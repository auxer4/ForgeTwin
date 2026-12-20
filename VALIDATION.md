# Validation evidence

Development environment: Python 3.13, FastAPI 0.128.2, scikit-learn 1.8.0, NumPy 2.3.5, Uvicorn 0.48.0, headless Chromium via Playwright. Other versions in the dependency ranges may give slightly different model results.

## Executed model evaluation
| Metric | Result |
|---|---:|
| Training trajectories | 110 |
| Training windows | 11,942 |
| Independent test trajectories | 30 |
| Test windows | 3,648 |
| Random Forest MAE | 10.38 h |
| Random Forest RMSE | 20.01 h |
| Random Forest R² | 0.987 |
| Simulator-aware baseline MAE | 3.95 h |

These are actual development-run results on generated synthetic data with a 500-hour target cap. The physics comparator has lower error. Do not present the R² as an accuracy percentage or these metrics as evidence of reliability on real machines.

## Automated tests
`python -m pytest -q`: nine tests covering initial state/model and static routes, pause and manual step/exports, non-mutating scenario and applying validated settings, fault alert/acknowledgment/expiry, maintenance state transitions and duplicate prevention, persisted state restoration, optimization constraint, stopped asset behavior and repeatable scenarios. All passed.

`FORGETWIN_BROWSER_ADAPTER=1 python tests/browser_smoke.py`: passed using actual Chromium with local HTML/CSS/JS mounted in the browser and fetch requests forwarded through a test-only Python bridge to a running Uvicorn server. Covered overview, asset detail, pause/step, fault/alert acknowledgment, what-if, optimization, applying setpoints, work-order completion, model metrics, reports, CSV HTTP response, mobile width, and no uncaught JavaScript errors. Direct browser navigation to localhost was blocked by the test environment; native browser downloading was not exercised in bridge mode. The normal browser test can be run without the adapter on a developer machine. Screenshots included in `docs/screenshots` are generated from this browser flow.

## Not validated
- Actual sponsor acceptance or real plant telemetry, physical I/O or model accuracy on industrial equipment.
- External MQTT broker, network reliability, native browser download path, Windows batch startup or Docker runtime.
- Load testing, security penetration testing, multi-user access, authentication, or failover. Use locally with trusted operators only.
