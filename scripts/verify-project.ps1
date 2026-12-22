[CmdletBinding()]
param(
    [switch]$SkipFrontendLint,
    [switch]$SkipFrontendBuild
)

$ErrorActionPreference = 'Stop'

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$frontendDirectory = Join-Path $repositoryRoot 'Brain Hemorrhage Interface\Brain_Hemorrhage_Interface'
$sourceDirectories = @(
    (Join-Path $repositoryRoot 'Brain Hemorrhage Interface\backend'),
    (Join-Path $repositoryRoot 'scripts')
) | Where-Object { Test-Path $_ }
$projectPython = @(
    (Join-Path $repositoryRoot '.venv\Scripts\python.exe'),
    (Join-Path $repositoryRoot 'venv\Scripts\python.exe')
) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory)] [string]$Command,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory = $repositoryRoot
    )

    Push-Location $WorkingDirectory
    try {
        & $Command @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed with exit code ${LASTEXITCODE}: $Command $($Arguments -join ' ')"
        }
    }
    finally {
        Pop-Location
    }
}

if (-not $projectPython) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw 'Python was not found on PATH and the project virtual environment is unavailable.'
    }
    $projectPython = $pythonCommand.Source
}

Write-Host 'Verifying portable project assets and paths...'
Invoke-CheckedCommand `
    -Command $projectPython `
    -Arguments @((Join-Path $repositoryRoot 'scripts\portable_project.py'), 'verify', '--quick')

$pythonFiles = foreach ($directory in $sourceDirectories) {
    Get-ChildItem -Path $directory -File -Recurse -Filter '*.py' |
        Where-Object {
            $_.Name -notlike '._*' -and
            $_.FullName -notmatch '[\\/]__MACOSX[\\/]'
        }
}

if ($pythonFiles.Count -eq 0) {
    throw 'No first-party Python files were found for syntax validation.'
}

Write-Host "Checking Python syntax for $($pythonFiles.Count) first-party files..."
foreach ($file in $pythonFiles) {
    Invoke-CheckedCommand -Command $projectPython -Arguments @('-m', 'py_compile', '--', $file.FullName)
}

if (Test-Path (Join-Path $repositoryRoot 'tests')) {
    Write-Host 'Running Python tests...'
    Invoke-CheckedCommand -Command $projectPython -Arguments @('-m', 'unittest', 'discover', '-s', 'tests')
}

if (-not $SkipFrontendLint) {
    Write-Host 'Running frontend lint...'
    Invoke-CheckedCommand -Command 'npm' -Arguments @('run', 'lint') -WorkingDirectory $frontendDirectory
}

Write-Host 'Running frontend tests...'
Invoke-CheckedCommand -Command 'npm' -Arguments @('run', 'test') -WorkingDirectory $frontendDirectory

if (-not $SkipFrontendBuild) {
    Write-Host 'Running frontend production build...'
    Invoke-CheckedCommand -Command 'npm' -Arguments @('run', 'build') -WorkingDirectory $frontendDirectory
}

Write-Host 'Project verification passed.'
