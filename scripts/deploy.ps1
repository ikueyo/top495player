# Deploy KidPlayer from Windows to the Raspberry Pi using built-in OpenSSH (ssh/scp).
# No WSL or Git Bash required.
#
# Usage (PowerShell, in the KidPlayer directory):
#   .\scripts\deploy.ps1
#   .\scripts\deploy.ps1 -PiUser ikueyo -PiHost 10.133.1.53
#
param(
  [string]$PiUser = "ikueyo",
  [string]$PiHost = "10.133.1.53",
  [string]$PiDir  = ""
)

$ErrorActionPreference = "Stop"

if (-not $PiDir) { $PiDir = "/home/$PiUser/kid_player" }

$ProjectDir = Split-Path -Parent $PSScriptRoot      # KidPlayer root
$Target = "${PiUser}@${PiHost}:${PiDir}"

Write-Host "==> Source: $ProjectDir"
Write-Host "==> Target: $Target"

# 1) Verify SSH reachability first (no point uploading if we cannot connect)
Write-Host "==> Testing SSH connection..."
& ssh -o ConnectTimeout=8 "${PiUser}@${PiHost}" "echo connected; mkdir -p '$PiDir'"
if ($LASTEXITCODE -ne 0) {
  Write-Error "Cannot SSH to ${PiUser}@${PiHost}. Check the Pi is on, SSH is enabled, and the IP is correct (run 'hostname -I' on the Pi)."
  exit 1
}

# 2) Upload required folders/files via scp.
#    (Windows has no rsync; scp -r overwrites. __pycache__ etc. are harmless.)
$items = @("backend", "frontend", "scripts", "systemd", "config", "README.md")
foreach ($item in $items) {
  $src = Join-Path $ProjectDir $item
  if (Test-Path $src) {
    Write-Host "==> Uploading $item"
    & scp -r -- "$src" "$Target/"
    if ($LASTEXITCODE -ne 0) { Write-Error "Failed to upload $item"; exit 1 }
  }
}

Write-Host ""
Write-Host "Done. Next, on the Pi:"
Write-Host "  ssh ${PiUser}@${PiHost}"
Write-Host "  cd $PiDir; bash scripts/install.sh           # first-time install"
Write-Host "  systemctl --user restart kid-player.service  # restart after redeploy"
