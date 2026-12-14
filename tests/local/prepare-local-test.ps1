<#
  PS4 Live Share — banc de test local (Windows), sans VM ni Docker.

  Ce script :
    1. génère des secrets de TEST aléatoires (jamais ceux de la VM) ;
    2. produit out\mediamtx.local.yml à partir de cloud\mediamtx.template.yml
       (même configuration que le serveur, mais écoute seulement sur 127.0.0.1) ;
    3. copie website\ dans out\www en pointant le lecteur sur http://127.0.0.1:8889 ;
    4. écrit out\commands.txt avec les commandes exactes à lancer.

  Usage :
    powershell -ExecutionPolicy Bypass -File tests\local\prepare-local-test.ps1

  Le dossier out\ est ignoré par Git.
#>
$ErrorActionPreference = 'Stop'

$here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$root    = Resolve-Path (Join-Path $here '..\..')
$out     = Join-Path $here 'out'
$www     = Join-Path $out 'www'
$webPort = 8080
$origin  = "http://localhost:$webPort"

function New-Secret([int]$len) {
  $chars = [char[]]'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
  $bytes = New-Object byte[] ($len)
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force $www | Out-Null

$publishPass   = New-Secret 24
$viewerToken   = New-Secret 20
$srtPassphrase = New-Secret 32

# --- Configuration MediaMTX : le modèle du serveur, adapté au poste local ---------------
$cfg = Get-Content (Join-Path $root 'cloud\mediamtx.template.yml') -Raw -Encoding UTF8
$cfg = $cfg.Replace('__PUBLISH_PASS__', $publishPass).
            Replace('__VIEWER_TOKEN__', $viewerToken).
            Replace('__SRT_PASSPHRASE__', $srtPassphrase).
            Replace('__SRT_READ_PASSPHRASE__', (New-Secret 32)).
            Replace('__PUBLIC_IP__', '127.0.0.1')
$cfg = $cfg -replace "webrtcAllowOrigin: '[^']*'", "webrtcAllowOrigin: '$origin'"
# Écoute uniquement en local (pas d'alerte du pare-feu Windows, rien d'exposé au réseau).
$cfg = $cfg -replace '(?m)^srtAddress: :8890', 'srtAddress: 127.0.0.1:8890'
$cfg = $cfg -replace '(?m)^webrtcAddress: :8889', 'webrtcAddress: 127.0.0.1:8889'
$cfg = $cfg -replace '(?m)^webrtcLocalUDPAddress: :8189', 'webrtcLocalUDPAddress: 127.0.0.1:8189'
$cfg = $cfg -replace '(?m)^webrtcLocalTCPAddress: :8189', 'webrtcLocalTCPAddress: 127.0.0.1:8189'
if ($cfg -match '__[A-Z_]+__') { throw 'Un marqueur du modèle n''a pas été remplacé.' }
[System.IO.File]::WriteAllText((Join-Path $out 'mediamtx.local.yml'), $cfg, (New-Object System.Text.UTF8Encoding $false))

# --- Site : copie avec l'adresse WHEP locale ---------------------------------------------
Copy-Item (Join-Path $root 'website\*') $www -Recurse -Force
$player = Join-Path $www 'player.js'
$js = Get-Content $player -Raw -Encoding UTF8
$js = $js.Replace("'https://stream.ondewave.fr/live/whep'", "'http://127.0.0.1:8889/live/whep'")
if ($js -notmatch '127\.0\.0\.1:8889') { throw 'whepUrl introuvable dans player.js.' }
[System.IO.File]::WriteAllText($player, $js, (New-Object System.Text.UTF8Encoding $false))

# --- Commandes ---------------------------------------------------------------------------
$srtUrl  = "srt://127.0.0.1:8890?streamid=publish:live:ps4:$publishPass&passphrase=$srtPassphrase&pkt_size=1316&latency=200000"
$viewUrl = "$origin/#token=$viewerToken"

$cmds = @"
# PS4 Live Share — test local (secrets de TEST, régénérés à chaque préparation)

PUBLISH_PASS=$publishPass
SRT_PASSPHRASE=$srtPassphrase
VIEWER_TOKEN=$viewerToken

## Terminal 1 : MediaMTX
<chemin>\mediamtx.exe "$out\mediamtx.local.yml"

## Terminal 2 : site web local
python -m http.server $webPort --bind 127.0.0.1 --directory "$www"

## Terminal 3 : mire 720p60 envoyée en SRT chiffré (simule la source)
ffmpeg -hide_banner -re -f lavfi -i "testsrc2=size=1280x720:rate=60" -c:v libx264 -preset veryfast -tune zerolatency -profile:v high -bf 0 -g 60 -keyint_min 60 -sc_threshold 0 -b:v 4500k -maxrate 4500k -bufsize 2250k -pix_fmt yuv420p -an -f mpegts "$srtUrl"

## Navigateur
$viewUrl
"@
[System.IO.File]::WriteAllText((Join-Path $out 'commands.txt'), $cmds, (New-Object System.Text.UTF8Encoding $false))

Write-Host "Prêt. Commandes et secrets de test : $out\commands.txt"
