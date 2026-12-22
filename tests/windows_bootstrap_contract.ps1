$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $projectRoot 'scripts\windows_prerequisites.psm1') -Force
Import-Module (Join-Path $projectRoot 'scripts\windows_bootstrap_core.psm1') -Force

function Assert-Contract {
    param(
        [Parameter(Mandatory)] [bool]$Condition,
        [Parameter(Mandatory)] [string]$Message
    )
    if (-not $Condition) {
        throw $Message
    }
}

$package = [pscustomobject]@{ winget_id = 'Example.Package' }
$confirmationCalls = [pscustomobject]@{ Count = 0 }
Confirm-BootstrapPrerequisitePackages `
    -Packages @() `
    -ConfirmationReader {
        $confirmationCalls.Count++
        throw 'An empty package list must not request confirmation.'
    }.GetNewClosure()
Assert-Contract ($confirmationCalls.Count -eq 0) 'An empty package plan requested confirmation.'

$capture = [pscustomobject]@{ Command = $null; Arguments = $null }
$runner = {
    param($Command, $Arguments)
    $capture.Command = $Command
    $capture.Arguments = @($Arguments)
    return 0
}.GetNewClosure()
Invoke-BootstrapWingetInstall -Package $package -WingetCommand 'winget.exe' -ProcessRunner $runner
Assert-Contract ($capture.Command -eq 'winget.exe') 'The WinGet runner received the wrong command.'
$expectedArguments = @(
    'install', '--id', 'Example.Package', '--exact', '--source', 'winget',
    '--architecture', 'x64', '--silent', '--disable-interactivity',
    '--accept-package-agreements', '--accept-source-agreements'
)
Assert-Contract `
    (($capture.Arguments -join '|') -eq ($expectedArguments -join '|')) `
    'The exact WinGet install contract changed.'

$failure = $null
try {
    Invoke-BootstrapWingetInstall `
        -Package $package `
        -WingetCommand 'winget.exe' `
        -ProcessRunner { param($Command, $Arguments) return -1978335189 }
}
catch {
    $failure = $_.Exception.Message
}
Assert-Contract ($failure -match 'Example\.Package') 'A WinGet failure did not name its package.'
Assert-Contract ($failure -match '0x[0-9A-F]{8}') 'A WinGet failure did not include its hexadecimal exit code.'

$probeRoot = Join-Path ([IO.Path]::GetTempPath()) ("braining-license-probe-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $probeRoot | Out-Null
$fakePython = Join-Path $probeRoot 'python.cmd'
Set-Content `
    -LiteralPath $fakePython `
    -Encoding ASCII `
    -Value "@echo off`r`necho simulated traceback 1>&2`r`nexit /b 7`r`n"
$previousErrorActionPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Stop'
    $licenseProbeStatus = Get-BootstrapTotalSegmentatorLicenseStatus -PythonPath $fakePython
}
finally {
    $ErrorActionPreference = $previousErrorActionPreference
    Remove-Item -LiteralPath $probeRoot -Recurse -Force
}
Assert-Contract ($licenseProbeStatus -eq 7) 'A failed license import did not return its native exit code quietly.'

