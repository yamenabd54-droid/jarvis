# set_api_keys.ps1 - paste API keys into C:\Users\yamen\Jarvis\.env safely.
#  * masked input, the key is never printed or logged
#  * Telegram bot keys are checked with Telegram (getMe) before saving
#  * .env is backed up to backup\env.<time>.bak before every save
#  * only the chosen KEY= line changes; BOM and line endings are kept
# Run: double-click set_api_keys.bat   (or update_telegram_token.bat = opens on TELEGRAM_TOKEN)

param([string]$Root = $PSScriptRoot, [string]$Key = '', [switch]$NoRestart)

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$envPath = Join-Path $Root '.env'
$logFile = Join-Path $Root 'logs\env_check.log'
$bakDir  = Join-Path $Root 'backup'
$tgKeys  = @('TELEGRAM_TOKEN', 'TELEGRAM_BOT_TOKEN_2', 'TRAP_BOT_TOKEN')
# which running bots must restart after a key changes
$restartFor = @{
    'TELEGRAM_TOKEN'    = @('Vega_Trade_Bot', 'Vega_Position_Guard', 'Jarvis_Healer', 'Jarvis_Security_Guard', 'Jarvis_Honey_Trap')
    'TELEGRAM_CHAT_ID'  = @('Vega_Trade_Bot', 'Vega_Position_Guard', 'Jarvis_Healer', 'Jarvis_Security_Guard', 'Jarvis_Honey_Trap')
    'TRADING212_KEY'    = @('Vega_Trade_Bot', 'Vega_Position_Guard')
    'TRADING212_SECRET' = @('Vega_Trade_Bot', 'Vega_Position_Guard')
    'TRADING212_MODE'   = @('Vega_Trade_Bot', 'Vega_Position_Guard')
    'TRAP_BOT_TOKEN'    = @('Jarvis_Honey_Trap')
    'OPENROUTER_API_KEY'= @('Vega_Position_Guard')
}

