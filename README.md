# NetPulse

NetPulse is a local network monitoring and fault-diagnosis console for macOS. It helps answer a practical question when a service stops working: can this machine still reach the gateway, reach an independent IP, resolve the service name and open a TCP connection? Each run saves the measurements, rule evidence and recommended next checks in SQLite.

![Network Overview captured from a simulated monitoring run](docs/images/overview.jpg)

## Run on macOS

Use Python 3.11 or later. From the repository root, run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

Open the [dashboard](http://127.0.0.1:8766) or [interactive API reference](http://127.0.0.1:8765/docs). The launcher starts both servers on loopback. Press Ctrl-C in its terminal to stop them. SQLite creates `data/netpulse.sqlite3` on first startup. For alternate ports or a different database path, export the variables in [.env.example](.env.example) before launching.

### Try an incident without sending probes

1. On **Network Overview**, choose **Start simulated demo**. If a previous run exists, use **Live Monitoring** to start or stop the collector.
2. The demo seeds 20 explicitly simulated cycles and continues every 15 seconds. In **Network Performance**, compare the external targets. One develops a sustained latency increase while the gateway remains responsive.
3. Open **Fault Diagnosis**, choose **Selected window** and expand a finding to inspect its evidence and recommendations. **Anomaly Detection** shows the preceding baseline, deviation threshold and sample count.
4. Stop the run from **Live Monitoring**. Select it again on **Historical Reports** to export a fixed window as JSON or CSV.

The committed examples contain the three simulated cycles around the latency increase. [Download JSON](data/sample/demo-report.json) · [Download CSV](data/sample/demo-report.csv)

### Configure real monitoring

1. Open **System Configuration** and identify the active interface, its IPv4 address, mask, CIDR and default gateway.
2. Select an interface and enter only endpoints you intend to monitor. Choose local device IPs, independent public IP targets, known TCP services and DNS resolvers as needed. Configure the DNS name and optional route destination separately. External probes require explicit endpoint configuration.
3. For discovery, save an authorized on-link CIDR of at most 256 addresses. Open **Device Discovery**, enter that range or a subset, confirm your authorization and start discovery. Newly discovered devices enter the next run's inventory.
4. Select **Start live monitoring**. The first complete cycle determines the initial status. A live run with default settings probes the local IPv4 address and the available default gateway. Empty DNS, service, Internet and route target lists produce empty sections.

Start with the included loopback profile to exercise the local API as a TCP service:

```bash
curl -fsS -X PUT http://127.0.0.1:8765/network/config \
  -H 'Content-Type: application/json' --data-binary @data/sample/loopback.json
```

The sample uses macOS `lo0` and the default API port. Saving a configuration replaces the previous settings. The GUI exposes the same fields and validates them through the same API.

## Architecture

```mermaid
flowchart LR
  UI[Streamlit and Plotly] --> API[FastAPI]
  API --> INV[Scoped discovery and neighbor inventory]
  API --> MON[Async monitoring scheduler]
  MON --> LIVE[ICMP / DNS / TCP / route]
  MON --> DEMO[Simulated source]
  LIVE --> RULES[Fault rules and rolling baselines]
  DEMO --> RULES
  RULES --> DB[(SQLite)]
  INV --> DB
  DB --> API
  API --> OUT[JSON and CSV reports]
```

Python asyncio schedules probes with a bounded semaphore. psutil supplies interface addresses, dnspython sends explicit resolver queries and Python sockets measure TCP connection establishment. Native utilities perform ICMP and route measurements. Optional Scapy sends on-link ARP requests. SQLAlchemy commits each cycle and its analysis together. NetworkX represents the known logical relationships and Plotly renders charts and topology.

| View | Operational question |
| --- | --- |
| Network Overview / Live Monitoring | Which probes answered, when, and which rules triggered? |
| Device Discovery / Network Topology | Which addresses have been observed and what relationships can we justify? |
| Network Performance | How did RTT, jitter, loss and TCP handshake time change by target? |
| DNS Diagnostics / Route Analysis | Which resolvers responded? How far along a route did probes receive replies? |
| Fault Diagnosis / Anomaly Detection | Which hypotheses fit the evidence, and which series deviate from earlier behavior? |
| Historical Reports / System Configuration | Can I reproduce the evidence and configure the next run? |

## Interpret the evidence

A responding gateway plus successful direct-IP checks and a failed DNS lookup localizes the immediate symptom to name resolution. A resolver returning NXDOMAIN has replied. A timeout leaves resolver availability uncertain. When several external IPs fail but the gateway responds, inspect the WAN path and target policies. An explicit unreachable response from a later intermediate hop adds evidence for a routing hypothesis.

![Expanded fault evidence captured from the simulated dashboard](docs/images/diagnosis.jpg)

The overview's RTT mean pools successful Echo samples. Loss uses the sum of failed attempts divided by total measured attempts. Sampled gateway uptime counts completed, measurable gateway cycles with at least one reply. It does not estimate continuous uptime between cycles. Threshold alerts and statistical anomalies have separate histories.

## Scope and limitations

- The application is a single-user, single-worker IPv4 collector. macOS is the primary platform. Linux adapters expect iproute2, iputils and traceroute.
- Discovery accepts private, link-local or loopback CIDRs on an active interface. Optional ARP needs Scapy and permitted raw-link access. Install it with `python -m pip install scapy` if desired. Bounded ICMP and the OS neighbor cache work as the fallback.
- ICMP filtering, small samples, Wi-Fi power saving and endpoint scheduling affect reachability and timing. A silent traceroute TTL only describes missing visibility. Logical inventory cannot reveal switch ports or physical cabling.
- Explicit local targets take priority. A run schedules up to 32 local device targets, plus the local machine, gateway and configured external targets. Additional inventory entries remain visible with unknown current status.
- The time series is run-scoped. Each baseline starts fresh; missing measurements remain missing. The database retains completed cycles until the operator archives or replaces it. Local exports contain device addresses and can include MAC addresses.
- NetPulse initiates diagnostic packets. It does not inspect user traffic or collect credentials. Use the native launcher locally. The optional container observes its own network namespace on Docker Desktop.

## Validation

```bash
python -m pytest -q
python scripts/validate_loopback.py
```

The first command uses mocked external probes, temporary SQLite files and an in-process HTTPX transport. The second runs a separate integration check with real sockets, a private temporary database, a local DNS responder and a loopback API. See the [development report](DEVELOPMENT_REPORT.md) for the observed results and test boundaries.

## Documentation

- [Architecture and storage](docs/ARCHITECTURE.md)
- [Networking protocols and measurements](docs/NETWORKING_CONCEPTS.md)
- [Rules, evidence strength and anomaly methodology](docs/DIAGNOSTIC_METHODOLOGY.md)
- [API endpoints and examples](docs/API_DOCUMENTATION.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Technical interview guide](docs/INTERVIEW_GUIDE.md)

Future work includes IPv6 neighbor discovery, multi-vantage monitoring, retention policies and authenticated access for shared deployments. NetPulse is released under the [MIT License](LICENSE).
