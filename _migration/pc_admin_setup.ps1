# One-time admin setup for Jarvis on the PC (miinm). Run elevated.
$ErrorActionPreference = "Continue"
$log = "C:\Users\yamen\Jarvis\_migration\pc_admin_setup.log"
Start-Transcript -Path $log -Force | Out-Null

# 1) server.ps1 listens on http://+:8770/ (phone/laptop via Tailscale) -> needs a URL ACL
netsh http delete urlacl url=http://+:8770/ 2>$null | Out-Null
netsh http add urlacl url=http://+:8770/ user="$env:COMPUTERNAME\yamen"

# 2) Firewall: Jarvis ports only from Tailscale (100.64.0.0/10); localhost is never blocked
foreach ($p in 8770, 8780) {
    $n = "Jarvis $p (Tailscale only)"
    Get-NetFirewallRule -DisplayName $n -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $n -Direction Inbound -Protocol TCP -LocalPort $p -RemoteAddress 100.64.0.0/10 -Action Allow -Profile Any | Out-Null
    "firewall: $n"
}
# Block anything else that python.exe might have been auto-allowed for on public/private nets
Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue | Where-Object { $_.Program -match 'python(w)?\.exe$' } | ForEach-Object {
    $r = $_ | Get-NetFirewallRule
    if ($r.Direction -eq 'Inbound' -and $r.Action -eq 'Allow') { $r | Disable-NetFirewallRule; "disabled broad rule: $($r.DisplayName)" }
}
"firewall rules for 8095 (render node):"
Get-NetFirewallRule -DisplayName "Jarvis Render Node" -ErrorAction SilentlyContinue | Select-Object DisplayName, Enabled | Format-Table | Out-String

Stop-Transcript | Out-Null
