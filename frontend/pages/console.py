import json
from datetime import datetime

import streamlit as st

from frontend.client import call
from visualization.charts import series
from visualization.topology import figure

TITLES = [
    "Network Overview",
    "Device Discovery",
    "Live Monitoring",
    "Network Performance",
    "DNS Diagnostics",
    "Route Analysis",
    "Fault Diagnosis",
    "Anomaly Detection",
    "Network Topology",
    "Historical Reports",
    "System Configuration",
]


def fmt(v, unit="", digits=1):
    return "—" if v is None else f"{v:,.{digits}f}{unit}"


def time_text(value):
    if not value:
        return "Awaiting a completed cycle"
    return datetime.fromisoformat(value).strftime("%d %b %Y · %H:%M:%S UTC")


def start_controls():
    a, b = st.columns(2)
    if a.button("Start live monitoring", type="primary", width="stretch"):
        st.session_state["new_run_id"] = call("/monitoring/start", "POST", body={"mode": "live"})["run_id"]
        st.rerun()
    if b.button("Start simulated demo", width="stretch"):
        st.session_state["new_run_id"] = call("/monitoring/start", "POST", body={"mode": "demo"})["run_id"]
        st.rerun()


def empty():
    with st.container(border=True):
        st.subheader("Start your first run")
        st.write(
            "Live monitoring uses the saved interface and targets. The simulated demo opens a repeatable incident history using documentation addresses."
        )
        start_controls()


def run_label(run):
    return f"Run {run['id']} · {'Simulated' if run['mode'] == 'demo' else 'Live'} · {run['state']}"


def heading(report):
    run, w = report["run"], report["window"]
    mode = "SIMULATED" if run["mode"] == "demo" else "LIVE SOURCE"
    st.caption(f"{mode}   /   RUN {run['id']:03d}   /   {run['state'].upper()}   /   {time_text(w['end'])}")


def line(cycles, field, kind, targets=None, unit="ms"):
    if not any(
        r.get(field) is not None and r["kind"] == kind and (targets is None or r["target"] in targets)
        for c in cycles
        for r in c["observations"]
    ):
        st.info("No measurements available for this series in the selected window.")
    else:
        st.plotly_chart(
            series(cycles, field, kind, targets, unit), width="stretch", config={"displayModeBar": False}
        )


def table(rows, fields=None):
    if not rows:
        st.caption("No observations in this window.")
        return
    if fields:
        rows = [{k: r.get(k) for k in fields} for r in rows]
    st.dataframe(rows, hide_index=True, width="stretch")


def evidence(finding):
    st.markdown(f"**{finding['problem']}**")
    st.caption(f"{finding['severity'].upper()}  /  EVIDENCE · {finding['strength'].upper()}")
    for item in finding["evidence"]:
        st.write("• " + item)
    st.write(finding["likely_cause"])
    for action in finding["recommendations"]:
        st.write("→ " + action)


def overview(r):
    summary, cycles = r["summary"], r["cycles"]
    tiles = st.columns(4)
    for box, (label, value) in zip(
        tiles,
        [
            ("Gateway", {"ok": "Reachable", "failed": "No reply"}.get(summary["gateway"], "Unknown")),
            ("Mean RTT", fmt(summary["avg_ms"], " ms")),
            ("ICMP loss", fmt(summary["loss_pct"], "%")),
            ("Active alerts", str(summary["active_alerts"])),
        ],
    ):
        box.metric(label, value, border=True)
    with st.container(border=True):
        a, b = st.columns([3, 2], vertical_alignment="center")
        a.subheader("Latency over time")
        options = list(
            dict.fromkeys(v["target"] for c in cycles for v in c["observations"] if v["kind"] == "icmp")
        )
        default = [
            v["target"]
            for v in r["latest_observations"]
            if v["kind"] == "icmp" and v["role"] in ("gateway", "external")
        ]
        selected = b.multiselect(
            "Chart targets",
            options,
            default=default or options[:3],
            label_visibility="collapsed",
            key=f"chart-{r['run']['id']}",
        )
        line(cycles, "avg_ms", "icmp", selected)
    a, b = st.columns([1, 1])
    with a.container(border=True):
        st.subheader("Device inventory")
        st.write(
            f"**{summary['discovered']} discovered** · {summary['online']} online · {summary['offline']} offline · {summary['devices'] - summary['online'] - summary['offline']} unknown"
        )
        table(r["devices"], ["ip", "role", "status"])
    with b.container(border=True):
        st.subheader("Latest findings")
        findings = cycles[-1]["findings"] if cycles else []
        for f in findings:
            st.markdown(f"**{f['problem']}**")
            st.caption(f"{f['severity'].upper()}  ·  {f['evidence'][0]}")
        if not findings:
            st.caption(
                "No rules triggered in the latest completed cycle." if cycles else "Awaiting evidence."
            )
    st.caption(
        f"Sampled gateway uptime {fmt(summary['uptime_pct'], '%')} across {summary['gateway_cycles']} measured gateway cycles. RTT and loss pool all ICMP samples in this window."
    )


