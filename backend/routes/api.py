import asyncio
import json
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response

from backend.schemas.config import Discover, Settings, Start
from backend.services.collector import scope_key
from backend.services.reports import build_report, csv_export
from core.network_discovery import check_scope, discover
from core.network_interfaces import interfaces, select_interface
from visualization.topology import graph_data

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=1000)]
RunId = Annotated[int | None, Query(ge=1)]
Before = Annotated[int | None, Query(ge=1)]


def window(req, rid, limit, before=None):
    repo = req.app.state.repo
    try:
        run = repo.run(rid)
    except KeyError:
        raise HTTPException(404, "No matching run. Start a live or simulated run first.") from None
    return run, repo.cycles(run["id"], limit, before)


@router.get("/health")
def health(req: Request):
    req.app.state.repo.config()
    return {"status": "ok", "service": "netpulse"}


@router.get("/network/interfaces")
def list_interfaces():
    return {"interfaces": interfaces()}


@router.get("/network/config", response_model=Settings)
def config(req: Request):
    return req.app.state.repo.config()


@router.put("/network/config", response_model=Settings)
def configure(req: Request, value: Settings):
    if value.interface or value.authorized_cidr:
        try:
            select_interface(interfaces(), value.interface, value.authorized_cidr)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    req.app.state.repo.configure(value)
    return value


@router.get("/network/devices")
def devices(req: Request):
    cfg = config(req)
    try:
        iface = select_interface(interfaces(), cfg.interface, cfg.authorized_cidr)
    except ValueError:
        return {"devices": []}
    return {"devices": req.app.state.repo.inventory(scope_key(iface, cfg))}


@router.post("/network/discover")
async def discovery(req: Request, body: Discover):
    state = req.app.state
    if state.discovery_lock.locked():
        raise HTTPException(409, "Discovery is already running")
    async with state.discovery_lock:
        cfg = await asyncio.to_thread(state.repo.config)
        try:
            iface = check_scope(cfg, body, await asyncio.to_thread(interfaces))
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        result = await discover(body, cfg, iface)
        await asyncio.to_thread(state.repo.save_discovery, scope_key(iface, cfg), result["devices"])
        return result


@router.post("/monitoring/start", status_code=201)
async def start(req: Request, body: Start):
    try:
        rid = await req.app.state.collector.start(body.mode)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return {"run_id": rid, "mode": body.mode}


@router.post("/monitoring/stop")
async def stop(req: Request):
    return {"stopped": await req.app.state.collector.stop()}


@router.get("/monitoring/status")
async def status(req: Request):
    state = req.app.state
    runs = await asyncio.to_thread(state.repo.runs, 1)
    return {"running": state.collector.running, "latest": runs[0] if runs else None}


@router.get("/monitoring/runs")
def history(req: Request, limit: Limit = 100, before: Before = None):
    return {"runs": req.app.state.repo.runs(limit, before)}


@router.get("/monitoring/metrics")
def metrics(req: Request, run_id: RunId = None, limit: Limit = 60, before: Before = None):
    run, cycles = window(req, run_id, limit, before)
    return {"run": run, "cycles": cycles}


@router.get("/diagnostics")
def diagnoses(req: Request, run_id: RunId = None, limit: Limit = 1, before: Before = None):
    run, cycles = window(req, run_id, limit, before)
    return {
        "run": run,
        "findings": [
            dict(**f, sequence=c["sequence"], timestamp=c["timestamp"]) for c in cycles for f in c["findings"]
        ],
    }


@router.get("/anomalies")
def anomalies(req: Request, run_id: RunId = None, limit: Limit = 60, before: Before = None):
    run, cycles = window(req, run_id, limit, before)
    return {
        "run": run,
        "anomalies": [
            dict(**a, sequence=c["sequence"], timestamp=c["timestamp"])
            for c in cycles
            for a in c["anomalies"]
        ],
    }


@router.get("/topology")
def topology(req: Request, run_id: RunId = None):
    report = build_report(*window(req, run_id, 1))
    return {
        "mode": report["run"]["mode"],
        **graph_data(report["devices"], report["run"]["context"]["interface"]),
    }


@router.get("/reports")
def reports(
    req: Request,
    run_id: RunId = None,
    limit: Limit = 60,
    before: Before = None,
    format: Literal["json", "csv"] = "json",
    download: bool = False,
):
    report = build_report(*window(req, run_id, limit, before))
    if format == "csv" or download:
        rid = report["run"]["id"]
        return Response(
            csv_export(report) if format == "csv" else json.dumps(report, indent=2),
            media_type="text/csv" if format == "csv" else "application/json",
            headers={
                "Content-Disposition": f'attachment; filename="netpulse-{report["run"]["mode"]}-{rid}.{format}"'
            },
        )
    return report
