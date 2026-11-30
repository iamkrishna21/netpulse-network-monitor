import asyncio
import csv
import io
from unittest.mock import AsyncMock

import httpx

from backend.main import create_app
from database.connection import connect
from database.repository import Repository
from backend.schemas.config import Settings

IFACE = dict(
    name="lo0",
    ip="127.0.0.1",
    netmask="255.0.0.0",
    cidr="127.0.0.0/8",
    up=True,
    default=False,
    mac=None,
    gateway=None,
)


def test_api_contract_and_persistence(tmp_path, monkeypatch):
    from backend.routes import api
    from backend.services import collector
    from core import network_discovery

    for module in (api, collector):
        monkeypatch.setattr(module, "interfaces", lambda: [IFACE])
    monkeypatch.setattr(network_discovery, "neighbors", lambda *a: {})
    path = tmp_path / "history.sqlite3"

    async def exercise():
        app = create_app(path)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client,
        ):
            assert (await client.get("/health")).json()["status"] == "ok"
            assert (await client.get("/reports")).status_code == 404
            assert (await client.get("/network/interfaces")).json()["interfaces"] == [IFACE]
            assert (
                await client.put("/network/config", json={"authorized_cidr": "8.8.8.0/24"})
            ).status_code == 422
            cfg = {"authorized_cidr": "127.0.0.1/32", "interface": "lo0"}
            assert (await client.put("/network/config", json=cfg)).is_success
            assert (await client.get("/network/config")).json()["interface"] == "lo0"
            assert (
                await client.post("/network/discover", json={"cidr": cfg["authorized_cidr"]})
            ).status_code == 403
            result = await client.post(
                "/network/discover", json={"cidr": cfg["authorized_cidr"], "authorized": True}
            )
            assert result.json()["devices"][0]["role"] == "self"
            assert (await client.get("/network/devices")).json()["devices"][0]["seen"]
            assert (
                await client.post(
                    "/monitoring/start", json={"mode": "demo"}, headers={"Origin": "https://example.org"}
                )
            ).status_code == 403
            started = await client.post("/monitoring/start", json={"mode": "demo"})
            assert started.status_code == 201
            assert (await client.post("/monitoring/start", json={"mode": "live"})).status_code == 409
            assert (await client.get("/monitoring/status")).json()["running"]
            for _ in range(200):
                cycles = (await client.get("/monitoring/metrics")).json()["cycles"]
                if len(cycles) >= 20:
                    break
                await asyncio.sleep(0.01)
            assert len(cycles) == 20
            assert (await client.post("/monitoring/stop")).json()["stopped"]
            assert not (await client.post("/monitoring/stop")).json()["stopped"]
            for route, key in [
                ("diagnostics", "findings"),
                ("anomalies", "anomalies"),
                ("topology", "nodes"),
            ]:
                assert (await client.get("/" + route)).json()[key]
            assert (await client.get("/monitoring/runs")).json()["runs"][0]["state"] == "stopped"
            json_report = (await client.get("/reports", params={"limit": 3, "before": 20})).json()
            assert [c["sequence"] for c in json_report["cycles"]] == [17, 18, 19]
            assert json_report["summary"]["loss_pct"] > 0
            assert (await client.get("/reports", params={"limit": 0})).status_code == 422
            response = await client.get("/reports?format=csv")
            assert "attachment" in response.headers["content-disposition"]
            parsed = list(csv.DictReader(io.StringIO(response.text)))
            assert {r["mode"] for r in parsed} == {"demo"} and any(
                r["section"] == "recommendation" for r in parsed
            )
            assert (await client.get("/openapi.json")).json()["paths"]["/monitoring/start"]
            assert (await client.get("/health", headers={"Host": "untrusted.example"})).status_code == 400
            original = started.json()["run_id"]
            # A later live run must never inherit historical demo evidence.
            monkeypatch.setattr(collector.network_monitor, "collect", AsyncMock(return_value=[]))
            live = (await client.post("/monitoring/start", json={"mode": "live"})).json()["run_id"]
            assert live != original
            report = (await client.get("/reports", params={"run_id": original})).json()
            assert report["run"]["mode"] == "demo" and report["window"]["cycles"] == 20
        engine, sessions = connect(path)
        try:
            repo = Repository(sessions)
            assert repo.config().interface == "lo0"
            assert len(repo.cycles(original)) == 20 and repo.run(live)["state"] == "stopped"
        finally:
            engine.dispose()

    asyncio.run(exercise())


def test_interrupted_run_recovery(tmp_path):
    engine, sessions = connect(tmp_path / "recovery.sqlite3")
    repo = Repository(sessions)
    rid = repo.new_run("live", Settings(), {}, "2026-01-01T00:00:00+00:00")
    repo.recover()
    assert repo.run(rid)["state"] == "interrupted"
    assert repo.run(rid)["ended"]
    engine.dispose()
