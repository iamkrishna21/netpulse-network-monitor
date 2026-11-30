import asyncio
import socket
from types import SimpleNamespace
from unittest.mock import AsyncMock

import dns.exception
import dns.message
import dns.rrset
import psutil
import pytest
from pydantic import ValidationError

from backend.schemas.config import Discover, Settings
from core import connectivity as con
from core import dns_analyzer as da
from core import network_discovery as nd
from core import network_interfaces as ni
from core import network_monitor as nm
from core.route_analyzer import parse_route

IFACE = dict(
    name="test0",
    ip="192.168.8.1",
    netmask="255.255.255.0",
    cidr="192.168.8.0/24",
    mac="02:00:00:00:00:01",
    up=True,
    default=True,
    gateway="192.168.8.254",
)


@pytest.mark.parametrize(
    "cidr",
    [
        "0.0.0.0/0",
        "8.8.8.0/24",
        "192.168.8.2/24",
        "10.0.0.0/23",
        "2001:db8::/64",
        "100.64.0.0/24",
        "not-a-range",
    ],
)
def test_cidr_rejected(cidr):
    with pytest.raises(ValidationError):
        Discover(cidr=cidr, authorized=True)


@pytest.mark.parametrize(
    "part",
    [
        {"internet_targets": ["10.0.0.1"]},
        {"local_targets": ["192.168.1.999"]},
        {"dns_servers": ["::1"]},
        {"services": [{"ip": "0.0.0.0", "port": 443}]},
        {"dns_name": "bad..name"},
        {"route_target": "224.0.0.1"},
        {"concurrency": 99},
    ],
)
def test_input_rejected(part):
    with pytest.raises(ValidationError):
        Settings(**part)


def test_interface_detection(monkeypatch):
    def addr(family, address, netmask=None):
        return SimpleNamespace(family=family, address=address, netmask=netmask)

    monkeypatch.setattr(
        ni.psutil,
        "net_if_addrs",
        lambda: {
            "test0": [addr(socket.AF_INET, IFACE["ip"], IFACE["netmask"]), addr(psutil.AF_LINK, IFACE["mac"])]
        },
    )
    monkeypatch.setattr(ni.psutil, "net_if_stats", lambda: {"test0": SimpleNamespace(isup=True)})
    monkeypatch.setattr(ni.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(ni, "command", lambda args: " gateway: 192.168.8.254\n interface: test0\n")
    assert ni.interfaces() == [IFACE]
    assert ni.select_interface([IFACE])["default"]


def test_scope_requires_consent_config_and_on_link():
    cfg = Settings(authorized_cidr="192.168.8.0/24")
    req = Discover(cidr="192.168.8.0/30")
    with pytest.raises(PermissionError):
        nd.check_scope(cfg, req, [IFACE])
    req.authorized = True
    assert nd.check_scope(cfg, req, [IFACE]) == IFACE
    with pytest.raises(PermissionError):
        nd.check_scope(Settings(), req, [IFACE])
    with pytest.raises(ValueError):
        nd.check_scope(cfg, req, [{**IFACE, "up": False}])


def test_arp_fallback_and_stale_neighbors(monkeypatch):
    def restricted(*a):
        raise PermissionError()

    monkeypatch.setattr(nd, "arp_sweep", restricted)
    ping = AsyncMock(return_value=None)
    monkeypatch.setattr(nd, "ping_sample", ping)
    monkeypatch.setattr(
        nd, "neighbors", lambda *args: {"192.168.8.2": "02:00:00:00:00:02", "192.168.8.99": "invalid"}
    )
    req = Discover(cidr="192.168.8.0/30", authorized=True)
    result = asyncio.run(nd.discover(req, Settings(authorized_cidr="192.168.8.0/24"), [IFACE]))
    assert result["method"] == "icmp" and result["warnings"]
    assert [(r["role"], r["status"]) for r in result["devices"]] == [
        ("self", "online"),
        ("device", "unknown"),
    ]
    ping.assert_awaited_once_with("192.168.8.2", 1, "test0")


def test_active_arp(monkeypatch):
    monkeypatch.setattr(nd, "arp_sweep", lambda *a: {"192.168.8.2": "02:00:00:00:00:02"})
    monkeypatch.setattr(nd, "neighbors", lambda *a: {})
    r = asyncio.run(
        nd.discover(
            Discover(cidr="192.168.8.0/30", authorized=True),
            Settings(authorized_cidr="192.168.8.0/24"),
            [IFACE],
        )
    )
    assert r["devices"][1]["evidence"] == "ARP reply" and r["devices"][1]["status"] == "online"


def test_statistics():
    actual = con.summarize([10, 14, None, 20, 26])
    assert actual == dict(sent=5, received=4, loss_pct=20, avg_ms=17.5, min_ms=10, max_ms=26, jitter_ms=5)
    assert con.summarize([None, None])["avg_ms"] is None
    assert con.summarize([])["loss_pct"] is None


@pytest.mark.parametrize(
    "result,expected", [((0, "64 bytes time=2.40 ms"), 2.4), ((2, "100.0% packet loss"), None)]
)
def test_ping_parse(monkeypatch, result, expected):
    monkeypatch.setattr(con, "utility", AsyncMock(return_value=result))
    assert asyncio.run(con.ping_sample("127.0.0.1", 0.2)) == expected


def test_permission_error_excluded(monkeypatch):
    monkeypatch.setattr(
        con, "utility", AsyncMock(return_value=(2, "Operation not permitted; 100.0% packet loss"))
    )
    r = asyncio.run(con.icmp("127.0.0.1", "self", 2, 0.2))
    assert r["state"] == "unknown" and "loss_pct" not in r


@pytest.mark.parametrize(
    "rcode,records,success", [(0, True, True), (3, False, False), (2, False, False), (0, False, False)]
)
def test_dns_positive_and_negative(monkeypatch, rcode, records, success):
    async def reply(query, *args, **kwargs):
        msg = dns.message.make_response(query)
        msg.set_rcode(rcode)
        if records:
            msg.answer.append(dns.rrset.from_text("demo.example.", 60, "IN", "A", "192.0.2.1"))
            # Simulate parsing a received wire message, including its RRset index.
            msg = dns.message.from_wire(msg.to_wire())
        return msg, False

    monkeypatch.setattr(da.dns.asyncquery, "udp_with_fallback", reply)
    r = asyncio.run(da.dns_probe("127.0.0.1", "demo.example", 0.2))
    assert r["responded"] and (r["state"] == "ok") == success and r["dns_ms"] >= 0


def test_dns_timeout(monkeypatch):
    monkeypatch.setattr(da.dns.asyncquery, "udp_with_fallback", AsyncMock(side_effect=dns.exception.Timeout))
    r = asyncio.run(da.dns_probe("127.0.0.1", "demo.example", 0.2))
    assert not r["responded"] and r["state"] == "failed"


def test_trace_gaps_and_markers():
    rows = parse_route("traceroute to host\n 1  192.0.2.1  1.2 ms\n 2  *\n 3  203.0.113.1  18.2 ms !N\n")
    assert rows[1]["ip"] is None and rows[2]["marker"] == "!N" and rows[2]["ttl"] == 3


def test_schedule_and_bounded_concurrency(monkeypatch):
    active = peak = 0

    async def probe(ip, role, *args):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.001)
        active -= 1
        return dict(kind="icmp", target=ip, role=role, state="ok")

    monkeypatch.setattr(nm, "icmp", probe)
    route = AsyncMock(return_value={"kind": "route"})
    monkeypatch.setattr(nm, "traceroute", route)
    cfg = Settings(local_targets=["192.168.8.2", "192.168.8.3"], route_target="192.168.8.1", concurrency=2)
    nodes = nm.plan(cfg, IFACE, [])
    asyncio.run(nm.collect(cfg, nodes, 1))
    asyncio.run(nm.collect(cfg, nodes, 2))
    assert peak == 2 and route.await_count == 1 and nodes[IFACE["gateway"]] == "gateway"
    with pytest.raises(ValueError):
        nm.plan(Settings(local_targets=["10.0.0.2"]), IFACE, [])


