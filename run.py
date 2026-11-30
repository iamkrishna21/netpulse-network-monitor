"""Launch the API and dashboard natively. All servers bind to loopback."""

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def main():
    api, ui = (
        int(os.environ.get(key, default))
        for key, default in [("NETPULSE_API_PORT", 8765), ("NETPULSE_UI_PORT", 8766)]
    )
    if api == ui:
        raise SystemExit("Choose distinct API and dashboard ports.")
    for port in (api, ui):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                raise SystemExit(f"Loopback port {port} is unavailable: {exc}") from None
    address = f"http://127.0.0.1:{api}"
    env = {**os.environ, "NETPULSE_API": address, "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}
    children = []

    def terminate(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, terminate)
    try:
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(api),
                    "--no-access-log",
                ],
                cwd=ROOT,
                env=env,
            )
        )
        for _ in range(100):
            if children[0].poll() is not None:
                raise SystemExit("API exited during startup. See the error above.")
            try:
                with urlopen(address + "/health", timeout=0.5) as res:
                    if res.status == 200:
                        break
            except (URLError, TimeoutError):
                time.sleep(0.15)
        else:
            raise SystemExit("Timed out waiting for the API.")
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "streamlit",
                    "run",
                    "frontend/app.py",
                    "--server.port",
                    str(ui),
                    "--server.address",
                    os.environ.get("NETPULSE_UI_BIND", "127.0.0.1"),
                    "--server.headless",
                    "true",
                ],
                cwd=ROOT,
                env=env,
            )
        )
        print(f"Dashboard http://127.0.0.1:{ui}   API {address}/docs", flush=True)
        while all(p.poll() is None for p in children):
            time.sleep(0.4)
        raise SystemExit("A server exited. See the process output above.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in reversed(children):
            if p.poll() is None:
                p.terminate()
        for p in children:
            try:
                p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    main()
