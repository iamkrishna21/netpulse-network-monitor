import csv
import io
import json
from statistics import mean


def build_report(run, cycles):
    all_rows = [r for c in cycles for r in c["observations"]]
    latest = cycles[-1] if cycles else {}
    latest_rows = latest.get("observations", [])
    icmp = [r for r in all_rows if r["kind"] == "icmp" and r.get("sent")]
    samples = [s for r in icmp for s in r["samples_ms"] if s is not None]
    sent, received = sum(r["sent"] for r in icmp), sum(r["received"] for r in icmp)
    gateways = [r for r in icmp if r["role"] == "gateway"]
    current_gw = next(
        (r["state"] for r in latest_rows if r["role"] == "gateway" and r["kind"] == "icmp"), "unknown"
    )
    current_ips = {r["target"]: r["state"] for r in latest_rows if r["kind"] == "icmp"}
    devices = [
        {**d, "status": {"ok": "online", "failed": "offline"}.get(current_ips.get(d["ip"]), "unknown")}
        for d in run["context"]["devices"]
    ]
    findings = [
        dict(**f, timestamp=c["timestamp"], sequence=c["sequence"]) for c in cycles for f in c["findings"]
    ]
    anomalies = [
        dict(**a, timestamp=c["timestamp"], sequence=c["sequence"]) for c in cycles for a in c["anomalies"]
    ]
    dns = [
        dict(**r, timestamp=c["timestamp"]) for c in cycles for r in c["observations"] if r["kind"] == "dns"
    ]
    summary = dict(
        devices=len(devices),
        discovered=sum(d["evidence"] != "Configured target" for d in devices),
        online=sum(d["status"] == "online" for d in devices),
        offline=sum(d["status"] == "offline" for d in devices),
        gateway=current_gw,
        avg_ms=round(mean(samples), 3) if samples else None,
        min_ms=min(samples, default=None),
        max_ms=max(samples, default=None),
        loss_pct=round(100 * (sent - received) / sent, 2) if sent else None,
        sent=sent,
        received=received,
        gateway_cycles=len(gateways),
        uptime_pct=round(100 * sum(r["state"] == "ok" for r in gateways) / len(gateways), 2)
        if gateways
        else None,
        active_alerts=len(latest.get("findings", [])),
    )
    return dict(
        run=run,
        window=dict(
            cycles=len(cycles), start=cycles[0]["timestamp"] if cycles else None, end=latest.get("timestamp")
        ),
        summary=summary,
        devices=devices,
        latest_observations=latest_rows,
        dns=dns,
        findings=findings,
        anomalies=anomalies,
        cycles=cycles,
        recommendations=sorted({action for f in findings for action in f["recommendations"]}),
    )


def csv_export(report):
    """Long-form CSV keeps scalar analysis fields and nested evidence intact."""
    buf = io.StringIO(newline="")
    fields = ["run_id", "mode", "section", "sequence", "timestamp", "target", "field", "value"]
    out = csv.DictWriter(buf, fieldnames=fields)
    out.writeheader()

    def add(section, record, seq=None, stamp=None):
        for field, val in record.items():
            value = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list)) else val
            out.writerow(
                dict(
                    run_id=report["run"]["id"],
                    mode=report["run"]["mode"],
                    section=section,
                    sequence=seq,
                    timestamp=stamp,
                    target=record.get("target", record.get("ip")),
                    field=field,
                    value=value,
                )
            )

    add("window", report["window"])
    add("summary", report["summary"])
    for device in report["devices"]:
        add("device", device)
    for c in report["cycles"]:
        for section in ("observations", "findings", "anomalies"):
            for i, row in enumerate(c[section], 1):
                add(f"{section}/{i}", row, c["sequence"], c["timestamp"])
    for action in report["recommendations"]:
        add("recommendation", {"action": action})
    return buf.getvalue()
