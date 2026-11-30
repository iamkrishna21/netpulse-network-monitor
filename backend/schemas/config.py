from ipaddress import IPv4Address, IPv4Network
from typing import Annotated, Literal

import dns.name
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PRIVATE = tuple(
    IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8")
)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


def endpoint(value: IPv4Address) -> IPv4Address:
    if value.is_multicast or value.is_unspecified or value.is_reserved:
        raise ValueError("Choose a unicast IPv4 host address")
    return value


def local_cidr(value: IPv4Network) -> IPv4Network:
    if value.num_addresses > 256 or not any(value.subnet_of(n) for n in PRIVATE):
        raise ValueError(
            "Choose an aligned private, link-local or loopback IPv4 CIDR with at most 256 addresses"
        )
    return value


class Service(Input):
    ip: IPv4Address
    port: int = Field(ge=1, le=65535)

    _ip = field_validator("ip")(endpoint)


class Settings(Input):
    authorized_cidr: IPv4Network | None = None
    interface: str | None = Field(default=None, min_length=1, max_length=80)
    include_gateway: bool = True
    local_targets: list[IPv4Address] = Field(default_factory=list, max_length=24)
    internet_targets: list[IPv4Address] = Field(default_factory=list, max_length=6)
    services: list[Service] = Field(default_factory=list, max_length=12)
    dns_servers: list[IPv4Address] = Field(default_factory=list, max_length=6)
    dns_port: int = Field(default=53, ge=1, le=65535)
    dns_name: str = Field(default="example.org", min_length=1, max_length=253)
    route_target: IPv4Address | None = None
    route_every: int = Field(default=6, ge=1, le=120)
    max_hops: int = Field(default=8, ge=1, le=20)
    interval_s: int = Field(default=15, ge=2, le=3600)
    timeout_s: float = Field(default=1, ge=0.2, le=5, allow_inf_nan=False)
    attempts: int = Field(default=3, ge=2, le=6)
    concurrency: int = Field(default=6, ge=1, le=16)
    latency_ms: float = Field(default=100, gt=0, le=60000, allow_inf_nan=False)
    jitter_ms: float = Field(default=25, gt=0, le=60000, allow_inf_nan=False)
    loss_pct: float = Field(default=25, gt=0, le=100, allow_inf_nan=False)

    @field_validator("authorized_cidr")
    @classmethod
    def scope(cls, v):
        return local_cidr(v) if v else None

    @field_validator("dns_name")
    @classmethod
    def domain(cls, v):
        import re

        name = v.rstrip(".")
        if not name or any(
            not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
            for part in name.split(".")
        ):
            raise ValueError("Enter a DNS hostname using ASCII labels")
        dns.name.from_text(name)
        return name.lower()

    @model_validator(mode="after")
    def addresses(self):
        for ip in (
            self.local_targets
            + self.internet_targets
            + self.dns_servers
            + ([self.route_target] if self.route_target else [])
        ):
            endpoint(ip)
        if any(not ip.is_global for ip in self.internet_targets):
            raise ValueError("Internet targets must be globally routable IPv4 addresses")
        if any(not any(ip in n for n in PRIVATE) for ip in self.local_targets):
            raise ValueError("Local targets must use private, link-local or loopback IPv4 addresses")
        for items in (self.local_targets, self.internet_targets, self.dns_servers):
            if len(items) != len(set(items)):
                raise ValueError("Remove duplicate probe targets")
        if len({(s.ip, s.port) for s in self.services}) != len(self.services):
            raise ValueError("Remove duplicate TCP services")
        return self


class Discover(Input):
    cidr: IPv4Network
    authorized: Annotated[bool, Field(strict=True)] = False
    method: Literal["auto", "icmp"] = "auto"
    _cidr = field_validator("cidr")(local_cidr)


class Start(Input):
    mode: Literal["live", "demo"] = "live"
