import time

import dns.asyncquery
import dns.exception
import dns.flags
import dns.message
import dns.rcode
import dns.rdatatype


async def dns_probe(server, name, timeout, port=53):
    base = dict(kind="dns", target=str(server), role="resolver", port=port, query=name, responded=False)
    query = dns.message.make_query(name + ".", "A")
    start = time.perf_counter()
    try:
        response, used_tcp = await dns.asyncquery.udp_with_fallback(
            query, str(server), timeout=timeout, port=port
        )
    except dns.exception.Timeout:
        return dict(**base, state="failed", reason="timeout")
    except (OSError, dns.exception.DNSException) as exc:
        return dict(**base, state="unknown", reason=type(exc).__name__)
    # Follow the answer chain, so a CNAME alone or an unrelated A record is insufficient.
    chain = response.resolve_chaining()
    answered = response.rcode() == dns.rcode.NOERROR and chain.answer is not None
    base.update(
        responded=True,
        dns_ms=round((time.perf_counter() - start) * 1000, 3),
        transport="TCP" if used_tcp else "UDP",
        rcode=dns.rcode.to_text(response.rcode()),
        answers=sorted(r.address for r in chain.answer) if answered else [],
    )
    return dict(
        **base,
        state="ok" if answered else "failed",
        reason=None if answered else (base["rcode"] if response.rcode() else "NODATA"),
    )
