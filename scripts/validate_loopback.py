"""Opt-in real-network integration check, isolated to the loopback interface."""

import contextlib
import json
import os
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import dns.message
import dns.rrset
import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]


class LocalDNS(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        query = dns.message.from_wire(data)
        reply = dns.message.make_response(query)
        reply.answer.append(dns.rrset.from_text(query.question[0].name, 30, "IN", "A", "127.0.0.1"))
        sock.sendto(reply.to_wire(), self.client_address)


def check(client, iface, port, dns_port):
    cfg = {
        "interface": iface,
        "authorized_cidr": "127.0.0.1/32",
        "include_gateway": False,
        "local_targets": ["127.0.0.1"],
        "dns_servers": ["127.0.0.1"],
        "dns_port": dns_port,
        "dns_name": "health.test",
        "services": [{"ip": "127.0.0.1", "port": port}],
        "route_target": "127.0.0.1",
        "max_hops": 2,
        "route_every": 1,
        "interval_s": 2,
        "attempts": 2,
        "timeout_s": 1,
    }
    client.put("/network/config", json=cfg).raise_for_status()
    inventory = (
        client.post("/network/discover", json={"cidr": "127.0.0.1/32", "authorized": True})
        .raise_for_status()
        .json()
    )
    assert [r["ip"] for r in inventory["devices"]] == ["127.0.0.1"]
    client.post("/monitoring/start", json={"mode": "live"}).raise_for_status()
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        report = client.get("/reports").raise_for_status().json()
        if report["window"]["cycles"] >= 2:
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("Timed out waiting for two persisted loopback cycles")
    client.post("/monitoring/stop").raise_for_status()
    probes = {r["kind"]: r for r in report["latest_observations"]}
    assert probes["tcp"]["state"] == "ok", probes["tcp"]
    assert probes["dns"]["answers"] == ["127.0.0.1"], probes["dns"]
    assert probes["icmp"]["received"] == cfg["attempts"], probes["icmp"]
    assert probes["route"]["reached"] and probes["route"]["hop_count"] == 1, probes["route"]
    assert "observations" in client.get("/reports", params={"format": "csv"}).raise_for_status().text
    print(
        json.dumps(
            {"cycles": report["window"]["cycles"], "mode": report["run"]["mode"], "probes": probes}, indent=2
        )
    )


def main():
    iface = next(
        n
        for n, addrs in psutil.net_if_addrs().items()
        if any(a.family == socket.AF_INET and a.address == "127.0.0.1" for a in addrs)
    )
    with (
        tempfile.TemporaryDirectory() as tmp,
        socketserver.UDPServer(("127.0.0.1", 0), LocalDNS) as dns_server,
    ):
        threading.Thread(target=dns_server.serve_forever, daemon=True).start()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        api = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            cwd=ROOT,
            env={**os.environ, "NETPULSE_DB": str(Path(tmp) / "loopback.sqlite3")},
            stdout=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10, trust_env=False) as client:
                for _ in range(100):
                    with contextlib.suppress(httpx.ConnectError):
                        if client.get("/health").is_success:
                            break
                    time.sleep(0.1)
                check(client, iface, port, dns_server.server_address[1])
        finally:
            api.terminate()
            api.wait(timeout=10)
            dns_server.shutdown()


if __name__ == "__main__":
    main()
