# PS4 Live Share — sonde la console depuis le PC, en lecture seule.
# N'envoie rien : ouvre seulement une connexion TCP sur chaque port puis la referme.
#   2121 FTP de GoldHEN   7520-7529 PBS-Payload (si lancé)
# Les ports des chargeurs (9090 BinLoader de GoldHEN, 9020/9021 elfldr) ne sont PAS sondés :
# un chargeur prend toute connexion pour un envoi de programme, et un chargeur à usage
# unique serait consommé par une connexion vide (avertissement repris des outils de PBS,
# tools/deploy.ps1). On vérifie le chargeur dans les réglages de GoldHEN, puis avec hello_world.
# Usage : powershell -ExecutionPolicy Bypass -File sonder-ps4.ps1 -Ip 192.168.1.42
param([Parameter(Mandatory = $true)][string]$Ip)

$ports = @(@(2121, 'FTP de GoldHEN'), @(7520, 'PBS-Payload')) +
  (7521..7529 | ForEach-Object { , @($_, 'PBS-Payload (port de secours)') })

Write-Host "Ping de $Ip..."
$ping = Test-Connection -ComputerName $Ip -Count 2 -Quiet
Write-Host ("  console joignable : " + $(if ($ping) { 'oui' } else { 'non (ou ping bloqué)' }))

foreach ($e in $ports) {
  $c = New-Object System.Net.Sockets.TcpClient
  try {
    $ok = $c.ConnectAsync($Ip, [int]$e[0]).Wait(800) -and $c.Connected
  } catch { $ok = $false }
  finally { $c.Close() }
  Write-Host ("  {0,-5} {1,-32} {2}" -f $e[0], $e[1], $(if ($ok) { 'OUVERT' } else { 'fermé' }))
}
try {
  $r = Invoke-WebRequest -Uri "http://${Ip}:7520/" -UseBasicParsing -TimeoutSec 3
  Write-Host "  PBS répond sur http://${Ip}:7520/ (code $($r.StatusCode))"
} catch { }
Write-Host '  Chargeurs (9090, 9021) : non sondés exprès ; voir PROTOCOLE-TEST.md, étape 1.'