function Write-Step($text) {   # status only, never a key value
    try { Add-Content -LiteralPath $logFile -Value ("{0} [key window] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text) -Encoding UTF8 } catch {}
}
function Show-Msg($text, $icon = 'Information') {
    Write-Step ($text -replace "`r?`n", ' | ')
    [void][System.Windows.Forms.MessageBox]::Show($text, 'Jarvis API keys', 'OK', $icon)
}

function Read-EnvFile {
    $bytes = [IO.File]::ReadAllBytes($envPath)
    $bom = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
    $enc = New-Object System.Text.UTF8Encoding($bom)
    $off = if ($bom) { 3 } else { 0 }
    @{ Text = $enc.GetString($bytes, $off, $bytes.Length - $off); Enc = $enc }
}
function Get-KeyList {
    $t = (Read-EnvFile).Text
    $list = @()
    foreach ($m in [regex]::Matches($t, '(?m)^([A-Za-z_][A-Za-z0-9_]*)=([^\r\n]*)')) {
        $state = if ($m.Groups[2].Value.Trim()) { 'set' } else { 'EMPTY' }
        $list += [pscustomobject]@{ Name = $m.Groups[1].Value; State = $state }
    }
    $list
}

if (-not (Test-Path -LiteralPath $envPath)) { Show-Msg ".env not found in $Root" 'Error'; exit 1 }
Write-Step 'opened'

# ---- window ----
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Jarvis API keys'
$form.Size = New-Object System.Drawing.Size(500, 250)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.TopMost = $true

$l1 = New-Object System.Windows.Forms.Label
$l1.Text = 'Field in .env:'
$l1.Location = New-Object System.Drawing.Point(15, 18); $l1.AutoSize = $true
$form.Controls.Add($l1)

$combo = New-Object System.Windows.Forms.ComboBox
$combo.DropDownStyle = 'DropDownList'
$combo.Location = New-Object System.Drawing.Point(110, 15)
$combo.Size = New-Object System.Drawing.Size(360, 24)
$form.Controls.Add($combo)
function Fill-Combo($select) {
    $combo.Items.Clear()
    foreach ($k in Get-KeyList) { [void]$combo.Items.Add(('{0}   [{1}]' -f $k.Name, $k.State)) }
    $idx = 0
    for ($i = 0; $i -lt $combo.Items.Count; $i++) { if ($combo.Items[$i] -like "$select *") { $idx = $i } }
    if ($combo.Items.Count) { $combo.SelectedIndex = $idx }
}
Fill-Combo $Key

$l2 = New-Object System.Windows.Forms.Label
$l2.Text = 'New value (hidden):'
$l2.Location = New-Object System.Drawing.Point(15, 58); $l2.AutoSize = $true
$form.Controls.Add($l2)

$box = New-Object System.Windows.Forms.TextBox
$box.Location = New-Object System.Drawing.Point(15, 80)
$box.Size = New-Object System.Drawing.Size(455, 24)
$box.UseSystemPasswordChar = $true
$form.Controls.Add($box)

$show = New-Object System.Windows.Forms.CheckBox
$show.Text = 'Show'
$show.Location = New-Object System.Drawing.Point(15, 110)
$show.Add_CheckedChanged({ $box.UseSystemPasswordChar = -not $show.Checked })
$form.Controls.Add($show)

$status = New-Object System.Windows.Forms.Label
$status.Location = New-Object System.Drawing.Point(15, 145)
$status.Size = New-Object System.Drawing.Size(455, 20)
$form.Controls.Add($status)

$save = New-Object System.Windows.Forms.Button
$save.Text = 'Save'
$save.Location = New-Object System.Drawing.Point(300, 172)
$form.Controls.Add($save)
$form.AcceptButton = $save

$close = New-Object System.Windows.Forms.Button
$close.Text = 'Close'
$close.Location = New-Object System.Drawing.Point(395, 172)
$close.DialogResult = 'Cancel'
$form.Controls.Add($close)
$form.CancelButton = $close

$script:changed = @()

$save.Add_Click({
    $name = ($combo.SelectedItem -split '\s+')[0]
    $value = $box.Text.Trim()
    if (-not $name) { return }
    if (-not $value) { $status.Text = 'Paste a value first.'; return }
    if ($value -match '[\r\n]') { $status.Text = 'The value must be one line.'; return }

    # ---- validation ----
    if ($tgKeys -contains $name) {
        if ($value -notmatch '^\d{6,}:[A-Za-z0-9_-]{30,}$') { Show-Msg "$name does not look like a bot key (number:letters). Not saved." 'Warning'; return }
        try {
            $me = Invoke-RestMethod -Uri "https://api.telegram.org/bot$value/getMe" -TimeoutSec 20
            if (-not $me.ok) { throw 'not ok' }
            $status.Text = "Telegram accepted the key: @$($me.result.username)"
        } catch { Show-Msg "Telegram rejected this $name. Copy it again from @BotFather. Not saved." 'Error'; return }
    } elseif ($name -like '*CHAT_ID*') {
        if ($value -notmatch '^-?\d{5,}$') { Show-Msg "$name must be a number. Not saved." 'Warning'; return }
    } elseif ($name -eq 'TRADING212_MODE') {
        if ($value -notin @('live', 'demo')) { Show-Msg 'TRADING212_MODE must be live or demo. Not saved.' 'Warning'; return }
    } elseif ($value -match '\s' -and $name -notlike '*PASSWORD*' -and $name -notlike '*NAME*') {
        Show-Msg "$name contains spaces; keys normally do not. Not saved." 'Warning'; return
    }

    # ---- backup + save (only this one line changes) ----
    try {
        New-Item -ItemType Directory -Force $bakDir | Out-Null
        $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
        Copy-Item -LiteralPath $envPath (Join-Path $bakDir "env.$stamp.bak")
        $f = Read-EnvFile
        $text = $f.Text
        $nl = if ($text -match "`r`n") { "`r`n" } else { "`n" }
        $pat = '(?m)^(' + [regex]::Escape($name) + '=)[^\r\n]*'
        if ([regex]::IsMatch($text, $pat)) {
            $text = [regex]::Replace($text, $pat, { param($m) $m.Groups[1].Value + $value }, 1)
        } else {
            if (-not $text.EndsWith($nl)) { $text += $nl }
            $text += "$name=$value$nl"
        }
        [IO.File]::WriteAllText($envPath, $text, $f.Enc)
        # read back to confirm
        $check = [regex]::Match((Read-EnvFile).Text, '(?m)^' + [regex]::Escape($name) + '=([^\r\n]*)').Groups[1].Value
        if ($check -ne $value) { throw 'read-back did not match' }
    } catch {
        Show-Msg "Could not save $name ($($_.Exception.Message)). The backup is in backup\env.$stamp.bak." 'Error'; return
    }
    Write-Step "saved $name (backup env.$stamp.bak)"
    $script:changed += $name
    $box.Text = ''
    $status.Text = "Saved $name. Backup: backup\env.$stamp.bak"
    Fill-Combo $name
})

[void]$form.ShowDialog()

# ---- restart the bots that use the changed keys ----
if ($script:changed -and -not $NoRestart) {
    $need = $script:changed | ForEach-Object { $restartFor[$_] } | Where-Object { $_ } | Select-Object -Unique
    $running = $need | Where-Object { (Get-ScheduledTask -TaskName $_ -ErrorAction SilentlyContinue).State -eq 'Running' }
    if ($running) {
        $ans = [System.Windows.Forms.MessageBox]::Show(
            "Saved: $($script:changed -join ', ')`n`nThese running bots must restart to use it:`n  $($running -join "`n  ")`n`nVega_Trade_Bot is LIVE trading. Restart them now?",
            'Jarvis API keys', 'YesNo', 'Question')
        if ($ans -eq 'Yes') {
            $done = @()
            foreach ($t in $running) {
                try { Stop-ScheduledTask -TaskName $t -ErrorAction Stop; Start-Sleep -Seconds 2; Start-ScheduledTask -TaskName $t -ErrorAction Stop; $done += $t }
                catch { Show-Msg "Could not restart $t. Restart it from Task Scheduler (End, then Run)." 'Warning' }
            }
            Show-Msg "Restarted: $($done -join ', ')"
        } else { Write-Step 'restart declined' }
    }
}
