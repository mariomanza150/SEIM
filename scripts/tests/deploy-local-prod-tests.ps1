<#
  Tests for scripts/deploy-local-prod.ps1 against a fake `docker` and `taskkill` and a local /health/ server
  (python3 -m http.server on :8020). Linux/macOS pwsh only (CI); no real docker, nothing is deployed.
    pwsh -NoProfile -File scripts/tests/deploy-local-prod-tests.ps1
#>
param([string]$Only = "")
$ErrorActionPreference = "Stop"
if (-not ($IsLinux -or $IsMacOS)) { Write-Output "skipped: needs Linux/macOS pwsh (fake docker is a shell script)"; exit 0 }

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$pwshExe = (Get-Process -Id $PID).Path
$root = Join-Path ([System.IO.Path]::GetTempPath()) ("seim-deploy-" + [Guid]::NewGuid().ToString("N"))
$sandbox = Join-Path $root "repo"
$bin = Join-Path $root "bin"
$www = Join-Path $root "www"
$calls = Join-Path $root "calls.log"
New-Item -ItemType Directory -Force -Path (Join-Path $sandbox "scripts"), $bin, $www | Out-Null
Copy-Item (Join-Path $repoRoot "scripts/deploy-local-prod.ps1"), (Join-Path $repoRoot "scripts/maintenance-lock.ps1") (Join-Path $sandbox "scripts")
New-Item -ItemType Directory -Force -Path (Join-Path $sandbox "deploy") | Out-Null
Set-Content -Path (Join-Path $sandbox "deploy/docker-compose.registry.yml") -Value "services: { registry: {} }"
Set-Content -Path (Join-Path $sandbox ".env.local-prod") -Value "CLOUDFLARE_TUNNEL_TOKEN=test-not-a-token`nLOCAL_REGISTRY=127.0.0.1:5000"
Set-Content -Path (Join-Path $sandbox "docker-compose.local-prod.yml") -Value "services: {}"

# Pre-baked dump payload (>= SEIM_DB_BACKUP_MIN_BYTES). Prefer cat over a short-lived python
# write so more bytes are in the pipe before the fake exits.
$pgDumpPayload = Join-Path $bin "pgdump.payload"
[System.IO.File]::WriteAllBytes($pgDumpPayload, [byte[]](,(0x50) * 1200))

