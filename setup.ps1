[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$PlanOnly,
    [ValidateSet('Auto', 'CPU', 'CUDA')]
    [string]$TorchVariant = 'Auto',
    [switch]$SkipTotalSegmentatorWeights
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
$portableProjectScript = Join-Path $projectRoot 'scripts\portable_project.py'
$portableManifestPath = Join-Path $projectRoot 'config\portable-assets.json'
$prerequisiteModule = Join-Path $projectRoot 'scripts\windows_prerequisites.psm1'
$bootstrapCoreModule = Join-Path $projectRoot 'scripts\windows_bootstrap_core.psm1'
$frontendDirectory = Join-Path $projectRoot 'Brain Hemorrhage Interface\Brain_Hemorrhage_Interface'
$virtualEnvironment = Join-Path $projectRoot '.venv'
$virtualEnvironmentPython = Join-Path $virtualEnvironment 'Scripts\python.exe'

Import-Module $prerequisiteModule -Force
Import-Module $bootstrapCoreModule -Force

function Get-RequiredCommand {
    param(
        [Parameter(Mandatory)] [string]$Name,
        [Parameter(Mandatory)] [string]$InstallHint
    )

    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $command) {
        throw "Missing prerequisite '$Name'. $InstallHint"
    }
    return $command.Source
}

function Get-SystemPython {
    $python = Get-CompatibleProjectPython
    if ($python) {
        return @{ Command = $python.Command; Prefix = @($python.Prefix) }
    }
    throw "Missing prerequisite 'python'. Install 64-bit Python 3.11, 3.12, or 3.13 and enable it on PATH."
}

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory)] [scriptblock]$Command,
        [Parameter(Mandatory)] [string]$FailureMessage
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw $FailureMessage
    }
}

$git = Get-RequiredCommand -Name 'git' -InstallHint 'Install Git for Windows with Git LFS.'
$null = Get-RequiredCommand -Name 'node' -InstallHint 'Install the current Node.js LTS release.'
$null = Get-RequiredCommand -Name 'npm' -InstallHint 'npm is included with Node.js.'
$python = Get-SystemPython

Invoke-CheckedCommand -FailureMessage 'Git LFS is required. Install Git LFS and run: git lfs install' -Command {
    & $git lfs version *> $null
}

if (-not $CheckOnly -and -not $PlanOnly) {
    $processStatePath = Join-Path $projectRoot 'runtime_logs\processes.json'
    $stoppedProcessTrees = Stop-BootstrapRecordedProjectProcesses -StatePath $processStatePath
    if ($stoppedProcessTrees -gt 0) {
        Write-Host "Stopped $stoppedProcessTrees running BRAINING process tree(s) before updating project files."
    }
    if (Test-Path -LiteralPath (Join-Path $projectRoot ".git")) {
    Push-Location $projectRoot
    try {
        Invoke-CheckedCommand -FailureMessage 'Unable to initialize Git LFS for this repository.' -Command {
            & $git lfs install --local
        }
        Invoke-CheckedCommand -FailureMessage 'Unable to download the ICHSeg checkpoints from Git LFS.' -Command {
            & $git lfs pull --include='ICHSeg-main/預訓練權重檔/checkpoint/*/checkpoint_final.pth'
        }
    }
    finally {
        Pop-Location
    }
    } else {
        Write-Host "Local distribution: using bundled checkpoints; SHA-256 verification follows."
    }
}

$verificationArguments = @($python.Prefix) + @($portableProjectScript, 'verify')
if ($CheckOnly -or $PlanOnly) {
    $verificationArguments += '--quick'
}
Invoke-CheckedCommand -FailureMessage 'Portable project assets are incomplete or corrupt. Run git lfs pull and retry.' -Command {
    & $python.Command @verificationArguments
}

if ($CheckOnly) {
    Write-Host 'Check-only complete.'
    exit 0
}

if ($TorchVariant -eq 'Auto') {
    $TorchVariant = if (Get-Command 'nvidia-smi' -ErrorAction SilentlyContinue) { 'CUDA' } else { 'CPU' }
}
$torchRequirementsFile = if ($TorchVariant -eq 'CUDA') {
    'requirements-cuda.txt'
}
else {
    'requirements-cpu.txt'
}
$torchRequirements = Join-Path $projectRoot $torchRequirementsFile

if ($PlanOnly) {
    Write-Host "Setup plan ready. Torch variant: $TorchVariant; requirements: $torchRequirementsFile"
    exit 0
}

