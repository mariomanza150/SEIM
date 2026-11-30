# Rebuild and redeploy the seim-localprod Docker Compose stack (Windows / PowerShell).
#
# Usage:
#   .\scripts\deploy-local-prod.ps1
#   .\scripts\deploy-local-prod.ps1 -NoCache
#   .\scripts\deploy-local-prod.ps1 -SkipPull
#   .\scripts\deploy-local-prod.ps1 -SkipBuild   # restart only (same images)
#
# Machine-wide maintenance lock (scripts/maintenance-lock.ps1, %ProgramData%\ops\maintenance.lock; one-time setup:
# scripts/setup-maintenance-lock-dir.ps1). Taken before the build and held to the end (through the Created fallback
# and the final health check), renewed by a heartbeat every TTL/3, released in finally. It serializes deploys across
# repos on this machine and keeps Otto (the local-ai-stack outage watcher) from starting containers mid-deploy.
# Another holder: wait up to -LockWaitSec, then fail fast. If the job is killed, the heartbeat dies with it and the
# lock goes stale within -LockTtlSec (or at once: the holder pid is gone).
#
# Every docker step has a hard timeout, and all of them together stay inside -TotalBudgetSec (18 min, under the
# job's timeout-minutes: 20): build (-BuildTimeoutSec), then `up --no-build --wait` (-ComposeUpTimeoutSec). up has
# hung on this machine after recreating containers (created, never started). On that timeout the compose process
# tree is killed and only this project's containers still in Created state are started with `docker start`, data
# services first; then the health check decides the job.
#
param(
    [switch]$NoCache,
    [switch]$SkipPull,
    [switch]$SkipBuild,
    [switch]$SkipMigrate,
    [switch]$SkipDbBackup,
    [switch]$SkipSmoke,
    [switch]$SkipRegistryPush,
    [switch]$SkipRollout,
    [switch]$SkipPostDeployWatch,
    [double]$MinFreeMemoryGiB = 1.5,
    [int]$RolloutTimeoutSec = 180,
    [int]$PostDeployWatchSec = 300,
    [int]$HealthTimeoutSec = 180,
    [int]$SmokeTimeoutSec = 240,
    [int]$RegistryTimeoutSec = 120,
    [int]$LockWaitSec = 180,
    [int]$LockTtlSec = 600,
    [int]$BuildTimeoutSec = 480,
    [int]$ComposeWaitTimeoutSec = 180,
    [int]$ComposeUpTimeoutSec = 240,
    [int]$MigrateTimeoutSec = 180,
    [int]$DbBackupTimeoutSec = 120,
    [int]$StartTimeoutSec = 30,
    [int]$FallbackTimeoutSec = 120,
    [int]$TotalBudgetSec = 1080
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$ComposeFile = "docker-compose.local-prod.yml"
$ProjectName = "seim-localprod"
$EnvFile = ".env.local-prod"
$CaddyHttpPort = if ($env:CADDY_HTTP_PORT) { $env:CADDY_HTTP_PORT } else { "8020" }
$HealthUrl = "http://localhost:${CaddyHttpPort}/health/live/"
$FinalHealthUrl = "http://localhost:${CaddyHttpPort}/health/"
$LockRepo = "SEIM"
$LockRunId = if ($env:GITHUB_RUN_ID) { "gh-$($env:GITHUB_RUN_ID)-$($env:GITHUB_RUN_ATTEMPT)" } else { "manual-$PID-$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())" }
# Fallback start order: data services first, proxy before tunnel; anything else in between.
$StartOrder = @("db", "redis", "toefl", "web", "celery", "celery-beat", "caddy", "cloudflared")
$ScriptDeadline = (Get-Date).AddSeconds($TotalBudgetSec)
$DbBackupDirRel = if ($env:SEIM_DB_BACKUP_DIR) { $env:SEIM_DB_BACKUP_DIR.Trim() } else { "backups/local-prod" }
$DbBackupKeep = 10
if ($env:SEIM_DB_BACKUP_KEEP -match '^\d+$') { $DbBackupKeep = [int]$env:SEIM_DB_BACKUP_KEEP }
$RegistryCompose = Join-Path $ProjectRoot "deploy/docker-compose.registry.yml"
$LocalRegistry = "127.0.0.1:5000"
$AppImage = ""
$ToeflImage = ""

. (Join-Path $PSScriptRoot "maintenance-lock.ps1")

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Get-StepTimeout([int]$CapSec, [string]$Step) {
    # The step's cap, or what is left of the total budget if that is less.
    $left = [int][Math]::Floor(($ScriptDeadline - (Get-Date)).TotalSeconds)
    if ($left -lt 5) { throw "Deploy budget (${TotalBudgetSec}s) used up before $Step" }
    return [Math]::Min($CapSec, $left)
}

function Invoke-Bounded([string[]]$ArgList, [int]$TimeoutSec, [string]$What) {
    # Run `docker <ArgList>` with a hard timeout. Returns the exit code, or $null when it timed out (the process tree
    # is killed then).
    $proc = Start-Process -FilePath "docker" -ArgumentList $ArgList -NoNewWindow -PassThru
    $null = $proc.Handle  # keep the handle so ExitCode is available after exit (Windows PowerShell)
    if ($proc.WaitForExit($TimeoutSec * 1000)) {
        return $proc.ExitCode
    }
    Write-Host "$What did not finish in ${TimeoutSec}s; killing it (pid $($proc.Id) and children)" -ForegroundColor Red
    & taskkill /T /F /PID $proc.Id | Out-Host
    return $null
}

function Get-StartRank([string]$Service) {
    $i = [Array]::IndexOf($StartOrder, $Service)
    if ($i -lt 0) { return ($StartOrder.Count - 1) - 0.5 }  # unknown services: after the app, before the tunnel
    return $i
}

function Invoke-CreatedContainerStart([string]$Project, [int]$PerContainerSec, [int]$TotalSec) {
    # docker start only this compose project's containers that are still in Created state, in $StartOrder.
    # {{.Labels}} has no inner quotes (Windows PowerShell 5.1 mangles quotes in native arguments).
    $lines = @(& docker ps -a --filter "label=com.docker.compose.project=$Project" --filter "status=created" --format "{{.Names}}|{{.Labels}}")
    $found = foreach ($line in @($lines | Where-Object { $_ })) {
        $name, $labels = $line -split '\|', 2
        $service = if ($labels -match 'com\.docker\.compose\.service=([^,]+)') { $Matches[1] } else { "" }
        [pscustomobject]@{ Name = $name.Trim(); Service = $service; Rank = (Get-StartRank $service) }
    }
    $found = @($found | Sort-Object Rank, Name)
    if ($found.Count -eq 0) {
        Write-Host "No $Project containers in Created state."
        return
    }
    $until = (Get-Date).AddSeconds($TotalSec)
    foreach ($c in $found) {
        $left = [int][Math]::Floor(($until - (Get-Date)).TotalSeconds)
        if ($left -lt 1) {
            Write-Host "Fallback budget (${TotalSec}s) used up; not starting $($c.Name)" -ForegroundColor Red
            continue
        }
        Write-Host "docker start $($c.Name) ($($c.Service))"
        $code = Invoke-Bounded @("start", $c.Name) ([Math]::Min($PerContainerSec, $left)) "docker start $($c.Name)"
        if ($null -ne $code -and $code -ne 0) {
            Write-Host "docker start $($c.Name) failed (exit $code)" -ForegroundColor Red
        }
    }
}

function Assert-LockHeld($Heartbeat) {
    # Stop the deploy when the lock can no longer be trusted: lost, the heartbeat runspace ended
    # (Handle.IsCompleted), or no renewal within 2x the renew interval.
    $why = Test-MaintenanceLockHeartbeat $Heartbeat
    if ($why) { throw "Maintenance lock heartbeat failed ($why); stopping the deploy" }
}

function Get-EnvFileValue([string]$Path, [string]$Key, [string]$Default = "") {
    $line = Select-String -Path $Path -Pattern ("^\s*" + [regex]::Escape($Key) + "\s*=") -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $line) { return $Default }
    $raw = ($line.Line -split "=", 2)[1].Trim()
    if ($raw.StartsWith('"') -and $raw.EndsWith('"')) { $raw = $raw.Substring(1, $raw.Length - 2) }
    if ($raw.StartsWith("'") -and $raw.EndsWith("'")) { $raw = $raw.Substring(1, $raw.Length - 2) }
    if (-not $raw) { return $Default }
    return $raw
}