def test_narrow_discovery_cannot_target_link_broadcast():
    cfg = Settings(authorized_cidr="192.168.8.0/24")
    with pytest.raises(ValueError, match="broadcast"):
        nd.check_scope(cfg, Discover(cidr="192.168.8.255/32", authorized=True), [IFACE])


def test_ttl_fallback_retains_missing_hop_rtt(monkeypatch):
    from core import route_analyzer as ra

    target = "192.0.2.50"
    monkeypatch.setattr(ra, "utility", AsyncMock(return_value=(None, "unavailable")))
    monkeypatch.setattr(
        ra,
        "echo_utility",
        AsyncMock(
            side_effect=[
                (2, "36 bytes from 192.0.2.1: Time to live exceeded"),
                (2, "100% packet loss"),
                (0, "64 bytes from 192.0.2.50: icmp_seq=0 ttl=64 time=4.21 ms"),
            ]
        ),
    )
    trace = asyncio.run(ra.traceroute(target, 8, 1))
    assert trace["method"] == "icmp-ttl" and trace["hop_count"] == 3
    assert trace["first_silent_ttl"] == 2
    assert trace["hops"][0] == dict(ttl=1, ip="192.0.2.1", rtt_ms=None, marker=None)


def test_native_route_preserves_silence(monkeypatch):
    from core import route_analyzer as ra

    monkeypatch.setattr(ra, "utility", AsyncMock(return_value=(0, " 1  192.0.2.1  2.3 ms\n 2  *\n")))
    result = asyncio.run(ra.traceroute("192.0.2.9", 2, 1))
    assert result["state"] == "unknown" and result["hop_count"] is None
    assert result["method"] == "udp-traceroute" and result["first_silent_ttl"] == 2
