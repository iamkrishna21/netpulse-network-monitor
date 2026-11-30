# Architecture and implementation plan

```mermaid
flowchart LR
  UI[Streamlit console] -->|HTTP on loopback| API[FastAPI]
  API --> D[Scoped discovery]
  D --> I[Interface inventory and ARP cache]
  D --> P[Bounded probes]
  API --> M[Async monitoring scheduler]
  M --> P
  M --> S[Simulated source]
  P --> B[Complete observation cycle]
  S --> B
  B --> E[Fault rules and rolling baselines]
  E --> DB[(SQLite via SQLAlchemy)]
  DB --> API
  API --> R[JSON and CSV reports]
```

1. Detect interfaces and the selected IPv4 route. Constrain discovery to a configured on-link range and require per-request authorization.
2. Collect bounded ICMP, DNS, TCP and route observations. Keep local probe errors separate from target failures.
3. Derive hypotheses from corroborated observations and compute deviations against earlier cycles.
4. Commit a cycle and its findings together. Expose run-scoped queries through FastAPI.
5. Render the same API data in the dashboard and reports. Exercise the offline suite, simulated workflow and live loopback probes separately.

The collector and discovery job live in one API process. Run one Uvicorn worker. Streamlit calls the API and never opens a raw socket or writes to SQLite. A run freezes the monitoring settings, mode, interface context and inventory scope at start. Historical dashboards select a run explicitly. Background work uses bounded asyncio tasks, finite subprocess deadlines and short database operations off the event loop.

## Persistence and failure behavior

| Table | Identity | Contents |
| --- | --- | --- |
| configuration | Singleton | Validated settings for future live runs |
| devices | Interface name, network, approved scope and IP | Last discovery evidence, available MAC and last sighting |
| runs | Run ID | Source mode, timestamps, lifecycle state, settings snapshot, interface and starting inventory |
| cycles | Run ID and unique sequence number | UTC completion timestamp, raw probe objects, same-cycle findings and anomalies |

SQLite uses WAL, short transactions, foreign keys and a busy timeout. Each cycle is one immutable record. Cancellable probes clean up their subprocesses. A pending cycle commit finishes before the run is marked stopped. On startup, a previously running record becomes interrupted. A new run gets a new ID. The collector never resumes a historical baseline implicitly.

The probe scheduler and discovery handler have independent concurrency limits. Snapshotting the inventory at run start makes a historical report reproducible when later discovery sees a different MAC or address. DNS and route observations carry protocol-specific fields alongside common target, role and state fields. Storing each bounded cycle as JSON simplifies atomic commits and evidence replay. Large cross-run queries and long-term retention would warrant indexed metric rows or time-series storage.

Demo observations enter the same analysis, storage and reporting pipeline as live observations, under a distinct run mode. Only the simulated source seeds earlier timestamps. Each live observation is recorded after a real probe cycle.