if (-not (Test-Path -LiteralPath $virtualEnvironmentPython)) {
    Write-Host 'Creating the project virtual environment...'
    Invoke-CheckedCommand -FailureMessage 'Unable to create the project virtual environment.' -Command {
        & $python.Command @($python.Prefix) -m venv $virtualEnvironment
    }
}

Write-Host "Installing the $TorchVariant PyTorch runtime..."
$lockFile = Join-Path $projectRoot 'requirements-lock.txt'
Invoke-CheckedCommand -FailureMessage 'Unable to install the locked Python packaging tools.' -Command {
    & $virtualEnvironmentPython -m pip install 'pip==26.1.1' 'setuptools==81.0.0' 'wheel==0.47.0'
}
Invoke-CheckedCommand -FailureMessage "Unable to install the $TorchVariant PyTorch runtime." -Command {
    & $virtualEnvironmentPython -m pip install -r $torchRequirements
}
Invoke-CheckedCommand -FailureMessage 'Unable to install the locked backend dependency graph.' -Command {
    & $virtualEnvironmentPython -m pip install --no-deps -r $lockFile
}
Invoke-CheckedCommand -FailureMessage 'Unable to register the bundled TotalSegmentator source.' -Command {
    & $virtualEnvironmentPython -m pip install --no-deps --editable (Join-Path $projectRoot 'TotalSegmentator-master')
}
Invoke-CheckedCommand -FailureMessage 'The locked Python environment contains incompatible dependencies.' -Command {
    & $virtualEnvironmentPython -m pip check
}

Write-Host 'Installing locked frontend dependencies...'
Push-Location $frontendDirectory
try {
    Invoke-CheckedCommand -FailureMessage 'Unable to install locked frontend dependencies.' -Command {
        & npm ci
    }
}
finally {
    Pop-Location
}

if (-not $SkipTotalSegmentatorWeights) {
    Write-Host 'Downloading the TotalSegmentator weights used by BRAINING...'
    $portableManifest = Get-Content -LiteralPath $portableManifestPath -Raw | ConvertFrom-Json
    $requiredTasks = @($portableManifest.totalsegmentator_tasks)
    $registryOutput = & $virtualEnvironmentPython -m totalsegmentator.bin.totalseg_info --json
    if ($LASTEXITCODE -ne 0) {
        throw 'Unable to query the bundled TotalSegmentator task registry.'
    }
    $registry = ($registryOutput -join [Environment]::NewLine) | ConvertFrom-Json
    $availableTasks = @($registry.tasks.PSObject.Properties.Name)
    $licensedTasks = @()
    foreach ($task in $requiredTasks) {
        if ($task -notin $availableTasks) {
            throw "Required TotalSegmentator task '$task' is not present in the bundled registry."
        }
        $taskDetails = $registry.tasks.PSObject.Properties[$task].Value
        if ($taskDetails.license_required) {
            $licensedTasks += $task
        }
    }
    if ($licensedTasks.Count -gt 0) {
        $licenseCheck = @'
from totalsegmentator.config import has_valid_license_offline
import sys
status, _ = has_valid_license_offline()
sys.exit(0 if status == "yes" else 1)
'@
        $licenseCheck | & $virtualEnvironmentPython -
        if ($LASTEXITCODE -ne 0) {
            $licensedTaskList = $licensedTasks -join ', '
            throw "TotalSegmentator task(s) $licensedTaskList require a license. Obtain a non-commercial license at https://backend.totalsegmentator.com/license-academic/ then run: .\.venv\Scripts\totalseg_set_license.exe -l aca_YOUR_LICENSE and rerun setup.ps1. Never commit the license."
        }
    }
    foreach ($task in $requiredTasks) {
        $licenseHint = if ($task -in $licensedTasks) {
            ' Confirm that the saved TotalSegmentator license is valid.'
        }
        else {
            ''
        }
        Invoke-CheckedCommand -FailureMessage "Unable to prepare TotalSegmentator task '$task'.$licenseHint" -Command {
            & $virtualEnvironmentPython -m totalsegmentator.bin.totalseg_download_weights --task $task
        }
    }
}

Invoke-CheckedCommand -FailureMessage 'ICHSeg checkpoints could not be prepared.' -Command {
    & $virtualEnvironmentPython (Join-Path $projectRoot 'Brain Hemorrhage Interface\backend\ichseg_worker.py') --prepare-only
}

Write-Host ''
Write-Host 'Setup complete. Start the application with: .\start_braining.bat'
