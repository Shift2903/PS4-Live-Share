<#
  PS4 Live Share — source de référence (ffmpeg) avec reconnexion automatique.

  Diffuse une mire H.264 1280x720 à 60 i/s, sans audio, en MPEG-TS sur SRT chiffré,
  exactement comme décrit dans docs/SPEC-SOURCE.md. Si la connexion tombe ou est
  refusée, elle réessaie après 1, 2, 4, 8 puis 10 s, sans fin (Ctrl+C pour arrêter).

  Les secrets sont lus dans un fichier (secrets.txt de la VM, ou commands.txt du banc
  local) et ne sont jamais affichés.

  Exemples :
    .\simuler-source.ps1 -SecretsFile C:\chemin\secrets.txt
    .\simuler-source.ps1 -SecretsFile .\out\commands.txt -SrtHost 127.0.0.1   (banc local)
    .\simuler-source.ps1 -SecretsFile ... -DebitKbps 8000 -Essais 3
#>
param(
  [Parameter(Mandatory = $true)][string]$SecretsFile,
  [string]$SrtHost = 'stream.ondewave.fr',
  [int]$DebitKbps = 4500,
  [int]$Essais = 0          # 0 = sans fin
)
$ErrorActionPreference = 'Stop'

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw 'ffmpeg introuvable dans le PATH.' }
if ($DebitKbps -lt 1000 -or $DebitKbps -gt 10000) { throw 'Débit hors plage : 1000 à 10000 kb/s.' }

$sec = @{}
foreach ($line in Get-Content -LiteralPath $SecretsFile -Encoding UTF8) {
  if ($line -match '^(PUBLISH_PASS|SRT_PASSPHRASE)=(\S+)') { $sec[$matches[1]] = $matches[2] }
}
foreach ($k in 'PUBLISH_PASS', 'SRT_PASSPHRASE') { if (-not $sec[$k]) { throw "$k introuvable dans $SecretsFile" } }
function Hide-Secrets([string]$s) { foreach ($v in $sec.Values) { $s = $s.Replace($v, '<secret>') }; $s }

$srt = "srt://${SrtHost}:8890?streamid=publish:live:ps4:$($sec.PUBLISH_PASS)&passphrase=$($sec.SRT_PASSPHRASE)&pkt_size=1316&latency=200000"
$buf = [int]($DebitKbps / 2)
$ffArgs = @('-hide_banner', '-loglevel', 'error', '-re',
  '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=60',
  '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'zerolatency', '-profile:v', 'high',
  '-bf', '0', '-g', '60', '-keyint_min', '60', '-sc_threshold', '0', '-x264-params', 'repeat-headers=1',
  '-b:v', "${DebitKbps}k", '-maxrate', "${DebitKbps}k", '-bufsize', "${buf}k", '-pix_fmt', 'yuv420p',
  '-an', '-f', 'mpegts', "`"$srt`"")

$delais = 1, 2, 4, 8, 10
$n = 0
Write-Host "Source de référence -> ${SrtHost}:8890 (720p60, $DebitKbps kb/s, sans audio). Ctrl+C pour arrêter."
while ($true) {
  $n++
  $log = Join-Path $env:TEMP ("pls-source-" + [guid]::NewGuid().ToString('N') + '.log')
  $debut = Get-Date
  $ff = Start-Process ffmpeg -ArgumentList $ffArgs -NoNewWindow -PassThru -RedirectStandardError $log
  $null = $ff.Handle   # garde le handle : sinon ExitCode reste vide avec -NoNewWindow
  $ff.WaitForExit()
  $duree = [int]((Get-Date) - $debut).TotalSeconds
  $err = Hide-Secrets ((Get-Content $log -ErrorAction SilentlyContinue | Select-Object -Last 2) -join ' / ')
  Remove-Item $log -ErrorAction SilentlyContinue
  # Une session qui a tenu plus de 30 s remet le compteur de délais à zéro.
  if ($duree -ge 30) { $n = 1 }
  $attente = $delais[[math]::Min($n - 1, $delais.Count - 1)]
  Write-Host ("[{0:HH:mm:ss}] connexion terminée après {1} s (code {2}) {3}" -f (Get-Date), $duree, $ff.ExitCode, $err) -ForegroundColor Yellow
  if ($Essais -gt 0 -and $n -ge $Essais) { Write-Host "Arrêt après $Essais essai(s)."; exit 1 }
  Write-Host "  nouvel essai dans $attente s…"
  Start-Sleep -Seconds $attente
}
