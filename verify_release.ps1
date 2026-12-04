<#
.SYNOPSIS
    Checks a CMAT bundle, install, reinstall and uninstall using disposable data.
.DESCRIPTION
    InstallDir must not exist. OutDir must be empty. Existing CMAT registrations
    or shortcuts are refused, so verification cannot replace a user's installation.
    All arguments support spaces. Every process exit and JSON report is checked;
    a failure still writes verify-release-summary.json and returns exit code 1.
    Run on a disposable Windows account or machine with no installed CMAT.
    This does not establish clean-machine status, audible playback or validity.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string]$BundleDir,
    [Parameter(Mandatory = $true)][string]$Setup,
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [Parameter(Mandatory = $true)][string]$OutDir
)

$ErrorActionPreference = 'Stop'
$BundleDir = [IO.Path]::GetFullPath($BundleDir)
$Setup = [IO.Path]::GetFullPath($Setup)
$InstallDir = [IO.Path]::GetFullPath($InstallDir)
$OutDir = [IO.Path]::GetFullPath($OutDir)
# Never delete a caller-supplied path, even if it was described as throwaway.
if ((Test-Path -LiteralPath $OutDir) -and
    @(Get-ChildItem -LiteralPath $OutDir -Force).Count -gt 0) {
    throw 'OutDir must be empty; choose a new verification report directory.'
}
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
$summary = Join-Path $OutDir 'verify-release-summary.json'
$results = [ordered]@{
    version = $Version; machine = $env:COMPUTERNAME
    started_utc = (Get-Date).ToUniversalTime().ToString('o')
    bundle = $BundleDir; setup = $Setup; install_dir = $InstallDir
    steps = [ordered]@{}; all_passed = $false
}
$exitCode = 1

function Step($name, [bool]$ok, $detail) {
    $results.steps[$name] = [ordered]@{ passed = $ok; detail = $detail }
    $mark = if ($ok) { 'PASS' } else { 'FAIL' }
    Write-Host ('[{0}] {1}: {2}' -f $mark, $name, $detail)
    if (-not $ok) { throw "${name}: $detail" }
}

