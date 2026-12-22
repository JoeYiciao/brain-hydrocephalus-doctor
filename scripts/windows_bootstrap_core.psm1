function Get-BootstrapWingetInstallArguments {
    param([Parameter(Mandatory)] $Package)
    return @(
        'install',
        '--id', [string]$Package.winget_id,
        '--exact',
        '--source', 'winget',
        '--architecture', 'x64',
        '--silent',
        '--disable-interactivity',
        '--accept-package-agreements',
        '--accept-source-agreements'
    )
}

function Confirm-BootstrapPrerequisitePackages {
    param(
        [Parameter(Mandatory)]
        [AllowEmptyCollection()]
        [array]$Packages,
        [switch]$AgreementsAccepted,
        [scriptblock]$ConfirmationReader = { Read-Host 'Type YES to install these packages' }
    )
    if ($Packages.Count -eq 0) {
        return
    }

    Write-Host ''
    Write-Host 'The following Microsoft WinGet packages are required:'
    foreach ($package in $Packages) {
        Write-Host "- $($package.display_name) | $($package.publisher) | $($package.winget_id)"
    }
    Write-Host 'Continuing accepts the Microsoft WinGet source agreements and each package agreement.'
    if ($AgreementsAccepted) {
        return
    }
    $confirmation = & $ConfirmationReader
    if ($confirmation -cne 'YES') {
        throw 'Prerequisite installation was cancelled before accepting package agreements.'
    }
}

function Invoke-BootstrapWingetInstall {
    param(
        [Parameter(Mandatory)] $Package,
        [Parameter(Mandatory)] [string]$WingetCommand,
        [Parameter(Mandatory)] [scriptblock]$ProcessRunner
    )
    $arguments = Get-BootstrapWingetInstallArguments -Package $Package
    $exitCode = & $ProcessRunner $WingetCommand $arguments
    if ($exitCode -ne 0) {
        $exitCodeBytes = [BitConverter]::GetBytes([int]$exitCode)
        $unsignedExitCode = [BitConverter]::ToUInt32($exitCodeBytes, 0)
        $hexCode = '0x{0:X8}' -f $unsignedExitCode
        throw "WinGet failed for $($Package.winget_id): $exitCode ($hexCode)."
    }
}

function Get-BootstrapTotalSegmentatorLicenseStatus {
    param([Parameter(Mandatory)] [string]$PythonPath)
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        return 42
    }
    $probe = @'
from totalsegmentator.config import has_valid_license_offline
import sys
status, _ = has_valid_license_offline()
sys.exit(0 if status == "yes" else 41)
'@
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $probe | & $PythonPath - 2>$null | Out-Null
        $probeExitCode = $LASTEXITCODE
        return $probeExitCode
    }
    catch {
        return 42
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
}

