# Troubleshooting

| Symptom | What to check |
| --- | --- |
| Dashboard cannot reach API | Open /health on the printed loopback API port. Launch from the repository with the virtual environment active. Check the launcher terminal for a storage or import error. |
| Port unavailable | Set NETPULSE_API_PORT and NETPULSE_UI_PORT to two free local ports. The bundled loopback profile's TCP target must match the API port. |
| Missing gateway | Compare the interface and OS default IPv4 route. A loopback-only run or VPN interface can legitimately lack a numeric gateway. |
| Discovery returns 403 | Save an authorized CIDR in System Configuration, choose a contained range and select the authorization checkbox for this scan. |
| Discovery returns 422 | Verify canonical network boundaries, an active matching interface, supported local address space and maximum of 256 addresses. |
| Few or no devices found | Check the VLAN and actual interface prefix. A host may filter ICMP. In auto mode inspect the ARP fallback warning. Cached neighbors can survive after disconnect. |
| Local ICMP marked unknown | Run the platform ping utility against loopback. Check utility availability, permissions and supported flags. Unknown measurements are excluded from loss. |
| DNS shows a failure with a response time | Inspect RCODE and the answer list. A syntactically valid DNS reply can still fail to resolve the requested record. |
| DNS / TCP / route page empty | Configure endpoints for that probe and start a new live run. Route sampling occurs on cycle 1 and then at the chosen cadence. Select a larger history window if needed. |
| Slow cycles | Several retries are sequential for each target. Inspect timeout, concurrency and route TTL. Interval is the pause following a completed cycle. |
| No anomaly baseline yet | Each numeric series needs eight earlier usable values in the same run. New runs and previously unseen series start cold. |
| Run interrupted after restart | Startup marks unfinished runs interrupted. Preserve the history and explicitly start a new run. |
| Database locked for an extended period | Run one API worker per database. Keep the database on local storage and close other writers. |

## Launch the components separately

Open two terminals at the repository root and activate the same virtual environment in each.

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --no-access-log
```

```bash
NETPULSE_API=http://127.0.0.1:8765 python -m streamlit run frontend/app.py --server.port 8766
```

## Preserve or reset history

Stop the launcher before copying database files. SQLite uses a write-ahead log while active. A backup of just the main file can omit recent commits while the database is open. The SQLite backup API can produce a consistent live backup. To start fresh without deleting history, set NETPULSE_DB to a new path. Treat stored live data and exports as private local inventory.

## Optional container

The native macOS launcher has access to the host interfaces. Docker Desktop places the collector inside a separate network namespace. Its gateway, ARP observations and routes describe that namespace. The following configuration exposes the dashboard on host loopback and keeps the API internal:

```bash
docker build -t netpulse .
docker run --rm -p 127.0.0.1:8766:8766 -v netpulse-data:/app/data netpulse
```

The container definition is provided for portability. The build validation in this release was performed on native macOS.
