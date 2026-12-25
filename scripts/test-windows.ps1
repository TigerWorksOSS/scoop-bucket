$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

if ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'This test requires an x64 Windows runner.'
}

$root = Split-Path $PSScriptRoot -Parent
$manifest = Join-Path $root 'bucket/whychanged.json'
$current = (Get-Content $manifest -Raw | ConvertFrom-Json).version
$previous = python "$root/scripts/release.py" previous
$start = $current
$fixture = Join-Path $env:RUNNER_TEMP 'whychanged-bucket'
$env:SCOOP = Join-Path $env:RUNNER_TEMP 'scoop-test'
$project = Join-Path $env:RUNNER_TEMP 'whychanged-project'
Remove-Item Env:WHICHANGED_DATA_DIR -ErrorAction SilentlyContinue

$installer = Join-Path $env:RUNNER_TEMP 'install-scoop.ps1'
Invoke-WebRequest https://get.scoop.sh -OutFile $installer
pwsh -NoProfile -ExecutionPolicy Bypass -File $installer -RunAsAdmin
$shims = Join-Path $env:SCOOP 'shims'
$env:Path = "$shims;$env:Path"
$env:WHYCHANGED_TEST_SHIM = Join-Path $shims 'whychanged.exe'

function Assert-Version($version) {
    $actual = pwsh -NoProfile -Command '
        $ErrorActionPreference = "Stop"
        $command = Get-Command whychanged -CommandType Application
        if ($command.Source -ne $env:WHYCHANGED_TEST_SHIM) { throw "Expected Scoop shim" }
        whychanged --version
        exit $LASTEXITCODE
    '
    if ($actual.Trim() -ne "whychanged $version") {
        throw "Expected whychanged $version, got $actual"
    }
    Write-Host "Fresh PowerShell reported $actual"
}

New-Item -ItemType Directory -Path "$fixture/bucket", $project | Out-Null
if ($previous) {
    python "$root/scripts/release.py" historical --version $previous --output "$fixture/bucket/whychanged.json"
    $start = $previous
} else {
    Write-Host "Upgrade not applicable: no older published stable Windows x64 release can be upgraded to v$current. Testing install, uninstall, and reinstall with history."
    Copy-Item $manifest "$fixture/bucket/whychanged.json"
}
git -C $fixture init -b main
git -C $fixture add bucket
git -C $fixture -c user.name=CI -c user.email=ci@example.invalid commit -m "Package v$start"
scoop bucket add tigerworksoss ([uri]$fixture).AbsoluteUri
scoop install tigerworksoss/whychanged
Assert-Version $start

Push-Location $project
try {
    whychanged init
    whychanged run -- cmd.exe /d /c 'echo scoop-history'
    $history = @(whychanged timeline --json | ConvertFrom-Json)
    if ($history.Count -ne 1 -or $history[0].execution.execution.exit_code -ne 0) {
        throw 'Expected one successful recorded execution'
    }

    if ($previous) {
        Write-Host "Testing the upgrade from v$previous to v$current."
        Copy-Item $manifest "$fixture/bucket/whychanged.json" -Force
        git -C $fixture add bucket
        git -C $fixture -c user.name=CI -c user.email=ci@example.invalid commit -m "Package v$current"
        scoop update
        scoop update whychanged
        Assert-Version $current

        $afterUpgrade = @(whychanged timeline --json | ConvertFrom-Json)
        if ($afterUpgrade.Count -ne 1 -or
            $afterUpgrade[0].execution.execution.id -ne $history[0].execution.execution.id -or
            $afterUpgrade[0].execution.execution.exit_code -ne 0) {
            throw 'Recorded execution was lost during upgrade'
        }
        Write-Host 'Recorded execution survived upgrade.'
    }

    $database = Join-Path $env:APPDATA 'WhyChanged/whychanged.sqlite3'
    $beforeUninstall = (Get-FileHash $database).Hash
    scoop uninstall whychanged
    pwsh -NoProfile -Command '
        if (Get-Command whychanged -ErrorAction SilentlyContinue) { exit 1 }
    '
    if ((Get-FileHash $database).Hash -ne $beforeUninstall) {
        throw 'Uninstall changed the history database'
    }

    scoop install tigerworksoss/whychanged
    Assert-Version $current
    $afterReinstall = @(whychanged timeline --json | ConvertFrom-Json)
    if ($afterReinstall.Count -ne 1 -or
        $afterReinstall[0].execution.execution.id -ne $history[0].execution.execution.id -or
        $afterReinstall[0].execution.execution.exit_code -ne 0) {
        throw 'Recorded execution was lost during uninstall and reinstall'
    }
    scoop uninstall whychanged
    Write-Host 'Recorded execution survived uninstall and a fresh install.'
} finally {
    Pop-Location
}
