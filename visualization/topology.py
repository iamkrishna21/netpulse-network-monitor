import networkx as nx
import plotly.graph_objects as go

COLORS = {"online": "#42d6ad", "offline": "#fb8b78", "unknown": "#8997ac"}


def graph_data(devices, interface):
    g = nx.Graph()
    for d in devices:
        g.add_node(d["ip"], **d)
    gateway, host = interface.get("gateway"), interface["ip"]
    if gateway and gateway in g and host in g and gateway != host:
        g.add_edge(host, gateway, relation="configured default route")
    return dict(
        nodes=[v for _, v in g.nodes(data=True)],
        edges=[dict(source=a, target=b, **v) for a, b, v in g.edges(data=True)],
    )


def figure(data):
    g = nx.Graph()
    g.add_nodes_from(n["ip"] for n in data["nodes"])
    g.add_edges_from((e["source"], e["target"]) for e in data["edges"])
    pos = nx.circular_layout(g)
    fig = go.Figure()
    for e in data["edges"]:
        a, b = pos[e["source"]], pos[e["target"]]
        fig.add_scatter(
            x=[a[0], b[0]],
            y=[a[1], b[1]],
            mode="lines",
            line=dict(color="#667798", dash="dot"),
            hoverinfo="skip",
        )
    for n in data["nodes"]:
        xy = pos[n["ip"]]
        fig.add_scatter(
            x=[xy[0]],
            y=[xy[1]],
            text=[f"{n['role'].upper()} · {n['ip']}"],
            customdata=[[n["status"], n.get("mac") or "unavailable"]],
            textposition="bottom center",
            mode="markers+text",
            marker=dict(
                color=COLORS[n["status"]], size=18, symbol="diamond" if n["role"] == "gateway" else "circle"
            ),
            hovertemplate="%{text}<br>%{customdata[0]}<br>MAC %{customdata[1]}<extra></extra>",
        )
    fig.update_layout(
        showlegend=False,
        height=420,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=15, r=15, t=20, b=20),
        xaxis=dict(visible=False, range=[-1.45, 1.45]),
        yaxis=dict(visible=False, range=[-1.25, 1.25]),
    )
    return fig