$fakeDocker = @'
#!/bin/bash
L="$FAKE_CALLS"
lock() { [ -e "$MAINTENANCE_LOCK" ] && echo held || echo free; }
echo "docker $* [lock=$(lock)]" >> "$L"
case "$*" in
  *" build "*)
    end=$(( $(date +%s) + ${FAKE_BUILD_SLEEP:-0} ))
    while [ "$(date +%s)" -lt "$end" ]; do
      [ -n "$FAKE_GUARD_DURING_BUILD" ] && echo someone > "$MAINTENANCE_LOCK.takeover"
      sleep 0.3
    done
    rm -f "$MAINTENANCE_LOCK.takeover"
    exit 0;;
  *pg_dump*)
    # Enough bytes for the default SEIM_DB_BACKUP_MIN_BYTES=1024 size gate.
    # cat a pre-baked payload; python flush alone is not enough because Start-Process
    # RedirectStandardOutput drains via an async pipe that can lag WaitForExit.
    if [ -n "${FAKE_PGDUMP_PAYLOAD:-}" ] && [ -f "$FAKE_PGDUMP_PAYLOAD" ]; then
      cat "$FAKE_PGDUMP_PAYLOAD"
    else
      python3 -c 'import sys; sys.stdout.buffer.write(b"P"*1200); sys.stdout.buffer.flush()'
    fi
    exit 0;;
  *pg_restore*)
    # Drain stdin so Start-Process -RedirectStandardInput does not hit Broken pipe
    # when this fake exits without reading the dump bytes (CI flake).
    cat >/dev/null 2>/dev/null || true
    # pg_restore treats "-" as a filename; stdin works only when no path is given.
    # Match a trailing " --list -" / " --list - " only (not "--list" itself).
    case " $* " in
      *" pg_restore --list - "*|*" --list - "*)
        echo "fake docker: reject pg_restore filename '-'; omit path so TOC is read from stdin" >&2
        exit 99;;
    esac
    if [ "${FAKE_RESTORE_LIST_EXIT:-0}" != "0" ]; then exit "$FAKE_RESTORE_LIST_EXIT"; fi
    # Flush like pg_dump: RedirectStandardOutput can observe an empty TOC otherwise.
    python3 -c 'import sys; sys.stdout.write("; Archive created at\nTOC Entries\n1; 2615 16386 SCHEMA - public seimuser\n"); sys.stdout.flush()'
    exit 0;;
  *'run --rm migrate'*) exit ${FAKE_MIGRATE_EXIT:-0};;
  *'docker-compose.registry.yml'*|*'up -d --wait --wait-timeout 60'*) exit 0;;
  *'up -d --no-build --wait'*'db redis'*) exit ${FAKE_DATA_UP_EXIT:-0};;
  *'ps -q web'*)
    if [ -f "$FAKE_WEB_SCALED_FLAG" ]; then
      printf '%s\n' "${FAKE_WEB_OLD_ID:-oldweb111}" "${FAKE_WEB_NEW_ID:-newweb222}"
    elif [ -n "$FAKE_WEB_PS_IDS" ]; then printf '%s\n' $FAKE_WEB_PS_IDS; fi
    exit 0;;
  *'ps -q celery'*)
    if [ -n "$FAKE_CELERY_PS_IDS" ]; then printf '%s\n' $FAKE_CELERY_PS_IDS; fi
    exit 0;;
  *'ps -q caddy'*)
    if [ -f "$FAKE_CADDY_UP_FLAG" ]; then
      printf '%s\n' "${FAKE_CADDY_ID:-caddy999}"
    elif [ -n "$FAKE_CADDY_PS_IDS" ]; then printf '%s\n' $FAKE_CADDY_PS_IDS; fi
    exit 0;;
  *'ps -q --filter publish='*|*'ps -q --filter'*"publish="*)
    # FAKE_PORT_PUBLISHERS="8020:oldweb111,8021:oldweb111" (comma-separated port:id)
    port=""
    for a in $*; do
      case "$a" in
        publish=*) port="${a#publish=}";;
      esac
    done
    if [ -n "$port" ] && [ -n "$FAKE_PORT_PUBLISHERS" ]; then
      echo "$FAKE_PORT_PUBLISHERS" | tr ',' '\n' | while IFS= read -r pair; do
        p="${pair%%:*}"; id="${pair#*:}"
        [ "$p" = "$port" ] && [ -n "$id" ] && printf '%s\n' "$id"
      done
    fi
    exit 0;;
  inspect*)
  # Health wait during blue-green rollout / caddy handoff.
    echo "${FAKE_INSPECT_HEALTH:-healthy}"
    exit 0;;
  'stop '*|'rm '*)
    exit 0;;
  'start '*)
    exit ${FAKE_START_EXIT:-0};;
  *'--scale web='*|*'--no-recreate --scale web='*)
    : > "$FAKE_WEB_SCALED_FLAG"
    exit 0;;
  *'up -d --no-build --no-deps --wait'*' web'*)
    exit 0;;
  *'up -d --no-build --no-deps --no-recreate --scale'*' web'*)
    exit 0;;
  *'up -d --no-build --no-deps --wait'*' caddy'*)
    : > "$FAKE_CADDY_UP_FLAG"
    # Clear port publishers after a successful handoff (old owner released).
    if [ "${FAKE_CADDY_UP_EXIT:-0}" = "0" ]; then
      unset FAKE_PORT_PUBLISHERS
    fi
    exit ${FAKE_CADDY_UP_EXIT:-0};;
  *'up -d --no-build --remove-orphans --wait'*' caddy'*)
    # Legacy pattern must not be used after the cutover fix.
    echo "fake docker: unexpected caddy up without --no-deps / with --remove-orphans: $*" >&2
    exit 97;;
  *'up -d --no-build --remove-orphans --no-deps'*' toefl'*)
    exit 0;;
  *'stop celery-beat'*|*'up -d --no-build --no-deps --wait'*' celery-beat'*)
    exit 0;;
  *'up -d --no-build --no-deps --wait'*' celery'*)
    exit 0;;
  *' up '*) [ "$FAKE_UP" = hang ] && exec sleep 600; exit ${FAKE_UP_EXIT:-0};;
  *'image inspect'*)
    if [ "${FAKE_LAST_GOOD_MISSING:-0}" = "1" ] && echo "$*" | grep -q 'last-good'; then exit 1; fi
    exit 0;;
  'push '*|'tag '*|'pull '*)
    if [ "${FAKE_LAST_GOOD_MISSING:-0}" = "1" ] && echo "$*" | grep -q 'last-good'; then exit 1; fi
    if [ -n "${FAKE_PULL_EXIT:-}" ] && echo "$*" | grep -q '^pull '; then exit "$FAKE_PULL_EXIT"; fi
    exit 0;;
  "ps -a "*)
    [ "$FAKE_UP" = hang ] && printf '%s\n' \
      "seim-web-local-prod|com.docker.compose.project=seim-localprod,com.docker.compose.service=web" \
      "seim-cloudflared-local-prod|com.docker.compose.service=cloudflared,com.docker.compose.project=seim-localprod" \
      "seim-redis-local-prod|com.docker.compose.project=seim-localprod,com.docker.compose.service=redis" \
      "seim-db-local-prod|com.docker.compose.project=seim-localprod,com.docker.compose.service=db"
    exit 0;;
  *) exit 0;;