function Invoke-Waiting($exe, $arguments, $label) {
    # Start-Process joins its ArgumentList with spaces; quote each argument.
    $quoted = @($arguments | ForEach-Object {
        if ($_ -match '"' -or $_.EndsWith('\')) { throw 'Unsupported process argument' }
        '"' + $_ + '"'
    })
    $p = Start-Process -FilePath $exe -ArgumentList $quoted -Wait -PassThru `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $OutDir "$label.out.txt") `
        -RedirectStandardError (Join-Path $OutDir "$label.err.txt")
    Step "$label-exit" ($p.ExitCode -eq 0) "exit=$($p.ExitCode)"
}

function Read-CheckReport($path, $label) {
    Step "$label-report" (Test-Path -LiteralPath $path) $path
    $json = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    Step $label ($json.passed -eq $true -and $json.frozen -eq $true) $json
    return $json
}

function Assert-UserFiles($hashes, $phase) {
    foreach ($name in $hashes.Keys) {
        $path = Join-Path $InstallDir $name
        $ok = (Test-Path -LiteralPath $path) -and
              ((Get-FileHash -LiteralPath $path).Hash -eq $hashes[$name])
        Step "$phase-kept-$name" $ok 'synthetic user file byte-for-byte preservation'
    }
}

try {
    Step 'fresh-install-target' (-not (Test-Path -LiteralPath $InstallDir)) $InstallDir
    $registrySuffix = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{E93B06D0-4BA4-4532-A503-8D10BB256314}_is1'
    foreach ($hive in 'HKCU:', 'HKLM:') {
        Step "no-existing-registration-$hive" (-not (Test-Path "$hive\$registrySuffix")) 'refuse to modify an existing CMAT installation'
    }
    $programs = [Environment]::GetFolderPath('Programs')
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shortcuts = @((Join-Path $programs 'CMAT.lnk'),
                   (Join-Path $programs 'Edit CMAT measurement weights.lnk'),
                   (Join-Path $desktop 'CMAT.lnk'))
    foreach ($shortcut in $shortcuts) {
        Step "no-existing-shortcut-$([IO.Path]::GetFileName($shortcut))" (-not (Test-Path -LiteralPath $shortcut)) $shortcut
    }
    $bundleExe = Join-Path $BundleDir 'CMAT.exe'
    Step 'bundle-present' ((Test-Path -LiteralPath $bundleExe) -and
                          (Test-Path -LiteralPath (Join-Path $BundleDir '_internal'))) $BundleDir
    Step 'setup-present' (Test-Path -LiteralPath $Setup) $Setup
    $results.setup_sha256 = (Get-FileHash -LiteralPath $Setup).Hash
    $results.executable_sha256 = (Get-FileHash -LiteralPath $bundleExe).Hash
    $info = Get-Content -LiteralPath (Join-Path $BundleDir 'BUILD_INFO.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    Step 'build-identity' ($info.build_label -eq $Version -and
                          $info.executable_sha256 -eq $results.executable_sha256) $info.build_label

    $pkg = Join-Path $OutDir 'packageCheck.json'
    Invoke-Waiting $bundleExe @('--check-package', $pkg) 'package-check'
    $null = Read-CheckReport $pkg 'bundle-package-check'

    Invoke-Waiting $Setup @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        '/TASKS=desktopicon', "/DIR=$InstallDir", "/LOG=$(Join-Path $OutDir 'install.log')") 'install'
    $installed = Join-Path $InstallDir 'CMAT.exe'
    Step 'installed-exe' ((Get-FileHash -LiteralPath $installed).Hash -eq $results.executable_sha256) 'installed executable matches the tested bundle'
    $shell = New-Object -ComObject WScript.Shell
    foreach ($shortcut in $shortcuts) {
        Step "shortcut-present-$([IO.Path]::GetFileName($shortcut))" (Test-Path -LiteralPath $shortcut) $shortcut
        $link = $shell.CreateShortcut($shortcut)
        $expected = if ([IO.Path]::GetFileName($shortcut) -eq 'Edit CMAT measurement weights.lnk') {
            Join-Path $env:WINDIR 'explorer.exe'
        } else { $installed }
        Step "shortcut-target-$([IO.Path]::GetFileName($shortcut))" ($link.TargetPath -eq $expected -and $link.WorkingDirectory -eq $InstallDir) $link.TargetPath
    }
    $inst = Join-Path $OutDir 'installCheck.json'
    Invoke-Waiting $installed @('--check-install', $inst) 'install-check'
    $null = Read-CheckReport $inst 'installed-layout-check'
    $installedPkg = Join-Path $OutDir 'installedPackageCheck.json'
    Invoke-Waiting $installed @('--check-package', $installedPkg) 'installed-package-check'
    $null = Read-CheckReport $installedPkg 'installed-package-check'

    # Seed disposable work and check content, not just surviving directories.
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    $cfg = Join-Path $InstallDir 'config.json'
    $config = Get-Content -LiteralPath $cfg -Raw -Encoding UTF8 | ConvertFrom-Json
    $config | Add-Member -NotePropertyName '_upgrade_marker' -NotePropertyValue 'synthetic qualification'
    [IO.File]::WriteAllText($cfg, ($config | ConvertTo-Json -Depth 100), $utf8)
    $sentinels = [ordered]@{
        'user_prefs.json' = '{"last_root_folder":null,"show_welcome_on_start":false}'
        'validation\synthetic_manual.csv' = "time_sec,type`n1,cut`n"
        'recipes\synthetic.json' = '{"qualification":true}'
        'constructs\synthetic.json' = '{"qualification":true}'
        'pipelines\synthetic.json' = '{"qualification":true}'
    }
    foreach ($name in $sentinels.Keys) {
        $path = Join-Path $InstallDir $name
        New-Item -ItemType Directory -Force -Path (Split-Path $path) | Out-Null
        [IO.File]::WriteAllText($path, $sentinels[$name], $utf8)
    }
    $hashes = [ordered]@{}
    foreach ($name in @('config.json') + @($sentinels.Keys)) {
        $hashes[$name] = (Get-FileHash -LiteralPath (Join-Path $InstallDir $name)).Hash
    }
    $fac = Join-Path $InstallDir 'config.factory.json'
    [IO.File]::WriteAllText($fac, '{"old_factory":true}', $utf8)
    Invoke-Waiting $Setup @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        "/DIR=$InstallDir", "/LOG=$(Join-Path $OutDir 'upgrade.log')") 'upgrade'
    Assert-UserFiles $hashes 'upgrade'
    Step 'factory-refreshed' ((Get-FileHash -LiteralPath $fac).Hash -eq
        (Get-FileHash -LiteralPath (Join-Path $BundleDir 'config.json')).Hash) 'factory defaults replaced with shipped content'

    $reg = Get-ItemProperty "HKCU:\$registrySuffix"
    Step 'registered-version' ($reg.DisplayVersion -eq $Version) $reg.DisplayVersion
    Step 'registered-location' ($reg.InstallLocation.TrimEnd('\') -eq $InstallDir.TrimEnd('\')) $reg.InstallLocation
    $uninstaller = $reg.UninstallString.Trim('"')
    Step 'uninstaller-location' ((Split-Path $uninstaller) -eq $InstallDir) $uninstaller
    Invoke-Waiting $uninstaller @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        "/LOG=$(Join-Path $OutDir 'uninstall.log')") 'uninstall'
    Assert-UserFiles $hashes 'uninstall'
    Step 'exe-removed' (-not (Test-Path -LiteralPath $installed)) $installed
    Step 'registration-removed' (-not (Test-Path "HKCU:\$registrySuffix")) 'uninstall registry entry removed'
    foreach ($shortcut in $shortcuts) {
        Step "shortcut-removed-$([IO.Path]::GetFileName($shortcut))" (-not (Test-Path -LiteralPath $shortcut)) $shortcut
    }
    $results.all_passed = $true
    $exitCode = 0
} catch {
    $results.error = $_.Exception.Message
    Write-Warning $results.error
} finally {
    $results.finished_utc = (Get-Date).ToUniversalTime().ToString('o')
    $results | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $summary -Encoding UTF8
    Write-Host "Summary: $summary"
}
exit $exitCode
