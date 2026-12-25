<#
Non-interactive sync: push the newest WorkBuddy tokens from local magpie
into the GitHub repo secret. Called by the logon / daily scheduled task.

Auth, in order:
  1) env WB_GH_SECRET_TOKEN  (fine-grained PAT: this repo, Secrets read/write)
  2) gh CLI already logged in (gh auth login, stored in hosts.yml)

Log: %LOCALAPPDATA%\wb-checkin\sync.log (rotated at 1MB)
#>
param(
  [string]$Repo = 'hugoleong133-boop/wb-checkin',
  [string]$WorkDir = (Split-Path -Parent $MyInvocation.MyCommand.Path)
)
$ErrorActionPreference = 'Stop'

$logDir = Join-Path $env:LOCALAPPDATA 'wb-checkin'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'sync.log'
function Write-Log([string]$msg) {
  $line = "{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
  Add-Content -Path $log -Value $line -Encoding utf8
}
try {
  if ((Test-Path $log) -and ((Get-Item $log).Length -gt 1MB)) { Move-Item $log "$log.1" -Force }
} catch {}

$tmp = Join-Path $env:TEMP ("wbacc-" + [guid]::NewGuid().ToString('N').Substring(0,8) + ".json")
try {
  $py = Join-Path $WorkDir 'wb_checkin.py'
  if (-not (Test-Path $py)) { $py = 'D:\Ai\DSH\程序\wb_checkin.py' }
  if (-not (Test-Path $py)) { throw 'wb_checkin.py not found' }

  $python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
  if (-not $python) { $python = 'C:\Users\14299\AppData\Local\Programs\Python\Python312\python.exe' }
  if (-not (Test-Path $python)) { throw 'python.exe not found' }

  $env:PYTHONIOENCODING = 'utf-8'
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  & $python $py --from-magpie --include-ai --export $tmp --quiet 2>&1 | Out-Null
  $ErrorActionPreference = $prevEap
  if (-not (Test-Path $tmp) -or (Get-Item $tmp).Length -lt 100) { throw 'export failed or empty' }

  $bytes = [IO.File]::ReadAllBytes($tmp)
  # GitHub Secret 上限约 64KB：先 gzip 再 base64，账号多也不会超
  $ms = New-Object IO.MemoryStream
  $gz = New-Object IO.Compression.GZipStream($ms, [IO.Compression.CompressionMode]::Compress)
  $gz.Write($bytes, 0, $bytes.Length)
  $gz.Close()
  $b64 = [Convert]::ToBase64String($ms.ToArray())
  $ms.Dispose()

  $gh = (Get-Command gh.exe -ErrorAction SilentlyContinue).Source
  if (-not $gh) { $gh = 'C:\Program Files\GitHub CLI\gh.exe' }
  if (-not (Test-Path $gh)) { throw 'gh.exe not found' }

  if ($env:WB_GH_SECRET_TOKEN) { $env:GH_TOKEN = $env:WB_GH_SECRET_TOKEN }

  $out = $b64 | & $gh secret set WB_ACCOUNTS_B64 --repo $Repo 2>&1 | Out-String
  if ($LASTEXITCODE -ne 0) { throw ('gh secret set failed: ' + $out.Trim()) }

  Write-Log ("OK  repo=$Repo  b64len=" + $b64.Length)
  exit 0
}
catch {
  Write-Log ('FAIL  ' + $_.Exception.Message)
  exit 1
}
finally {
  if (Test-Path $tmp) { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
}