$processStateRoot = Join-Path ([IO.Path]::GetTempPath()) ("braining-process-state-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $processStateRoot | Out-Null
$processStatePath = Join-Path $processStateRoot 'processes.json'
$recordedFrontendExecutable = Join-Path $processStateRoot 'frontend.cmd'
$recordedBackendExecutable = Join-Path $processStateRoot 'backend.exe'
$unrelatedExecutable = Join-Path $processStateRoot 'unrelated-reused-pid.exe'
$recordedStartUtc = [DateTime]::Parse(
    '2026-11-02T12:00:00.0000000Z',
    [Globalization.CultureInfo]::InvariantCulture,
    [Globalization.DateTimeStyles]::RoundtripKind
)
[ordered]@{
    frontend_pid = 101
    frontend_executable = $recordedFrontendExecutable
    frontend_start_time_utc = $recordedStartUtc.ToString('o')
    backend_pid = 102
    backend_executable = $recordedBackendExecutable
    backend_start_time_utc = $recordedStartUtc.ToString('o')
} | ConvertTo-Json | Set-Content -LiteralPath $processStatePath -Encoding UTF8
$stopCalls = [Collections.Generic.List[int]]::new()
$processResolver = {
    param($ProcessId)
    if ($ProcessId -eq 101) {
        return [pscustomobject]@{
            Id = 101
            Handle = [IntPtr]::Zero
            Path = $recordedFrontendExecutable
            StartTime = $recordedStartUtc.ToLocalTime()
        }
    }
    if ($ProcessId -eq 102) {
        return [pscustomobject]@{
            Id = 102
            Handle = [IntPtr]::Zero
            Path = $unrelatedExecutable
            StartTime = $recordedStartUtc.ToLocalTime()
        }
    }
    return $null
}.GetNewClosure()
$treeStopper = {
    param($Process)
    $stopCalls.Add([int]$Process.Id)
    return 0
}.GetNewClosure()
try {
    $stoppedProcessTrees = Stop-BootstrapRecordedProjectProcesses `
        -StatePath $processStatePath `
        -ProcessResolver $processResolver `
        -TreeStopper $treeStopper
}
finally {
    if (Test-Path -LiteralPath $processStateRoot) {
        Remove-Item -LiteralPath $processStateRoot -Recurse -Force
    }
}
Assert-Contract ($stoppedProcessTrees -eq 1) 'The recorded project process tree was not stopped.'
Assert-Contract (($stopCalls -join ',') -eq '101') 'A reused or unrelated PID was stopped.'
Assert-Contract (-not (Test-Path -LiteralPath $processStatePath)) 'The consumed process state was not removed.'

$previousErrorActionPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Stop'
    $taskkillExitCode = Invoke-BootstrapTaskkillTree `
        -Process ([pscustomobject]@{ Id = 2147483647 })
    $taskkillRestoredErrorPreference = $ErrorActionPreference
}
finally {
    $ErrorActionPreference = $previousErrorActionPreference
}
Assert-Contract ($taskkillExitCode -ne 0) 'A missing taskkill target did not preserve its native exit code.'
Assert-Contract ($taskkillRestoredErrorPreference -eq 'Stop') 'Taskkill changed ErrorActionPreference.'

$resolution = [pscustomobject]@{ ResolveCalls = 0; RegisterCalls = 0 }
$resolver = {
    $resolution.ResolveCalls++
    if ($resolution.ResolveCalls -ge 2) { return 'winget.exe' }
    return $null
}.GetNewClosure()
$register = { $resolution.RegisterCalls++ }.GetNewClosure()
$resolved = Resolve-BootstrapWingetCommand `
    -CommandResolver $resolver `
    -RegisterAppInstaller $register `
    -OpenAppInstaller { param($Url) throw 'The Store page should not open after registration succeeds.' } `
    -AppInstallerUrl 'https://apps.microsoft.com/detail/9nblggh4nns1'
Assert-Contract ($resolved -eq 'winget.exe') 'WinGet was not re-resolved after App Installer registration.'
Assert-Contract ($resolution.RegisterCalls -eq 1) 'App Installer registration was not attempted exactly once.'

$openedUrl = [pscustomobject]@{ Value = $null }
$missingError = $null
try {
    Resolve-BootstrapWingetCommand `
        -CommandResolver { return $null } `
        -RegisterAppInstaller {} `
        -OpenAppInstaller { param($Url) $openedUrl.Value = $Url }.GetNewClosure() `
        -AppInstallerUrl 'https://apps.microsoft.com/detail/9nblggh4nns1'
}
catch {
    $missingError = $_.Exception.Message
}
Assert-Contract ($openedUrl.Value -like 'https://apps.microsoft.com/*') 'The official App Installer page was not opened.'
Assert-Contract ($missingError -match 'unavailable') 'Missing App Installer did not stop safely.'

Assert-Contract `
    (Test-WindowsX64Architecture -ProcessArchitecture 'AMD64' -Wow64Architecture '') `
    'AMD64 should satisfy the x64 contract.'
Assert-Contract `
    (-not (Test-WindowsX64Architecture -ProcessArchitecture 'ARM64' -Wow64Architecture '')) `
    'ARM64 must not satisfy the x64 contract.'
Assert-Contract `
    (-not (Test-WindowsX64Architecture -ProcessArchitecture 'AMD64' -Wow64Architecture 'ARM64')) `
    'An emulated x64 process on ARM64 must not satisfy the native x64 contract.'

$separator = [char]92
$uncRoot = "$separator$separator" + "server${separator}share${separator}專案 含 空白"
$uncPaths = Resolve-BootstrapProjectPaths -ScriptsDirectory "$uncRoot${separator}scripts"
Assert-Contract `
    ($uncPaths.ProjectRoot -eq $uncRoot) `
    'UNC project root resolution changed.'
Assert-Contract `
    ($uncPaths.Setup -eq "$uncRoot${separator}setup.ps1") `
    'UNC setup path resolution changed.'

Write-Host 'Windows bootstrap core contract passed.'