function ConvertTo-BootstrapUtcTimestamp {
    param([Parameter(Mandatory)] $Value)
    try {
        if ($Value -is [DateTime]) {
            return $Value.ToUniversalTime().ToString('o')
        }
        $parsed = [DateTime]::Parse(
            [string]$Value,
            [Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::RoundtripKind
        )
        return $parsed.ToUniversalTime().ToString('o')
    }
    catch {
        return $null
    }
}

function Test-BootstrapRecordedProcessIdentity {
    param(
        [Parameter(Mandatory)] $Process,
        [Parameter(Mandatory)] [string]$ExpectedExecutable,
        [Parameter(Mandatory)] $ExpectedStartTimeUtc
    )
    try {
        $actualExecutable = [IO.Path]::GetFullPath([string]$Process.Path)
        $recordedExecutable = [IO.Path]::GetFullPath($ExpectedExecutable)
        $actualStartTime = ConvertTo-BootstrapUtcTimestamp -Value $Process.StartTime
        $recordedStartTime = ConvertTo-BootstrapUtcTimestamp -Value $ExpectedStartTimeUtc
        return (
            [string]::Equals(
                $actualExecutable,
                $recordedExecutable,
                [StringComparison]::OrdinalIgnoreCase
            ) -and
            $actualStartTime -and
            $actualStartTime -eq $recordedStartTime
        )
    }
    catch {
        return $false
    }
}

function Test-BootstrapRecordedProcess {
    param(
        [Parameter(Mandatory)] [int]$ProcessId,
        [Parameter(Mandatory)] [string]$ExpectedExecutable,
        [Parameter(Mandatory)] $ExpectedStartTimeUtc,
        [scriptblock]$ProcessResolver = {
            param($Id)
            Get-Process -Id $Id -ErrorAction SilentlyContinue
        }
    )
    $process = & $ProcessResolver $ProcessId
    if (-not $process) {
        return $false
    }
    try {
        $null = $process.Handle
        return Test-BootstrapRecordedProcessIdentity `
            -Process $process `
            -ExpectedExecutable $ExpectedExecutable `
            -ExpectedStartTimeUtc $ExpectedStartTimeUtc
    }
    catch {
        return $false
    }
    finally {
        if ($process -is [IDisposable]) {
            $process.Dispose()
        }
    }
}

function Invoke-BootstrapTaskkillTree {
    param([Parameter(Mandatory)] $Process)
    $taskkill = Join-Path $env:SystemRoot 'System32\taskkill.exe'
    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $taskkill
    $startInfo.Arguments = "/PID $([int]$Process.Id) /T /F"
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $taskkillProcess = $null
    try {
        $taskkillProcess = [Diagnostics.Process]::Start($startInfo)
        $null = $taskkillProcess.StandardOutput.ReadToEnd()
        $null = $taskkillProcess.StandardError.ReadToEnd()
        $taskkillProcess.WaitForExit()
        return $taskkillProcess.ExitCode
    }
    catch {
        return 1
    }
    finally {
        if ($taskkillProcess) {
            $taskkillProcess.Dispose()
        }
    }
}

function Stop-BootstrapRecordedProjectProcesses {
    param(
        [Parameter(Mandatory)] [string]$StatePath,
        [scriptblock]$ProcessResolver = {
            param($ProcessId)
            Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
        },
        [scriptblock]$TreeStopper = {
            param($Process)
            Invoke-BootstrapTaskkillTree -Process $Process
        }
    )
    if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf)) {
        return 0
    }
    try {
        $state = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    }
    catch {
        throw "BRAINING process state is unreadable: $StatePath. Close BRAINING, remove this file, and retry."
    }

    $records = @(
        [pscustomobject]@{
            Role = 'frontend'
            ProcessId = $state.frontend_pid
            Executable = $state.frontend_executable
            StartTimeUtc = $state.frontend_start_time_utc
        },
        [pscustomobject]@{
            Role = 'backend'
            ProcessId = $state.backend_pid
            Executable = $state.backend_executable
            StartTimeUtc = $state.backend_start_time_utc
        }
    )
    $stopped = 0
    foreach ($record in $records) {
        if (-not $record.ProcessId -or -not $record.Executable -or -not $record.StartTimeUtc) {
            continue
        }
        $process = & $ProcessResolver ([int]$record.ProcessId)
        if (-not $process) {
            continue
        }
        try {
            $null = $process.Handle
        }
        catch {
            if ($process -is [IDisposable]) {
                $process.Dispose()
            }
            continue
        }
        try {
            $identityMatches = Test-BootstrapRecordedProcessIdentity `
                -Process $process `
                -ExpectedExecutable ([string]$record.Executable) `
                -ExpectedStartTimeUtc $record.StartTimeUtc
            if (-not $identityMatches) {
                continue
            }
            $stopExitCode = & $TreeStopper $process
            if ($stopExitCode -ne 0) {
                throw "Unable to stop the recorded BRAINING $($record.Role) process tree. Close BRAINING or restart Windows, then retry setup."
            }
            $stopped++
        }
        finally {
            if ($process -is [IDisposable]) {
                $process.Dispose()
            }
        }
    }
    Remove-Item -LiteralPath $StatePath -Force
    return $stopped
}

function Resolve-BootstrapWingetCommand {
    param(
        [Parameter(Mandatory)] [scriptblock]$CommandResolver,
        [Parameter(Mandatory)] [scriptblock]$RegisterAppInstaller,
        [Parameter(Mandatory)] [scriptblock]$OpenAppInstaller,
        [Parameter(Mandatory)] [string]$AppInstallerUrl
    )
    $winget = & $CommandResolver
    if ($winget) {
        return $winget
    }

    $null = & $RegisterAppInstaller
    $winget = & $CommandResolver
    if ($winget) {
        return $winget
    }

    $null = & $OpenAppInstaller $AppInstallerUrl
    throw 'Microsoft App Installer (WinGet) is unavailable. Install it from the page that was opened, then run BRAINING_Setup.exe again.'
}

Export-ModuleMember -Function @(
    'Get-BootstrapWingetInstallArguments',
    'Confirm-BootstrapPrerequisitePackages',
    'Invoke-BootstrapWingetInstall',
    'Get-BootstrapTotalSegmentatorLicenseStatus',
    'Test-BootstrapRecordedProcess',
    'Invoke-BootstrapTaskkillTree',
    'Stop-BootstrapRecordedProjectProcesses',
    'Resolve-BootstrapWingetCommand'
)
