# 把本机 magpie 的最新 WorkBuddy token 推到 GitHub 仓库 secret（WB_ACCOUNTS_B64）
# 建议每次开机 / 每周跑一次，让云端签到用的 token 与 magpie 保持一致。
#
# 用法:
#   .\sync-tokens.ps1 -Repo yourname/wb-checkin
#
param(
  [Parameter(Mandatory=$true)][string]$Repo
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$script = Join-Path $root 'wb_checkin.py'
if (-not (Test-Path $script)) { $script = Join-Path $PSScriptRoot 'wb_checkin.py' }

$tmp = Join-Path $env:TEMP ("wb-accounts-" + [guid]::NewGuid().ToString('N').Substring(0,8) + ".json")
$env:PYTHONIOENCODING = 'utf-8'
try {
  python $script --from-magpie --export $tmp 2>$null
  if (-not (Test-Path $tmp)) { throw "导出失败: $tmp" }
  $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($tmp))
  # --body 走参数会进命令行历史；用 stdin 更稳妥
  $b64 | gh secret set WB_ACCOUNTS_B64 --repo $Repo
  Write-Host "[ok] 已更新 $Repo 的 WB_ACCOUNTS_B64（$($b64.Length) 字符）" -ForegroundColor Green
}
finally {
  if (Test-Path $tmp) { Remove-Item $tmp -Force }
}
