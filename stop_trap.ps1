# stop_trap.ps1 - disarm the honey trap for maintenance. Run as Administrator.
#   -Remove   also delete the task, the honeyport firewall rule and the canary file audit rule
#   -Unblock  also delete every "HoneyTrap Block <ip>" firewall rule
param([switch]$Remove, [switch]$Unblock, [int]$Port = 8080)

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'Run this as Administrator.'; exit 1 }

$Canary = Join-Path ([Environment]::GetFolderPath('Desktop')) 'passwords.txt'
Stop-ScheduledTask -TaskName 'Jarvis_Honey_Trap' -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'honey_trap\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "stopped $($_.ProcessId)" }

if ($Remove) {
  Unregister-ScheduledTask -TaskName 'Jarvis_Honey_Trap' -Confirm:$false -ErrorAction SilentlyContinue
  Get-NetFirewallRule -DisplayName "HoneyTrap Port $Port" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  if (Test-Path $Canary) {
    $acl = Get-Acl $Canary -Audit
    $acl.GetAuditRules($true, $false, [System.Security.Principal.SecurityIdentifier]) | ForEach-Object { [void]$acl.RemoveAuditRule($_) }
    Set-Acl -Path $Canary -AclObject $acl
  }
  & 'C:\Users\yamen\AppData\Local\Programs\Python\Python313\python.exe' 'C:\Users\yamen\Jarvis\security_guard.py' --init | Out-Null
  Write-Host 'removed: task, honeyport rule, canary audit rule'
}

$blocks = @(Get-NetFirewallRule -DisplayName 'HoneyTrap Block *' -ErrorAction SilentlyContinue)
if ($Unblock) { $blocks | Remove-NetFirewallRule; Write-Host "removed $($blocks.Count) block rules" }
else { Write-Host "block rules kept: $($blocks.Count) (use -Unblock to remove)" }
Write-Host 'trap disarmed'
