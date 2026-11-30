import ipaddress
import platform
import shutil
import socket
import subprocess

import psutil


def command(args):
    executable = shutil.which(args[0])
    if not executable:
        return ""
    try:
        return subprocess.run(
            [executable, *args[1:]], capture_output=True, text=True, timeout=2, check=False
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def default_route():
    if platform.system() == "Darwin":
        lines = command(["route", "-n", "get", "default"]).splitlines()
        fields = dict(s.strip().split(": ", 1) for s in lines if ": " in s.strip())
        gateway, iface = fields.get("gateway"), fields.get("interface")
    else:
        line = command(["ip", "-4", "route", "show", "default"]).splitlines()
        parts = line[0].split() if line else []
        gateway = parts[parts.index("via") + 1] if "via" in parts else None
        iface = parts[parts.index("dev") + 1] if "dev" in parts else None
    try:
        return str(ipaddress.IPv4Address(gateway)), iface
    except (ValueError, TypeError):
        return None, iface


def interfaces():
    gateway, default = default_route()
    stats = psutil.net_if_stats()
    rows = []
    for name, addrs in psutil.net_if_addrs().items():
        mac = next((a.address for a in addrs if a.family == psutil.AF_LINK and a.address), None)
        for a in addrs:
            if a.family != socket.AF_INET or not a.netmask:
                continue
            try:
                network = ipaddress.IPv4Interface(f"{a.address}/{a.netmask}").network
            except ValueError:
                continue
            rows.append(
                dict(
                    name=name,
                    ip=a.address,
                    netmask=a.netmask,
                    cidr=str(network),
                    mac=mac,
                    up=bool(stats.get(name) and stats[name].isup),
                    default=name == default,
                    gateway=gateway if name == default else None,
                )
            )
    return rows


def select_interface(rows, name=None, cidr=None):
    eligible = [
        r
        for r in rows
        if r["up"]
        and (not name or r["name"] == name)
        and (not cidr or cidr.subnet_of(ipaddress.IPv4Network(r["cidr"])))
    ]
    if not eligible:
        raise ValueError("No active IPv4 interface matches the selected interface and subnet")
    return max(eligible, key=lambda r: (r["default"], not ipaddress.ip_address(r["ip"]).is_loopback))
