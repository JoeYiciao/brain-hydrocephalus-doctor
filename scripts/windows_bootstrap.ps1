[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$Json,
    [switch]$NoLaunch,
    [switch]$NoPause,
    [switch]$AcceptPrerequisiteAgreements,
    [ValidateSet('Auto', 'CPU', 'CUDA')]
    [string]$TorchVariant = 'Auto',
    [switch]$SkipTotalSegmentatorWeights
)

$ErrorActionPreference = 'Stop'
$prerequisiteModule = Join-Path $PSScriptRoot 'windows_prerequisites.psm1'
$bootstrapCoreModule = Join-Path $PSScriptRoot 'windows_bootstrap_core.psm1'
Import-Module $prerequisiteModule -Force
Import-Module $bootstrapCoreModule -Force
$bootstrapPaths = Resolve-BootstrapProjectPaths -ScriptsDirectory $PSScriptRoot
$projectRoot = $bootstrapPaths.ProjectRoot
$manifestPath = $bootstrapPaths.Manifest
$setupScript = $bootstrapPaths.Setup
$launcherScript = $bootstrapPaths.Launcher
$licenseUrl = 'https://backend.totalsegmentator.com/license-academic/'

function Refresh-ProcessPath {
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $additionalPaths = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\Scripts')
    )
    $env:Path = (@($machinePath, $userPath) + $additionalPaths) -join ';'
}

function Get-PrerequisiteStatus {
    $git = Get-Command 'git' -ErrorAction SilentlyContinue
    $gitReady = $false
    $gitLfsReady = $false
    if ($git) {
        & $git.Source --version *> $null
        $gitReady = $LASTEXITCODE -eq 0
        if ($gitReady) {
            & $git.Source lfs version *> $null
            $gitLfsReady = $LASTEXITCODE -eq 0
        }
    }

    $pythonReady = $null -ne (Get-CompatibleProjectPython)
    $nodeReady = Test-SupportedProjectNode
    $npm = Get-Command 'npm' -ErrorAction SilentlyContinue
    $npmReady = $false
    if ($npm) {
        & $npm.Source --version *> $null
        $npmReady = $LASTEXITCODE -eq 0
    }

    return [ordered]@{
        git = $gitReady
        'git-lfs' = $gitLfsReady
        python = $pythonReady
        node = $nodeReady
        npm = $npmReady
    }
}

function Get-MissingPrerequisites {
    param([Parameter(Mandatory)] $Status)
    return @($Status.Keys | Where-Object { -not $Status[$_] })
}

function Get-WingetCommand {
    $resolveCommand = { Get-Command 'winget' -ErrorAction SilentlyContinue }
    $registerAppInstaller = {
        Write-Host 'WinGet is not registered. Trying the official App Installer registration...'
        try {
            Add-AppxPackage `
                -RegisterByFamilyName `
                -MainPackage 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe' `
                -ErrorAction Stop |
                Out-Null
        }
        catch {
            Write-Warning "App Installer registration did not complete: $($_.Exception.Message)"
        }
    }
    $openAppInstaller = { param($Url) Start-Process $Url | Out-Null }
    return Resolve-BootstrapWingetCommand `
        -CommandResolver $resolveCommand `
        -RegisterAppInstaller $registerAppInstaller `
        -OpenAppInstaller $openAppInstaller `
        -AppInstallerUrl $script:manifest.app_installer_url
}

