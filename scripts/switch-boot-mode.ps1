# switch-boot-mode.ps1 - Boot-mode switcher for Xiaomi Pad 6S Pro (sheng)
# Supports: official single-slot dualboot (A), official A/B slot switching (B), kShimC menu (C)
# All operations print what they will do and require explicit confirmation.
param(
    [string]$RepoRoot = '',
    [string]$InstallerBat = '',
    [string]$Iso = ''
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = Split-Path -Parent $PSScriptRoot
}
$RepoRoot = $RepoRoot.TrimEnd('\')

$Fastboot = 'fastboot'
$Python = 'python'

function Say([string]$Msg) { Write-Host $Msg }
function Warn([string]$Msg) { Write-Host $Msg -ForegroundColor Yellow }
function Err([string]$Msg) { Write-Host $Msg -ForegroundColor Red }

function Find-Fastboot {
    $cmd = Get-Command fastboot -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @(
        "$PSScriptRoot\..\tools\platform-tools\fastboot.exe",
        "$RepoRoot\tools\platform-tools\fastboot.exe",
        'C:\platform-tools\fastboot.exe'
    )) {
        if (Test-Path -LiteralPath $p) { return (Resolve-Path $p).Path }
    }
    return $null
}

function Find-FastbootDevice {
    try {
        $out = & $script:Fastboot devices 2>&1
    } catch {
        return $null
    }
    $line = $out | Where-Object { $_ -match '\s+fastboot\s*$' } | Select-Object -First 1
    if ($line) { return ($line -split '\s+')[0] }
    return $null
}

function Get-CurrentSlot {
    $out = & $script:Fastboot getvar current-slot 2>&1
    $m = ($out | Out-String) | Select-String 'current-slot:\s*(\w)'
    if ($m -and $m.Matches) { return $m.Matches[0].Groups[1].Value }
    return '?'
}

function Show-Status {
    Say ''
    Say '=== Device / boot status ==='
    $dev = Find-FastbootDevice
    if (-not $dev) {
        Err 'No fastboot device found. Boot the tablet into fastboot (power + volume-down) and retry.'
        return
    }
    Say "Device serial : $dev"
    Say ("Current slot  : " + (Get-CurrentSlot))
    foreach ($slot in 'a', 'b') {
        $vars = & $script:Fastboot getvar "partition-size:boot_$slot" 2>&1
        Say ("boot_$slot size : " + (($vars | Out-String).Trim()))
    }
    Say ''
    Say 'Local boot images in repo:'
    foreach ($f in @('boot_kshimc.img', 'boot_dualboot.img', 'boot_a.backup.img', 'boot_b.backup.img', 'boot_dualboot_16gb.img')) {
        $p = Join-Path $RepoRoot $f
        if (Test-Path -LiteralPath $p) {
            $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower()
            Say ("  {0,-26} {1,10:N0} B  {2}" -f $f, (Get-Item $p).Length, $h)
        }
    }
    $pd = Join-Path $RepoRoot 'installer\patch_dualboot.py'
    if ((Test-Path -LiteralPath $pd) -and (Get-Command python -ErrorAction SilentlyContinue)) {
        foreach ($f in @('boot_a.backup.img', 'boot_kshimc.img', 'boot_dualboot.img')) {
            $p = Join-Path $RepoRoot $f
            if (Test-Path -LiteralPath $p) {
                Say ''
                Say "inspect $f :"
                & $Python $pd inspect "$p" 2>&1 | ForEach-Object { Say ("  " + $_) }
            }
        }
    }
}

function Confirm-Action([string]$What) {
    Say ''
    Warn "About to: $What"
    $ans = Read-Host 'Type YES to continue'
    return ($ans -eq 'YES')
}

function Backup-Boot([string]$Slot) {
    $dev = Find-FastbootDevice
    if (-not $dev) { Err 'No fastboot device.'; return }
    $dst = Join-Path $RepoRoot ("boot_{0}.backup.img" -f $Slot)
    if (Test-Path -LiteralPath $dst) {
        Warn "Backup already exists: $dst (will be overwritten only if fetch succeeds)"
    }
    Say "Trying 'fastboot fetch boot_$Slot' -> $dst"
    $tmp = "$dst.part"
    & $script:Fastboot fetch "boot_$Slot" "$tmp" 2>&1 | ForEach-Object { Say ("  " + $_) }
    if ((Test-Path -LiteralPath $tmp) -and ((Get-Item $tmp).Length -gt 1024)) {
        Move-Item -LiteralPath $tmp -Destination $dst -Force
        Say ("[OK] saved $dst ({0:N0} B, sha256 {1})" -f (Get-Item $dst).Length, (Get-FileHash $dst -Algorithm SHA256).Hash.ToLower())
    } else {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        Warn 'This fastboot build does not support fetch. Keep the original image file you flashed (boot_a/boot_b) as your backup.'
    }
}

