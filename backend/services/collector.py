import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from backend.schemas.config import Settings
from core import demo, network_monitor
from core.network_interfaces import interfaces, select_interface
from database.repository import now
from diagnostics.anomaly_detector import WINDOW, detect
from diagnostics.fault_engine import diagnose

log = logging.getLogger(__name__)


def scope_key(interface, settings):
    return f"{interface['name']}|{interface['cidr']}|{settings.authorized_cidr}"


def device_snapshot(interface, inventory, nodes):
    values = {d["ip"]: dict(d) for d in inventory}
    for ip, role in nodes.items():
        if role != "external":
            values.setdefault(
                ip,
                dict(
                    ip=ip,
                    mac=interface["mac"] if role == "self" else None,
                    role="device" if role == "local" else role,
                    evidence="Local interface" if role == "self" else "Configured target",
                    status="unknown",
                ),
            )
    return list(values.values())


class Collector:
    def __init__(self, repo):
        self.repo = repo
        self.lock = asyncio.Lock()
        self.task = None
        self.current = None

    @property
    def running(self):
        return self.task is not None and not self.task.done()

    async def start(self, mode):
        async with self.lock:
            if self.running:
                raise RuntimeError("A run is already active")
            cfg = await asyncio.to_thread(self.repo.config) if mode == "live" else Settings(attempts=4)
            if mode == "demo":
                interface, devices, nodes = demo.IFACE, demo.inventory(), {}
            else:
                interface = select_interface(
                    await asyncio.to_thread(interfaces), cfg.interface, cfg.authorized_cidr
                )
                inventory = await asyncio.to_thread(self.repo.inventory, scope_key(interface, cfg))
                nodes = network_monitor.plan(cfg, interface, inventory)
                devices = device_snapshot(interface, inventory, nodes)
            stamp = datetime.now(UTC)
            if mode == "demo":
                stamp -= timedelta(seconds=(demo.SEED - 1) * cfg.interval_s)
            rid = await asyncio.to_thread(
                self.repo.new_run, mode, cfg, dict(interface=interface, devices=devices), stamp.isoformat()
            )
            self.current = rid
            self.task = asyncio.create_task(self._loop(rid, mode, cfg, nodes, stamp))
            return rid

    async def _loop(self, rid, mode, cfg, nodes, start):
        previous = []
        seq = 0
        end = "stopped"
        try:
            while True:
                seq += 1
                if mode == "demo":
                    rows = demo.observations(seq)
                else:
                    rows = await network_monitor.collect(cfg, nodes, seq)
                stamp = (
                    (start + timedelta(seconds=(seq - 1) * cfg.interval_s)).isoformat()
                    if mode == "demo" and seq <= demo.SEED
                    else now()
                )
                commit = asyncio.create_task(
                    asyncio.to_thread(
                        self.repo.record, rid, seq, stamp, rows, diagnose(rows, cfg), detect(rows, previous)
                    )
                )
                try:
                    await asyncio.shield(commit)
                except asyncio.CancelledError:
                    await commit
                    raise
                previous = (previous + [rows])[-WINDOW:]
                if mode != "demo" or seq >= demo.SEED:
                    await asyncio.sleep(cfg.interval_s)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            end = "error"
            log.error("Collector stopped (%s)", type(exc).__name__)
        finally:
            await asyncio.to_thread(self.repo.finish, rid, end)

    async def stop(self):
        async with self.lock:
            if not self.running:
                return False
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            # Covers cancellation before the task's first instruction.
            await asyncio.to_thread(self.repo.finish, self.current, "stopped")
            return True
