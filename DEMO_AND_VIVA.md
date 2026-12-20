# Demonstration and viva guide

## Suggested 7–10 minute demonstration

| Sequence | Action | Explain |
|---|---|---|
| 1 | Launch, pause, open overview | Four simulated assets and plant-level KPIs. One simulated hour per tick. |
| 2 | Inspect coolant pump | High wear, low RUL, high tree disagreement-derived risk signal. RUL is a prediction; health is a sensor-derived index. |
| 3 | Inject conveyor imbalance; +1h | Vibration deviation is detected using a residual, creating an anomaly alert. Acknowledge without resolving. |
| 4 | CNC scenario lab | Test load/speed/cooling changes without changing live state. Trade-off between wear and production. |
| 5 | Find candidates; apply one | Risk-constrained heuristic planning. Operator-confirmed simulated setpoints. |
| 6 | Create/start/complete pump work order | Closed-loop maintenance workflow, improved health and fresh RUL window. |
| 7 | Model intelligence | Independent trajectory split, measured metrics, fair disclosure that physics baseline does better. |
| 8 | Reports/audit; restart server | Persistent records and CSV exports; restore state. |

## Common questions
**What makes this a digital twin rather than a dashboard?** The simulator emits changing sensor readings; the software representation synchronizes the equipment state and estimates latent health and remaining life. It also performs virtual what-if experiments and supports explicit feedback to the software simulator. It is a software twin, not a connected physical twin.

**Why Random Forest?** It models nonlinear relationships among tabular sensors and operating conditions, is easy to train and evaluate, and provides feature importance and tree disagreement. We chose it for a transparent, reproducible academic prototype; it is not automatically the best model.

**What are the input and output of ML?** Twelve numerical features from the most recent ten sensor readings; predicted capped RUL in simulated hours. Tree vote share below 48 hours is a heuristic risk signal.

**How do you avoid leakage?** Complete synthetic runs are generated independently for training and testing with separate seeds. Overlapping windows from one run never appear on both sides. The evaluation does not establish real-world accuracy.

**Why is the physics baseline better?** The underlying simulator equations are known, so direct inversion and wear-rate projection are unusually strong. The ML model demonstrates learning sensor relationships without explicitly using the wear law in its prediction. Real-world data may have dynamics not captured by known equations, but that must be tested rather than assumed.

**How does fault detection work?** Reconstruct expected signals at estimated wear and compare normalized residuals. A large deviation produces an alert. It is threshold-based diagnostics, distinct from the Random Forest RUL regression.

**How do the simulations differ from the ML predictions?** The Random Forest predicts life from a historical sensor window. The scenario lab instead projects a physics-style stochastic wear law under new setpoints; it produces trajectory statistics without changing current state.

**How do you persist records?** SQLite stores simulated assets, telemetry by tick, alerts, work orders and audit events. Recent history and pause/speed configuration are restored at startup.

**Is this industrial-ready?** No. This is a working academic software prototype. Real integration requires sensor interfaces, sponsor data, equipment-specific validation, cybersecurity controls, and a reviewed deployment architecture.

## Suggested semester documentation structure
This is a suggested way to document work actually completed, not an invented historical timeline: requirements and draft analysis; simulator and architecture; data generation and model validation; persistence and backend; fault/maintenance workflows; UI and scenario lab; integration testing; limitations and sponsor integration plan. Record actual contributors, dates, screenshots and results in your own project log.
