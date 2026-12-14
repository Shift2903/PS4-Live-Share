<#
  PS4 Live Share — vérification du déploiement, depuis ton PC Windows.

  Contrôle, sans rien modifier :
    1. le DNS (stream -> la VM, sans proxy Cloudflare ; live -> Cloudflare Pages) ;
    2. le serveur stream.ondewave.fr (certificat, redirection, 404, CORS, refus d'un faux code) ;
    3. le site live.ondewave.fr sur Cloudflare Pages (HTTPS, redirection, en-têtes de _headers,
       pas de CORS ouvert, lecteur à jour) ;
    4. avec -SecretsFile : le code spectateur, puis une vraie publication SRT de test (ffmpeg)
       et une négociation WHEP qui doit renvoyer les adresses WebRTC de la VM.

  Les secrets ne sont jamais affichés.

  Exemples :
    .\verifier-deploiement.ps1 -VmIp 203.0.113.10
    .\verifier-deploiement.ps1 -VmIp 203.0.113.10 -SecretsFile C:\chemin\secrets.txt
    .\verifier-deploiement.ps1 -Local -SecretsFile ..\local\out\commands.txt   (banc local)
#>
param(
  [string]$StreamHost = 'stream.ondewave.fr',
  [string]$SiteHost = 'live.ondewave.fr',
  [string]$VmIp = '',
  [string]$SecretsFile = '',
  [int]$DureeSecondes = 30,
  [switch]$Local
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if ($Local) {
  $streamBase = 'http://127.0.0.1:8889'
  $siteBase = 'http://localhost:8080'
  $origin = 'http://localhost:8080'
  $srtHost = '127.0.0.1'
  if (-not $VmIp) { $VmIp = '127.0.0.1' }
} else {
  $streamBase = "https://$StreamHost"
  $siteBase = "https://$SiteHost"
  $origin = "https://$SiteHost"
  $srtHost = $StreamHost
}

$script:fails = 0
$script:warns = 0
function Write-Result([string]$etat, [string]$texte) {
  switch ($etat) {
    'OK'    { Write-Host ("  [OK]     " + $texte) -ForegroundColor Green }
    'ECHEC' { Write-Host ("  [ECHEC]  " + $texte) -ForegroundColor Red; $script:fails++ }
    'ATTN'  { Write-Host ("  [ATTN]   " + $texte) -ForegroundColor Yellow; $script:warns++ }
    default { Write-Host ("  [--]     " + $texte) -ForegroundColor DarkGray }
  }
}
function Write-Section([string]$t) { Write-Host ""; Write-Host $t -ForegroundColor Cyan }

# Requête HTTP brute : pas de redirection automatique, pas d'exception sur 4xx/5xx.
function Invoke-Http {
  param([string]$Method, [string]$Url, [hashtable]$Headers = @{}, [string]$Body = $null,
        [string]$User = $null, [string]$Pass = $null)
  $req = [Net.HttpWebRequest]::Create($Url)
  $req.Method = $Method
  $req.AllowAutoRedirect = $false
  $req.Timeout = 15000
  $req.UserAgent = 'ps4-live-share-check'
  foreach ($k in $Headers.Keys) {
    if ($k -eq 'Content-Type') { $req.ContentType = $Headers[$k] } else { $req.Headers[$k] = $Headers[$k] }
  }
  if ($User) {
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("${User}:${Pass}"))
    $req.Headers['Authorization'] = "Basic $b64"
  }
  if ($PSBoundParameters.ContainsKey('Body')) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($Body)
    $req.ContentLength = $bytes.Length
    $s = $req.GetRequestStream(); $s.Write($bytes, 0, $bytes.Length); $s.Close()
  }
  $resp = $null
  try { $resp = $req.GetResponse() }
  catch [Net.WebException] {
    if ($_.Exception.Response) { $resp = $_.Exception.Response } else { return @{ Error = $_.Exception.Message } }
  }
  $reader = New-Object IO.StreamReader($resp.GetResponseStream())
  $text = $reader.ReadToEnd(); $reader.Close()
  $cert = $null
  if ($req.ServicePoint.Certificate) { $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($req.ServicePoint.Certificate) }
  $r = @{ Status = [int]$resp.StatusCode; Headers = $resp.Headers; Body = $text; Cert = $cert }
  $resp.Close()
  return $r
}

