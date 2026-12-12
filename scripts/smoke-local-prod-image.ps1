# Smoke-test the running seim-localprod Compose stack.
# Self-hosted runner policy: do not create ephemeral containers; only talk to
# the already-running Compose project via ``docker compose exec`` and HTTP.
# Checks: /health/live/, /health/, and ``manage.py check --deploy``.
#
#   .\scripts\smoke-local-prod-image.ps1
#   .\scripts\smoke-local-prod-image.ps1 -LiveUrl "http://localhost:8020/health/live/"
#
param(
    [string]$Project = "seim-localprod",
    [string]$ComposeFile = "docker-compose.local-prod.yml",
    [string]$EnvFile = ".env.local-prod",
    [string]$LiveUrl = "http://localhost:8020/health/live/",
    [string]$ReadyUrl = "http://localhost:8020/health/",
    [int]$TimeoutSec = 180
)

$ErrorActionPreference = "Stop"
$deadline = (Get-Date).AddSeconds($TimeoutSec)

function Assert-Budget {
    if ((Get-Date) -gt $deadline) { throw "Smoke test budget (${TimeoutSec}s) exhausted" }
}

function Test-HttpOk([string]$Url) {
    Assert-Budget
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Invoke-ComposeExec([string[]]$Command) {
    Assert-Budget
    $args = @(
        "compose", "-p", $Project, "-f", $ComposeFile, "--env-file", $EnvFile,
        "exec", "-T", "web"
    ) + $Command
    & docker @args
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose exec web $($Command -join ' ') failed (exit $LASTEXITCODE)"
    }
}

Write-Host "==> Smoke: HTTP $LiveUrl"
$liveOk = $false
for ($i = 0; $i -lt 30; $i++) {
    if (Test-HttpOk $LiveUrl) { $liveOk = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $liveOk) { throw "Smoke: $LiveUrl did not return 200" }

Write-Host "==> Smoke: HTTP $ReadyUrl"
$readyOk = $false
for ($i = 0; $i -lt 15; $i++) {
    if (Test-HttpOk $ReadyUrl) { $readyOk = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $readyOk) { throw "Smoke: $ReadyUrl did not return 200" }

Write-Host "==> Smoke: compose exec web python manage.py check --deploy"
Invoke-ComposeExec @("python", "manage.py", "check", "--deploy")

Write-Host "OK: stack smoke passed ($LiveUrl, $ReadyUrl, check --deploy)" -ForegroundColor Green
