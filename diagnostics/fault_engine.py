from diagnostics.recommendations import ACTIONS


def diagnose(rows, settings):
    results = []

    def emit(code, title, severity, cause, strength, evidence):
        results.append(
            dict(
                code=code,
                problem=title,
                severity=severity,
                likely_cause=cause,
                strength=strength,
                evidence=evidence,
                recommendations=ACTIONS[code],
            )
        )

    pings = [r for r in rows if r["kind"] == "icmp" and r["state"] != "unknown"]
    gateways = [r for r in pings if r["role"] == "gateway"]
    gateway_ok = any(r["state"] == "ok" for r in gateways)
    local_down = [r["target"] for r in pings if r["role"] == "local" and r["state"] == "failed"]
    if any(r["state"] == "failed" for r in gateways):
        evidence = [
            f"Gateway {r['target']} returned 0/{r['sent']} Echo replies."
            for r in gateways
            if r["state"] == "failed"
        ]
        evidence += [f"Local target {ip} also failed ICMP." for ip in local_down]
        emit(
            "gateway",
            "Gateway unreachable by ICMP",
            "critical" if len(local_down) >= 2 else "warning",
            "Local access link or gateway impairment, or gateway ICMP filtering.",
            "corroborated" if len(local_down) >= 2 else "limited",
            evidence,
        )
    if local_down:
        emit(
            "device",
            "Local device reachability failure",
            "warning",
            "Device offline, address changed, access link interrupted, or ICMP blocked.",
            "moderate" if gateway_ok else "limited",
            [f"No Echo replies from {ip}." for ip in local_down]
            + (["Gateway responded during this cycle."] if gateway_ok else []),
        )

    direct = [
        r
        for r in rows
        if r["role"] == "external" and r["kind"] in ("icmp", "tcp") and r["state"] != "unknown"
    ]
    positive = {r["target"] for r in direct if r["state"] == "ok" or r.get("reason") == "refused"}
    failed = {r["target"] for r in direct if r["state"] == "failed"} - positive
    dns = [r for r in rows if r["kind"] == "dns" and r["state"] == "failed"]
    if dns:
        emit(
            "dns",
            "DNS resolution failure",
            "warning",
            "Resolver path, resolver policy or DNS record issue. Response codes narrow the possibilities.",
            "corroborated" if gateway_ok and positive else "limited",
            [f"{r['target']} lookup of {r['query']} returned {r['reason']}." for r in dns]
            + ([f"Direct IP connectivity observed to {', '.join(sorted(positive))}."] if positive else [])
            + (["Gateway responded."] if gateway_ok else []),
        )
    if failed and not positive:
        emit(
            "internet",
            "External connectivity checks failed",
            "critical" if len(failed) >= 2 and gateway_ok else "warning",
            "WAN path impairment, a target policy, or failure at the selected endpoints.",
            "corroborated" if len(failed) >= 2 and gateway_ok else "limited",
            [f"Direct IP probes failed for {ip}." for ip in sorted(failed)]
            + (["Local gateway responded."] if gateway_ok else []),
        )
        for r in rows:
            if r["kind"] != "route" or r["target"] not in failed or not gateway_ok or len(failed) < 2:
                continue
            markers = [
                h
                for h in r.get("hops", [])
                if h["marker"] in ("!N", "!H")
                and h["ip"]
                and h["ttl"] > 1
                and h["ip"] not in {g["target"] for g in gateways} | {r["target"]}
            ]
            if markers:
                emit(
                    "upstream",
                    "Potential upstream routing problem",
                    "warning",
                    "An intermediate router reported an unreachable network or host.",
                    "corroborated",
                    [
                        f"{len(failed)} external IPs failed while the gateway responded.",
                        f"Route to {r['target']}, TTL {markers[0]['ttl']}, returned {markers[0]['marker']}.",
                    ],
                )
    for field, threshold, code, title, cause, unit in [
        (
            "avg_ms",
            settings.latency_ms,
            "latency",
            "High round-trip latency",
            "Queuing, path distance or endpoint scheduling.",
            "ms",
        ),
        (
            "loss_pct",
            settings.loss_pct,
            "loss",
            "Excessive ICMP loss",
            "Echo requests or replies dropped, delayed or rate-limited.",
            "%",
        ),
        (
            "jitter_ms",
            settings.jitter_ms,
            "unstable",
            "Unstable round-trip timing",
            "Variable queuing, radio contention or scheduling delays.",
            "ms",
        ),
    ]:
        hit = [r for r in pings if r.get(field) is not None and r[field] >= threshold]
        if hit:
            emit(
                code,
                title,
                "warning",
                cause,
                "measured",
                [
                    f"{r['target']} measured {r[field]:g}{unit} (threshold {threshold:g}{unit}, {r['sent']} probes)."
                    for r in hit
                ],
            )
    return results
