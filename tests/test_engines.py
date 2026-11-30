from backend.schemas.config import Settings
from core.demo import IFACE, inventory, observations
from diagnostics.anomaly_detector import detect
from diagnostics.fault_engine import diagnose
from visualization.topology import graph_data


def codes(rows):
    return {f["code"]: f for f in diagnose(rows, Settings())}


def test_all_eight_hypotheses_have_evidence():
    covered = {}
    for phase in (14, 20, 24, 28):
        covered.update(codes(observations(phase)))
    assert set(covered) == {"dns", "gateway", "device", "internet", "upstream", "loss", "latency", "unstable"}
    assert all(
        f["evidence"] and f["recommendations"] and f["likely_cause"] and f["strength"]
        for f in covered.values()
    )
    assert covered["dns"]["strength"] == "corroborated"
    assert covered["gateway"]["strength"] == "corroborated"


def test_silent_ttl_and_refused_tcp():
    rows = observations(24)
    route = next(r for r in rows if r["kind"] == "route")
    route["hops"] = [{"ip": None, "ttl": 2, "marker": None}]
    assert "upstream" not in codes(rows)
    next(r for r in rows if r["kind"] == "tcp")["reason"] = "refused"
    assert "internet" not in codes(rows)


def test_unknowns_do_not_trigger_outage_rule():
    assert codes([dict(kind="icmp", target="192.0.2.1", role="gateway", state="unknown")]) == {}


def test_anomaly_excludes_current_and_handles_noise_floor():
    row = dict(kind="icmp", role="local", target="192.0.2.1", state="ok", avg_ms=10, loss_pct=0)
    past = [[row]] * 8
    candidate = {**row, "avg_ms": 30, "loss_pct": 25}
    assert detect([candidate], past[:7]) == []
    hits = detect([candidate], past)
    assert {h["metric"] for h in hits} == {"avg_ms", "loss_pct"}
    assert hits[0]["mean"] == 10 and hits[0]["threshold"] == 15
    assert not detect([{**row, "avg_ms": 12}], past)
    assert not detect([{**candidate, "target": "192.0.2.2"}], past)


def test_failures_must_be_consecutive_in_series():
    failure = dict(kind="dns", target="192.0.2.1", state="failed", query="demo.example")
    assert detect([failure], [[failure], [failure]])[0]["metric"] == "failure_streak"
    assert not detect([failure], [[failure], [{**failure, "state": "unknown"}]])


def test_topology_only_represents_known_route():
    data = graph_data(inventory(), IFACE)
    assert len(data["nodes"]) == 5
    assert data["edges"] == [
        dict(source=IFACE["ip"], target=IFACE["gateway"], relation="configured default route")
    ]


def test_unknown_route_adapter_error_preserves_other_findings():
    rows = [r for r in observations(24) if r["kind"] != "route"]
    rows.append(
        dict(
            kind="route", role="route", target="198.51.100.10", state="unknown", detail="Probe adapter error"
        )
    )
    assert "internet" in codes(rows) and "upstream" not in codes(rows)


def test_window_loss_is_weighted_and_missing_evidence_is_excluded():
    from backend.services.reports import build_report
    from core.connectivity import summarize

    def batch(role, samples):
        return dict(kind="icmp", role=role, target=role, state="ok", samples_ms=samples, **summarize(samples))

    run = {"context": {"devices": []}}
    rows = [
        batch("gateway", [10, None]),
        batch("self", [1, 1, 1, 1]),
        dict(kind="icmp", role="local", target="unknown", state="unknown"),
    ]
    c = dict(timestamp="2026-01-01T00:00:00+00:00", sequence=1, observations=rows, findings=[], anomalies=[])
    result = build_report(run, [c])["summary"]
    assert result["loss_pct"] == 16.67 and result["avg_ms"] == 2.8 and result["uptime_pct"] == 100
    assert build_report(run, [])["summary"]["uptime_pct"] is None
