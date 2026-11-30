from datetime import UTC, datetime

from sqlalchemy import select, update

from backend.schemas.config import Settings
from database.models import Config, Cycle, Device, Run


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def run_view(r):
    return dict(id=r.id, mode=r.mode, started=r.started, ended=r.ended, state=r.state)


class Repository:
    def __init__(self, sessions):
        self.sessions = sessions

    def recover(self):
        with self.sessions.begin() as s:
            s.execute(update(Run).where(Run.state == "running").values(state="interrupted", ended=now()))

    def config(self):
        with self.sessions() as s:
            row = s.get(Config, 1)
            return Settings.model_validate(row.value if row else {})

    def configure(self, value):
        with self.sessions.begin() as s:
            s.merge(Config(id=1, value=value.model_dump(mode="json")))

    def inventory(self, scope):
        with self.sessions() as s:
            return [d.value for d in s.scalars(select(Device).where(Device.scope == scope))]

    def save_discovery(self, scope, rows):
        stamp = now()
        with self.sessions.begin() as s:
            for row in rows:
                s.merge(Device(scope=scope, ip=row["ip"], value={**row, "seen": stamp}))

    def new_run(self, mode, settings, context, started):
        with self.sessions.begin() as s:
            r = Run(
                mode=mode,
                started=started,
                state="running",
                settings=settings.model_dump(mode="json"),
                context=context,
            )
            s.add(r)
            s.flush()
            return r.id

    def finish(self, rid, state):
        with self.sessions.begin() as s:
            s.execute(update(Run).where(Run.id == rid).values(state=state, ended=now()))

    def record(self, rid, sequence, stamp, rows, findings, anomalies):
        with self.sessions.begin() as s:
            s.add(
                Cycle(
                    run_id=rid,
                    sequence=sequence,
                    timestamp=stamp,
                    observations=rows,
                    findings=findings,
                    anomalies=anomalies,
                )
            )

    def runs(self, limit=100, before=None):
        with self.sessions() as s:
            q = select(Run)
            if before is not None:
                q = q.where(Run.id < before)
            return [run_view(r) for r in s.scalars(q.order_by(Run.id.desc()).limit(limit))]

    def run(self, rid=None):
        with self.sessions() as s:
            r = s.get(Run, rid) if rid is not None else s.scalar(select(Run).order_by(Run.id.desc()).limit(1))
            if not r:
                raise KeyError("No matching monitoring run")
            return {**run_view(r), "settings": r.settings, "context": r.context}

    def cycles(self, rid, limit=60, before=None):
        with self.sessions() as s:
            q = select(Cycle).where(Cycle.run_id == rid)
            if before is not None:
                q = q.where(Cycle.sequence < before)
            result = [
                dict(
                    sequence=c.sequence,
                    timestamp=c.timestamp,
                    observations=c.observations,
                    findings=c.findings,
                    anomalies=c.anomalies,
                )
                for c in s.scalars(q.order_by(Cycle.sequence.desc()).limit(limit))
            ]
            return result[::-1]
