# NetPulse technical interview guide

## 1. How does ARP find a neighbor?

Start with a routing decision. A host sending to a local IPv4 destination needs a link-layer address to construct an Ethernet frame. It asks the segment who owns that IP, receives an ARP reply and can cache the mapping. Sending outside the subnet normally uses the next-hop router's MAC. Explain why an ARP request does not enumerate peers across a router. In NetPulse, an active response, a locally configured address and a cached entry carry different evidence labels.

**Follow-up:** Can one MAC identify a physical device? Virtual interfaces, proxy ARP, address randomization and reassignment prevent that guarantee. Show the inventory and its timestamps.

## 2. How does DNS resolution work?

A stub client sends a query to a recursive resolver. The resolver can use cached data or traverse referrals from root to TLD to authoritative service. NetPulse sends the same absolute A-record question to explicit resolvers and follows the returned answer chain. It records the RCODE and duration. Explain why two legitimate resolvers can return different answers and why NXDOMAIN proves a DNS response was received.

**Follow-up:** What happens if a UDP answer is too large? A truncated response triggers a TCP retry through dnspython. Both legs contribute to the elapsed time.

## 3. Why use TCP and UDP probes?

TCP establishes connection state with a handshake and provides ordered reliable byte delivery. UDP sends independent datagrams. A successful TCP connect to an IP literal isolates the transport test from DNS. A UDP DNS question instead needs a matching application-level response. NetPulse closes each TCP socket after establishment and sends no credentials or application payload.

**Follow-up:** What does ECONNREFUSED tell you? The service was unavailable for that attempt and an endpoint or middlebox actively rejected the connection. A total path outage is less plausible.

## 4. What does ICMP measure?

Echo can establish a round trip to a responding host. Time Exceeded and Destination Unreachable supply control messages. Rate limits and filters can suppress these messages while other protocols work. The application uses the RTT reported by the native ping utility and excludes utility/permission errors from network-failure counts.

**Follow-up:** Why avoid using one failed ping to call a device dead? The probe exposes behavior for this protocol, target, vantage point and deadline.

## 5. How is subnet authorization enforced?

Show `backend/schemas/config.py` and `core/network_discovery.py`. The API accepts a strict IPv4 prefix in a supported local range. The requested scope must fit the configured authorized scope and an active interface prefix. Enumeration uses host addresses and caps the range at 256 addresses. Each discovery requires an affirmative authorization value. Configuration and permission are checked before sending packets.

**Whiteboard exercise:** Split a /24 into four /26s. The block starts are .0, .64, .128 and .192. Explain why a canonical network begins on one of those boundaries. Discuss the special treatment of /31 and /32.

## 6. How are latency, jitter and loss calculated?

Use `[10, 14, missing, 20, 26]` ms. Four successful samples yield a 17.5 ms average. One missing sample among five attempts yields 20% loss. Two eligible adjacent pairs yield jitter of 5 ms. Explain why reporting zero RTT for the missing sample biases the average downward. For a whole-window loss metric, sum lost and sent counts before dividing.

**Follow-up:** Why can a healthy link show one bad sample? Client scheduling, wireless contention, endpoint load or transient queues can affect individual observations.

## 7. How does traceroute work?

Increase TTL from one upward. Each responding router can identify where a probe expired. Native UDP traceroute and the fallback ICMP Echo walk can encounter different filtering or load-balanced paths. Report destination TTL only after receiving a destination reply. The first silent TTL describes missing response visibility. Later TTLs may still reveal routers or the destination.

**Follow-up:** Can a 200 ms second hop followed by a 20 ms third hop mean negative link latency? Each response has its own processing delay and return path, so differences between hop RTTs do not isolate link delay.

## 8. How do the fault and anomaly engines differ?

Walk through a healthy gateway, two successful direct-IP checks and one failed DNS lookup. The DNS evidence narrows the symptom. The next step depends on whether the resolver timed out or returned an explicit code. Show another case where several public IPs fail and a later intermediate hop explicitly reports a network unreachable error. Explain what remains unknown at a single vantage point.

Then show the baseline detector. Each target/port/query series compares its current value with preceding cycles. Eight earlier values, a 24-cycle window and a minimum excursion control sensitivity. Report the observed deviation and evidence strength. Operational impact still needs corroboration.

## 9. What are the main limitations?

Discuss ICMP policy, ambiguous timeouts, changing routing, mutable IP identity, short samples and single-host observation. The gateway uptime figure measures successful sample batches. Run-scoped baselines need a warm-up period. SQLite and a single scheduler fit a local workstation. The topology cannot reconstruct cabling. Use the historical report to show the precise scope of a claim.

## 10. How would you scale this design?

Place authorized collectors in relevant sites or VLANs and attach stable collector IDs and configuration versions to observations. Use a persistent queue, bounded per-site concurrency and idempotent cycle IDs. Move long-term metrics to partitioned time-series storage with retention and aggregation. Correlate evidence across independent vantage points. Add authentication, authorization, audit events and per-tenant target scopes before sharing a control plane. A site that stops reporting needs its own collector-health signal.

**Trade-off to defend:** More targets and higher cadence increase coverage but consume endpoint, link and storage capacity. Size the probing budget from target count, attempts, timeout, concurrency and expected cycle duration before raising the schedule frequency.
