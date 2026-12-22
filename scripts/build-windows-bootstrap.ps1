[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$source = Join-Path $projectRoot 'installer\BRAINING_Setup.cs'
$output = Join-Path $projectRoot 'BRAINING_Setup.exe'
$compilerCandidates = @(
    (Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'),
    (Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe')
)
$compiler = $compilerCandidates |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
    Select-Object -First 1

if (-not $compiler) {
    throw 'The .NET Framework 4.x C# compiler is unavailable.'
}

& $compiler `
    /nologo `
    /target:exe `
    /platform:anycpu `
    /optimize+ `
    /codepage:65001 `
    "/out:$output" `
    $source
if ($LASTEXITCODE -ne 0) {
    throw 'Unable to compile BRAINING_Setup.exe.'
}

$hash = (Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host "Built: $output"
Write-Host "SHA-256: $hash"
Write-Host 'Record this hash in config/windows-bootstrap.json before committing.'
