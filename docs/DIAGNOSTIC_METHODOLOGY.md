# Diagnostic methodology

## Evidence model

Each completed cycle contains typed observations with a target, role, measurement kind and state. A target can respond to ICMP and refuse a TCP connection in the same cycle. Keep both observations. Timing thresholds use inclusive comparisons. Default thresholds are 100 ms mean RTT, 25 ms adjacent RTT jitter and 25% missing Echo replies.

| Rule | Required observation | Strength and follow-up |
| --- | --- | --- |
| Gateway unreachable by ICMP | A measured gateway batch has zero replies | Limited alone. Two or more failed local devices corroborate a local link/gateway hypothesis. Verify the gateway's ICMP policy. |
| Local device reachability failure | A configured local device has zero Echo replies | A responsive gateway improves isolation. Check power, current address and a known service. |
| DNS resolution failure | A resolver times out, returns a failure code, or supplies no terminal A record | Same-cycle gateway response and direct-IP evidence corroborate the name-resolution symptom. Inspect the RCODE and compare resolvers. |
| High latency | Mean of received Echo RTTs meets the threshold | Measured threshold crossing. Compare that target with the gateway and its history. |
| Excessive ICMP loss | Missing replies divided by measured attempts meets the threshold | Inspect sample count and repeat with another protocol. |
| Unstable connection timing | Mean absolute adjacent RTT change meets the jitter threshold | Inspect successive samples and check local contention. |
| Internet connectivity failure | Measured probes to external IPs fail with no positive external IP evidence | Two distinct failed IPs and a responding gateway corroborate the hypothesis. A successful connect, Echo reply or TCP refusal supplies positive path evidence. |
| Potential upstream routing problem | The previous multi-target condition plus an intermediate TTL above 1 returning !H or !N on a trace to one failed IP | Additional route evidence narrows the investigation. A gap or destination reply alone cannot trigger this rule. |

Each finding includes severity, likely cause, exact evidence, qualitative strength and ordered recommendations. A critical severity expresses potential operational impact. Strength labels describe the available evidence and carry no calculated probability. Missing probes produce unknowns. A quiet cycle with no configured external targets says nothing about Internet availability.

![Example expanded finding in simulated mode](images/diagnosis.jpg)

## Historical anomaly detector

Use a maximum of 24 previous completed cycles within the same run. Match the measurement kind, target, service port and DNS question. Compute a population mean and standard deviation independently for mean RTT, jitter, loss, TCP connect time and DNS reply time. Skip nulls and require eight earlier numeric observations per series. Exclude the current value from its baseline.

A value is unusual when it exceeds `mean + max(3 × population_SD, noise_floor)`. The floor is 5 ms for timing and 10 percentage points for ICMP loss. A nearly constant baseline therefore has a minimum meaningful excursion. Separately, a failed probe following two failed observations in the same series produces a failure-streak event. An unknown observation breaks the streak. This event records a lower bound of three failures.

The records expose sample count, mean, standard deviation, threshold and current value. Repeated events can represent successive cycles of one incident. A change in usage or a routing change may explain a deviation. A persistently bad baseline may conceal an incident, so the absolute rules continue to run independently. Three standard deviations is an operational heuristic, without a normal-distribution assumption or a calibrated false-positive rate.

## Report denominators

Metrics and findings cover the requested cycle window. Device reachability and active alerts refer to its last complete cycle. RTT summaries pool individual received samples. ICMP loss weights each target by measured attempts. Gateway uptime divides responding gateway batches by measured gateway batches, excluding utility errors. Downtime while the collector was stopped is unobserved. Run timestamps, probe counts and window bounds accompany the exports.