# Plages IPv4 publiées par Cloudflare (https://www.cloudflare.com/ips-v4/)
$cfRanges = '173.245.48.0/20','103.21.244.0/22','103.22.200.0/22','103.31.4.0/22','141.101.64.0/18',
            '108.162.192.0/18','190.93.240.0/20','188.114.96.0/20','197.234.240.0/22','198.41.128.0/17',
            '162.158.0.0/15','104.16.0.0/13','104.24.0.0/14','172.64.0.0/13','131.0.72.0/22'
function Test-Cloudflare([string]$ip) {
  $a = [BitConverter]::ToUInt32(([Net.IPAddress]::Parse($ip).GetAddressBytes()[3..0]), 0)
  foreach ($r in $cfRanges) {
    $p = $r.Split('/'); $n = [BitConverter]::ToUInt32(([Net.IPAddress]::Parse($p[0]).GetAddressBytes()[3..0]), 0)
    $mask = [uint32]([math]::Pow(2, 32) - [math]::Pow(2, 32 - [int]$p[1]))
    if (($a -band $mask) -eq ($n -band $mask)) { return $true }
  }
  return $false
}

# --- Secrets (facultatif) ------------------------------------------------------
$sec = @{}
if ($SecretsFile) {
  foreach ($line in Get-Content -LiteralPath $SecretsFile -Encoding UTF8) {
    if ($line -match '^(PUBLISH_PASS|SRT_PASSPHRASE|VIEWER_TOKEN)=(\S+)') { $sec[$matches[1]] = $matches[2] }
  }
  foreach ($k in 'PUBLISH_PASS', 'SRT_PASSPHRASE', 'VIEWER_TOKEN') {
    if (-not $sec[$k]) { throw "$k introuvable dans $SecretsFile" }
  }
}
function Hide-Secrets([string]$s) {
  foreach ($v in $sec.Values) { $s = $s.Replace($v, '<secret>') }
  return $s
}

Write-Host "PS4 Live Share — vérification du déploiement" -ForegroundColor White
if ($Local) { Write-Host "Mode banc local : $streamBase / $siteBase" }

# --- 1. DNS --------------------------------------------------------------------
Write-Section "1. DNS"
if ($Local) { Write-Result 'SKIP' 'DNS non vérifié en mode local' }
else {
  try {
    $a = @(Resolve-DnsName $StreamHost -Type A -Server 1.1.1.1 -ErrorAction Stop | Where-Object Type -eq 'A' | ForEach-Object IPAddress)
    if ($a.Count -eq 0) { Write-Result 'ECHEC' "$StreamHost n'a pas d'enregistrement A" }
    elseif (Test-Cloudflare $a[0]) { Write-Result 'ECHEC' "$StreamHost pointe sur Cloudflare ($($a[0])) : mets l'enregistrement en « DNS only » (nuage gris). SRT et WebRTC ne passent pas par le proxy." }
    elseif ($VmIp -and ($a -notcontains $VmIp)) { Write-Result 'ECHEC' "$StreamHost -> $($a -join ', '), attendu $VmIp" }
    else { Write-Result 'OK' "$StreamHost -> $($a -join ', ')" }
    if (-not $VmIp -and $a.Count -gt 0) { $VmIp = $a[0] }
    $aaaa = @(Resolve-DnsName $StreamHost -Type AAAA -Server 1.1.1.1 -ErrorAction SilentlyContinue | Where-Object Type -eq 'AAAA')
    if ($aaaa.Count -gt 0) { Write-Result 'ATTN' "$StreamHost a un enregistrement AAAA : à supprimer, sauf si l'IPv6 est configurée sur la VM" }
  } catch { Write-Result 'ECHEC' "$StreamHost ne se résout pas (enregistrement absent ou pas encore propagé)" }
  try {
    $l = @(Resolve-DnsName $SiteHost -Server 1.1.1.1 -ErrorAction Stop | Where-Object { $_.Type -eq 'A' } | ForEach-Object IPAddress)
    if ($l.Count -eq 0) { Write-Result 'ECHEC' "$SiteHost n'a pas d'adresse IPv4" }
    elseif (Test-Cloudflare $l[0]) { Write-Result 'OK' "$SiteHost -> Cloudflare ($($l -join ', ')) : servi par Cloudflare Pages" }
    else { Write-Result 'ATTN' "$SiteHost -> $($l -join ', ') : pas une IP Cloudflare. Le CNAME live doit pointer sur ps4-live-share.pages.dev, nuage orange" }
  } catch { Write-Result 'ECHEC' "$SiteHost ne se résout pas" }
}

