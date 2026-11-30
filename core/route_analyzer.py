import math
import re

from core.connectivity import echo_utility, utility


def parse_route(text):
    hops = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+(.*)$", line)
        if not m:
            continue
        body = m[2]
        address = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", body)
        timing = re.search(r"([\d.]+)\s*ms", body)
        marker = re.search(r"!(?:[A-Z]|\d+)", body)
        hops.append(
            dict(
                ttl=int(m[1]),
                ip=address[0] if address else None,
                rtt_ms=float(timing[1]) if timing else None,
                marker=marker[0] if marker else None,
            )
        )
    return hops


async def echo_route(ip, hops, timeout):
    """Fallback for systems with an Echo utility and no usable UDP traceroute."""
    result = []
    for ttl in range(1, hops + 1):
        code, out = await echo_utility(ip, timeout, ttl=ttl)
        if code is None or re.search("operation not permitted|permission denied|illegal option", out, re.I):
            break
        # An address printed in ping's header is never evidence of a responding hop.
        reply = re.search(r"bytes from ((?:\d{1,3}\.){3}\d{1,3})[^\n]*time[=<]\s*([\d.]+)\s*ms", out, re.I)
        intermediate = re.search(
            r"from ((?:\d{1,3}\.){3}\d{1,3})[^\n]*(?:time to live exceeded|time exceeded)", out, re.I
        )
        address = reply[1] if reply else (intermediate[1] if intermediate else None)
        result.append(dict(ttl=ttl, ip=address, rtt_ms=float(reply[2]) if reply else None, marker=None))
        if reply and address == str(ip):
            break
    return result


async def traceroute(ip, hops, timeout):
    wait = math.ceil(timeout)
    code, out = await utility(
        ["traceroute", "-n", "-q", "1", "-m", str(hops), "-w", str(wait), str(ip)], hops * (wait + 0.3) + 3
    )
    path = parse_route(out)
    method = "udp-traceroute"
    if not path and code != 0:
        path = await echo_route(ip, hops, timeout)
        method = "icmp-ttl"
    reached = any(h["ip"] == str(ip) and not h["marker"] for h in path)
    return dict(
        kind="route",
        target=str(ip),
        role="route",
        method=method,
        state="ok" if reached else "unknown",
        reached=reached,
        hops=path,
        observed_ttls=len(path),
        hop_count=next((h["ttl"] for h in path if h["ip"] == str(ip) and not h["marker"]), None),
        first_silent_ttl=next((h["ttl"] for h in path if not h["ip"]), None),
        detail="Destination responded"
        if reached
        else ("Partial route visibility" if path else "Route utility unavailable or restricted"),
    )
