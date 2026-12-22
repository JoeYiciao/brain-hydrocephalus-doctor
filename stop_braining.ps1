[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$bootstrapCoreModule = Join-Path $projectRoot 'scripts\windows_bootstrap_core.psm1'
$processStatePath = Join-Path $projectRoot 'runtime_logs\processes.json'

Import-Module $bootstrapCoreModule -Force

if (-not (Test-Path -LiteralPath $processStatePath -PathType Leaf)) {
    Write-Host 'BRAINING is already stopped.'
    exit 0
}

$stoppedProcessTrees = Stop-BootstrapRecordedProjectProcesses -StatePath $processStatePath
if ($stoppedProcessTrees -gt 0) {
    Write-Host "Stopped $stoppedProcessTrees BRAINING process tree(s)."
}
else {
    Write-Host 'BRAINING is already stopped; stale process state was cleared.'
}
