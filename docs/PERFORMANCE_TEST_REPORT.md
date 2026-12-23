# Local verification
Run python -m scripts.verify_local with Chrome, Playwright and psutil installed. The script creates an isolated SQLite database and a single Uvicorn server on 127.0.0.1:18761. These are warm local measurements on synthetic simulator posts with one WS subscriber. They include app and client overhead. No production capacity estimate follows.

| Measurement | Result |
|---|---:|
| Mean history GET, 20 requests | 4.25 ms |
| Mean history GET, 40 requests at four threads | 16.09 ms |
| Median POST start through WS receipt, 30 sequential | 21.43 ms |
| Serial POST and receive throughput | 44.65/s |
| Mean SQLite history top 10, 100 queries | 0.0246 ms |
| Mean SQLite alert top 10, 100 queries, empty alerts | 0.0051 ms |
| Shared Python process RSS before Chrome | 205.85 MiB |
| Database plus WAL and sidecars over 30 posts | 2,245,400 bytes |

SQLite EXPLAIN used gg_telemetry_source_equipment_id_timestamp and gg_alerts_status_timestamp. Short-run WAL growth includes journal overhead and cannot be extrapolated to long-term storage. Long-term growth and memory stability remain unmeasured.

## Browser
[34 screenshots](screenshots/) include dashboard, equipment, alerts, analytics, maintenance and settings at 1600×900, 1366×768, 768×1024 and 390×844. Chrome loaded six navigation links per page. The run clicked equipment navigation, exercised simulator start/stop, toggled theme and presentation, confirmed Real then Demo, downloaded simulator CSV and forced API failure. Dashboard and analytics each had four canvases. Analytics and maintenance populated tables. WebSocket connections were accepted with the simulator filter. Hardware latest returned the expected 404 for an empty source. One additional resource 404 was observed, plus forced network errors. No uncaught page errors logged. No physical telemetry was injected.

First pass exposed 649–691 px document widths at 390 px and duplicate simulator start (409). After header and startup fixes all six reported 390 px and simulator controls ran without conflict. Chart updates coalesce per frame and background panel polling skips hidden tabs. An additional run confirmed a settings notification and captured equipment loading with delayed requests. The first delayed-request script tried to resume an already handled route. Reloading after removing interception corrected the test. Visual correctness of every chart and long-duration browser behavior remain unverified.
