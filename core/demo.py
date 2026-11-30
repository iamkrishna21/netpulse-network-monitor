"""Deterministic documentation-only addresses. No network adapters run in this mode."""

import math

from core.connectivity import summarize

SEED = 20
IFACE = dict(
    name="demo0",
    ip="192.0.2.10",
    mac="02:00:00:00:00:10",
    netmask="255.255.255.0",
    cidr="192.0.2.0/24",
    gateway="192.0.2.1",
    up=True,
    default=True,
)


def inventory():
    values = [(10, "self"), (1, "gateway"), (21, "device"), (32, "device"), (43, "device")]
    return [
        dict(
            ip=f"192.0.2.{n}",
            role=role,
            mac=IFACE["mac"] if role == "self" else f"02:00:00:00:00:{n:02x}",
            evidence="Simulated inventory",
            status="online",
        )
        for n, role in values
    ]


def observations(seq):
    phase = seq % 32
    rows = []
    for i, (ip, role) in enumerate(
        [
            ("192.0.2.10", "self"),
            ("192.0.2.1", "gateway"),
            ("192.0.2.21", "local"),
            ("192.0.2.32", "local"),
            ("192.0.2.43", "local"),
            ("198.51.100.10", "external"),
            ("203.0.113.20", "external"),
        ]
    ):
        base = (0.3, 2, 4, 8, 6, 27, 34)[i]
        samples = [round(base * (1 + 0.12 * math.sin(seq * 0.7 + i + j * 0.45)), 2) for j in range(4)]
        if phase in (18, 19, 20, 21) and i == 6:
            samples = [110 + phase, None, 164 + phase, 121 + phase]
        if (phase in (24, 25, 26) and i in (5, 6)) or (phase in (28, 29) and i in (1, 2, 3)):
            samples = [None] * 4
        rows.append(
            dict(
                kind="icmp",
                target=ip,
                role=role,
                state="ok" if any(v is not None for v in samples) else "failed",
                samples_ms=samples,
                **summarize(samples),
            )
        )
    for server in ("192.0.2.53", "192.0.2.54"):
        fail = phase in (13, 14, 15) and server.endswith(".53")
        rows.append(
            dict(
                kind="dns",
                target=server,
                query="demo.example",
                role="resolver",
                state="failed" if fail else "ok",
                responded=True,
                transport="UDP",
                dns_ms=round(8 + math.sin(seq) * 2, 2),
                rcode="SERVFAIL" if fail else "NOERROR",
                reason="SERVFAIL" if fail else None,
                answers=[] if fail else ["198.51.100.10"],
            )
        )
    fail = phase in (24, 25, 26)
    rows.append(
        dict(
            kind="tcp",
            role="external",
            target="198.51.100.10",
            port=443,
            state="failed" if fail else "ok",
            connect_ms=None if fail else round(30 + 3 * math.sin(seq), 2),
            reason="timeout" if fail else None,
        )
    )
    route = [
        dict(ttl=1, ip="192.0.2.1", rtt_ms=2.1, marker=None),
        dict(ttl=2, ip=None, rtt_ms=None, marker=None),
        dict(ttl=3, ip="203.0.113.1", rtt_ms=18.4, marker="!N" if fail else None),
    ]
    if not fail:
        route.append(dict(ttl=4, ip="198.51.100.10", rtt_ms=31.8, marker=None))
    rows.append(
        dict(
            kind="route",
            role="route",
            target="198.51.100.10",
            state="unknown" if fail else "ok",
            reached=not fail,
            observed_ttls=len(route),
            hop_count=None if fail else 4,
            first_silent_ttl=2,
            hops=route,
            detail="Simulated TTL responses",
        )
    )
    return rows
