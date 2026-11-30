# Networking concepts in NetPulse

## Interfaces, subnets and the default route

An IPv4 interface has an address and a contiguous subnet mask. Applying the mask to the address yields the network prefix. For example, the documentation address 192.0.2.10 with mask 255.255.255.0 belongs to 192.0.2.0/24. A /30 typically has four addresses, including two ordinary hosts. Python's `ipaddress.hosts()` also handles /31 point-to-point networks and /32 host routes.

psutil enumerates IPv4 addresses, masks, link-layer addresses and administrative link state. macOS `route -n get default` or Linux `ip -4 route show default` supplies the gateway and interface when available. A tunnel may have an interface route without a numeric next hop. The gateway can then remain unknown. An interface being up only establishes local link state.

Before discovery, NetPulse requires an explicitly approved request, an allowed prefix inside the configured prefix, and an active interface whose connected network contains the requested prefix. This avoids an apparent private subnet silently becoming a routed discovery target. Numeric IPs also eliminate surprise name resolution during an address sweep. Monitoring endpoints use the OS routing table. VPN policy and more-specific routes can change which path traffic actually takes.

## ARP and device inventory

IPv4 Ethernet needs a link-layer destination. For a directly connected IP the sender broadcasts an ARP request asking who owns that IP. An owner can reply with its MAC. For a routed destination, the next-hop gateway normally supplies the MAC used on the local segment. A switched LAN and a routed path are different layers of observation.

Optional Scapy discovery transmits paced ARP requests on the selected interface. The fallback sends single, bounded, interface-bound ICMP probes and reads the OS neighbor table for available MACs. The table is local kernel state. Entries may have aged, and proxy ARP or virtual interfaces may associate many IPs with one MAC. A cached entry alone enters the inventory with unknown reachability. The application records the evidence source and discovery timestamp.

The topology uses a dotted logical edge for the configured default route. Hosts discovered in the same subnet have no inferred physical edges. An IP can be reassigned, so an inventory key identifies an address within a scope, not a durable hardware identity.

## ICMP, latency, jitter and loss

Echo Request and Echo Reply are ICMP messages carried by IP. The native ping utility reports elapsed round-trip time in milliseconds. NetPulse runs a finite number of single-request probes per target, uses numeric output and parses the utility's RTT. Process startup time is outside the RTT supplied by ping. Scheduling and endpoint processing still influence the result.

For a batch with RTTs `[10, 14, missing, 20, 26]` ms:

| Quantity | Calculation | Result |
| --- | --- | --- |
| Loss | (5 attempts − 4 replies) / 5 | 20% |
| Mean RTT | (10 + 14 + 20 + 26) / 4 | 17.5 ms |
| Minimum / maximum | Extremes of received RTTs | 10 / 26 ms |
| Jitter | Mean of absolute successive RTT changes for adjacent successful attempts | (4 + 6) / 2 = 5 ms |

A missing reply breaks the adjacency chain. No eligible pair yields unknown jitter. A missing utility, restricted socket or unrecognized error makes the batch unknown and removes it from the loss denominator. This jitter metric describes RTT variability. One-way delay variation requires different instrumentation and clock assumptions. A three-attempt batch can report loss only in coarse steps.

## DNS over UDP and TCP

A DNS client sends a question containing a name, record type and class. NetPulse asks each configured resolver for an A record with the same absolute name. dnspython matches the response to the question and retries over TCP when the UDP response is truncated. The normal service port is 53. An alternate port supports local forwarders and the isolated integration test.

A recursive resolver may answer from cache or contact upstream servers. Client-observed time covers this exchange and any TCP fallback. The response exposes the RCODE, transport, returned addresses and measured duration. NOERROR plus a terminal A RRset can include a CNAME chain. NXDOMAIN means the resolver says the name does not exist. NOERROR without the requested record is NODATA. SERVFAIL reports resolver-side failure. A timeout cannot distinguish server overload, filtering and an unavailable path.

Different answers across resolvers can be ordinary cache, CDN, geography or split-horizon behavior. The dashboard compares observations without declaring answer differences malicious.

## TCP and service availability

A TCP connection normally begins with SYN, SYN-ACK and ACK. NetPulse times a nonblocking socket connect to a configured IPv4/port using a monotonic timer. It closes the socket immediately after success. This measures connection establishment from the client, including client scheduling. It does not measure TLS validation, HTTP latency, application readiness or payload throughput.

A refused connection often indicates an active reject or a closed listener. It is evidence against a blanket IP-connectivity outage, even though that service check failed. A timeout is ambiguous. UDP has no analogous connection handshake. DNS uses an application response to establish that a query was answered.

## Traceroute and missing hops

Routers decrement the IPv4 TTL. When TTL expires, a router may send ICMP Time Exceeded. Native numeric UDP traceroute sends one probe per TTL up to a configured cap. An ICMP port-unreachable reply normally terminates a UDP trace at the destination. NetPulse parses the responding addresses, reported RTTs and explicit unreachable markers. If the utility cannot supply a route, a bounded TTL-limited ICMP Echo walk is available. The fallback stores an intermediate RTT only when timing is actually available.

One TTL can be silent while a later one responds. The intermediate router may forward transit traffic while filtering, deprioritizing or rate-limiting its own control-plane replies. Each RTT includes the return path from that hop. Subtracting adjacent RTTs does not establish individual link delay. The destination TTL is reported only when the destination replies. A loopback response at TTL 1 represents a local probe with zero intervening routers.

## Sampling and scale

The collector waits the configured interval after each complete cycle. Slow probes increase the time between observations. A timestamp is the UTC completion time of the cycle. Probes within one cycle run concurrently or queue at the semaphore, so their wire times need not be identical. A single vantage point cannot prove where a failure occurred. Comparing target roles and independent protocols provides evidence for the next troubleshooting step.
