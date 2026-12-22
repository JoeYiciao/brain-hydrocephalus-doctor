[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [ValidateSet('Auto', 'CPU', 'CUDA')]
    [string]$Device = 'Auto',
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$localTotalSeg = Join-Path $projectRoot '.runtime\totalsegmentator'
if (-not $env:TOTALSEG_HOME_DIR -and (Test-Path -LiteralPath $localTotalSeg)) {
    $env:TOTALSEG_HOME_DIR = $localTotalSeg
}
if (-not $env:TOTALSEG_WEIGHTS_PATH -and $env:TOTALSEG_HOME_DIR -eq $localTotalSeg) {
    $env:TOTALSEG_WEIGHTS_PATH = Join-Path $localTotalSeg 'weights'
}
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$bootstrapCoreModule = Join-Path $projectRoot 'scripts\windows_bootstrap_core.psm1'
$backendDirectory = Join-Path $projectRoot 'Brain Hemorrhage Interface\backend'
$frontendDirectory = Join-Path $projectRoot 'Brain Hemorrhage Interface\Brain_Hemorrhage_Interface'
$backendConsoleRunner = Join-Path $projectRoot 'scripts\run-backend-console.cmd'
$frontendConsoleRunner = Join-Path $projectRoot 'scripts\run-frontend-console.cmd'
$frontendPort = 5174
$backendPort = 8000
$pythonCandidates = @(
    (Join-Path $projectRoot '.venv\Scripts\python.exe'),
    (Join-Path $projectRoot 'venv\Scripts\python.exe')
)
Import-Module $bootstrapCoreModule -Force
$python = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

if (-not $python) {
    throw 'Project Python environment is missing. Run: powershell -ExecutionPolicy Bypass -File .\setup.ps1'
}
if (-not (Test-Path -LiteralPath (Join-Path $backendDirectory 'main.py') -PathType Leaf)) {
    throw 'Backend entry point is missing. Restore the repository and retry.'
}
if (-not (Test-Path -LiteralPath (Join-Path $frontendDirectory 'package.json') -PathType Leaf)) {
    throw 'Frontend package is missing. Restore the repository and retry.'
}
if (-not (Test-Path -LiteralPath $backendConsoleRunner -PathType Leaf) -or
    -not (Test-Path -LiteralPath $frontendConsoleRunner -PathType Leaf)) {
    throw 'Visible service console runners are missing. Restore the repository and retry.'
}

if ($Device -eq 'Auto') {
    $detectedDevice = & $python -c "import torch; print('cuda' if torch.cuda.is_available() else 'cpu')"
    if ($LASTEXITCODE -ne 0) {
        throw 'PyTorch is unavailable in the project environment. Run setup.ps1 again.'
    }
    $deviceName = $detectedDevice.Trim().ToLowerInvariant()
}
else {
    $deviceName = $Device.ToLowerInvariant()
}

if ($deviceName -eq 'cuda') {
    & $python -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw 'CUDA was requested but PyTorch cannot access a CUDA device. Use -Device CPU or update the NVIDIA driver.'
    }
}

$status = [ordered]@{
    project_root = $projectRoot
    python = $python
    device = $deviceName
    backend_url = 'http://127.0.0.1:8000'
    frontend_url = "http://127.0.0.1:$frontendPort"
    frontend_port = $frontendPort
}

if ($CheckOnly) {
    if ($Json) {
        $status | ConvertTo-Json -Compress
    }
    else {
        Write-Host "Launcher check passed. Device: $deviceName"
        Write-Host "Project: $projectRoot"
    }
    exit 0
}

