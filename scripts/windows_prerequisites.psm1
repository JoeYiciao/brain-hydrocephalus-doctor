function Get-CompatibleProjectPython {
    $candidates = @(
        @{ Name = 'python'; Prefix = @() },
        @{ Name = 'py'; Prefix = @('-3.13') },
        @{ Name = 'py'; Prefix = @('-3.12') },
        @{ Name = 'py'; Prefix = @('-3.11') }
    )
    foreach ($candidate in $candidates) {
        $command = Get-Command $candidate.Name -ErrorAction SilentlyContinue
        if (-not $command) {
            continue
        }
        & $command.Source @($candidate.Prefix) -c "import struct, sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) and struct.calcsize('P') == 8 else 1)" *> $null
        if ($LASTEXITCODE -eq 0) {
            return [pscustomobject]@{
                Command = $command.Source
                Prefix = @($candidate.Prefix)
            }
        }
    }
    return $null
}

function Test-SupportedProjectNode {
    $node = Get-Command 'node' -ErrorAction SilentlyContinue
    if (-not $node) {
        return $false
    }
    $versionText = & $node.Source -p 'process.versions.node' 2>$null
    if ($LASTEXITCODE -ne 0) {
        return $false
    }
    try {
        $version = [version]$versionText.Trim()
        return (($version.Major -eq 20 -and $version -ge [version]'20.19.0') -or $version.Major -ge 22)
    }
    catch {
        return $false
    }
}

function Get-NativeWindowsArchitecture {
    param(
        [string]$ProcessArchitecture = $env:PROCESSOR_ARCHITECTURE,
        [string]$Wow64Architecture = $env:PROCESSOR_ARCHITEW6432
    )
    $architecture = if ($Wow64Architecture) { $Wow64Architecture } else { $ProcessArchitecture }
    return ([string]$architecture).ToUpperInvariant()
}

function Test-WindowsX64Architecture {
    param(
        [string]$ProcessArchitecture = $env:PROCESSOR_ARCHITECTURE,
        [string]$Wow64Architecture = $env:PROCESSOR_ARCHITEW6432
    )
    return (Get-NativeWindowsArchitecture `
        -ProcessArchitecture $ProcessArchitecture `
        -Wow64Architecture $Wow64Architecture) -eq 'AMD64'
}

function Resolve-BootstrapProjectPaths {
    param([Parameter(Mandatory)] [string]$ScriptsDirectory)
    $projectRoot = Split-Path -Parent $ScriptsDirectory
    return [pscustomobject]@{
        ProjectRoot = $projectRoot
        Manifest = Join-Path $projectRoot 'config\windows-bootstrap.json'
        Setup = Join-Path $projectRoot 'setup.ps1'
        Launcher = Join-Path $projectRoot 'start_braining.ps1'
    }
}

Export-ModuleMember -Function @(
    'Get-CompatibleProjectPython',
    'Test-SupportedProjectNode',
    'Get-NativeWindowsArchitecture',
    'Test-WindowsX64Architecture',
    'Resolve-BootstrapProjectPaths'
)
