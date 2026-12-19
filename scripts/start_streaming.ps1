<#
.SYNOPSIS
    NV 11 One-Command System Launcher for Crypto Sentiment Analysis (Streaming or Offline mode).
.DESCRIPTION
    - Streaming mode (default): verifies Docker Desktop, brings up Redpanda + Flink, checks Flink REST API
      to submit candles.sql ONLY if no RUNNING 'candles' job exists (preventing duplicate candle emission),
      then opens background workers (news_collector, price_collector, shipper, sentiment, sqlite_writer)
      and launches the Streamlit Dashboard on http://localhost:8501.
    - Offline mode (-Offline): runs a live collection + FinBERT + SQLite backfill pass without Docker
      and launches the Streamlit Dashboard.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1
    powershell -ExecutionPolicy Bypass -File scripts/start_streaming.ps1 -Offline
#>
param(
    [switch]$Offline
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$Py = if (Test-Path "$RepoRoot\.venv\Scripts\python.exe") { "$RepoRoot\.venv\Scripts\python.exe" } else { "python" }
Write-Host "[1/5] Using Python: $Py" -ForegroundColor Cyan

if ($Offline) {
    Write-Host "[2/5] Running Offline Live Pass (RSS + Kraken OHLC + FinBERT + SQLite)..." -ForegroundColor Yellow
    & $Py src/news_collector/collect.py --once
    & $Py src/price_collector/backfill_ohlc.py
    & $Py src/sentiment/score.py --from-file
    & $Py src/sqlite_writer/writer.py --from-files
    Write-Host "[3/5] Launching Streamlit Dashboard at http://localhost:8501 ..." -ForegroundColor Green
    & $Py -m streamlit run src/dashboard/app.py
    exit 0
}

# Verify Docker daemon
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Docker Desktop daemon is not running! Start Docker Desktop first, or run with -Offline."
    exit 1
}

Write-Host "[2/5] Starting Redpanda + Redpanda Console + Apache Flink..." -ForegroundColor Cyan
docker compose -f infra/docker-compose.yml up -d

Write-Host "[3/5] Waiting for Flink JobManager REST API (http://localhost:8081)..." -ForegroundColor Cyan
$flinkReady = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $overview = Invoke-RestMethod -Uri "http://localhost:8081/jobs/overview" -TimeoutSec 3
        $flinkReady = $true
        break
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $flinkReady) {
    throw "Flink JobManager did not become ready at http://localhost:8081 within 40s."
}

$runningCandles = @($overview.jobs | Where-Object { $_.name -eq "candles" -and $_.state -eq "RUNNING" })
if ($runningCandles.Count -gt 0) {
    Write-Host "      Flink job 'candles' is already RUNNING (jid=$($runningCandles[0].jid)) — skipping duplicate submit." -ForegroundColor Green
} else {
    Write-Host "      Submitting Flink SQL job /opt/flink/jobs/candles.sql ..." -ForegroundColor Yellow
    docker compose -f infra/docker-compose.yml exec jobmanager ./bin/sql-client.sh -f /opt/flink/jobs/candles.sql
}

Write-Host "[4/5] Starting background collectors, shipper, FinBERT worker, and SQLite writer..." -ForegroundColor Cyan
$workers = @(
    @{ Title = "1-NewsCollector";  Cmd = "& '$Py' src/news_collector/collect.py" },
    @{ Title = "2-PriceCollector"; Cmd = "& '$Py' src/price_collector/collect.py" },
    @{ Title = "3-Shipper";        Cmd = "& '$Py' src/shipper/ship.py" },
    @{ Title = "4-FinBERT";        Cmd = "& '$Py' src/sentiment/score.py" },
    @{ Title = "5-SQLiteWriter";   Cmd = "& '$Py' src/sqlite_writer/writer.py" }
)
foreach ($w in $workers) {
    Start-Process powershell -WorkingDirectory $RepoRoot -ArgumentList "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = '$($w.Title)'; $($w.Cmd)"
}

Write-Host "[5/5] Launching Streamlit Dashboard (http://localhost:8501)..." -ForegroundColor Green
& $Py -m streamlit run src/dashboard/app.py
