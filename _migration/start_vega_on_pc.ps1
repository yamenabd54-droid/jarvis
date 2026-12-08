# Start Vega (trading + Telegram) on the PC. Run by Yamen himself. Needs admin for 2 tasks.
$ErrorActionPreference = "Continue"
$d = "C:\Users\yamen\Jarvis\_migration\tasks"

# Safety: Vega must NOT be running on the laptop at the same time (duplicate orders / Telegram conflict)
Write-Host "Vega on the laptop was stopped and its tasks disabled during the move." -ForegroundColor Yellow

# Tasks that needed admin rights
foreach ($n in "Jarvis_Honey_Trap", "Vega_AI_Monitor") {
    schtasks /create /tn $n /xml "$d\fixed_$n.xml" /f
}
# Same state as on the laptop: these were enabled there; Gold_Monitor and Stock_Signals stay disabled
foreach ($n in "Vega_Trade_Bot", "Vega_Position_Guard", "Vega_AI_Monitor", "Jarvis_Honey_Trap") {
    Enable-ScheduledTask -TaskName $n | Out-Null
}
foreach ($n in "Vega_Trade_Bot", "Vega_Position_Guard", "Jarvis_Honey_Trap") { Start-ScheduledTask -TaskName $n; "started $n" }
Start-Sleep 8
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'vega_|honey_trap' } | ForEach-Object { "running: $(($_.CommandLine -split '\\')[-1])" }
Write-Host "`nVega is running on the PC. Telegram answers from here now." -ForegroundColor Green
Read-Host "Enter to close"
