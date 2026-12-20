# ForgeTwin 2.0 — AI-Driven Digital Twin for Predictive Manufacturing Operations

**Vishwakarma Institute of Technology, Pune | B.Tech, Semester V**  
Industry-sponsored academic project — software-only demonstration, not a certified industrial control system.

ForgeTwin mirrors four simulated manufacturing assets, streams sensor readings into digital twin state, uses a Random Forest regressor to estimate remaining useful life (RUL), detects abnormal sensor deviations, and provides a closed-loop operator workflow for virtual experimentation and simulated maintenance. It extends the original ForgeTwin draft rather than changing its topic.

> **Important:** All training and live telemetry are synthetic. No physical machine, sponsor data, PLC or real-time industrial system is connected. Do not use these outputs for real maintenance, safety, or operating decisions. This local single-operator prototype has no authentication.

## 1. Run the project

Prerequisites: Python 3.10–3.13 recommended, a modern browser, internet for the initial dependency installation. No Node.js, API keys, external database, CDN, or internet connection is needed for normal operation after installation.

**Windows:** extract the project folder and double-click `start_windows.bat`, or run the commands below from that folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

**macOS/Linux:** `sh start.sh` or:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** after Uvicorn prints `Application startup complete`. Model training takes several seconds (about 9 seconds in the development environment; hardware-dependent). The first launch initializes the machines and simulates 12 warm-up hours. Thereafter one second equals one simulated machine-hour by default. Use Pause for a presentation, +1h to advance manually, and Reports & audit to change speed. SQLite retains state across restarts. To start a fresh demo, stop the server, rename or delete the entire `data/` folder (destructive reset), and restart.

Optional Docker: `docker compose up --build` (Docker configuration supplied, not executed in development). `docker compose down` retains the named volume; `docker compose down -v` deletes it. Do not run multiple Uvicorn workers against the same DB; the in-process simulator assumes one writer. The default local bind is intentionally not public.

## 2. What is new

| Workspace | Functionality |
|---|---|
| Plant overview | Four asset health cards, availability, production, live sensor chart, priority conditions |
| Asset twins | Temperature, vibration, current history, diagnostic residuals, RUL, tree prediction spread, fault injection, telemetry export |
| Scenario lab | Repeatable stochastic life/output comparison; configurable horizon, constrained grid search, separate confirmed setpoint application |
| Maintenance | Work-order queue with Open → In progress → Completed transitions; completion repairs simulated equipment |
| Alert center | Automatic condition/anomaly alerts, acknowledgment, automatic resolution, history |
| Model intelligence | Held-out MAE, RMSE, R², physics baseline, predicted-vs-actual scatter, feature importance |
| Reports & audit | CSV fleet, telemetry and audit exports; persistent event history, simulator speed control |

The backend adds SQLite persistence, structured API schemas, validation, state restoration, serialized operations, deterministic training, simulation controls, and automated tests. The frontend is custom responsive HTML/CSS/JS with locally rendered SVG charts; it does not depend on React CDN or chart-library downloads.

## 3. Architecture

```mermaid
flowchart LR
  S[Equipment simulator] --> T[Telemetry and twin state]
  T --> D[(SQLite)]
  T --> M[Random Forest RUL]
  T --> R[Residual diagnostics]
  M --> A[Alerts]
  R --> A
  A --> U[FastAPI and dashboard]
  D --> U
  U --> P[What-if and setpoint search]
  P --> U
  U -->|Confirmed simulated setpoints| S
  U -->|Completed work order| S
  S -. Optional publish .-> B[MQTT broker]
```

| File | Responsibility |
|---|---|
| `sim.py` | Four asset instances, stochastic wear, sensor generation, injected faults |
| `model.py` | Training and test generation, 12-dimensional feature extraction, Random Forest, sensor inversions and residuals |
| `planning.py` | Monte Carlo virtual experiments and constrained discrete search |
| `engine.py` | Simulation orchestration, persistent state/history, twin synchronization, alerts, maintenance, audit |
| `app.py` | FastAPI endpoints, lifecycle, background ticks, CSVs and static file serving |
| `static/` | Local dashboard assets |
| `tests/` | System tests and optional browser smoke test |
| `docs/` | Technical design, test evidence, demo and viva guide |

