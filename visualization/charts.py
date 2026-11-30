import plotly.graph_objects as go

COLORS = ["#47d9b3", "#70b6f9", "#b399fd", "#f3ba6b", "#f08897", "#94c9db", "#c3cb76"]


def series(cycles, field, kind, targets=None, unit="ms"):
    fig = go.Figure()
    groups = {}
    for cycle in cycles:
        for r in cycle["observations"]:
            if r["kind"] != kind or (targets is not None and r["target"] not in targets):
                continue
            label = r["target"] + (f":{r['port']}" if r.get("port") else "")
            groups.setdefault(label, {})[cycle["timestamp"]] = r.get(field)
    dates = [c["timestamp"] for c in cycles]
    for i, (label, values) in enumerate(groups.items()):
        fig.add_scatter(
            x=dates,
            y=[values.get(t) for t in dates],
            name=label,
            mode="lines+markers",
            connectgaps=False,
            marker=dict(size=4),
            line=dict(width=2.3, color=COLORS[i % len(COLORS)]),
            hovertemplate=f"%{{y:.2f}} {unit}<extra>{label}</extra>",
        )
    fig.update_layout(
        height=310,
        margin=dict(l=8, r=10, t=10, b=8),
        hovermode="x unified",
        legend=dict(orientation="h", y=-0.16, font=dict(size=11)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(type="date", showgrid=False, tickformat="%H:%M:%S"),
        yaxis=dict(title=unit, gridcolor="#26313e", rangemode="tozero", zeroline=False),
    )
    return fig