esac
'@
$fakeTaskkill = @'
#!/bin/bash
pid="${@: -1}"; echo "taskkill $pid" >> "$FAKE_CALLS"; pkill -9 -P "$pid"; kill -9 "$pid"; echo "SUCCESS: killed $pid"
'@
[System.IO.File]::WriteAllText((Join-Path $bin "docker"), $fakeDocker.Replace("`r", ""))
[System.IO.File]::WriteAllText((Join-Path $bin "taskkill"), $fakeTaskkill.Replace("`r", ""))
& chmod +x (Join-Path $bin "docker") (Join-Path $bin "taskkill")

function Set-Healthy([bool]$Ok) {
    # http.server answers 200 with a listing for a directory without index.html: remove the directory for a 404.
    $health = Join-Path $www "health"
    if ($Ok) {
        New-Item -ItemType Directory -Force -Path (Join-Path $health "live") | Out-Null
        Set-Content -Path (Join-Path $health "index.html") -Value "ok"
        Set-Content -Path (Join-Path $health "live/index.html") -Value "ok"
    } elseif (Test-Path $health) { Remove-Item -Recurse -Force $health }
}
Set-Healthy $true
$server = Start-Process -FilePath "python3" -ArgumentList @("-m", "http.server", "8020", "--bind", "127.0.0.1", "--directory", $www) -PassThru -RedirectStandardError (Join-Path $root "http.err") -RedirectStandardOutput (Join-Path $root "http.out")
Start-Sleep -Seconds 1

$script:failures = 0
$script:passed = 0
function Assert([bool]$Cond, [string]$Message) { if (-not $Cond) { throw "assertion failed: $Message" } }

function Invoke-Deploy([hashtable]$Env, [string[]]$DeployArgs, [switch]$WithRollout, [switch]$WithWatch) {
    $lock = Join-Path $root ("lock-" + [Guid]::NewGuid().ToString("N") + "/maintenance.lock")
    $scaledFlag = Join-Path $root ("scaled-" + [Guid]::NewGuid().ToString("N"))
    $caddyUpFlag = Join-Path $root ("caddyup-" + [Guid]::NewGuid().ToString("N"))
    $vars = @{ PATH = "$bin$([IO.Path]::PathSeparator)$env:PATH"; MAINTENANCE_LOCK = $lock; FAKE_CALLS = $calls;
               FAKE_WEB_SCALED_FLAG = $scaledFlag; FAKE_CADDY_UP_FLAG = $caddyUpFlag;
               FAKE_PGDUMP_PAYLOAD = $pgDumpPayload;
               GITHUB_RUN_ID = "111"; GITHUB_RUN_ATTEMPT = "1";
               SEIM_IMAGE_TAG = "testdeadbeef"; GIT_COMMIT = "testdeadbeef";
               LOCAL_REGISTRY = "127.0.0.1:5000" } + $Env
    $saved = @{}
    foreach ($k in $vars.Keys) { $saved[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, [string]$vars[$k]) }
    if (Test-Path $calls) { Remove-Item $calls }
    try {
        if ($Env.ContainsKey("PRELOCK")) {
            New-Item -ItemType Directory -Force -Path (Split-Path $lock) | Out-Null
            Set-Content -Path $lock -Value $Env.PRELOCK -NoNewline
        }
        $scriptArgs = @("-SkipPull", "-SkipSmoke", "-HealthTimeoutSec", "6", "-ComposeUpTimeoutSec", "3", "-LockWaitSec", "2", "-StartTimeoutSec", "5", "-MinFreeMemoryGiB", "0", "-RolloutTimeoutSec", "30")
        if (-not $WithRollout) { $scriptArgs += "-SkipRollout" }
        if (-not $WithWatch) { $scriptArgs += "-SkipPostDeployWatch" }
        $out = & $pwshExe -NoProfile -File (Join-Path $sandbox "scripts/deploy-local-prod.ps1") @scriptArgs @DeployArgs 2>&1 | Out-String
        $code = $LASTEXITCODE
    } finally {
        foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    }
    $log = if (Test-Path $calls) { @(Get-Content $calls) } else { @() }
    return [pscustomobject]@{ Code = $code; Out = $out; Calls = $log; LockLeft = (Test-Path $lock); Lock = $lock }
}

