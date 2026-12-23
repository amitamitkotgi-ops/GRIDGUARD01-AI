# Single-host deployment
Local verification only. Public access, credential provisioning, proxy activation, DNS and certificate issuance require operator approval. Use Python 3.11, a dedicated low-privilege account, durable local SQLite storage, a protected backup target and a TLS reverse proxy. One Uvicorn process owns the simulator and WebSocket registry. Do not run additional workers or reload in production.

## Installation and development
From D:\GRIDGUARD-AI-master use the existing virtual environment. For a clean installation run the first two commands. Keep an approved dependency snapshot and trusted model files for rollback.

~~~powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
~~~

Use two distinct random ASCII keys from a password manager, at least 32 characters each with no whitespace. In PowerShell 7 use masked input for this shell only. No credentials were configured by this delivery. For a local run with a separate database use the following.

~~~powershell
Set-Location D:\GRIDGUARD-AI-master
$env:OPERATOR_KEY = Read-Host 'Operator key' -MaskInput
$env:DEVICE_KEY = Read-Host 'Device key' -MaskInput
$env:API_HOST = '127.0.0.1'
$env:API_PORT = '8000'
$env:CORS_ORIGINS = 'http://127.0.0.1:8000'
$env:PRODUCTION = 'false'
$env:DEMO_AUTO_START = 'false'
$env:DATABASE_URL = 'sqlite:///./local-preview.db'
.venv\Scripts\python -m backend.main
~~~

Open http://127.0.0.1:8000/dashboard/ and enter the operator key. Start the simulator explicitly for Demo. Close with Ctrl+C. The app creates missing tables, runs pending migrations, verifies schema and seeds MOTOR_001 if absent. Use the [backup guide](BACKUP_AND_RECOVERY.md) before switching to existing data. Authentication details are in the [audit](SECURITY_AUDIT.md).

## Production profile
Inject keys through the service environment. Set PRODUCTION=true, DEMO_AUTO_START=false, API_HOST=127.0.0.1, API_PORT=8000, CORS_ORIGINS=https://monitor.example.org and DATABASE_URL=sqlite:///D:/GridGuardData/gridguard.db with actual approved paths and hostname. Create the parent directory and grant the service write access to it and the log directory. Keep .env and secrets.h private. Use the repository root as working directory. Run .venv\Scripts\python.exe -m backend.main via a supervised service with restart on failure. The launcher forces loopback and one worker. Restrict direct backend access to trusted local processes.

## HTTPS
Point the approved hostname to the proxy. Provision a matching certificate chain, protect the private key and test renewal. Allow only trusted clients. Redirect HTTP to HTTPS. Require WSS, forward Upgrade and Connection and preserve Origin. Follow [NGINX WebSocket guidance](https://nginx.org/en/docs/http/websocket.html) and [OWASP TLS guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html). Example NGINX http-context fragment for a proxy sharing the host network follows. Replace placeholders, add access controls and login throttling, and validate with nginx -t before activation.

~~~nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    '' close;
}
limit_req_zone $binary_remote_addr zone=logins:10m rate=5r/m;
server {
    listen 80;
    server_name monitor.example.org;
    return 308 https://monitor.example.org$request_uri;
}
server {
    listen 443 ssl;
    server_name monitor.example.org;
    ssl_certificate /etc/gridguard/fullchain.pem;
    ssl_certificate_key /etc/gridguard/key.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 64k;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $connection_upgrade;
    proxy_http_version 1.1;
    proxy_read_timeout 120s;
    location = /session {
        limit_req zone=logins burst=5 nodelay;
        proxy_pass http://127.0.0.1:8000;
    }
    location / { proxy_pass http://127.0.0.1:8000; }
}
~~~

## Operations
Poll /api/health for ok and connected. With operator X-API-Key check /api/simulator/status and /api/telemetry/latest?source=hardware. A 404 means no hardware data. Compare timestamps with UTC and inspect /ws/telemetry?source=hardware heartbeat freshness. A connected socket alone gives no evidence of an active device. Watch gridguard.log (2 MB plus five rotations), Uvicorn stderr, error rates, disk including WAL, backup age, memory and CPU. Investigate stale readings after 20 seconds at default cadence. Check NTP, source, Wi-Fi, device key, CA chain and proxy upgrade headers. For login failures check exact origin, secure cookie and expiry. For migration or integrity failures stop and recover a copy.

Before rollout run pwsh -File scripts/gate.ps1 and .venv\Scripts\python -m scripts.recovery_check. The latter exercises a restored local copy on 18762 with the production profile and temporary keys. For Chrome install Playwright and psutil in the test environment and run python -m scripts.verify_local with that interpreter. Verify HTTPS, rejection of unauthenticated writes, authenticated WS, backup and restart on the approved target before release. Roll back by stopping writes, preserving the failed state, restoring the previous code, environment and matching snapshot to a new path, then verifying counts and reconciling missed data before reconnecting devices.