function Flash-BootImage([string]$Slot, [string]$ImagePath) {
    if (-not (Test-Path -LiteralPath $ImagePath)) { Err "Image not found: $ImagePath"; return }
    $size = (Get-Item $ImagePath).Length
    $hash = (Get-FileHash -LiteralPath $ImagePath -Algorithm SHA256).Hash.ToLower()
    $dev = Find-FastbootDevice
    if (-not $dev) { Err 'No fastboot device.'; return }
    Say ("Image : {0} ({1:N0} B, sha256 {2})" -f $ImagePath, $size, $hash)
    if (-not (Confirm-Action "flash boot_$Slot with $ImagePath")) { Say 'Cancelled.'; return }
    Backup-Boot $Slot
    & $script:Fastboot flash "boot_$Slot" "$ImagePath" 2>&1 | ForEach-Object { Say ("  " + $_) }
    if ($LASTEXITCODE -ne 0) { Err "flash failed (exit $LASTEXITCODE)"; return }
    Say '[OK] flashed.'
    if ((Read-Host 'Reboot now? [y/N]') -match '^(y|yes)$') {
        & $script:Fastboot reboot 2>&1 | Out-Null
    }
}

function Set-ActiveSlot([string]$Slot) {
    $dev = Find-FastbootDevice
    if (-not $dev) { Err 'No fastboot device.'; return }
    $cur = Get-CurrentSlot
    Say "Current slot: $cur -> target: $Slot"
    if ($cur -eq $Slot) { Say 'Already on that slot.'; return }
    if (-not (Confirm-Action "switch active slot to $Slot (requires A/B layout)")) { Say 'Cancelled.'; return }
    & $script:Fastboot --set-active=$Slot 2>&1 | ForEach-Object { Say ("  " + $_) }
    if ($LASTEXITCODE -ne 0) { Err "set-active failed (exit $LASTEXITCODE)"; return }
    Say "[OK] active slot = $Slot"
    if ((Read-Host 'Reboot now? [y/N]') -match '^(y|yes)$') {
        & $script:Fastboot reboot 2>&1 | Out-Null
    }
}

function Start-OfficialDualboot {
    $bat = $InstallerBat
    if ([string]::IsNullOrWhiteSpace($bat)) {
        foreach ($cand in @(
            (Join-Path $RepoRoot 'installer\install.bat'),
            (Join-Path $RepoRoot 'install.bat'),
            (Join-Path (Split-Path -Parent $RepoRoot) 'installer\install.bat')
        )) {
            if (Test-Path -LiteralPath $cand) { $bat = $cand; break }
        }
    }
    if (-not $bat -or -not (Test-Path -LiteralPath $bat)) {
        Err 'install.bat not found. Pass -InstallerBat <path to installer\install.bat>.'
        return
    }
    $args = @('--update-drivers', '--flash-uefi', 'dualboot', '--non-interactive')
    if ($Iso -and (Test-Path -LiteralPath $Iso)) { $args += @('--iso', $Iso) }
    Say ''
    Say "Will run: $bat $($args -join ' ')"
    Warn 'This boots WinPE and rebuilds boot_a in place (HyperOS untouched). Requires the v1.7.4+ installer bundle.'
    if (-not (Confirm-Action 'run official dualboot (single-slot) update')) { Say 'Cancelled.'; return }
    Push-Location (Split-Path -Parent $bat)
    try {
        & cmd /c "`"$bat`" $($args -join ' ')"
    } finally {
        Pop-Location
    }
}

function Show-Menu {
    Say ''
    Say '========================================================'
    Say '  sheng boot-mode switcher'
    Say '  A = official single-slot dualboot'
    Say '  B = official A/B slot switching'
    Say '  C = kShimC custom menu'
    Say '========================================================'
    Say '  1) Show status (slot, images, inspect dualboot)'
    Say '  2) Switch active slot: A'
    Say '  3) Switch active slot: B'
    Say '  4) Flash kShimC image to boot_a          (mode C)'
    Say '  5) Flash arbitrary image to boot_a       (mode A/B)'
    Say '  6) Flash arbitrary image to boot_b'
    Say '  7) Run official dualboot update          (mode A)'
    Say '  8) Backup boot_a / boot_b (fetch if supported)'
    Say '  9) Open docs/16-boot-options.md'
    Say '  0) Exit'
    Say ''
}

# --- main ---
$fb = Find-Fastboot
if (-not $fb) {
    Err 'fastboot not found in PATH. Install Android platform-tools or place fastboot.exe in tools\platform-tools\.'
    exit 1
}
$Fastboot = $fb

while ($true) {
    Show-Menu
    $choice = Read-Host 'Select'
    switch ($choice) {
        '1' { Show-Status }
        '2' { Set-ActiveSlot 'a' }
        '3' { Set-ActiveSlot 'b' }
        '4' {
            $img = Join-Path $RepoRoot 'boot_kshimc.img'
            if (-not (Test-Path -LiteralPath $img)) {
                $img = Read-Host 'Path to kShimC image (boot_kshimc.img)'
            }
            Flash-BootImage 'a' $img
        }
        '5' {
            $img = Read-Host 'Path to boot image for boot_a'
            Flash-BootImage 'a' $img
        }
        '6' {
            $img = Read-Host 'Path to boot image for boot_b'
            Flash-BootImage 'b' $img
        }
        '7' { Start-OfficialDualboot }
        '8' { Backup-Boot 'a'; Backup-Boot 'b' }
        '9' {
            $doc = Join-Path $RepoRoot 'docs\16-boot-options.md'
            if (Test-Path -LiteralPath $doc) { Start-Process notepad.exe $doc } else { Warn 'docs/16-boot-options.md not found' }
        }
        '0' { return }
        default { Warn 'Invalid choice.' }
    }
}
