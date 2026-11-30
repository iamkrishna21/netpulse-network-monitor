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
