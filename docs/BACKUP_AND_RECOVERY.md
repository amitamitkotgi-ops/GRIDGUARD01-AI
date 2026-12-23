# Backup and recovery
Run commands at the project root in PowerShell. Confirm the source matches DATABASE_URL. Protect backups with service-account ACLs and encrypted storage. The utility uses SQLite online backup including committed WAL data. It checks integrity, foreign keys and required tables on source and destination. Destination must be new. A failed run can leave an incomplete file. Quarantine it and retry with another name.

~~~powershell
pwsh -File scripts/backup.ps1
.venv\Scripts\python -m scripts.storage backup gridguard.db backups/manual-001.db
.venv\Scripts\python -m scripts.storage restore backups/manual-001.db backups/recovered-001.db
.venv\Scripts\python -m scripts.recovery_check
~~~

For automation configure Task Scheduler daily at 02:00 under the service identity. Use pwsh.exe with arguments below. Configure the destination on a protected separate volume, monitor exit status, copy validated snapshots off-host and rehearse recovery regularly. Scheduling has not been activated.

~~~text
-NoProfile -File D:\GRIDGUARD-AI-master\scripts\backup.ps1 -Database D:\GRIDGUARD-AI-master\gridguard.db -Destination D:\GRIDGUARD-AI-master\backups
~~~

## Recovery checklist
1. Quiesce ingestion and stop the service. Preserve the current database and sidecars together. Record the latest timestamp per source.
2. Restore a validated backup into a fresh directory or filename. Compare equipment, telemetry, alerts and predictions, migration versions and latest timestamps.
3. Point a private test instance at the restored copy. Check startup, health, authenticated history, WS and simulator state. Reconcile gaps before requesting cutover approval.
4. After approval switch DATABASE_URL to the recovered file, restart, verify freshness and keep the old files for rollback. Do not replace a live SQLite file.

The local rehearsal restored a new copy twice in separate trials. Each preserved 2 equipment, 329 telemetry, 14 alerts and 802 predictions through migration and restart. No production cutover.

## Retention
~~~powershell
.venv\Scripts\python -m scripts.storage retain gridguard.db backups/archive-001.db --simulator-days 90 --hardware-days 365
~~~
Default zero days disables selection. This command reports UTC age candidates without deletion. Save JSON output in the maintenance log. After separate approval only, repeat with --apply and a new archive path during downtime. A write lock protects the checked full snapshot and transaction. Simulator telemetry without linked alerts and its linked predictions are eligible. Historical detail remains in the full archive. Hardware age is for archival selection only. No hardware rows are deleted. Never schedule automatic deletion.