function Test-Case([string]$Name, [scriptblock]$Body) {
    if ($Only -and $Name -notmatch $Only) { return }
    try { & $Body; $script:passed++; Write-Output "ok   $Name" }
    catch { $script:failures++; Write-Output "FAIL $Name : $($_.Exception.Message)" }
}

try {
    Test-Case "a normal deploy: lock, registry, build, push, db/redis, pg_dump, migrate, up, last-good, release" {
        $r = Invoke-Deploy @{} @()
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match 'docker-compose.registry.yml' -or $_ -match 'wait-timeout 60' }).Count -ge 1) "registry up"
        Assert (@($r.Calls | Where-Object { $_ -match 'build web celery celery-beat toefl \[lock=held\]' }).Count -eq 1) "build under the lock"
        Assert (@($r.Calls | Where-Object { $_ -match 'push 127.0.0.1:5000/seim-app:testdeadbeef' }).Count -ge 1) "push sha"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --wait --wait-timeout 180 db redis' }).Count -eq 1) "db/redis up first"
        Assert (@($r.Calls | Where-Object { $_ -match 'pg_dump' }).Count -eq 1) "pg_dump before migrate"
        Assert (@($r.Calls | Where-Object { $_ -match 'pg_restore --list' }).Count -eq 1) "pg_restore --list verifies dump"
        Assert (@($r.Calls | Where-Object { $_ -match 'pg_restore --list -' }).Count -eq 0) "pg_restore must not get '-' filename"
        Assert (@($r.Calls | Where-Object { $_ -match 'run --rm migrate' }).Count -eq 1) "one-shot migrate"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --remove-orphans --wait --wait-timeout 180 \[lock=held\]' }).Count -eq 1) "app up"
        Assert (@($r.Calls | Where-Object { $_ -match 'tag .*last-good' }).Count -ge 1) "last-good tagged"
        Assert (-not $r.LockLeft) "released"
    }

    Test-Case "SkipMigrate skips the migrate service but still dumps and rolls out" {
        $r = Invoke-Deploy @{} @("-SkipMigrate")
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match 'pg_dump' }).Count -eq 1) "still dumps"
        Assert (@($r.Calls | Where-Object { $_ -match 'pg_restore --list' }).Count -eq 1) "still verifies"
        Assert (@($r.Calls | Where-Object { $_ -match 'run --rm migrate' }).Count -eq 0) "no migrate"
    }

    Test-Case "unverified dump (pg_restore --list fails) aborts before migrate" {
        $r = Invoke-Deploy @{ FAKE_RESTORE_LIST_EXIT = "1" } @()
        Assert ($r.Code -ne 0) "should fail: $($r.Out)"
        Assert ($r.Out -match "pg_restore --list failed|dump not verified") "reason: $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match 'pg_dump' }).Count -eq 1) "dumped"
        Assert (@($r.Calls | Where-Object { $_ -match 'run --rm migrate' }).Count -eq 0) "migrate never ran"
        Assert (-not $r.LockLeft) "released"
    }

    Test-Case "up hangs: compose killed, Created containers started db/redis first under the lock, job passes with a warning" {
        $r = Invoke-Deploy @{ FAKE_UP = "hang" } @()
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match '^taskkill ' }).Count -eq 1) "compose killed"
        $starts = @($r.Calls | Where-Object { $_ -match '^docker start ' })
        Assert ($starts.Count -eq 4) "starts: $($starts -join ' | ')"
        Assert ($starts[0] -match "seim-db-local-prod" -and $starts[1] -match "seim-redis-local-prod" -and $starts[3] -match "cloudflared") "order: $($starts -join ' | ')"
        Assert (@($starts | Where-Object { $_ -notmatch '\[lock=held\]' }).Count -eq 0) "lock held through the fallback"
        Assert ($r.Out -match "::warning::docker compose up hung") "warning"
        Assert (-not $r.LockLeft) "released"
    }

    Test-Case "heartbeat renewals stop during the build: Assert-LockHeld fails the deploy before up" {
        $r = Invoke-Deploy @{ FAKE_BUILD_SLEEP = "5"; FAKE_GUARD_DURING_BUILD = "1" } @("-LockTtlSec", "3")
        Assert ($r.Code -ne 0) "should fail: $($r.Out)"
        Assert ($r.Out -match "heartbeat failed \(no renewal for") "reason: $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match 'remove-orphans|--profile migrate|pg_dump' }).Count -eq 0) "app rollout never ran"
        Assert (-not $r.LockLeft) "released"
    }

    Test-Case "a healthy heartbeat keeps a 3 s TTL lock through a 5 s build" {
        $r = Invoke-Deploy @{ FAKE_BUILD_SLEEP = "5" } @("-LockTtlSec", "3")
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
    }

    Test-Case "another holder: fails fast, its lock untouched" {
        $future = [DateTimeOffset]::UtcNow.AddMinutes(10).ToString("o", [Globalization.CultureInfo]::InvariantCulture)
        $other = '{"repo": "local-ai-stack/x", "run_id": "other", "pid": 1, "host": "elsewhere", "started_at": "' + $future + '", "expires_at": "' + $future + '"}'
        $r = Invoke-Deploy @{ PRELOCK = $other } @()
        Assert ($r.Code -ne 0) "should fail"
        Assert ($r.Out -match "Another deploy holds this machine") "message: $($r.Out)"
        Assert ($r.Calls.Count -eq 0) "no docker calls"
        Assert ((Get-Content $r.Lock -Raw) -eq $other) "untouched"
    }

    Test-Case "a build that outlives its timeout is killed and fails the job" {
        $r = Invoke-Deploy @{ FAKE_BUILD_SLEEP = "30" } @("-BuildTimeoutSec", "2")
        Assert ($r.Code -ne 0 -and $r.Out -match "build timed out after 2s") "out: $($r.Out)"
        Assert (-not $r.LockLeft) "released"
    }

    Test-Case "unhealthy: fails after the health window" {
        Set-Healthy $false
        try {
            $r = Invoke-Deploy @{} @()
            Assert ($r.Code -ne 0 -and $r.Out -match "not healthy") "out: $($r.Out)"
            Assert (-not $r.LockLeft) "released"
        } finally { Set-Healthy $true }
    }

    Test-Case "memory check runs after db/redis and before pg_dump backup" {
        $r = Invoke-Deploy @{} @()
        Assert ($r.Code -eq 0) "exit $($r.Code)"
        $memAt = $r.Out.IndexOf("Available memory")
        $dumpAt = $r.Out.IndexOf("Pre-migrate database backup")
        Assert ($memAt -ge 0 -and $dumpAt -gt $memAt) "memory before backup: mem=$memAt dump=$dumpAt"
        $dbIdx = -1; $dumpIdx = -1
        for ($i = 0; $i -lt $r.Calls.Count; $i++) {
            if ($dbIdx -lt 0 -and $r.Calls[$i] -match 'up -d --no-build --wait --wait-timeout 180 db redis') { $dbIdx = $i }
            if ($dumpIdx -lt 0 -and $r.Calls[$i] -match 'pg_dump') { $dumpIdx = $i }
        }
        Assert ($dbIdx -ge 0 -and $dumpIdx -gt $dbIdx) "db/redis docker call before pg_dump"
    }

    Test-Case "blue-green rollout: web scale, caddy before stop rm old web, then celery" {
        $r = Invoke-Deploy @{ FAKE_WEB_PS_IDS = "oldweb111"; FAKE_WEB_OLD_ID = "oldweb111"; FAKE_WEB_NEW_ID = "newweb222"; FAKE_CELERY_PS_IDS = "" } @() -WithRollout
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match '--scale web=' }).Count -ge 1) "web scaled"
        $caddyIdx = -1; $stopIdx = -1
        for ($i = 0; $i -lt $r.Calls.Count; $i++) {
            if ($caddyIdx -lt 0 -and $r.Calls[$i] -match 'up -d --no-build --no-deps --wait.* caddy') { $caddyIdx = $i }
            if ($stopIdx -lt 0 -and $r.Calls[$i] -match '^docker stop oldweb111') { $stopIdx = $i }
        }
        Assert ($caddyIdx -ge 0 -and $stopIdx -gt $caddyIdx) "caddy before docker stop old web"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --remove-orphans --wait.* caddy' }).Count -eq 0) "caddy up must not use --remove-orphans"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --no-deps --wait.* celery' }).Count -ge 1) "celery cold up after web/caddy"
        Assert (@($r.Calls | Where-Object { $_ -match 'stop celery-beat' }).Count -ge 1) "beat bounce"
    }

    Test-Case "post-deploy watch rolls back to last-good when health fails" {
        $healthDir = Join-Path $www "health"
        $liveDir = Join-Path $healthDir "live"
        # Drop health mid-watch, then restore so rollback health retries can succeed.
        $flip = Start-Process -FilePath $pwshExe -ArgumentList @(
            "-NoProfile", "-Command",
            @"
Start-Sleep -Seconds 8
if (Test-Path -LiteralPath '$healthDir') { Remove-Item -Recurse -Force -LiteralPath '$healthDir' }
Start-Sleep -Seconds 14
New-Item -ItemType Directory -Force -Path '$liveDir' | Out-Null
Set-Content -Path (Join-Path '$healthDir' 'index.html') -Value 'ok'
Set-Content -Path (Join-Path '$liveDir' 'index.html') -Value 'ok'
"@
        ) -PassThru
        try {
            $r = Invoke-Deploy @{} @("-PostDeployWatchSec", "45") -WithWatch
            Assert ($r.Code -ne 0) "should fail after rollback: $($r.Out)"
            Assert ($r.Out -match "Deploy rolled back to last-good|CODE-ONLY ROLLBACK") "rollback path: $($r.Out)"
            Assert (@($r.Calls | Where-Object { $_ -match 'pull .*last-good' }).Count -ge 1) "pulled last-good"
            Assert (@($r.Calls | Where-Object { $_ -match 'image inspect .*last-good' }).Count -ge 1) "inspected last-good before pull"
            Assert ($r.Out -notmatch "Slack deploy alert sent") "Slack stays off when webhook unset"
            Assert (-not $r.LockLeft) "released"
        } finally {
            if (-not $flip.HasExited) { Stop-Process -Id $flip.Id -Force -ErrorAction SilentlyContinue }
            Set-Healthy $true
        }
    }

    Test-Case "rollback aborts clearly when last-good images are missing" {
        $healthDir = Join-Path $www "health"
        $flip = Start-Process -FilePath $pwshExe -ArgumentList @(
            "-NoProfile", "-Command",
            "Start-Sleep -Seconds 8; if (Test-Path -LiteralPath '$healthDir') { Remove-Item -Recurse -Force -LiteralPath '$healthDir' }"
        ) -PassThru
        try {
            $r = Invoke-Deploy @{ FAKE_LAST_GOOD_MISSING = "1" } @("-PostDeployWatchSec", "45") -WithWatch
            Assert ($r.Code -ne 0) "should fail: $($r.Out)"
            Assert ($r.Out -match "does not exist yet|Cannot roll back") "missing last-good: $($r.Out)"
            Assert (-not $r.LockLeft) "released"
        } finally {
            if (-not $flip.HasExited) { Stop-Process -Id $flip.Id -Force -ErrorAction SilentlyContinue }
            Set-Healthy $true
        }
    }

    Test-Case "caddy cutover: no port conflict uses --no-deps and does not stop foreign publishers" {
        $r = Invoke-Deploy @{
            FAKE_WEB_PS_IDS = "oldweb111"; FAKE_WEB_OLD_ID = "oldweb111"; FAKE_WEB_NEW_ID = "newweb222"
            FAKE_CELERY_PS_IDS = ""; FAKE_PORT_PUBLISHERS = ""
        } @() -WithRollout
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match 'ps -q --filter publish=' }).Count -ge 1) "probed publish filters"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --no-deps --wait.* caddy' }).Count -eq 1) "caddy --no-deps"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --remove-orphans --wait.* caddy' }).Count -eq 0) "no remove-orphans on caddy"
        # Handoff stop is only for port blockers; retirement stop of oldweb still happens after caddy.
        $handoffStops = @()
        $caddyIdx = -1
        for ($i = 0; $i -lt $r.Calls.Count; $i++) {
            if ($caddyIdx -lt 0 -and $r.Calls[$i] -match 'up -d --no-build --no-deps --wait.* caddy') { $caddyIdx = $i }
            if ($caddyIdx -lt 0 -and $r.Calls[$i] -match '^docker stop ') { $handoffStops += $r.Calls[$i] }
        }
        Assert ($handoffStops.Count -eq 0) "no pre-caddy stop when ports are free: $($handoffStops -join ' | ')"
        Assert ($r.Out -match "No non-caddy publisher") "log notes clear ports: $($r.Out)"
    }

    Test-Case "caddy cutover: old container holds ports — stop owner, then caddy --no-deps" {
        $r = Invoke-Deploy @{
            FAKE_WEB_PS_IDS = "oldweb111"; FAKE_WEB_OLD_ID = "oldweb111"; FAKE_WEB_NEW_ID = "newweb222"
            FAKE_CELERY_PS_IDS = ""
            FAKE_PORT_PUBLISHERS = "8020:oldweb111,8021:oldweb111"
        } @() -WithRollout
        Assert ($r.Code -eq 0) "exit $($r.Code): $($r.Out)"
        $stopHandoffIdx = -1; $caddyIdx = -1; $retireIdx = -1
        for ($i = 0; $i -lt $r.Calls.Count; $i++) {
            if ($stopHandoffIdx -lt 0 -and $r.Calls[$i] -match '^docker stop oldweb111') { $stopHandoffIdx = $i }
            if ($caddyIdx -lt 0 -and $r.Calls[$i] -match 'up -d --no-build --no-deps --wait.* caddy') { $caddyIdx = $i }
            if ($caddyIdx -ge 0 -and $retireIdx -lt 0 -and $i -gt $caddyIdx -and $r.Calls[$i] -match '^docker stop oldweb111') { $retireIdx = $i }
        }
        Assert ($stopHandoffIdx -ge 0 -and $caddyIdx -gt $stopHandoffIdx) "stop port owner before caddy"
        Assert ($r.Out -match "Port conflict before caddy up") "logs conflict: $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match '^docker start oldweb111' }).Count -eq 0) "no rollback start on success"
    }

    Test-Case "caddy cutover: unhealthy caddy restores previous port owner and fails" {
        $r = Invoke-Deploy @{
            FAKE_WEB_PS_IDS = "oldweb111"; FAKE_WEB_OLD_ID = "oldweb111"; FAKE_WEB_NEW_ID = "newweb222"
            FAKE_CELERY_PS_IDS = ""
            FAKE_PORT_PUBLISHERS = "8020:oldweb111,8021:oldweb111"
            FAKE_CADDY_UP_EXIT = "1"
        } @() -WithRollout
        Assert ($r.Code -ne 0) "should fail: $($r.Out)"
        Assert ($r.Out -match "compose up caddy failed|Caddy handoff failed|rolling back") "reason: $($r.Out)"
        Assert (@($r.Calls | Where-Object { $_ -match '^docker stop oldweb111' }).Count -ge 1) "released owner"
        Assert (@($r.Calls | Where-Object { $_ -match '^docker start oldweb111' }).Count -ge 1) "restored owner"
        Assert (@($r.Calls | Where-Object { $_ -match 'up -d --no-build --no-deps --wait.* caddy' }).Count -eq 1) "attempted caddy --no-deps"
        # Rollout must not retire old web after a failed handoff.
        Assert (@($r.Calls | Where-Object { $_ -match '^docker rm oldweb111' }).Count -eq 0) "old web not removed"
        Assert (-not $r.LockLeft) "released lock"
    }
} finally {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force $root -ErrorAction SilentlyContinue
}
Write-Output "$($script:passed) passed, $($script:failures) failed"
exit [int]($script:failures -gt 0)
