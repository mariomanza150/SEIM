<#
  Tests for scripts/smoke-local-prod-image.ps1.
  - Static: must never call ``docker run`` (banned on the self-hosted runner).
  - Functional: fake docker + local /health/ HTTP server (Linux/macOS pwsh).
    pwsh -NoProfile -File scripts/tests/smoke-local-prod-image-tests.ps1
#>
param([string]$Only = "")
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$smokeScript = Join-Path $repoRoot "scripts/smoke-local-prod-image.ps1"
$script:failures = 0
$script:passed = 0

function Assert([bool]$Cond, [string]$Message) { if (-not $Cond) { throw "assertion failed: $Message" } }

function Test-Case([string]$Name, [scriptblock]$Body) {
    if ($Only -and $Name -notmatch $Only) { return }
    try { & $Body; $script:passed++; Write-Output "ok   $Name" }
    catch { $script:failures++; Write-Output "FAIL $Name : $($_.Exception.Message)" }
}

Test-Case "smoke script source must not invoke docker run" {
    Assert (Test-Path $smokeScript) "missing $smokeScript"
    # Strip comments so doc strings mentioning the ban do not false-positive.
    $text = (Get-Content -LiteralPath $smokeScript | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
    Assert ($text -notmatch '(?i)\bdocker\s+run\b') "executable 'docker run' present"
    Assert ($text -notmatch '(?i)@\(\s*["'']run["'']') "Invoke-Docker/@() 'run' subcommand present"
    Assert ($text -notmatch '(?i)"run",\s*("-d"|''-d'')') "detached docker run pattern present"
    Assert ($text -match 'Invoke-ComposeExec' -or $text -match 'compose.*exec') "expected compose exec"
    Assert ($text -match '/health/live/') "expected /health/live/"
    Assert ($text -match '[^/]/health/') "expected /health/"
}

if (-not ($IsLinux -or $IsMacOS)) {
    Write-Output "skipped functional smoke tests: needs Linux/macOS pwsh (fake docker)"
    if ($script:failures -gt 0) { exit 1 }
    Write-Output "$script:passed passed (static only), 0 failed"
    exit 0
}

$pwshExe = (Get-Process -Id $PID).Path
$root = Join-Path ([System.IO.Path]::GetTempPath()) ("seim-smoke-" + [Guid]::NewGuid().ToString("N"))
$bin = Join-Path $root "bin"
$www = Join-Path $root "www"
$calls = Join-Path $root "calls.log"
New-Item -ItemType Directory -Force -Path $bin, $www | Out-Null

$fakeDocker = @'
#!/bin/bash
echo "docker $*" >> "$FAKE_CALLS"
case "$*" in
  *' run '*|$'run '*|*' run'|run)
    echo "fake docker: docker run is banned in smoke" >&2
    exit 97;;
  *'exec -T web python manage.py check --deploy'*)
    exit ${FAKE_CHECK_EXIT:-0};;
  *) exit 0;;
esac
'@
[System.IO.File]::WriteAllText((Join-Path $bin "docker"), $fakeDocker.Replace("`r", ""))
& chmod +x (Join-Path $bin "docker")

function Set-Healthy([bool]$Ok) {
    $health = Join-Path $www "health"
    if ($Ok) {
        New-Item -ItemType Directory -Force -Path (Join-Path $health "live") | Out-Null
        Set-Content -Path (Join-Path $health "index.html") -Value "ok"
        Set-Content -Path (Join-Path $health "live/index.html") -Value "ok"
    } elseif (Test-Path $health) { Remove-Item -Recurse -Force $health }
}
Set-Healthy $true
$server = Start-Process -FilePath "python3" -ArgumentList @("-m", "http.server", "18020", "--bind", "127.0.0.1", "--directory", $www) -PassThru -RedirectStandardError (Join-Path $root "http.err") -RedirectStandardOutput (Join-Path $root "http.out")
Start-Sleep -Seconds 1

try {
    Test-Case "stack smoke: HTTP health + compose exec check --deploy (no docker run)" {
        if (Test-Path $calls) { Remove-Item $calls }
        $env:FAKE_CALLS = $calls
        $env:PATH = "$bin$([IO.Path]::PathSeparator)$env:PATH"
        $out = & $pwshExe -NoProfile -File $smokeScript `
            -LiveUrl "http://127.0.0.1:18020/health/live/" `
            -ReadyUrl "http://127.0.0.1:18020/health/" `
            -TimeoutSec 30 2>&1 | Out-String
        $code = $LASTEXITCODE
        Assert ($code -eq 0) "exit ${code}: $out"
        $log = @(Get-Content $calls)
        Assert (@($log | Where-Object { $_ -match 'exec -T web python manage.py check --deploy' }).Count -eq 1) "compose exec check"
        Assert (@($log | Where-Object { $_ -match '(^| )run( |$)' }).Count -eq 0) "no docker run in calls: $($log -join ' | ')"
    }

    Test-Case "stack smoke fails when check --deploy fails" {
        if (Test-Path $calls) { Remove-Item $calls }
        $env:FAKE_CALLS = $calls
        $env:FAKE_CHECK_EXIT = "3"
        $env:PATH = "$bin$([IO.Path]::PathSeparator)$env:PATH"
        try {
            $out = & $pwshExe -NoProfile -File $smokeScript `
                -LiveUrl "http://127.0.0.1:18020/health/live/" `
                -ReadyUrl "http://127.0.0.1:18020/health/" `
                -TimeoutSec 30 2>&1 | Out-String
            $code = $LASTEXITCODE
            Assert ($code -ne 0) "should fail: $out"
            Assert ($out -match "check --deploy failed|failed \(exit 3\)") "reason: $out"
        } finally {
            Remove-Item Env:FAKE_CHECK_EXIT -ErrorAction SilentlyContinue
        }
    }
} finally {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force $root -ErrorAction SilentlyContinue
}

if ($script:failures -gt 0) {
    Write-Output "$script:passed passed, $script:failures failed"
    exit 1
}
Write-Output "$script:passed passed, 0 failed"
exit 0
