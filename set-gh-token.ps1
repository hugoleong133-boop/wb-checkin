<#
Store a GitHub fine-grained PAT as the user env var WB_GH_SECRET_TOKEN,
without it ever reaching a shell history or this chat.

Create the token at https://github.com/settings/personal-access-tokens/new
  Repository access : Only select repositories -> hugoleong133-boop/wb-checkin
  Permissions       : Repository permissions -> Secrets : Read and write
  Expiration        : 1 year (or none)

Then run:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\set-gh-token.ps1
Paste the token at the prompt (input is hidden).
#>
$ErrorActionPreference = 'Stop'
$sec = Read-Host -AsSecureString "Paste the fine-grained PAT (hidden)"
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
try {
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}
if (-not $plain -or $plain.Length -lt 20) { throw "token looks empty or too short" }
if ($plain -notmatch '^(github_pat_|ghp_)') { Write-Host "[warn] not a known GitHub token prefix" -ForegroundColor Yellow }

[Environment]::SetEnvironmentVariable('WB_GH_SECRET_TOKEN', $plain, 'User')
$env:WB_GH_SECRET_TOKEN = $plain
Write-Host "[ok] stored WB_GH_SECRET_TOKEN for user $env:USERNAME (length $($plain.Length))" -ForegroundColor Green
Write-Host "Verify now: schtasks.exe /Run /TN WorkBuddyTokenSyncDaily" -ForegroundColor DarkGray
Write-Host "Then check: Get-Content `"$env:LOCALAPPDATA\wb-checkin\sync.log`" -Tail 3" -ForegroundColor DarkGray
