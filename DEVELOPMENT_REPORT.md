# Development and validation report

## Delivered

NetPulse runs natively on macOS with a FastAPI collector, a Streamlit dashboard and a local SQLite database. The eleven dashboard pages share the API's monitoring data. Discovery is restricted to an authorized, directly connected IPv4 scope. The collector records ICMP, DNS, TCP and route observations. Eight diagnostic rules and a rolling historical detector attach evidence to individual cycles. Reports export that evidence with its timestamps, provenance and denominators.

The [architecture diagram](docs/ARCHITECTURE.md), [protocol guide](docs/NETWORKING_CONCEPTS.md), [diagnostic methodology](docs/DIAGNOSTIC_METHODOLOGY.md) and [interview guide](docs/INTERVIEW_GUIDE.md) explain the implementation. Two browser screenshots in the README were captured from a labeled simulated run. The [sample JSON](data/sample/demo-report.json) and [sample CSV](data/sample/demo-report.csv) are actual downloads from the demo API covering cycles 18–20.

## Validation performed on native macOS

| Check | Observed result |
| --- | --- |
| Fresh installation | A clean Git checkout, Python 3.13.1 virtual environment and installation from requirements.txt succeeded. pip check reported no broken requirements. |
| Automated suite | 42 tests passed in the development environment and again in a fresh environment. External probe behavior was mocked. HTTPX exercised the ASGI application in process. |
| Native launch | The launcher started the API and Streamlit. Both health endpoints responded. Starting and stopping a simulated run preserved its cycles. |
| Real loopback monitoring | Two complete live cycles per integration check. A loopback Echo batch received both replies, an actual TCP connection reached the temporary API, and a local UDP DNS responder returned 127.0.0.1 for health.test. |
| Route handling | This execution environment restricted the native traceroute utility. The TTL-limited ICMP fallback reached 127.0.0.1 at TTL 1. Offline fixtures exercised intermediate responses, silent TTLs and explicit unreachable markers. |
| Discovery | The live /32 loopback check identified the local machine. Mocked tests exercised active ARP replies, fallback, cached observations and scope rejection. Physical LAN discovery and raw ARP transmission were outside the authorized validation scope. |
| UI | Opened all eleven pages. Started and stopped a simulated run, inspected expanded evidence, submitted the guided loopback settings, and checked the overview at desktop and mobile viewport sizes. |
| Reports | Downloaded JSON and CSV through the API and parsed both. Verified the simulated mode, cycle range, active alerts, recommendations and CSV sections. |
| Persistence | Tests reopened SQLite, retrieved stopped runs, recovered an interrupted run and verified that a later live run did not contaminate demo history. The preview database passed SQLite integrity_check. |

The native live test uses a temporary database, a loopback-only API, an ephemeral TCP port and an ephemeral UDP DNS port. It sends no Internet or physical-LAN probes. Its timing values describe the machine executing the test and are unsuitable as a benchmark for a LAN. The optional container recipe and native Linux adapters were not exercised in this build.

## Reproduce the checks

From the repository root with the environment activated:

```bash
python -m pytest -q
python scripts/validate_loopback.py
python run.py
```

The integration script prints the measured loopback observations and shuts down its temporary services. Select **Start simulated demo** to replay the same incident sequence. In a populated installation, new runs can be started from **Live Monitoring**.

## Release and publication

The project was initialized as a Git repository on main. The release includes source, tests, synthetic examples, documentation and sanitized screenshots. Database files and sidecars, generated reports, virtual environments, .env files, secrets files and caches are ignored. The local preview database is generated runtime state and is excluded from Git.

At validation time GitHub CLI reported no authenticated account, and the repository had no configured remote. Public publication is pending. From the repository root, with GitHub CLI on PATH:

```bash
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git
gh repo create netpulse-network-monitor --public --source=. --remote=origin --push
gh repo view --json url,visibility
git ls-remote --exit-code origin refs/heads/main
```

After a successful push, verify PUBLIC visibility and compare the remote main revision with `git rev-parse HEAD`. The CLI returns the account-specific repository URL.