function Invoke-PreMigrateDbBackup([string]$Project, [string]$Compose, [string]$EnvPath, [int]$TimeoutSec) {
    # Custom-format dump from the running db container into SEIM_DB_BACKUP_DIR (host path).
    $dbPass = Get-EnvFileValue $EnvPath "DB_PASSWORD" "changeme123"
    $backupRoot = if ([System.IO.Path]::IsPathRooted($DbBackupDirRel)) { $DbBackupDirRel } else { Join-Path $ProjectRoot $DbBackupDirRel }
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    $outFile = Join-Path $backupRoot ("seim_prod-" + $stamp + ".dump")
    Write-Host "pg_dump -> $outFile"
    $dumpArgs = @(
        "compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath,
        "exec", "-T", "-e", "PGPASSWORD=$dbPass", "db",
        "pg_dump", "-U", "seimuser", "-d", "seim_prod", "-Fc"
    )
    $proc = Start-Process -FilePath "docker" -ArgumentList $dumpArgs -NoNewWindow -PassThru `
        -RedirectStandardOutput $outFile -RedirectStandardError (Join-Path $backupRoot "pg_dump.err")
    $null = $proc.Handle
    if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
        Write-Host "pg_dump did not finish in ${TimeoutSec}s; killing it" -ForegroundColor Red
        & taskkill /T /F /PID $proc.Id | Out-Host
        throw "pg_dump timed out after ${TimeoutSec}s"
    }
    if ($proc.ExitCode -ne 0) {
        $err = if (Test-Path (Join-Path $backupRoot "pg_dump.err")) { Get-Content (Join-Path $backupRoot "pg_dump.err") -Raw } else { "" }
        throw "pg_dump failed (exit $($proc.ExitCode)): $err"
    }
    # Retention: keep newest N dumps.
    $dumps = @(Get-ChildItem -Path $backupRoot -Filter "seim_prod-*.dump" | Sort-Object LastWriteTime -Descending)
    if ($dumps.Count -gt $DbBackupKeep) {
        $dumps | Select-Object -Skip $DbBackupKeep | ForEach-Object { Remove-Item -Force $_.FullName }
    }
}

function Invoke-MigrateService([string]$Project, [string]$Compose, [string]$EnvPath, [int]$TimeoutSec) {
    # One-shot migrate profile (does not stay running). Requires db healthy.
    $args = @(
        "compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath,
        "--profile", "migrate",
        "run", "--rm", "migrate"
    )
    $code = Invoke-Bounded $args $TimeoutSec "docker compose run migrate"
    if ($null -eq $code) { throw "docker compose run migrate timed out after ${TimeoutSec}s" }
    if ($code -ne 0) { throw "docker compose run migrate failed (exit $code)" }
}

function Ensure-LocalRegistry([int]$TimeoutSec) {
    if (-not (Test-Path $RegistryCompose)) {
        throw "Missing $RegistryCompose - local registry compose file required"
    }
    Write-Host "Ensuring local registry at $LocalRegistry (loopback only)"
    $upArgs = @(
        "compose", "-f", $RegistryCompose, "--env-file", $EnvFile,
        "up", "-d", "--wait", "--wait-timeout", "60"
    )
    $code = Invoke-Bounded $upArgs $TimeoutSec "docker compose up registry"
    if ($null -eq $code) { throw "local registry up timed out after ${TimeoutSec}s" }
    if ($code -ne 0) { throw "local registry up failed (exit $code)" }
}

function Publish-ImageTags([string]$AppImage, [string]$ToeflImage, [switch]$AlsoLastGood) {
    $targets = @($AppImage, $ToeflImage)
    if ($AlsoLastGood) {
        $targets += @(($AppImage -replace ':[^:]+$', ':last-good'), ($ToeflImage -replace ':[^:]+$', ':last-good'))
    }
    foreach ($t in $targets) {
        Write-Host "docker push $t"
        $code = Invoke-Bounded @("push", $t) 120 "docker push $t"
        if ($null -eq $code) { throw "docker push $t timed out" }
        if ($code -ne 0) { throw "docker push $t failed (exit $code)" }
    }
}

function Set-LastGoodTags([string]$AppImage, [string]$ToeflImage) {
    $appGood = ($AppImage -replace ':[^:]+$', ':last-good')
    $toeflGood = ($ToeflImage -replace ':[^:]+$', ':last-good')
    foreach ($pair in @(@($AppImage, $appGood), @($ToeflImage, $toeflGood))) {
        Write-Host "docker tag $($pair[0]) -> $($pair[1])"
        $code = Invoke-Bounded @("tag", $pair[0], $pair[1]) 30 "docker tag $($pair[1])"
        if ($null -eq $code -or $code -ne 0) { throw "docker tag $($pair[1]) failed" }
    }
    if (-not $SkipRegistryPush) {
        Publish-ImageTags -AppImage $appGood -ToeflImage $toeflGood
    }
}

function Get-AvailableMemoryGiB {
    if ($IsLinux) {
        $avail = (Select-String -Path /proc/meminfo -Pattern '^MemAvailable:\s+(\d+)' -ErrorAction SilentlyContinue).Matches.Groups[1].Value
        if ($avail) { return [double]$avail / (1024.0 * 1024.0) }
    }
    if (-not ($IsLinux -or $IsMacOS)) {
        $os = Get-CimInstance Win32_OperatingSystem
        return [double]$os.FreePhysicalMemory / (1024.0 * 1024.0)
    }
    return [double]::MaxValue
}

function Assert-SufficientMemory([double]$MinGiB) {
    $free = Get-AvailableMemoryGiB
    Write-Host ("Available memory: {0:N2} GiB (minimum {1:N2} GiB)" -f $free, $MinGiB)
    if ($free -lt $MinGiB) {
        throw ("Aborting deploy: free memory {0:N2} GiB is below {1:N2} GiB (blue-green needs headroom for a second web/celery)" -f $free, $MinGiB)
    }
}

function Get-ComposeServiceIds([string]$Project, [string]$Compose, [string]$EnvPath, [string]$Service) {
    $out = & docker compose -p $Project -f $Compose --env-file $EnvPath ps -q $Service 2>$null
    return @($out | Where-Object { $_ -and $_.Trim() } | ForEach-Object { $_.Trim() })
}

function Wait-ContainersHealthy([string[]]$Ids, [int]$TimeoutSec) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    foreach ($id in $Ids) {
        $ok = $false
        while ((Get-Date) -lt $deadline) {
            $health = (& docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' $id 2>$null)
            if ($health -eq "healthy" -or $health -eq "running") {
                # Prefer explicit healthy when a healthcheck exists.
                $hasHc = (& docker inspect --format '{{if .State.Health}}yes{{else}}no{{end}}' $id 2>$null)
                if ($hasHc -eq "no" -and $health -eq "running") { $ok = $true; break }
                if ($health -eq "healthy") { $ok = $true; break }
            }
            Start-Sleep -Seconds 3
        }
        if (-not $ok) { throw "Container $id did not become healthy within ${TimeoutSec}s" }
    }
}

function Invoke-BlueGreenRollout([string]$Project, [string]$Compose, [string]$EnvPath, [string]$Service, [int]$TimeoutSec) {
    # Port of docker-rollout: scale to 2x, wait for new healthy, retire old. No container_name/ports on service.
    $oldIds = Get-ComposeServiceIds $Project $Compose $EnvPath $Service
    if ($oldIds.Count -eq 0) {
        Write-Host "Cold start $Service"
        $code = Invoke-Bounded @(
            "compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath,
            "up", "-d", "--no-build", "--no-deps", "--wait", "--wait-timeout", "$TimeoutSec", $Service
        ) $TimeoutSec "compose up $Service"
        if ($null -eq $code -or $code -ne 0) { throw "compose up $Service failed" }
        return
    }
    $scale = $oldIds.Count * 2
    Write-Host "Scaling $Service to $scale (keeping $($oldIds.Count) old)"
    $code = Invoke-Bounded @(
        "compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath,
        "up", "-d", "--no-build", "--no-deps", "--no-recreate", "--scale", "$Service=$scale", $Service
    ) $TimeoutSec "compose scale $Service"
    if ($null -eq $code -or $code -ne 0) { throw "compose scale $Service failed" }

    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $newIds = @()
    while ((Get-Date) -lt $deadline) {
        $all = Get-ComposeServiceIds $Project $Compose $EnvPath $Service
        $newIds = @($all | Where-Object { $oldIds -notcontains $_ })
        if ($newIds.Count -ge $oldIds.Count) { break }
        Start-Sleep -Seconds 3
    }
    if ($newIds.Count -lt $oldIds.Count) {
        throw "Timed out waiting for new $Service containers (have $($newIds.Count), need $($oldIds.Count))"
    }
    Wait-ContainersHealthy -Ids $newIds -TimeoutSec ([Math]::Max(30, [int]($deadline - (Get-Date)).TotalSeconds))
    Write-Host "Retiring old $Service containers: $($oldIds -join ', ')"
    foreach ($id in $oldIds) {
        $null = Invoke-Bounded @("stop", $id) 60 "docker stop $id"
        $null = Invoke-Bounded @("rm", $id) 30 "docker rm $id"
    }
}

function Invoke-BeatBounce([string]$Project, [string]$Compose, [string]$EnvPath, [int]$TimeoutSec) {
    Write-Host "celery-beat: stop then start (single replica)"
    $null = Invoke-Bounded @(
        "compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath, "stop", "celery-beat"
    ) 60 "compose stop celery-beat"
    $code = Invoke-Bounded @(
        "compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath,
        "up", "-d", "--no-build", "--no-deps", "--wait", "--wait-timeout", "$TimeoutSec", "celery-beat"
    ) $TimeoutSec "compose up celery-beat"
    if ($null -eq $code -or $code -ne 0) { throw "compose up celery-beat failed" }
}

function Send-DeploySlackAlert([string]$Text) {
    # Incoming webhook URL from runner env / Actions secret — never commit the URL.
    $url = $env:SEIM_DEPLOY_SLACK_WEBHOOK_URL
    if (-not $url) {
        Write-Host "SEIM_DEPLOY_SLACK_WEBHOOK_URL unset; Slack alert skipped" -ForegroundColor Yellow
        return
    }
    try {
        $body = @{ text = $Text } | ConvertTo-Json -Compress
        Invoke-RestMethod -Uri $url -Method Post -ContentType "application/json; charset=utf-8" -Body $body -TimeoutSec 15 | Out-Null
        Write-Host "Slack deploy alert sent"
    } catch {
        Write-Host "Slack deploy alert failed: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

function Test-HealthOnce([string]$Url) {
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Invoke-CodeOnlyRollback([string]$Project, [string]$Compose, [string]$EnvPath, [string[]]$ProfileArgs, [int]$TimeoutSec) {
    # Roll images back to last-good. Never touches Postgres / migrate.
    Write-Host "CODE-ONLY ROLLBACK to $LocalRegistry/seim-app:last-good (DB unchanged)" -ForegroundColor Yellow
    $env:SEIM_IMAGE_TAG = "last-good"
    $script:AppImage = "$LocalRegistry/seim-app:last-good"
    $script:ToeflImage = "$LocalRegistry/seim-toefl:last-good"
    $null = Invoke-Bounded @("pull", $script:AppImage) 120 "docker pull last-good app"
    $null = Invoke-Bounded @("pull", $script:ToeflImage) 120 "docker pull last-good toefl"

    if ($SkipRollout) {
        $upArgs = @("compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath) + $ProfileArgs + @(
            "up", "-d", "--no-build", "--force-recreate", "--wait", "--wait-timeout", "$TimeoutSec",
            "web", "celery", "celery-beat", "caddy", "toefl")
        $code = Invoke-Bounded $upArgs $TimeoutSec "compose rollback up"
        if ($null -eq $code -or $code -ne 0) { throw "rollback compose up failed (exit $code)" }
    } else {
        Invoke-BlueGreenRollout -Project $Project -Compose $Compose -EnvPath $EnvPath -Service "web" -TimeoutSec $TimeoutSec
        Invoke-BlueGreenRollout -Project $Project -Compose $Compose -EnvPath $EnvPath -Service "celery" -TimeoutSec $TimeoutSec
        Invoke-BeatBounce -Project $Project -Compose $Compose -EnvPath $EnvPath -TimeoutSec $TimeoutSec
        $proxyArgs = @("compose", "-p", $Project, "-f", $Compose, "--env-file", $EnvPath) + $ProfileArgs + @(
            "up", "-d", "--no-build", "--wait", "--wait-timeout", "$TimeoutSec", "caddy", "toefl")
        $code = Invoke-Bounded $proxyArgs $TimeoutSec "compose rollback caddy"
        if ($null -eq $code -or $code -ne 0) { throw "rollback caddy up failed (exit $code)" }
    }
    if (-not (Test-HealthOnce $HealthUrl)) {
        throw "Rollback to last-good completed but $HealthUrl is still unhealthy"
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI not found. Start Docker Desktop and retry."
}

if (-not (Test-Path $EnvFile)) {
    throw @"
$EnvFile not found.
Copy env.local-prod.example to .env.local-prod and configure secrets first.
"@
}

if ($env:LOCAL_REGISTRY) {
    $LocalRegistry = $env:LOCAL_REGISTRY.Trim()
} else {
    $fromEnv = Get-EnvFileValue $EnvFile "LOCAL_REGISTRY" ""
    if ($fromEnv) { $LocalRegistry = $fromEnv }
}
$env:LOCAL_REGISTRY = $LocalRegistry
if (-not $env:LOCAL_REGISTRY_PORT) {
    $portPart = ($LocalRegistry -split ":", 2)[-1]
    if ($portPart -match '^\d+$') { $env:LOCAL_REGISTRY_PORT = $portPart }
}

if (-not $SkipPull) {
    Write-Step "Pulling latest git changes"
    git pull --ff-only
}

# Stamp the build with the deployed commit (tester version badge / settings.BUILD_COMMIT, and the
# GlitchTip release unless SENTRY_RELEASE is set). It is a build arg baked into the image, so
# -SkipBuild reuses the running images and keeps their release.
# SEIM_IMAGE_TAG may be pre-set (tests / pinned rollback); otherwise use git HEAD.
if (-not $env:SEIM_IMAGE_TAG) {
    try {
        $env:GIT_COMMIT = (git rev-parse HEAD).Trim()
    } catch {
        $env:GIT_COMMIT = ""
    }
    if (-not $env:GIT_COMMIT) { throw "Could not resolve git HEAD for SEIM_IMAGE_TAG" }
    $env:SEIM_IMAGE_TAG = $env:GIT_COMMIT
} else {
    if (-not $env:GIT_COMMIT) { $env:GIT_COMMIT = $env:SEIM_IMAGE_TAG }
}
$AppImage = "$LocalRegistry/seim-app:$($env:SEIM_IMAGE_TAG)"
$ToeflImage = "$LocalRegistry/seim-toefl:$($env:SEIM_IMAGE_TAG)"

Write-Step "Taking the maintenance lock ($LockRepo run $LockRunId, wait up to ${LockWaitSec}s)"
try {
    Enter-MaintenanceLock -Repo $LockRepo -RunId $LockRunId -TtlSeconds $LockTtlSec -WaitSeconds (Get-StepTimeout $LockWaitSec "the lock") | Out-Null
} catch {
    if (Test-MaintenanceLockBusyError $_) { throw "Another deploy holds this machine: $($_.Exception.Message)" }
    throw "Could not take the maintenance lock: $($_.Exception.Message)"
}

$heartbeat = $null
$recovered = $false
try {
    $heartbeat = Start-MaintenanceLockHeartbeat -Repo $LockRepo -RunId $LockRunId -TtlSeconds $LockTtlSec

    Ensure-LocalRegistry -TimeoutSec (Get-StepTimeout $RegistryTimeoutSec "local registry")
    Assert-LockHeld $heartbeat

    if (-not $SkipBuild) {
        $buildTimeout = Get-StepTimeout $BuildTimeoutSec "the build"
        Write-Step "Building images tagged $AppImage (and toefl) (hard timeout ${buildTimeout}s)"
        $buildArgs = @(
            "compose", "-p", $ProjectName,
            "-f", $ComposeFile,
            "--env-file", $EnvFile,
            "build"
        )
        if ($NoCache) {
            $buildArgs += "--no-cache"
        }
        # Build tags as image: LOCAL_REGISTRY/seim-app:SEIM_IMAGE_TAG (and seim-toefl).
        $buildArgs += @("web", "celery", "celery-beat", "toefl")
        $buildExit = Invoke-Bounded $buildArgs $buildTimeout "docker compose build"
        if ($null -eq $buildExit) { throw "docker compose build timed out after ${buildTimeout}s" }
        if ($buildExit -ne 0) { throw "docker compose build failed (exit $buildExit)" }

        if (-not $SkipSmoke) {
            $smokeTimeout = Get-StepTimeout $SmokeTimeoutSec "image smoke test"
            Write-Step "Smoke-testing $AppImage (empty Postgres -> migrate -> check --deploy -> /health/live/)"
            $smokeScript = Join-Path $PSScriptRoot "smoke-local-prod-image.ps1"
            $smokeProc = Start-Process -FilePath "pwsh" -ArgumentList @(
                "-NoProfile", "-File", $smokeScript, "-Image", $AppImage, "-TimeoutSec", "$smokeTimeout"
            ) -NoNewWindow -PassThru
            $null = $smokeProc.Handle
            if (-not $smokeProc.WaitForExit(($smokeTimeout + 30) * 1000)) {
                & taskkill /T /F /PID $smokeProc.Id | Out-Host
                throw "smoke test timed out after ${smokeTimeout}s"
            }
            if ($smokeProc.ExitCode -ne 0) { throw "smoke test failed (exit $($smokeProc.ExitCode))" }
        }

        if (-not $SkipRegistryPush) {
            Write-Step "Pushing SHA tags to local registry $LocalRegistry"
            Publish-ImageTags -AppImage $AppImage -ToeflImage $ToeflImage
        }
    } else {
        Write-Step "SkipBuild: using existing tag $AppImage"
        if (-not $SkipRegistryPush) {
            # Prefer the exact SHA from the local registry when rebuilding was skipped.
            $null = Invoke-Bounded @("pull", $AppImage) 120 "docker pull $AppImage"
            $null = Invoke-Bounded @("pull", $ToeflImage) 120 "docker pull $ToeflImage"
        }
    }
    Assert-LockHeld $heartbeat

    # Data plane first so pg_dump / migrate can talk to a healthy Postgres before app rollout.
    $dataUpTimeout = Get-StepTimeout $ComposeWaitTimeoutSec "db/redis up"
    Write-Step "Ensuring db and redis are up (hard timeout ${dataUpTimeout}s)"
    $dataUpArgs = @(
        "compose", "-p", $ProjectName, "-f", $ComposeFile, "--env-file", $EnvFile,
        "up", "-d", "--no-build", "--wait", "--wait-timeout", "$ComposeWaitTimeoutSec", "db", "redis")
    $dataUpExit = Invoke-Bounded $dataUpArgs $dataUpTimeout "docker compose up db redis"
    if ($null -eq $dataUpExit) { throw "docker compose up db redis timed out after ${dataUpTimeout}s" }
    if ($dataUpExit -ne 0) { throw "docker compose up db redis failed (exit $dataUpExit)" }
    Assert-LockHeld $heartbeat

    if (-not $SkipDbBackup) {
        $backupTimeout = Get-StepTimeout $DbBackupTimeoutSec "pg_dump"
        Write-Step "Pre-migrate database backup (pg_dump, hard timeout ${backupTimeout}s)"
        Invoke-PreMigrateDbBackup -Project $ProjectName -Compose $ComposeFile -EnvPath $EnvFile -TimeoutSec $backupTimeout
        Assert-LockHeld $heartbeat
    }

    if (-not $SkipMigrate) {
        $migrateTimeout = Get-StepTimeout $MigrateTimeoutSec "migrate"
        Write-Step "Applying migrations (one-shot migrate service, hard timeout ${migrateTimeout}s)"
        Invoke-MigrateService -Project $ProjectName -Compose $ComposeFile -EnvPath $EnvFile -TimeoutSec $migrateTimeout
        Assert-LockHeld $heartbeat
    }

    # Include the named-tunnel profile when a token is configured; otherwise
    # --remove-orphans would tear down the running cloudflared container.
    $profileArgs = @()
    $tokenLine = Select-String -Path $EnvFile -Pattern '^\s*CLOUDFLARE_TUNNEL_TOKEN\s*=\s*\S+' -ErrorAction SilentlyContinue
    if ($tokenLine) {
        $profileArgs += @("--profile", "cloudflare")
    }
    $autohealLine = Select-String -Path $EnvFile -Pattern '^\s*SEIM_AUTOHEAL\s*=\s*(1|true|yes)\s*$' -ErrorAction SilentlyContinue
    if ($autohealLine -or ($env:SEIM_AUTOHEAL -match '^(1|true|yes)$')) {
        $profileArgs += @("--profile", "autoheal")
    }

    Assert-SufficientMemory -MinGiB $MinFreeMemoryGiB
    Assert-LockHeld $heartbeat

    $upTimeout = Get-StepTimeout $ComposeUpTimeoutSec "docker compose up"
    if ($SkipRollout) {
        Write-Step "Starting / updating stack (no blue-green) $($profileArgs -join ' ') (hard timeout ${upTimeout}s)"
        $upArgs = @("compose", "-p", $ProjectName, "-f", $ComposeFile, "--env-file", $EnvFile) + $profileArgs + @(
            "up", "-d", "--no-build", "--remove-orphans", "--wait", "--wait-timeout", "$ComposeWaitTimeoutSec")
        $upExit = Invoke-Bounded $upArgs $upTimeout "docker compose up"
        if ($null -eq $upExit) {
            $recovered = $true
            Write-Step "Fallback: starting $ProjectName containers left in Created state ($($StartOrder -join ', '))"
            Invoke-CreatedContainerStart -Project $ProjectName -PerContainerSec $StartTimeoutSec -TotalSec (Get-StepTimeout $FallbackTimeoutSec "the fallback")
        } elseif ($upExit -ne 0) {
            throw "docker compose up failed (exit $upExit)"
        }
    } else {
        # Side services first (proxy starts after web is healthy via depends_on during web rollout).
        Write-Step "Starting side services (toefl + profiles) then blue-green web/celery"
        $sideArgs = @("compose", "-p", $ProjectName, "-f", $ComposeFile, "--env-file", $EnvFile) + $profileArgs + @(
            "up", "-d", "--no-build", "--remove-orphans", "--no-deps", "toefl")
        $null = Invoke-Bounded $sideArgs (Get-StepTimeout 120 "toefl up") "compose up toefl"

        $rolloutTimeout = Get-StepTimeout $RolloutTimeoutSec "blue-green rollout"
        Invoke-BlueGreenRollout -Project $ProjectName -Compose $ComposeFile -EnvPath $EnvFile -Service "web" -TimeoutSec $rolloutTimeout
        Assert-LockHeld $heartbeat
        Invoke-BlueGreenRollout -Project $ProjectName -Compose $ComposeFile -EnvPath $EnvFile -Service "celery" -TimeoutSec $rolloutTimeout
        Assert-LockHeld $heartbeat
        Invoke-BeatBounce -Project $ProjectName -Compose $ComposeFile -EnvPath $EnvFile -TimeoutSec $rolloutTimeout
        Assert-LockHeld $heartbeat

        Write-Step "Starting caddy (+ optional cloudflare/autoheal profiles)"
        $proxyArgs = @("compose", "-p", $ProjectName, "-f", $ComposeFile, "--env-file", $EnvFile) + $profileArgs + @(
            "up", "-d", "--no-build", "--remove-orphans", "--wait", "--wait-timeout", "$ComposeWaitTimeoutSec", "caddy")
        if ($profileArgs -contains "cloudflare") { $proxyArgs += "cloudflared" }
        if ($profileArgs -contains "autoheal") { $proxyArgs += "autoheal" }
        $proxyExit = Invoke-Bounded $proxyArgs $upTimeout "compose up caddy"
        if ($null -eq $proxyExit) {
            $recovered = $true
            Write-Step "Fallback: starting $ProjectName containers left in Created state"
            Invoke-CreatedContainerStart -Project $ProjectName -PerContainerSec $StartTimeoutSec -TotalSec (Get-StepTimeout $FallbackTimeoutSec "the fallback")
        } elseif ($proxyExit -ne 0) {
            throw "compose up caddy/profiles failed (exit $proxyExit)"
        }
    }
    Assert-LockHeld $heartbeat

    $healthTimeout = Get-StepTimeout $HealthTimeoutSec "the health check"
    Write-Step "Waiting for health check ($HealthUrl, up to ${healthTimeout}s)"
    $deadline = (Get-Date).AddSeconds($healthTimeout)
    $healthy = $false
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 5
            if ($response.StatusCode -eq 200) {
                $healthy = $true
                break
            }
        }
        catch {
            Write-Verbose "health: $($_.Exception.Message)"
        }
        Start-Sleep -Seconds 5   # also after a non-200 answer
    }

    if (-not $healthy) {
        Write-Host ""
        Write-Host "Health check timed out after ${healthTimeout}s." -ForegroundColor Red
        Write-Host "Recent web logs:" -ForegroundColor Yellow
        $null = Invoke-Bounded @("compose", "-p", $ProjectName, "-f", $ComposeFile, "logs", "--tail", "40", "web") 30 "docker compose logs"
        throw "Deploy finished but app is not healthy at $HealthUrl"
    }

    $finalStatus = 0
    try {
        $finalStatus = (Invoke-WebRequest -Uri $FinalHealthUrl -UseBasicParsing -TimeoutSec 10).StatusCode
    } catch {
        $finalStatus = 0
    }
    if ($finalStatus -ne 200) {
        throw "Deploy finished but $FinalHealthUrl returned $finalStatus, not 200"
    }
    if ($recovered) {
        Write-Host "::warning::docker compose up hung and was killed; the stack was started by the fallback and is healthy."
    }

    # Watch after the switch before promoting last-good so rollback still has the previous tag.
    if (-not $SkipPostDeployWatch -and $PostDeployWatchSec -gt 0) {
        Write-Step "Post-deploy health watch (${PostDeployWatchSec}s) before promoting last-good"
        $watchDeadline = (Get-Date).AddSeconds($PostDeployWatchSec)
        $rolledBack = $false
        while ((Get-Date) -lt $watchDeadline) {
            Assert-LockHeld $heartbeat
            if (-not (Test-HealthOnce $HealthUrl)) {
                $msg = "SEIM local-prod health failed within ${PostDeployWatchSec}s after deploying $($env:SEIM_IMAGE_TAG); rolling back images to last-good (DB untouched)."
                Write-Host $msg -ForegroundColor Red
                Send-DeploySlackAlert $msg
                Invoke-CodeOnlyRollback -Project $ProjectName -Compose $ComposeFile -EnvPath $EnvFile -ProfileArgs $profileArgs -TimeoutSec (Get-StepTimeout $RolloutTimeoutSec "rollback")
                $rolledBack = $true
                throw "Deploy rolled back to last-good after post-deploy health failure"
            }
            Start-Sleep -Seconds 15
        }
        if (-not $rolledBack) {
            Write-Host "Post-deploy watch passed"
        }
    }

    Write-Step "Promoting $AppImage to last-good (local registry)"
    Set-LastGoodTags -AppImage $AppImage -ToeflImage $ToeflImage
} finally {
    Stop-MaintenanceLockHeartbeat $heartbeat
    Exit-MaintenanceLock -Repo $LockRepo -RunId $LockRunId | Out-Null
}

Write-Step "Deploy complete"
Write-Host "App: http://localhost:${CaddyHttpPort}/seim/" -ForegroundColor Green
Write-Host "Health: $HealthUrl" -ForegroundColor Green
Write-Host "Image: $AppImage (last-good updated)" -ForegroundColor Green
$null = Invoke-Bounded @("compose", "-p", $ProjectName, "-f", $ComposeFile, "ps") 30 "docker compose ps"