def monitoring(r):
    status = call("/monitoring/status")
    if status["running"]:
        if st.button(f"Stop active run {status['latest']['id']}"):
            call("/monitoring/stop", "POST")
            st.rerun()
    else:
        start_controls()
    st.subheader("Latest probes")
    table(
        r["latest_observations"],
        [
            "kind",
            "role",
            "target",
            "port",
            "state",
            "sent",
            "received",
            "avg_ms",
            "jitter_ms",
            "loss_pct",
            "dns_ms",
            "connect_ms",
            "reason",
        ],
    )
    st.caption(
        "Unknown indicates unavailable evidence. Offline indicates zero Echo replies in the latest measured batch."
    )


def performance(r):
    metric = st.selectbox(
        "Measurement", ["Mean RTT", "Minimum RTT", "Maximum RTT", "Jitter", "ICMP loss", "TCP handshake"]
    )
    field = {
        "Mean RTT": "avg_ms",
        "Minimum RTT": "min_ms",
        "Maximum RTT": "max_ms",
        "Jitter": "jitter_ms",
        "ICMP loss": "loss_pct",
        "TCP handshake": "connect_ms",
    }[metric]
    line(
        r["cycles"],
        field,
        "tcp" if metric == "TCP handshake" else "icmp",
        unit="%" if field == "loss_pct" else "ms",
    )
    st.caption(
        f"{r['summary']['received']} replies / {r['summary']['sent']} ICMP attempts across {r['window']['cycles']} completed cycles."
    )
    table(
        r["latest_observations"] and [v for v in r["latest_observations"] if v["kind"] in ("icmp", "tcp")],
        [
            "target",
            "kind",
            "port",
            "min_ms",
            "avg_ms",
            "max_ms",
            "jitter_ms",
            "loss_pct",
            "connect_ms",
            "state",
        ],
    )


def dns_page(r):
    line(r["cycles"], "dns_ms", "dns")
    st.subheader("Resolver comparison")
    table(
        [v for v in r["latest_observations"] if v["kind"] == "dns"],
        ["target", "query", "responded", "state", "rcode", "answers", "dns_ms", "transport", "reason"],
    )
    st.caption(
        "Response time includes negative answers. A resolver can respond successfully with NXDOMAIN or SERVFAIL while the requested lookup fails."
    )


def route_page(r):
    traces = [(c, v) for c in r["cycles"] for v in c["observations"] if v["kind"] == "route"]
    if not traces:
        st.info("No route sample in this window. Configure a route target, then start a live run.")
        return
    c, trace = traces[-1]
    st.caption(f"Target {trace['target']} · {time_text(c['timestamp'])}")
    a, b, d = st.columns(3)
    st.caption(trace.get("method", "Simulated trace" if r["run"]["mode"] == "demo" else "Route probe"))
    a.metric("Destination", "Reached" if trace.get("reached") else "Unconfirmed", border=True)
    b.metric("Destination TTL", trace.get("hop_count") or "—", border=True)
    d.metric("First silent TTL", trace.get("first_silent_ttl") or "—", border=True)
    table(trace.get("hops", []), ["ttl", "ip", "rtt_ms", "marker"])
    st.caption(
        "A silent hop means no TTL response arrived before the deadline. Later hops may still reply. This trace cannot establish transit packet loss."
    )


