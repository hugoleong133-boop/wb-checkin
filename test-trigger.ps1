<#
自测：用你的 fine-grained PAT 触发一次云端签到工作流（等价于 cron-job.org 要发的请求）。
PAT 不写进文件、不进历史：先用 set-gh-token.ps1 那种方式存环境变量 WB_PAT，或直接在这里临时粘贴。

用法:
  $env:WB_PAT = 'github_pat_xxx'          # 只在本窗口生效
  powershell -NoProfile -ExecutionPolicy Bypass -File .\test-trigger.ps1

成功标志: 输出 HTTP 204（No Content），随后 GitHub Actions 里出现一条 workflow_dispatch 运行。
#>
param(
  [string]$Repo = 'hugoleong133-boop/wb-checkin',
  [string]$Workflow = 'wb-checkin.yml',
  [string]$Ref = 'main'
)
$ErrorActionPreference = 'Stop'
$pat = $env:WB_PAT
if (-not $pat) { throw "先设置环境变量 WB_PAT（不要把 token 传参写在命令行里）" }

$uri = "https://api.github.com/repos/$Repo/actions/workflows/$Workflow/dispatches"
$headers = @{
  'Authorization'        = "Bearer $pat"
  'Accept'               = 'application/vnd.github+json'
  'X-GitHub-Api-Version' = '2022-11-28'
  'User-Agent'           = 'wb-checkin-trigger'
}
$body = (@{ ref = $Ref } | ConvertTo-Json)
try {
  $r = Invoke-WebRequest -Method Post -Uri $uri -Headers $headers -Body $body -ContentType 'application/json' -TimeoutSec 30
  "OK  HTTP $($r.StatusCode)  —— 已触发，去 Actions 看新运行"
} catch {
  $code = $_.Exception.Response.StatusCode.value__
  "FAIL HTTP $code : $($_.Exception.Message)"
  if ($code -eq 401) { "   → PAT 无效或已过期" }
  if ($code -eq 403) { "   → PAT 缺 Actions: write 权限，或没授权该仓库" }
  if ($code -eq 404) { "   → 仓库/工作流名不对，或 PAT 没有该仓库权限" }
  exit 1
}
