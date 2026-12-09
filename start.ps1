# Local development only. No bootstrap, migrations, seeding, or dependency updates.
[CmdletBinding()]
param(
    [string]$PgBin = 'D:\PostgreSQL\18\bin',
    [ValidateRange(1024, 65535)][int]$BackendPort = 8000,
    [ValidateRange(1024, 65535)][int]$FrontendPort = 5173,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$pgData = Join-Path $projectRoot '.local\postgres'
$logDir = Join-Path $projectRoot '.local\startup'
$started = @()
$savedApiUrl = $env:VITE_API_URL
$savedFrontendHost = $env:FRONTEND_HOST

function Test-Port([int]$Port) {
    return @([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
        Where-Object Port -eq $Port).Count -gt 0
}

function Test-Http([string]$Url, [string]$Pattern) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2 -Headers @{ Accept = 'text/html,application/json' }
        return $response.StatusCode -eq 200 -and $response.Content -match $Pattern
    } catch { return $false }
}

function Assert-ProjectListener([int]$Port) {
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
        $commandLine = ([string]$processInfo.CommandLine).Replace('/', '\')
        if (-not $commandLine.ToLowerInvariant().Contains($projectRoot.ToLowerInvariant())) {
            throw "Port $Port belongs to another or unidentified process. It has not been stopped."
        }
    }
    if ($listeners.Count -eq 0) { throw "Could not identify the listener on port $Port. Please retry." }
}

function Start-ServiceProcess([string]$Name, [string]$Executable, [string[]]$Arguments, [string]$Directory) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $outputLog = Join-Path $logDir "$Name-$stamp.out.log"
    $errorLog = Join-Path $logDir "$Name-$stamp.err.log"
    Write-Host "Starting $Name (logs: $logDir)"
    return Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $Directory `
        -WindowStyle Hidden -RedirectStandardOutput $outputLog -RedirectStandardError $errorLog -PassThru
}

function Wait-Service([string]$Name, [string]$Url, [string]$Pattern, $Process) {
    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline) {
        if ($Process.HasExited) { throw "$Name exited with code $($Process.ExitCode). See $logDir." }
        if (Test-Http $Url $Pattern) { return }
        Start-Sleep -Milliseconds 400
    }
    throw "$Name was not ready after 45 seconds. See $logDir."
}

try {
    if ($BackendPort -eq $FrontendPort -or $BackendPort -eq 55439 -or $FrontendPort -eq 55439) {
        throw 'The frontend, backend, and database must use different ports.'
    }
    foreach ($requiredPath in @('.env', '.venv\Scripts\python.exe', 'node_modules', '.local\postgres\PG_VERSION')) {
        if (-not (Test-Path -LiteralPath (Join-Path $projectRoot $requiredPath))) {
            throw "Missing $requiredPath. Complete initial setup in docs/deployment/local-windows.md first."
        }
    }
    $databaseUrl = $env:DATABASE_URL
    if (-not $databaseUrl) {
        $envText = Get-Content -LiteralPath (Join-Path $projectRoot '.env') -Raw
        $databaseUrl = [regex]::Match($envText, '(?m)^\s*DATABASE_URL\s*=\s*(.*?)\s*$').Groups[1].Value.Trim().Trim('"').Trim("'")
    }
    $databaseUri = $null
    if (-not [Uri]::TryCreate($databaseUrl, [UriKind]::Absolute, [ref]$databaseUri) -or
        $databaseUri.Scheme -notin @('postgres', 'postgresql', 'postgresql+psycopg') -or
        $databaseUri.Host -notin @('localhost', '127.0.0.1') -or
        $databaseUri.Port -ne 55439 -or $databaseUri.AbsolutePath -ne '/river_dev') {
        throw 'This launcher requires the local river_dev database on localhost:55439. No credentials are printed.'
    }
    $uv = (Get-Command uv.exe -ErrorAction Stop).Source
    $bun = Get-Command bun.exe -ErrorAction SilentlyContinue
    if ($bun) { $bunPath = $bun.Source } else {
        # The npm-installed Windows Bun shim points to this executable.
        $bunShim = (Get-Command bun.cmd -ErrorAction Stop).Source
        $bunPath = Join-Path (Split-Path $bunShim) 'node_modules\bun\bin\bun.exe'
    }
    if (-not (Test-Path -LiteralPath $bunPath)) { throw 'Bun executable not found. Install Bun first.' }
    $pgCtl = Join-Path $PgBin 'pg_ctl.exe'
    if (-not (Test-Path -LiteralPath $pgCtl)) { throw "pg_ctl.exe missing in $PgBin. Use -PgBin to specify its folder." }
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null

    & $pgCtl -D $pgData status *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host 'Database already running; reusing it.'
    } else {
        if (Test-Port 55439) { throw 'Database port 55439 is occupied. No process was stopped.' }
        & $pgCtl -D $pgData -l (Join-Path $projectRoot '.local\postgres.log') -w -t 30 start
        if ($LASTEXITCODE -ne 0) { throw 'Database startup failed. See .local/postgres.log.' }
    }
    if (-not (Test-Port 55439)) { throw 'Local database is not listening on port 55439.' }

    $backendUrl = "http://localhost:$BackendPort"
    $frontendUrl = "http://localhost:$FrontendPort"
    $env:FRONTEND_HOST = $frontendUrl
    $env:VITE_API_URL = $backendUrl
    if (Test-Port $BackendPort) {
        Assert-ProjectListener $BackendPort
        if (-not (Test-Http "$backendUrl/api/v1/utils/health-check/" '^true$')) {
            throw "Backend port $BackendPort is occupied but its health check failed."
        }
        Write-Host 'Backend already running; reusing it.'
    } else {
        $backend = Start-ServiceProcess 'backend' $uv @('run', '--no-sync', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$BackendPort") (Join-Path $projectRoot 'backend')
        $started += $backend
        Wait-Service 'Backend' "$backendUrl/api/v1/utils/health-check/" '^true$' $backend
    }
    if (Test-Port $FrontendPort) {
        Assert-ProjectListener $FrontendPort
        if (-not (Test-Http "$frontendUrl/@vite/client" 'vite')) {
            throw "Frontend port $FrontendPort is occupied but Vite is not ready."
        }
        Write-Host 'Frontend already running; reusing it.'
    } else {
        $frontend = Start-ServiceProcess 'frontend' $bunPath @('run', 'dev', '--host', '127.0.0.1', '--port', "$FrontendPort", '--strictPort') (Join-Path $projectRoot 'frontend')
        $started += $frontend
        Wait-Service 'Frontend' "$frontendUrl/@vite/client" 'vite' $frontend
    }
    Write-Host "`nReady! Open $frontendUrl"
    Write-Host "API documentation: $backendUrl/docs"
    if ($started.Count -gt 0 -and -not $Check) {
        Write-Host 'Keep this window open. Ctrl+C stops only the frontend/backend started here. Database stays running.'
        while ($true) {
            foreach ($service in $started) {
                if ($service.HasExited) { throw "A service exited. See $logDir." }
            }
            Start-Sleep -Seconds 1
        }
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    foreach ($service in $started) {
        if (-not $service.HasExited) {
            # Only terminate trees created by this invocation; never kill by port/name.
            & taskkill.exe /PID $service.Id /T /F *> $null
        }
    }
    $env:VITE_API_URL = $savedApiUrl
    $env:FRONTEND_HOST = $savedFrontendHost
}
