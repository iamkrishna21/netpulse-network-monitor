import asyncio
import ipaddress
import platform
import re

from core.connectivity import ping_sample
from core.network_interfaces import command, select_interface


def check_scope(settings, request, rows):
    if not request.authorized:
        raise PermissionError("Confirm authorization for active discovery")
    if not settings.authorized_cidr or not request.cidr.subnet_of(settings.authorized_cidr):
        raise PermissionError("Requested range must be inside the configured authorized CIDR")
    iface = select_interface(rows, settings.interface, request.cidr)
    link = ipaddress.IPv4Network(iface["cidr"])
    if link.prefixlen < 31 and request.cidr.prefixlen >= 31:
        if any(ip in (link.network_address, link.broadcast_address) for ip in request.cidr.hosts()):
            raise ValueError(
                "Choose host addresses inside the selected link, excluding its network and broadcast addresses"
            )
    return iface


def neighbors(interface, network):
    macos = platform.system() == "Darwin"
    text = command(
        ["arp", "-an", "-i", interface] if macos else ["ip", "-4", "neigh", "show", "dev", interface]
    )
    result = {}
    for line in text.splitlines():
        ip = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", line)
        mac = re.search(r"\b(?:[a-f\d]{1,2}:){5}[a-f\d]{1,2}\b", line, re.IGNORECASE)
        if macos and f" on {interface} " not in f"{line} ":
            continue
        if ip and mac and ipaddress.IPv4Address(ip[0]) in network:
            normalized = ":".join(v.zfill(2).lower() for v in mac[0].split(":"))
            if normalized != "00:00:00:00:00:00" and not int(normalized[:2], 16) & 1:
                result[ip[0]] = normalized
    return result


def arp_sweep(network, iface, timeout):
    # Optional Scapy adapter; a single on-link request per destination, no packet capture retained.
    from scapy.all import ARP, Ether, srp

    answered, _ = srp(
        Ether(dst="ff:ff:ff:ff:ff:ff") / ARP(pdst=[str(ip) for ip in network.hosts()]),
        iface=iface,
        timeout=timeout,
        inter=0.015,
        retry=0,
        verbose=False,
    )
    return {
        str(reply.psrc): str(reply.hwsrc)
        for _, reply in answered
        if ipaddress.IPv4Address(reply.psrc) in network
    }


async def discover(request, settings, rows):
    interface = check_scope(settings, request, rows)
    network = request.cidr
    usable = set(str(ip) for ip in network.hosts())
    found, warnings = {}, []
    method = request.method
    if method == "auto" and not network.network_address.is_loopback:
        try:
            macs = await asyncio.to_thread(arp_sweep, network, interface["name"], settings.timeout_s)
            for ip, mac in macs.items():
                if ip in usable:
                    found[ip] = dict(ip=ip, mac=mac, evidence="ARP reply", status="online")
            method = "arp"
        except Exception:
            warnings.append("Raw ARP unavailable. Used bounded ICMP and the OS neighbor table.")
            method = "icmp"
    else:
        method = "icmp"
    if method == "icmp":
        limit = asyncio.Semaphore(settings.concurrency)

        async def check(ip):
            async with limit:
                try:
                    if await ping_sample(ip, settings.timeout_s, interface["name"]) is not None:
                        found[ip] = dict(ip=ip, mac=None, evidence="ICMP reply", status="online")
                except OSError:
                    return False
            return True

        outcomes = await asyncio.gather(*(check(ip) for ip in sorted(usable) if ip != interface["ip"]))
        if False in outcomes:
            warnings.append("Some ICMP probes could not execute. Inventory may be incomplete.")
    cached = await asyncio.to_thread(neighbors, interface["name"], network)
    for ip, mac in cached.items():
        if ip in usable:
            found.setdefault(ip, dict(ip=ip, evidence="OS neighbor cache", status="unknown"))["mac"] = mac
    if interface["ip"] in usable:
        ip = interface["ip"]
        found[ip] = dict(ip=ip, mac=interface["mac"], evidence="Local interface", status="online")
    for row in found.values():
        row["role"] = (
            "self"
            if row["ip"] == interface["ip"]
            else ("gateway" if row["ip"] == interface["gateway"] else "device")
        )
    return dict(
        interface=interface,
        method=method,
        warnings=warnings,
        devices=sorted(found.values(), key=lambda x: ipaddress.ip_address(x["ip"])),
    )
