from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Config(Base):
    __tablename__ = "configuration"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class Device(Base):
    __tablename__ = "devices"
    scope: Mapped[str] = mapped_column(String, primary_key=True)
    ip: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    mode: Mapped[str]
    started: Mapped[str]
    ended: Mapped[str | None]
    state: Mapped[str]
    settings: Mapped[dict] = mapped_column(JSON)
    context: Mapped[dict] = mapped_column(JSON)


class Cycle(Base):
    __tablename__ = "cycles"
    __table_args__ = (UniqueConstraint("run_id", "sequence"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"))
    sequence: Mapped[int] = mapped_column(Integer)
    timestamp: Mapped[str]
    observations: Mapped[list] = mapped_column(JSON)
    findings: Mapped[list] = mapped_column(JSON)
    anomalies: Mapped[list] = mapped_column(JSON)
