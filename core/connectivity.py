import asyncio
import errno
import math
import os
import platform
import re
import shutil
import socket
import statistics
import time
from contextlib import suppress


async def utility(args, budget):
    """Reap children on timeout and cancellation. Keep utility output in memory."""
    exe = shutil.which(args[0])
    if not exe:
        return None, "utility unavailable"
    try:
        proc = await asyncio.create_subprocess_exec(
            exe,
            *args[1:],
            env={**os.environ, "LC_ALL": "C"},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except OSError:
        return None, "utility could not start"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), budget)
        return proc.returncode, out.decode(errors="replace")
    except (TimeoutError, asyncio.CancelledError) as exc:
        with suppress(ProcessLookupError):
            proc.kill()
        await proc.communicate()
        if isinstance(exc, asyncio.CancelledError):
            raise
        return None, "utility deadline exceeded"


def summarize(samples):
    received = [v for v in samples if v is not None]
    adjacent = [abs(a - b) for a, b in zip(samples, samples[1:]) if a is not None and b is not None]
    return dict(
        sent=len(samples),
        received=len(received),
        loss_pct=round(100 * (len(samples) - len(received)) / len(samples), 2) if samples else None,
        avg_ms=round(statistics.mean(received), 3) if received else None,
        min_ms=min(received, default=None),
        max_ms=max(received, default=None),
        jitter_ms=round(statistics.mean(adjacent), 3) if adjacent else None,
    )


async def echo_utility(ip, timeout, interface=None, ttl=None):
    mac = platform.system() == "Darwin"
    wait = str(math.ceil(timeout * 1000) if mac else math.ceil(timeout))
    args = ["ping", "-n", "-c", "1", "-W", wait]
    if mac:
        args.extend(["-t", str(math.ceil(timeout))])
    if interface:
        args.extend(["-b" if mac else "-I", interface])
    if ttl is not None:
        args.extend(["-m" if mac else "-t", str(ttl)])
    return await utility([*args, str(ip)], math.ceil(timeout) + 1.5)


async def ping_sample(ip, timeout, interface=None):
    code, output = await echo_utility(ip, timeout, interface)
    match = re.search(r"time[=<]\s*([\d.]+)\s*ms", output)
    if code == 0 and match:
        return float(match[1])
    if code is not None and re.search(
        r"(100(?:\.0+)?% packet loss|0 (?:packets )?received|destination .*unreachable|request timeout)",
        output,
        re.IGNORECASE,
    ):
        if not re.search(r"(operation not permitted|permission denied)", output, re.IGNORECASE):
            return None
    raise OSError("ICMP utility unavailable, interrupted or restricted")


async def icmp(ip, role, attempts, timeout):
    base = dict(kind="icmp", target=str(ip), role=role)
    try:
        samples = []
        for i in range(attempts):
            if i:
                await asyncio.sleep(0.12)
            samples.append(await ping_sample(ip, timeout))
    except OSError as exc:
        return dict(**base, state="unknown", detail=str(exc))
    return dict(
        **base,
        state="ok" if any(v is not None for v in samples) else "failed",
        samples_ms=samples,
        **summarize(samples),
    )


async def tcp(ip, port, role, timeout):
    base = dict(kind="tcp", target=str(ip), role=role, port=port)
    loop = asyncio.get_running_loop()
    start = time.perf_counter()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setblocking(False)
        try:
            await asyncio.wait_for(loop.sock_connect(sock, (str(ip), port)), timeout)
            return dict(**base, state="ok", connect_ms=round((time.perf_counter() - start) * 1000, 3))
        except ConnectionRefusedError:
            return dict(**base, state="failed", reason="refused")
        except TimeoutError:
            return dict(**base, state="failed", reason="timeout")
        except OSError as exc:
            if exc.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.ETIMEDOUT):
                return dict(**base, state="failed", reason="unreachable")
            return dict(**base, state="unknown", reason="local_socket_error")