def faults(r):
    items = r["findings"]
    scope = st.radio("Show", ["Latest cycle", "Selected window"], horizontal=True)
    if scope == "Latest cycle":
        items = [f for f in items if r["cycles"] and f["sequence"] == r["cycles"][-1]["sequence"]]
    if not items:
        st.info("No diagnostic rule triggered for the selected cycles.")
    for f in reversed(items):
        with st.expander(f"{f['severity'].upper()} · {f['problem']} · cycle {f['sequence']}"):
            st.caption(time_text(f["timestamp"]))
            evidence(f)


def anomaly_page(r):
    st.write(
        "Each series is compared with up to 24 prior cycles from this run. A numerical baseline needs eight earlier values. Three consecutive failures are tracked separately."
    )
    hits = r["anomalies"]
    if not hits:
        st.info("No statistical deviations or failure streaks in this window.")
        return
    st.metric("Anomaly observations", len(hits), border=True)
    table(
        hits[::-1],
        [
            "sequence",
            "target",
            "port",
            "metric",
            "current",
            "mean",
            "sd",
            "threshold",
            "baseline_n",
            "detail",
        ],
    )
    st.caption(
        "A deviation describes unusual behavior. Confirm its operational impact with the probe evidence and fault rules."
    )


def topology_page(r):
    data = call("/topology", params={"run_id": r["run"]["id"]})
    st.plotly_chart(figure(data), width="stretch", config={"displayModeBar": False})
    st.caption(
        "Dotted edge = configured default route. Unconnected points share an inventory. Physical cabling, switch ports and wireless associations are unknown."
    )
    table(data["nodes"], ["role", "ip", "mac", "status", "evidence"])


def reports_page(r):
    st.write(
        f"Report covers {r['window']['cycles']} completed cycles from {time_text(r['window']['start'])} to {time_text(r['window']['end'])}."
    )
    st.caption(
        "Exports include IP addresses and available MAC addresses. Review live exports before sharing."
    )
    run = r["run"]
    name = f"netpulse-{run['mode']}-run-{run['id']}"
    a, b = st.columns(2)
    a.download_button(
        "Download JSON",
        json.dumps(r, indent=2),
        file_name=name + ".json",
        mime="application/json",
        width="stretch",
    )
    from backend.services.reports import csv_export

    b.download_button(
        "Download CSV", csv_export(r), file_name=name + ".csv", mime="text/csv", width="stretch"
    )
    st.subheader("Recommended checks")
    for action in r["recommendations"]:
        st.write("• " + action)
    if not r["recommendations"]:
        st.caption("No recommendations in the selected window.")
    table([r["summary"]])


def discovery():
    cfg = call("/network/config")
    st.caption("LIVE NETWORK  /  ACTIVE DISCOVERY")
    st.write(
        "Discovery sends probes to the entered on-link range. Only use a subnet you own or have explicit permission to monitor."
    )
    with st.form("scope"):
        cidr = st.text_input(
            "Authorized IPv4 range",
            value=cfg["authorized_cidr"] or "",
            placeholder="Configure a CIDR in System Configuration first",
        )
        method = st.selectbox(
            "Discovery method",
            ["auto", "icmp"],
            format_func=lambda v: "ARP with ICMP fallback" if v == "auto" else "ICMP and neighbor cache",
        )
        authorized = st.checkbox("I am authorized to probe this range.")
        submitted = st.form_submit_button("Discover devices", disabled=not cfg["authorized_cidr"])
    if submitted:
        if not authorized:
            st.warning("Confirm authorization before starting discovery.")
        else:
            with st.spinner("Discovering devices on the approved subnet…"):
                res = call(
                    "/network/discover",
                    "POST",
                    body={"cidr": cidr, "authorized": True, "method": method},
                    timeout=2100,
                )
            st.success(f"{len(res['devices'])} devices observed via {res['method'].upper()}.")
            for w in res["warnings"]:
                st.info(w)
    st.subheader("Saved discovery inventory")
    table(call("/network/devices")["devices"], ["ip", "mac", "role", "status", "evidence", "seen"])
    st.caption(
        "Status here reflects the last discovery sighting. Cached ARP entries do not establish current reachability."
    )


