# PS4 Live Share — sonde la console depuis le PC, en lecture seule.
# N'envoie rien : ouvre seulement une connexion TCP sur chaque port puis la referme.
#   9090 BinLoader de GoldHEN   9021 elfldr   9020 elfldr (une seule fois)   2121 FTP de GoldHEN
#   7520-7529 PBS-Payload (si lancé)
# Usage : powershell -ExecutionPolicy Bypass -File sonder-ps4.ps1 -Ip 192.168.1.42
param([Parameter(Mandatory = $true)][string]$Ip)

$ports = @(
  @(9090, 'BinLoader de GoldHEN'), @(9021, 'elfldr'), @(9020, 'elfldr (port à usage unique)'),
  @(2121, 'FTP de GoldHEN'), @(7520, 'PBS-Payload')
) + (7521..7529 | ForEach-Object { , @($_, 'PBS-Payload (port de secours)') })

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
if ($true) {
  try {
    $r = Invoke-WebRequest -Uri "http://${Ip}:7520/" -UseBasicParsing -TimeoutSec 3
    Write-Host "  PBS répond sur http://${Ip}:7520/ (code $($r.StatusCode))"
  } catch { }
}