## 4. Quick demo

1. Open overview immediately after launch. Pause to preserve the initial critical coolant pump and warning press.
2. Open conveyor, inject **Rotor imbalance** for 2–24 hours, and press +1h. Its vibration residual triggers an anomaly alert. Acknowledge the alert in Alert center; note that acknowledgment is not resolution.
3. Select CNC in Scenario lab. Reduce load, set cooling to 90–100%, run a virtual experiment. Compare life, output, and modeled failure frequency. Change maximum risk and find candidates. Apply only after confirming; the next readings reflect new settings.
4. Open Maintenance, create a high-priority coolant pump order, Start, then Complete. The simulated asset is repaired, health improves, and the RUL model collects a fresh ten-sample window. Press +1h repeatedly or Resume to obtain a fresh window.
5. Open Model intelligence, discuss the synthetic train/test split and physics comparator. Export fleet and telemetry CSVs from Reports & audit and review the action history.

More detail: [Technical design](docs/TECHNICAL_DESIGN.md), [Demo and viva guide](docs/DEMO_AND_VIVA.md), [Validation](docs/VALIDATION.md).

## 5. API

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`. Examples (base URL `http://127.0.0.1:8000`):

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Readiness |
| GET | `/api/state` | Current fleet and simulation state |
| GET | `/api/model` | Training/holdout metrics |
| GET | `/api/telemetry/{mid}?limit=1000` | Recent archived readings |
| POST | `/api/simulation` | Pause/resume or set interval |
| POST | `/api/simulation/step` | Advance one simulated hour |
| POST | `/api/fault/{mid}` | Configure a simulated fault |
| POST | `/api/whatif/{mid}` | Compare baseline and proposed scenario |
| POST | `/api/optimize/{mid}` | Constrained setpoint candidates |
| POST | `/api/settings/{mid}` | Apply simulated setpoints |
| GET | `/api/alerts` | Latest alerts |
| POST | `/api/alerts/{aid}/ack` | Acknowledge |
| GET/POST | `/api/orders` | List/create work orders |
| POST | `/api/orders/{oid}/transition` | Start or complete order |
| GET | `/api/events` | Audit events |
| GET | `/api/report.csv` | Fleet CSV |
| GET | `/api/telemetry/{mid}/csv` | Telemetry CSV |
| GET | `/api/events.csv` | Audit CSV |

`mid` is one of `cnc`, `press`, `conveyor`, `pump`. Example JSON for scenario: `{"load":55,"speed":90,"cooling":90,"horizon":168}`. Settings omit `horizon`. Example order: `{"asset":"pump","title":"Inspect pump bearings","priority":"Urgent","notes":"Simulated intervention"}`. Invalid payloads return 422, unknown assets return 404, invalid workflow transitions return 409.

## 6. Optional MQTT telemetry

MQTT is not required. Set `MQTT_HOST` and optionally `MQTT_PORT` (default 1883) before running the server. The simulator publishes to `factory/{machine_id}/telemetry`. **Version 2 uses the local database as the authoritative telemetry source and MQTT as an optional outbound integration**, unlike the draft's publish/subscribe loop. External inbound sensor ingestion is not implemented. The dashboard continues locally if the broker is unavailable. Use a trusted local broker only; TLS, authentication, broker delivery verification, and live external device integration are future work. MQTT was not exercised against a broker in this environment.

## 7. Tests and limitations

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
# Optional browser test: install Chromium if needed
python -m playwright install chromium
python tests/browser_smoke.py
```

Nine backend system tests and a Chromium UI flow were executed in the development environment. The latter used a test-only HTTP bridge because direct browser navigation was blocked; API requests were served by a real local Uvicorn application. See validation for exact scope. No Windows installer, container build, MQTT broker, or real machinery was available to test. No claim of plant-grade security, reliability, real-world accuracy, or production readiness is made.