function Test-TcpPortInUse {
    param([Parameter(Mandatory)] [int]$Port)

    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        $connection = $client.ConnectAsync('127.0.0.1', $Port)
        return $connection.Wait(300) -and $client.Connected
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function Stop-StartedProcessTree {
    param([Parameter(Mandatory)] $Process)
    if (-not $Process.HasExited) {
        $exitCode = Invoke-BootstrapTaskkillTree -Process $Process
        if ($exitCode -ne 0) {
            Write-Warning "Unable to stop startup process tree $($Process.Id); run stop_braining.bat."
        }
    }
}

$npm = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
if (-not $npm) {
    throw "npm is unavailable. Install Node.js, then run setup.ps1."
}

$runtimeLogs = Join-Path $projectRoot 'runtime_logs'
New-Item -ItemType Directory -Path $runtimeLogs -Force | Out-Null
$processStatePath = Join-Path $runtimeLogs 'processes.json'

if (Test-Path -LiteralPath $processStatePath -PathType Leaf) {
    try {
        $processState = Get-Content -LiteralPath $processStatePath -Raw | ConvertFrom-Json
        $backendAlive = Test-BootstrapRecordedProcess `
            -ProcessId ([int]$processState.backend_pid) `
            -ExpectedExecutable $processState.backend_executable `
            -ExpectedStartTimeUtc $processState.backend_start_time_utc
        $frontendAlive = Test-BootstrapRecordedProcess `
            -ProcessId ([int]$processState.frontend_pid) `
            -ExpectedExecutable $processState.frontend_executable `
            -ExpectedStartTimeUtc $processState.frontend_start_time_utc
    }
    catch {
        $backendAlive = $false
        $frontendAlive = $false
    }

    if ($backendAlive -and $frontendAlive) {
        $backendReady = Test-TcpPortInUse -Port $backendPort
        $frontendReady = Test-TcpPortInUse -Port $frontendPort
        $message = if ($backendReady -and $frontendReady) {
            'BRAINING is already running; no additional processes were started.'
        }
        else {
            'BRAINING processes are already starting; no additional processes were started.'
        }
        Write-Host $message
        Write-Host "Backend PID: $($processState.backend_pid) — $($status.backend_url)"
        Write-Host "Frontend PID: $($processState.frontend_pid) — $($status.frontend_url)"
        exit 0
    }
    if ($backendAlive -or $frontendAlive) {
        throw 'BRAINING is only partially running. Stop the recorded process and retry; see runtime_logs/processes.json.'
    }
    Remove-Item -LiteralPath $processStatePath -Force
}

if (Test-TcpPortInUse -Port $backendPort) {
    throw "Backend port $backendPort is already in use. Stop the conflicting service and retry."
}
if (Test-TcpPortInUse -Port $frontendPort) {
    throw "Frontend port $frontendPort is already in use. Stop the conflicting service and retry."
}

$env:ICHSEG_DEVICE = $deviceName
$env:ICHSEG_FOLDS = '0,1,2,3,4'
$env:ICHSEG_DISABLE_TTA = '0'
$env:ICHSEG_STEP_SIZE = '0.5'
$env:BRAINING_TOTALSEG_DEVICE = if ($deviceName -eq 'cuda') { 'gpu' } else { 'cpu' }

$backendProcess = Start-Process `
    -FilePath $env:ComSpec `
    -ArgumentList @('/d', '/c', 'scripts\run-backend-console.cmd') `
    -WorkingDirectory $projectRoot `
    -WindowStyle Normal `
    -PassThru

try {
    $frontendProcess = Start-Process `
        -FilePath $env:ComSpec `
        -ArgumentList @('/d', '/c', 'scripts\run-frontend-console.cmd') `
        -WorkingDirectory $projectRoot `
        -WindowStyle Normal `
        -PassThru
}
catch {
    Stop-StartedProcessTree -Process $backendProcess
    throw
}

Start-Sleep -Milliseconds 750
$backendProcess.Refresh()
$frontendProcess.Refresh()
if ($backendProcess.HasExited -or $frontendProcess.HasExited) {
    Stop-StartedProcessTree -Process $backendProcess
    Stop-StartedProcessTree -Process $frontendProcess
    throw 'BRAINING failed during startup. Review the visible Backend and Frontend terminals, then run stop_braining.bat.'
}

[ordered]@{
    backend_pid = $backendProcess.Id
    backend_executable = $backendProcess.Path
    backend_start_time_utc = $backendProcess.StartTime.ToUniversalTime().ToString('o')
    frontend_pid = $frontendProcess.Id
    frontend_executable = $frontendProcess.Path
    frontend_start_time_utc = $frontendProcess.StartTime.ToUniversalTime().ToString('o')
    device = $deviceName
} | ConvertTo-Json | Set-Content -LiteralPath $processStatePath -Encoding UTF8

$startupDeadline = [DateTime]::UtcNow.AddSeconds(60)
do {
    $backendReady = Test-TcpPortInUse -Port $backendPort
    $frontendReady = Test-TcpPortInUse -Port $frontendPort
    if ($backendReady -and $frontendReady) {
        break
    }
    Start-Sleep -Milliseconds 500
} while ([DateTime]::UtcNow -lt $startupDeadline)

if (-not $backendReady -or -not $frontendReady) {
    throw 'BRAINING did not become ready within 60 seconds. Review the visible Backend and Frontend terminals, then run stop_braining.bat.'
}

Write-Host "BRAINING started with $deviceName inference."
Write-Host "Backend PID: $($backendProcess.Id) — $($status.backend_url)"
Write-Host "Frontend PID: $($frontendProcess.Id) — $($status.frontend_url)"
Write-Host 'Use the visible Backend and Frontend terminals for live logs.'
Write-Host 'Run stop_braining.bat to stop both services.'