def configuration():
    cfg = call("/network/config")
    rows = call("/network/interfaces")["interfaces"]
    st.subheader("Local IPv4 interfaces")
    table(rows, ["name", "ip", "netmask", "cidr", "gateway", "up", "default"])
    st.subheader("Monitoring settings")
    st.caption("Changes take effect when the next live run starts.")
    names = list(dict.fromkeys(r["name"] for r in rows if r["up"]))
    options = [None, *names]
    with st.form("settings"):
        a, b = st.columns(2)
        iface = a.selectbox(
            "Monitoring interface",
            options,
            index=options.index(cfg["interface"]) if cfg["interface"] in options else 0,
            format_func=lambda v: v or "Automatic",
        )
        cidr = b.text_input(
            "Authorized discovery CIDR", cfg["authorized_cidr"] or "", placeholder="Blank disables discovery"
        )
        gateway = st.checkbox("Monitor the default gateway when available", cfg["include_gateway"])
        local = st.text_input(
            "Local device IPv4 addresses",
            ", ".join(cfg["local_targets"]),
            help="Comma-separated on-link targets.",
        )
        internet = st.text_input(
            "Internet reachability targets",
            ", ".join(cfg["internet_targets"]),
            help="Comma-separated public IPv4 literals. Blank disables these checks.",
        )
        services = st.text_input(
            "TCP services",
            ", ".join(f"{v['ip']}:{v['port']}" for v in cfg["services"]),
            help="IPv4:port pairs separated by commas.",
        )
        a, b = st.columns(2)
        servers = a.text_input("DNS server IPv4 addresses", ", ".join(cfg["dns_servers"]))
        name = b.text_input("DNS query name", cfg["dns_name"])
        route = st.text_input("Traceroute destination IPv4", cfg["route_target"] or "")
        updated = dict(cfg)
        with st.expander("Timing, limits and alert thresholds"):
            for key, label, lo, hi in [
                ("interval_s", "Interval after each completed cycle (s)", 2, 3600),
                ("timeout_s", "Probe timeout (s)", 0.2, 5.0),
                ("attempts", "Echo attempts per target", 2, 6),
                ("concurrency", "Concurrent probes", 1, 16),
                ("dns_port", "DNS service port", 1, 65535),
                ("route_every", "Cycles between traces", 1, 120),
                ("max_hops", "Maximum route TTL", 1, 20),
                ("latency_ms", "High mean RTT (ms)", 0.0, 60000.0),
                ("jitter_ms", "High jitter (ms)", 0.0, 60000.0),
                ("loss_pct", "High ICMP loss (%)", 0.0, 100.0),
            ]:
                cast = float if isinstance(lo, float) else int
                updated[key] = st.number_input(label, min_value=lo, max_value=hi, value=cast(cfg[key]))
        if st.form_submit_button("Save configuration", type="primary"):

            def entries(value):
                return [v.strip() for v in value.split(",") if v.strip()]

            try:
                endpoints = []
                for value in entries(services):
                    host, port = value.rsplit(":", 1)
                    endpoints.append({"ip": host.strip(), "port": int(port)})
            except ValueError:
                st.error("Each TCP service needs an IPv4 address and numeric port separated by a colon.")
                return
            updated.update(
                interface=iface,
                authorized_cidr=cidr.strip() or None,
                include_gateway=gateway,
                local_targets=entries(local),
                internet_targets=entries(internet),
                services=endpoints,
                dns_servers=entries(servers),
                dns_name=name.strip(),
                route_target=route.strip() or None,
            )
            call("/network/config", "PUT", body=updated)
            st.success("Configuration saved for the next run.")


VIEWS = {
    "Network Overview": overview,
    "Live Monitoring": monitoring,
    "Network Performance": performance,
    "DNS Diagnostics": dns_page,
    "Route Analysis": route_page,
    "Fault Diagnosis": faults,
    "Anomaly Detection": anomaly_page,
    "Network Topology": topology_page,
    "Historical Reports": reports_page,
}
