import asyncio
import ipaddress
import logging

from core.connectivity import icmp, tcp
from core.dns_analyzer import dns_probe
from core.route_analyzer import traceroute

log = logging.getLogger(__name__)


def plan(settings, interface, inventory):
    network = ipaddress.IPv4Network(interface["cidr"])
    if any(ip not in network for ip in settings.local_targets):
        raise ValueError("Local monitoring targets must be on the selected interface subnet")
    gateway = interface["gateway"] if settings.include_gateway else None
    nodes = {str(ip): "local" for ip in settings.local_targets}
    for row in sorted(inventory, key=lambda d: ipaddress.IPv4Address(d["ip"])):
        if row["role"] == "device" and len(nodes) < 32:
            nodes.setdefault(row["ip"], "local")
    nodes[interface["ip"]] = "self"
    if gateway:
        nodes[gateway] = "gateway"
    nodes.update({str(ip): "external" for ip in settings.internet_targets})
    return nodes


async def collect(settings, nodes, sequence):
    limit = asyncio.Semaphore(settings.concurrency)

    async def guarded(kind, ip, role, fn, *args):
        async with limit:
            try:
                return await fn(*args)
            except Exception as exc:
                log.warning("Probe adapter error (%s, %s)", kind, type(exc).__name__)
                return dict(
                    kind=kind, target=str(ip), role=role, state="unknown", detail="Probe adapter error"
                )

    jobs = [
        guarded("icmp", ip, role, icmp, ip, role, settings.attempts, settings.timeout_s)
        for ip, role in nodes.items()
    ]
    for svc in settings.services:
        role = "external" if svc.ip.is_global else nodes.get(str(svc.ip), "local")
        jobs.append(guarded("tcp", svc.ip, role, tcp, svc.ip, svc.port, role, settings.timeout_s))
    for server in settings.dns_servers:
        jobs.append(
            guarded(
                "dns",
                server,
                "resolver",
                dns_probe,
                server,
                settings.dns_name,
                settings.timeout_s,
                settings.dns_port,
            )
        )
    if settings.route_target and (sequence - 1) % settings.route_every == 0:
        jobs.append(
            guarded(
                "route",
                settings.route_target,
                "route",
                traceroute,
                settings.route_target,
                settings.max_hops,
                settings.timeout_s,
            )
        )
    return list(await asyncio.gather(*jobs))
