# Copy an Ollama model from the laptop to this PC over SSH (Tailscale/LAN), no internet needed.
#   powershell -ExecutionPolicy Bypass -File copy_ollama_model_from_laptop.ps1 -Model qwen2.5-coder:14b
param([string]$Model = "qwen2.5-coder:14b", [string]$Laptop = "yamen@100.78.65.98")
$ErrorActionPreference = "Stop"
$key = "$env:USERPROFILE\.ssh\jarvis_laptop"
$ssh = @('-i', $key, '-o', 'BatchMode=yes')
$name, $tag = $Model -split ':', 2; if (-not $tag) { $tag = 'latest' }
if ($name -notmatch '/') { $name = "library/$name" }

# Model folders (respect OLLAMA_MODELS if set)
$remoteRoot = (ssh @ssh $Laptop "powershell -NoProfile -Command `"if (`$env:OLLAMA_MODELS) { `$env:OLLAMA_MODELS } else { `$env:USERPROFILE + '\.ollama\models' }`"").Trim()
$localRoot = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { "$env:USERPROFILE\.ollama\models" }
$rel = "manifests\registry.ollama.ai\$($name -replace '/', '\')\$tag"
"laptop: $remoteRoot\$rel"; "pc:     $localRoot\$rel"

# 1) Manifest -> list of blobs
$tmpMan = Join-Path $env:TEMP "ollama_manifest_$tag.json"
scp @ssh "${Laptop}:$($remoteRoot -replace '\\','/')/$($rel -replace '\\','/')" $tmpMan
if ($LASTEXITCODE -ne 0) { throw "Manifest not found on laptop - is '$Model' in 'ollama list' there?" }
$man = Get-Content $tmpMan -Raw | ConvertFrom-Json
$digests = @($man.config.digest) + @($man.layers | ForEach-Object digest)
$total = ($man.layers | Measure-Object size -Sum).Sum + $man.config.size
"{0} blobs, {1:N1} GB" -f $digests.Count, ($total / 1GB)

# 2) Blobs (skip ones already on the PC with the right size)
New-Item -ItemType Directory -Force "$localRoot\blobs" | Out-Null
$sizes = @{}; $sizes[$man.config.digest] = $man.config.size; foreach ($l in $man.layers) { $sizes[$l.digest] = $l.size }
foreach ($d in $digests) {
    $file = $d -replace ':', '-'
    $dst = "$localRoot\blobs\$file"
    if ((Test-Path $dst) -and (Get-Item $dst).Length -eq $sizes[$d]) { "skip  $file (already here)"; continue }
    "copy  $file ({0:N2} GB)..." -f ($sizes[$d] / 1GB)
    $t0 = Get-Date
    scp @ssh "${Laptop}:$($remoteRoot -replace '\\','/')/blobs/$file" "$dst.part"
    if ($LASTEXITCODE -ne 0) { throw "scp failed for $file" }
    # verify sha256 before accepting
    $hash = (Get-FileHash "$dst.part" -Algorithm SHA256).Hash.ToLower()
    if ("sha256:$hash" -ne $d) { Remove-Item "$dst.part"; throw "checksum mismatch for $file" }
    Move-Item "$dst.part" $dst -Force
    "      ok in {0:N0}s" -f ((Get-Date) - $t0).TotalSeconds
}

# 3) Manifest last, so Ollama only sees the model once all blobs are complete
New-Item -ItemType Directory -Force (Split-Path "$localRoot\$rel") | Out-Null
Copy-Item $tmpMan "$localRoot\$rel" -Force
Remove-Item $tmpMan
"`ndone:"; ollama list
