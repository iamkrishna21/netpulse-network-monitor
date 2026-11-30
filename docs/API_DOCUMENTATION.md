# HTTP API

Base URL `http://127.0.0.1:8765`. [Swagger UI](http://127.0.0.1:8765/docs) and the [OpenAPI schema](http://127.0.0.1:8765/openapi.json) describe the installed version. Use a single local worker. Browser control requests must originate from the local API origin. Streamlit calls the API from its server process.

| Method and path | Result |
| --- | --- |
| GET /health | API and configuration-storage readiness |
| GET /network/interfaces | IPv4 interface rows with mask, CIDR and available gateway/MAC |
| GET /network/config | Saved live configuration, including defaults |
| PUT /network/config | Validate and replace settings for the next run |
| POST /network/discover | Check authorization and on-link scope, probe and upsert observed devices |
| GET /network/devices | Last observations in the current live discovery scope |
| POST /monitoring/start | Create a live or demo run and return 201 with run ID immediately |
| POST /monitoring/stop | Stop current collection and return a boolean; safe to repeat |
| GET /monitoring/status | Running flag and latest run metadata |
| GET /monitoring/runs | Newest runs first; optional limit and exclusive before run ID |
| GET /monitoring/metrics | Run metadata and cycles with observations, findings and anomalies |
| GET /diagnostics | Rule findings with evidence, severity, recommendations and cycle reference |
| GET /anomalies | Baseline comparisons and failure streaks with cycle reference |
| GET /topology | Nodes and known logical edges for one run |
| GET /reports | Window summary, inventory, raw cycles, DNS, analyses and recommendations |

### Start a simulated run

```bash
api=http://127.0.0.1:8765
curl -fsS -X POST "$api/monitoring/start" -H 'Content-Type: application/json' -d '{"mode":"demo"}'
curl -fsS "$api/monitoring/status"
curl -fsS "$api/diagnostics?limit=20"
curl -fsS -X POST "$api/monitoring/stop"
```

### Configure and discover loopback

```bash
api=http://127.0.0.1:8765
curl -fsS -X PUT "$api/network/config" -H 'Content-Type: application/json' --data-binary @data/sample/loopback.json
curl -fsS -X POST "$api/network/discover" -H 'Content-Type: application/json' \
  -d '{"authorized":true,"cidr":"127.0.0.1/32","method":"icmp"}'
curl -fsS -X POST "$api/monitoring/start" -H 'Content-Type: application/json' -d '{"mode":"live"}'
```

Discovery waits for its bounded scan. Other API requests can proceed during discovery. Automatic mode attempts optional active ARP first on an Ethernet-like subnet. The ICMP method is an explicit alternative. The response lists devices observed in this operation, the effective method and any adapter warning. Cached sightings may remain in the inventory after an address stops responding.

### Read and export history

Read the run ID from the start response or run list. Supply `run_id` to pin queries to a source. Omission selects the most recent run. `limit` selects 1–1000 complete cycles, in chronological response order. The default is 60, except for diagnoses which default to the latest cycle. Supply `before` (exclusive sequence number) to page backward. Runs have their own ID cursor.

```bash
api=http://127.0.0.1:8765
run_id=1
curl -fsS "$api/monitoring/metrics?run_id=$run_id&limit=5"
curl -fsS "$api/reports?run_id=$run_id&download=true" -o report.json
curl -fsS "$api/reports?run_id=$run_id&format=csv" -o report.csv
```

JSON exports preserve nested observations. Long-form CSV uses one row per field with run, source mode, section, sequence, timestamp and target columns. Nested sample arrays, hop lists and rule evidence are JSON-encoded within CSV cells. Sections include the summary, window, device inventory, observations, findings, anomalies and recommendations. A download can contain local device identifiers.

### Configuration and errors

The complete defaults can be obtained with GET /network/config. Target arrays contain literal IPv4 addresses. A TCP endpoint has `ip` and `port`. DNS settings share one query name and port across the selected resolvers. A route has one destination, maximum TTL and sample cadence. The approved discovery range must be a canonical IPv4 CIDR. Check the OpenAPI schemas for numeric bounds and array limits.

- **400** indicates an invalid Host header.
- **403** indicates missing discovery consent, an unconfigured or out-of-scope prefix, or a foreign browser origin for a control request.
- **404** indicates an unknown run or no monitoring history.
- **409** indicates concurrent collection or concurrent discovery of the same job type.
- **422** indicates invalid values, incompatible target addresses or an unavailable selected interface.
- A supported probe can still return `unknown` inside a successful API response. Inspect the observation's detail before treating it as a reachability failure.