# --- 2. Serveur stream -----------------------------------------------------------
Write-Section "2. Serveur $streamBase"
$whep = "$streamBase/live/whep"
$r = Invoke-Http -Method GET -Url "$streamBase/"
if ($r.Error) { Write-Result 'ECHEC' "Injoignable : $($r.Error)  (Security List, iptables, docker compose ps, certificat ?)" }
else {
  if ($r.Status -eq 404) { Write-Result 'OK' "Page d'accueil masquée (404)" } else { Write-Result 'ECHEC' "GET / -> $($r.Status), attendu 404" }
  if ($r.Cert) {
    $jours = [int]($r.Cert.NotAfter - (Get-Date)).TotalDays
    Write-Result 'OK' ("Certificat valide, émis par " + ($r.Cert.Issuer -replace '^.*?O=([^,]+).*$', '$1') + ", expire dans $jours jours")
  }
  if (-not $Local) {
    $h = Invoke-Http -Method GET -Url "http://$StreamHost/live/whep"
    if ($h.Error) { Write-Result 'ATTN' "Port 80 fermé : pas de redirection HTTP -> HTTPS (non bloquant si le certificat est obtenu)" }
    elseif ($h.Status -in 301, 302, 307, 308 -and $h.Headers['Location'] -like 'https://*') { Write-Result 'OK' "http:// redirige vers https:// ($($h.Status))" }
    else { Write-Result 'ATTN' "http:// -> $($h.Status), redirection attendue" }
  }
  $p = Invoke-Http -Method OPTIONS -Url $whep -Headers @{ 'Origin' = $origin; 'Access-Control-Request-Method' = 'POST'; 'Access-Control-Request-Headers' = 'authorization,content-type' }
  if ($p.Status -eq 204 -and $p.Headers['Access-Control-Allow-Origin'] -eq $origin) { Write-Result 'OK' "CORS : pré-vol 204, origine autorisée $origin" }
  else { Write-Result 'ECHEC' "CORS : pré-vol $($p.Status), Allow-Origin='$($p.Headers['Access-Control-Allow-Origin'])' (attendu $origin : vérifie webrtcAllowOrigin)" }
  $e = Invoke-Http -Method OPTIONS -Url $whep -Headers @{ 'Origin' = 'https://example.com'; 'Access-Control-Request-Method' = 'POST' }
  if ($e.Headers -and $e.Headers['Access-Control-Allow-Origin'] -in 'https://example.com', '*') { Write-Result 'ECHEC' "CORS : une origine étrangère est acceptée" }
  else { Write-Result 'OK' "CORS : une origine étrangère n'est pas autorisée" }
  $b = Invoke-Http -Method POST -Url $whep -User 'viewer' -Pass 'code-faux-de-test' -Headers @{ 'Origin' = $origin; 'Content-Type' = 'application/sdp' } -Body 'v=0'
  if ($b.Status -in 400, 401 -and $b.Body -match 'authentication failed') { Write-Result 'OK' "Faux code spectateur refusé ($($b.Status))" }
  else { Write-Result 'ECHEC' "Faux code -> $($b.Status) $($b.Body)" }
}