function Install-PrerequisitePackage {
    param([Parameter(Mandatory)] $Package)

    $winget = Get-WingetCommand
    Write-Host "Installing $($Package.display_name)..."
    $processRunner = {
        param($Command, $Arguments)
        & $Command @Arguments | Out-Host
        return $LASTEXITCODE
    }
    Invoke-BootstrapWingetInstall `
        -Package $Package `
        -WingetCommand $winget.Source `
        -ProcessRunner $processRunner
    Refresh-ProcessPath
}

function Install-MissingPrerequisites {
    $packages = @{}
    foreach ($package in $script:manifest.packages) {
        $packages[$package.key] = $package
    }

    $installOrder = @('git', 'git-lfs', 'python', 'node')
    $initialStatus = Get-PrerequisiteStatus
    $plannedPackages = @(
        foreach ($packageKey in $installOrder) {
            $package = $packages[$packageKey]
            $missing = @($package.satisfies | Where-Object { -not $initialStatus[$_] })
            if ($missing.Count -gt 0) {
                $package
            }
        }
    )
    Confirm-BootstrapPrerequisitePackages `
        -Packages $plannedPackages `
        -AgreementsAccepted:$script:AcceptPrerequisiteAgreements

    foreach ($packageKey in $installOrder) {
        $status = Get-PrerequisiteStatus
        $package = $packages[$packageKey]
        $stillMissing = @($package.satisfies | Where-Object { -not $status[$_] })
        if ($stillMissing.Count -eq 0) {
            continue
        }
        Install-PrerequisitePackage -Package $package
    }

    $remaining = Get-MissingPrerequisites -Status (Get-PrerequisiteStatus)
    if ($remaining.Count -gt 0) {
        throw "Prerequisite installation finished but these commands are still unavailable: $($remaining -join ', '). Restart Windows and retry."
    }
}

function Invoke-Setup {
    $arguments = @(
        '-NoProfile',
        '-ExecutionPolicy', 'Bypass',
        '-File', $script:setupScript,
        '-TorchVariant', $script:TorchVariant
    )
    if ($script:SkipTotalSegmentatorWeights) {
        $arguments += '-SkipTotalSegmentatorWeights'
    }
    & powershell.exe @arguments | Out-Host
    $exitCode = $LASTEXITCODE
    return $exitCode
}

function Read-TotalSegmentatorLicense {
    while ($true) {
        $secure = Read-Host 'Paste your aca_ TotalSegmentator license (input is hidden)' -AsSecureString
        if ($secure.Length -eq 0) {
            return $null
        }
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try {
            $plainText = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        }
        finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
        if ($plainText.StartsWith('aca_') -and $plainText.Length -eq 18) {
            return $plainText
        }
        $plainText = $null
        Write-Warning 'The license must start with aca_ and contain 18 characters. Press Enter without a value to stop.'
    }
}

function Set-TotalSegmentatorLicense {
    param([Parameter(Mandatory)] [string]$License)

    $python = Join-Path $script:projectRoot '.venv\Scripts\python.exe'
    $saveScript = @'
from totalsegmentator.config import setup_totalseg, set_license_number
import sys
setup_totalseg()
# Windows PowerShell 5.1 can prepend a UTF-8 BOM to native stdin.
# Remove the transport marker before submitting the unchanged key for validation.
set_license_number(sys.stdin.readline().lstrip('\ufeff').strip())
'@
    $License | & $python -c $saveScript
    $License = $null
    if ($LASTEXITCODE -ne 0) {
        throw 'TotalSegmentator rejected the license. Confirm the value and network connection, then retry.'
    }
}

if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    throw "Bootstrap manifest is missing: $manifestPath"
}
if (-not (Test-Path -LiteralPath $setupScript -PathType Leaf)) {
    throw "Project setup script is missing: $setupScript"
}
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json

$windowsReady = (
    [Environment]::Is64BitOperatingSystem -and
    (Test-WindowsX64Architecture) -and
    [Environment]::OSVersion.Version.Build -ge $manifest.minimum_windows_build
)
$projectItem = Get-Item -LiteralPath $projectRoot
$availableFreeSpace = if ($projectItem.PSDrive) { $projectItem.PSDrive.Free } else { $null }
$diskReady = $null -eq $availableFreeSpace -or $availableFreeSpace -ge [int64]$manifest.required_free_bytes
$prerequisiteStatus = Get-PrerequisiteStatus
$missingPrerequisites = Get-MissingPrerequisites -Status $prerequisiteStatus
$portableAssetsReady = $false
$portableCheckOutput = @()
if ($missingPrerequisites.Count -eq 0) {
    $portableCheckOutput = @(& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $setupScript -CheckOnly 2>&1)
    $portableAssetsReady = $LASTEXITCODE -eq 0
}

if ($CheckOnly) {
    $ready = $windowsReady -and $diskReady -and $missingPrerequisites.Count -eq 0 -and $portableAssetsReady
    $result = [ordered]@{
        status = if ($ready) { 'ready' } else { 'not_ready' }
        project_root = $projectRoot
        windows_x64_ready = $windowsReady
        disk_space_ready = $diskReady
        prerequisite_status = $prerequisiteStatus
        missing_prerequisites = @($missingPrerequisites)
        portable_assets_ready = $portableAssetsReady
    }
    if ($Json) {
        $result | ConvertTo-Json -Compress
    }
    else {
        $result | Format-List
        $portableCheckOutput | ForEach-Object { Write-Host $_ }
    }
    if ($ready) { exit 0 } else { exit 1 }
}

if (-not $windowsReady) {
    throw 'BRAINING requires Windows 10 build 17763 or newer, Windows 11, and an x64 operating system.'
}
if (-not $diskReady) {
    throw 'At least 12 GB of free space is required for the first setup.'
}

$runtimeLogs = Join-Path $projectRoot 'runtime_logs'
New-Item -ItemType Directory -Path $runtimeLogs -Force | Out-Null
$bootstrapLogPath = Join-Path $runtimeLogs 'bootstrap-install.log'
@(
    "[$([DateTime]::UtcNow.ToString('o'))] BRAINING bootstrap started",
    "Project: $projectRoot"
) | Set-Content -LiteralPath $bootstrapLogPath -Encoding UTF8
try {
    Write-Host 'BRAINING one-click setup'
    Write-Host "Project: $projectRoot"
    Write-Host "Log: $bootstrapLogPath"

    Add-Content -LiteralPath $bootstrapLogPath -Value 'Checking and installing OS prerequisites.' -Encoding UTF8
    Install-MissingPrerequisites
    $git = Get-Command 'git' -ErrorAction Stop
    & $git.Source lfs install
    if ($LASTEXITCODE -ne 0) {
        throw 'Git LFS initialization failed.'
    }

    Add-Content -LiteralPath $bootstrapLogPath -Value 'Running setup.ps1; child output is intentionally excluded because it may contain user-specific third-party messages.' -Encoding UTF8
    $setupExitCode = Invoke-Setup
    $licenseStatus = 0
    if ($setupExitCode -ne 0) {
        $licenseProbePython = Join-Path $projectRoot '.venv\Scripts\python.exe'
        $licenseStatus = Get-BootstrapTotalSegmentatorLicenseStatus -PythonPath $licenseProbePython
    }
    if ($setupExitCode -ne 0 -and $licenseStatus -eq 41) {
        Write-Host ''
        Write-Host 'A personal TotalSegmentator license is required for brain_structures.'
        Write-Host "Apply here: $licenseUrl"
        Start-Process $licenseUrl
        $license = Read-TotalSegmentatorLicense
        if (-not $license) {
            throw 'Setup paused because no TotalSegmentator license was entered. Obtain a license and run this installer again.'
        }
        Set-TotalSegmentatorLicense -License $license
        $license = $null
        Add-Content -LiteralPath $bootstrapLogPath -Value 'A user-provided TotalSegmentator license was configured through standard input; the value was not logged.' -Encoding UTF8
        $setupExitCode = Invoke-Setup
    }
    if ($setupExitCode -ne 0) {
        throw "Project setup failed with exit code $setupExitCode. Review $bootstrapLogPath."
    }

    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $launcherScript -CheckOnly
    if ($LASTEXITCODE -ne 0) {
        throw 'Setup finished, but the launcher verification failed.'
    }

    Write-Host ''
    Write-Host 'BRAINING setup completed successfully.'
    Add-Content -LiteralPath $bootstrapLogPath -Value 'Setup and launcher verification completed successfully.' -Encoding UTF8
    if (-not $NoLaunch) {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $launcherScript
        if ($LASTEXITCODE -ne 0) {
            throw 'BRAINING was installed, but startup failed. Review the visible Backend and Frontend terminals, then run stop_braining.bat.'
        }
        Start-Sleep -Seconds 2
        Start-Process 'http://127.0.0.1:5174'
    }
}
catch {
    Add-Content -LiteralPath $bootstrapLogPath -Value "Setup failed: $($_.Exception.Message)" -Encoding UTF8
    throw
}
