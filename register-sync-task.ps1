<#
Register token-sync without admin:
  - daily 12:00 task  -> schtasks /SC DAILY        (works unelevated)
  - at logon          -> a .vbs in the Startup folder (works unelevated)

Usage:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\register-sync-task.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File .\register-sync-task.ps1 -Time 12:00 -Uninstall
#>
param(
  [string]$Time = '12:00',
  [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$sync = Join-Path $root 'sync-secret.ps1'
$nameDaily = 'WorkBuddyTokenSyncDaily'
$startup = [Environment]::GetFolderPath('Startup')
$vbsPath = Join-Path $startup 'WorkBuddyTokenSync.vbs'

if ($Uninstall) {
  schtasks.exe /Delete /TN $nameDaily /F 2>$null | Out-Null
  if (Test-Path $vbsPath) { Remove-Item $vbsPath -Force }
  Write-Host "[ok] removed daily task and startup item"
  return
}
if (-not (Test-Path $sync)) { throw "sync-secret.ps1 not found: $sync" }

# 1) daily task
$tr = 'powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $sync + '"'
$out = schtasks.exe /Create /TN $nameDaily /TR $tr /SC DAILY /ST $Time /F 2>&1 | Out-String
Write-Host $out.Trim()

# 2) logon via Startup folder
$vbs = @"
Set sh = CreateObject("WScript.Shell")
sh.Run "powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File ""$sync""", 0, False
"@
Set-Content -Path $vbsPath -Value $vbs -Encoding ASCII
Write-Host "[ok] startup item: $vbsPath"
Write-Host "[ok] daily task:   $nameDaily at $Time"
Write-Host "Test:  schtasks.exe /Run /TN $nameDaily"
Write-Host "Log:   $env:LOCALAPPDATA\wb-checkin\sync.log"