# --- 3. Site -------------------------------------------------------------------
Write-Section "3. Site $siteBase"
$s = Invoke-Http -Method GET -Url "$siteBase/"
if ($s.Error) { Write-Result 'ECHEC' "Injoignable : $($s.Error)" }
else {
  if ($s.Status -eq 200 -and $s.Body -match 'player\.js') { Write-Result 'OK' "Page du lecteur servie (200)" }
  else { Write-Result 'ECHEC' "GET / -> $($s.Status) : la page du lecteur n'est pas servie (domaine personnalisé du projet Pages actif ?)" }
  if ($s.Cert) { Write-Result 'OK' ("Certificat valide, expire dans " + [int]($s.Cert.NotAfter - (Get-Date)).TotalDays + " jours") }
  $js = Invoke-Http -Method GET -Url "$siteBase/player.js"
  if ($js.Status -eq 200 -and $js.Body.Contains("'$whep'")) { Write-Result 'OK' "player.js pointe sur $whep" }
  else { Write-Result 'ECHEC' "player.js absent ou whepUrl différent de $whep" }
  if ($Local) { Write-Result 'SKIP' "En-têtes _headers et redirection non vérifiés en mode local" }
  else {
    $csp = $s.Headers['Content-Security-Policy']
    if ($csp -and $csp.Contains("connect-src $streamBase")) { Write-Result 'OK' "CSP présente, connect-src $streamBase" }
    else { Write-Result 'ECHEC' "CSP absente ou sans connect-src $streamBase : _headers absent de l'archive déployée sur Pages ?" }
    if ($csp -and $csp.Contains("frame-ancestors 'none'") -and $s.Headers['X-Frame-Options'] -eq 'DENY') { Write-Result 'OK' "Intégration dans un autre site interdite (frame-ancestors, X-Frame-Options)" }
    else { Write-Result 'ECHEC' "frame-ancestors 'none' ou X-Frame-Options: DENY absent" }
    if ($s.Headers['X-Robots-Tag'] -match 'noindex') { Write-Result 'OK' "noindex actif" } else { Write-Result 'ATTN' "X-Robots-Tag noindex absent" }
    $manquants = @('X-Content-Type-Options', 'Referrer-Policy', 'Permissions-Policy', 'Strict-Transport-Security') | Where-Object { -not $s.Headers[$_] }
    if ($manquants.Count -eq 0) { Write-Result 'OK' "nosniff, Referrer-Policy, Permissions-Policy et HSTS présents" } else { Write-Result 'ECHEC' ("En-têtes absents : " + ($manquants -join ', ')) }
    $acao = $s.Headers['Access-Control-Allow-Origin']
    if (-not $acao) { Write-Result 'OK' "Pas de CORS ouvert sur le site" } else { Write-Result 'ATTN' "Access-Control-Allow-Origin: $acao sur le site (ligne « ! Access-Control-Allow-Origin » absente de _headers ?)" }
    $hd = Invoke-Http -Method GET -Url "$siteBase/_headers"
    if ($hd.Body -match 'Content-Security-Policy:') { Write-Result 'ECHEC' "_headers est téléchargeable tel quel" } else { Write-Result 'OK' "_headers non exposé ($($hd.Status))" }
    $url = "http://$SiteHost/"; $ok = $false
    for ($i = 0; $i -lt 5; $i++) {
      $x = Invoke-Http -Method GET -Url $url
      if ($x.Error) { Write-Result 'ATTN' "http:// injoignable : $($x.Error)"; break }
      if ($x.Status -in 301, 302, 307, 308) { $url = $x.Headers['Location']; continue }
      if ($x.Status -eq 200 -and $url -like 'https://*') { $ok = $true }
      break
    }
    if ($ok) { Write-Result 'OK' "http:// redirige vers https:// sans boucle" }
    elseif ($i -ge 5) { Write-Result 'ECHEC' "Boucle de redirection sur http://$SiteHost" }
    else { Write-Result 'ATTN' "Redirection http -> https non confirmée (arrivée sur $url)" }
  }
}

