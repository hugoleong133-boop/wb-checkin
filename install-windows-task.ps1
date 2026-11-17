# 在本机注册「每天 00:05 唤醒电脑 -> 签到 -> 回到睡眠」
# 免费、零外部依赖；只解决「睡眠/休眠」的情况，彻底关机无效。
#
# 用法（管理员 PowerShell）:
#   .\install-windows-task.ps1
#   .\install-windows-task.ps1 -Time 00:05 -Uninstall
#
param(
  [string]$Time = '00:05',
  [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
paramBlock = $null
$task = 'WorkBuddyDailyCheckin'

if ($Uninstall) {
  Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "[ok] 已移除计划任务 $task" -ForegroundColor Green
  return
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $root 'wb_checkin.py'
if (-not (Test-Path $script)) { throw "找不到 wb_checkin.py: $script" }

# 优先 pythonw（无窗口）
$py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command python.exe -ErrorAction Stop).Source }

$action = New-ScheduledTaskAction -Execute $py -Argument ('"{0}" --from-magpie' -f $script) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Highest

Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "[ok] 已注册 $task，每天 $Time 唤醒并签到（$py）" -ForegroundColor Green
Write-Host "     测试: Start-ScheduledTask -TaskName $task" -ForegroundColor DarkGray
Write-Host "     注意: 需在电源选项里允许『唤醒定时器』，且机器处于睡眠/休眠而非关机" -ForegroundColor Yellow
