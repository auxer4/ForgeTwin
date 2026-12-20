# Technical design and methodology

## Problem statement
Manufacturing equipment degradation can interrupt production. ForgeTwin demonstrates how a synchronized software representation, condition monitoring, predictive modeling, virtual experiments, and maintenance tracking can support an operator's decision-making in a simulated environment. The industry-specific requirements, plant data and equipment interfaces were not supplied; the draft's four-equipment manufacturing scenario is retained.

## Simulation and digital twin
The source equipment simulator retains hidden wear `w` in [0,1]. A tick is one simulated hour. Nominal wear rate is:

`r = 0.002 × (load/70)^3 × (speed/100)^1.5 × (1 + (70 − cooling)/100)`.

Each hour adds `r × Uniform(0.6,1.4)` to wear, with an additional illustrative multiplier during injected faults. Wear >= 1 stops simulated production. Measurements include temperature (°C), vibration (mm/s), current (A), actual load/speed (% of nominal), cooling (%) and stopped state. These are synthetic engineering-style quantities, not calibrated sensor measurements. Output = load × speed / 7000 equivalent units per productive tick. Availability = (elapsed hours − stopped hours) / elapsed hours. Output is not OEE or actual part counts.

The twin derives wear from the measured temperature, vibration and current by reversing the simplified sensor equations, taking robust medians across channels and the latest ten measurements. It does not read simulator hidden wear when making RUL predictions or scenario estimates. Health index = 100 × (1 − estimated wear). The equipment simulator and digital twin share an in-process application, not a physical link.

## ML methodology
- Generate 110 independent training trajectories and 30 held-out trajectories using different seeded operating conditions. Only completed run-to-failure trajectories are labeled; censored trajectories are skipped. No windows cross the train/test boundary.
- Use windows of ten productive readings; stride six for training samples. The 12 features are six means (temperature, vibration, current, load, speed, cooling), three latest sensor values, and three sensor standard deviations.
- Target is number of hours until the simulated failure tick, capped at 500. Random Forest: 48 trees, maximum depth 15, minimum leaf size 3, fixed random seed 42. This is supervised regression, not deep learning.
- Test MAE = average absolute error, RMSE = square root of mean squared error, R² = fraction of variance explained relative to mean prediction. The comparator estimates wear using known sensor equations and divides remaining wear by the known rate. This comparator has privileged simulator physics, not knowledge of future random draws.
- RUL tree mean is used for display; the 10th–90th percentiles of individual tree outputs show model disagreement, **not** a calibrated prediction interval. Fraction of trees predicting <48 h is a risk signal, not a calibrated failure probability. No RUL is presented in the dashboard during fresh-window collection, except stopped equipment is explicitly zero. Early-window backend values are provisional.
- Synthetic faults are out of distribution for the trained model. Residual diagnostics compare latest sensor readings against expected values from the wear estimate with fixed illustrative scales (1.4°C, 0.3 mm/s, 0.4A); absolute normalized residual >=4 triggers an alert. Fault injection demonstrates detection but is not a validated fault classifier.

## Planning and optimization
Virtual scenarios take an estimated wear snapshot and run 128 seeded stochastic trajectories using the same nominal wear law. Common random draws make comparisons repeatable. Report median life, empirical P10/P90, fraction failing within the selected horizon, expected productive output, and a relative energy index. Life is capped at 4,000 h; no future injected fault effects are projected. Relative energy index is deliberately not kWh. Optimization screens 60 discrete operating combinations and evaluates up to 20 finalists with 64 trajectories; returns up to five candidates satisfying the simulated risk constraint, ranked by output then energy index. It is a heuristic search, not a mathematical global optimum. No operation is applied automatically.

## Data model
| Table | Purpose |
|---|---|
| `meta` | Current simulation tick, run state, interval and fresh-window start markers |
| `assets` | Current equipment settings, simulator seed, hidden wear, counters and fault state |
| `telemetry` | Per-asset sensor snapshot keyed by `(id,tick)` |
| `alerts` | Open and resolved condition/anomaly events; separate acknowledgment flag |
| `orders` | Work order state, priority, timestamps in simulated hours and notes |
| `events` | Audit actions with UTC timestamp and simulated tick |

SQLite WAL and a re-entrant lock serialize local operations. Startup restores asset snapshots and recent readings. Telemetry is append-per-tick; immediate service and setpoint readings replace the selected asset's same-hour snapshot, and the action is independently audited. Archive data are kept without automatic retention; exports are limited to recent records. Dashboard alert/order/history lists show the latest 100 rows. A production design should separate every acquisition event using an immutable sequence ID, paginate records, enforce database migrations and retention, and use a robust ingestion service.

## Workflows
- Healthy → Warning / Critical / Failed based on RUL and diagnostics. A new severity opens a new alert; acknowledgment does not close it. Clearing the condition resolves it.
- Work order Open → In progress → Completed. Only completion resets simulator wear, clears faults and increments service count. Duplicate concurrent orders per asset are rejected. The demo models an instantaneous service intervention, not realistic repair duration or technician scheduling.
- What-if calculations never mutate the simulator. Applying settings is a separate confirmed action. Results are marked with the simulation tick; current wear may change before applying.

## Deployment roadmap
For sponsor integration: obtain approved tag mappings, engineering ranges and historical run/maintenance data; ingest read-only MQTT/OPC UA data through an authenticated adapter; align timestamps and missing-data handling; validate RUL and anomaly performance on real independent assets and operating regimes; calibrate risk; implement identity, roles, audit immutability, TLS, backups, data retention and monitoring; review changes with domain engineers. Direct closed-loop physical control is not in scope for this prototype.