# --- 4. Bout en bout (avec les secrets) --------------------------------------------
Write-Section "4. Bout en bout"
if (-not $SecretsFile) { Write-Result 'SKIP' "Sans -SecretsFile : code spectateur, publication SRT et WebRTC non testés" }
else {
  $g = Invoke-Http -Method POST -Url $whep -User 'viewer' -Pass $sec.VIEWER_TOKEN -Headers @{ 'Origin' = $origin; 'Content-Type' = 'application/sdp' } -Body 'v=0'
  if ($g.Status -eq 404) { Write-Result 'OK' "Bon code spectateur accepté (404 : aucun direct en cours)" }
  elseif ($g.Status -eq 400 -and $g.Body -match 'authentication') { Write-Result 'ECHEC' "Le code spectateur de $SecretsFile est refusé (secrets régénérés depuis ?)" }
  else { Write-Result 'ATTN' "Bon code -> $($g.Status) (un direct est peut-être déjà en cours)" }

  if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Result 'SKIP' "ffmpeg introuvable : publication SRT non testée" }
  else {
    $srt = "srt://${srtHost}:8890?streamid=publish:live:ps4:$($sec.PUBLISH_PASS)&passphrase=$($sec.SRT_PASSPHRASE)&pkt_size=1316&latency=200000"
    $log = Join-Path $env:TEMP ("pls-ffmpeg-" + [guid]::NewGuid().ToString('N') + '.log')
    $ffArgs = @('-hide_banner', '-loglevel', 'error', '-re', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=60',
              '-t', "$DureeSecondes", '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'zerolatency', '-profile:v', 'high',
              '-bf', '0', '-g', '60', '-b:v', '4500k', '-maxrate', '4500k', '-bufsize', '2250k', '-pix_fmt', 'yuv420p',
              '-an', '-f', 'mpegts', "`"$srt`"")
    $ff = Start-Process ffmpeg -ArgumentList $ffArgs -NoNewWindow -PassThru -RedirectStandardError $log
    Start-Sleep -Seconds 5
    if ($ff.HasExited) {
      Write-Result 'ECHEC' ("Publication SRT refusée ou injoignable : " + (Hide-Secrets (@(Get-Content $log | Where-Object { $_ -match 'REJECT|rejected|failed|error' } | Select-Object -First 2) -join ' / ')) + " (port 8890/udp, passphrase, journaux mediamtx)")
    } else {
      Write-Result 'OK' "Publication SRT acceptée (ffmpeg diffuse une mire 720p60 pendant $DureeSecondes s)"
      # Offre WebRTC minimale (réception vidéo H.264) : MediaMTX doit répondre 201 avec ses candidats ICE.
      $fp = (1..32 | ForEach-Object { '{0:X2}' -f (Get-Random -Maximum 256) }) -join ':'
      $offer = (@('v=0', 'o=- 1 2 IN IP4 127.0.0.1', 's=-', 't=0 0', 'a=group:BUNDLE 0',
                  'm=video 9 UDP/TLS/RTP/SAVPF 102', 'c=IN IP4 0.0.0.0', 'a=rtcp:9 IN IP4 0.0.0.0',
                  'a=ice-ufrag:plscheck', 'a=ice-pwd:plscheckplscheckplscheck', "a=fingerprint:sha-256 $fp",
                  'a=setup:actpass', 'a=mid:0', 'a=recvonly', 'a=rtcp-mux',
                  'a=rtpmap:102 H264/90000', 'a=fmtp:102 level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=42e01f') -join "`r`n") + "`r`n"
      $w = Invoke-Http -Method POST -Url $whep -User 'viewer' -Pass $sec.VIEWER_TOKEN -Headers @{ 'Origin' = $origin; 'Content-Type' = 'application/sdp' } -Body $offer
      if ($w.Status -eq 201) {
        $cands = @([regex]::Matches($w.Body, 'a=candidate:\S+ \d+ (\w+) \d+ (\S+) (\d+) typ (\w+)') | ForEach-Object { "$($_.Groups[2].Value):$($_.Groups[3].Value)/$($_.Groups[1].Value.ToLower())" } | Sort-Object -Unique)
        if ($cands -contains "${VmIp}:8189/udp") { Write-Result 'OK' "WHEP 201, candidats annoncés : $($cands -join ', ')" }
        else { Write-Result 'ECHEC' "WHEP 201 mais candidats $($cands -join ', ') : ${VmIp}:8189/udp attendu (webrtcAdditionalHosts ?)" }
        if ($w.Headers['Location']) {
          $loc = $w.Headers['Location']; if ($loc -notlike 'http*') { $loc = $streamBase + $loc }
          [void](Invoke-Http -Method DELETE -Url $loc -User 'viewer' -Pass $sec.VIEWER_TOKEN -Headers @{ 'Origin' = $origin })
        }
      } else { Write-Result 'ECHEC' "WHEP avec flux actif -> $($w.Status) $(Hide-Secrets $w.Body)" }
      Write-Host ""
      Write-Host "  Dernier contrôle, à faire à l'oeil pendant que la mire tourne :" -ForegroundColor White
      Write-Host "  ouvre le lien spectateur de secrets.txt sur le PC puis sur un téléphone en 4G."
      Write-Host "  La mire animée doit s'afficher ; c'est le seul test du média WebRTC (port 8189)."
      Write-Host "  Patiente jusqu'à la fin de la mire ($DureeSecondes s)..."
      $ff.WaitForExit()
    }
    Remove-Item $log -ErrorAction SilentlyContinue
  }
}

Write-Host ""
if ($script:fails -eq 0) { Write-Host "Résultat : aucun échec ($script:warns avertissement(s))." -ForegroundColor Green }
else { Write-Host "Résultat : $script:fails échec(s), $script:warns avertissement(s)." -ForegroundColor Red }
exit $script:fails
