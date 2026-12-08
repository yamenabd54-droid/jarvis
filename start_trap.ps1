# start_trap.ps1 - arm the honey trap (honeyport + canary file). Run as Administrator.
# Registers the elevated logon task Jarvis_Honey_Trap, opens the honeyport in the firewall,
# turns on file auditing for the canary file, starts the trap, refreshes security_guard's baseline.
param([int]$Port = 8080)

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'Run this as Administrator (right click PowerShell > Run as administrator).'; exit 1 }

$Here = 'C:\Users\yamen\Jarvis'
$PyW = 'C:\Users\yamen\AppData\Local\Programs\Python\Python313\pythonw.exe'
$Py = 'C:\Users\yamen\AppData\Local\Programs\Python\Python313\python.exe'
$Canary = Join-Path ([Environment]::GetFolderPath('Desktop')) 'passwords.txt'
if ($Port -eq 8770) { Write-Host 'Port 8770 belongs to Jarvis. Pick another honeyport.'; exit 1 }

# 1. elevated task at logon (restarts if it crashes)
$act = New-ScheduledTaskAction -Execute $PyW -Argument "`"$Here\honey_trap.py`" --port $Port" -WorkingDirectory $Here
$trg = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$prn = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName 'Jarvis_Honey_Trap' -Action $act -Trigger $trg -Principal $prn -Settings $set -Description 'Jarvis honey trap: honeyport + canary file, auto-block, Telegram alert' -Force | Out-Null
Write-Host 'task Jarvis_Honey_Trap registered'

# 2. let LAN scans reach the honeyport (only the trap program, only this port)
$rule = "HoneyTrap Port $Port"
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule -Direction Inbound -Protocol TCP -LocalPort $Port -Program $PyW -Action Allow | Out-Null
}
Write-Host "firewall: $rule open"

# 3. start the trap (it creates the canary file)
Start-ScheduledTask -TaskName 'Jarvis_Honey_Trap'
Start-Sleep -Seconds 4

# 4. audit any open/change/delete of the canary file (Security event 4663)
& auditpol /set /subcategory:"{0CCE921D-69AE-11D9-BED3-505054503030}" /success:enable | Out-Null
if (Test-Path $Canary) {
  $acl = Get-Acl $Canary -Audit
  $everyone = New-Object System.Security.Principal.SecurityIdentifier('S-1-1-0')
  $ar = New-Object System.Security.AccessControl.FileSystemAuditRule($everyone, 'ReadData, WriteData, Delete', 'Success')
  $acl.AddAuditRule($ar); Set-Acl -Path $Canary -AclObject $acl
  Write-Host "auditing on: $Canary"
} else { Write-Host "canary not found yet: $Canary (check logs\honey_trap.log)" }

# 5. the new task is ours: tell security_guard so it does not alert on it
& $Py "$Here\security_guard.py" --init | Out-Null

$run = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'honey_trap\.py' }).Count
Write-Host "trap running: $run process(es). Log: $Here\logs\honey_trap.log"
