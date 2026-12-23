param([string]$Database = "gridguard.db", [string]$Destination = "backups")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$stamp = [datetime]::UtcNow.ToString("yyyyMMddTHHmmssfffZ")
$path = Join-Path $Destination "gridguard_$stamp.db"
& .venv\Scripts\python.exe -m scripts.storage backup $Database $path
if ($LASTEXITCODE) { throw "Backup validation failed" }
Write-Output "Validated $path"
