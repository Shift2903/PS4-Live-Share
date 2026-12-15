# PS4 Live Share — envoie un fichier .elf au chargeur de la console (elfldr ou GoldHEN).
# À lancer seulement à l'étape prévue du protocole (PROTOCOLE-TEST.md), console prête.
# Le chargeur reçoit le fichier par TCP et le lance ; rien n'est installé : un redémarrage
# de la console efface tout.
# Usage : powershell -ExecutionPolicy Bypass -File envoyer-elf.ps1 -Ip 192.168.1.42 -Port 9090 -Elf chemin\fichier.elf
param(
  [Parameter(Mandatory = $true)][string]$Ip,
  [Parameter(Mandatory = $true)][ValidateSet(9020, 9021, 9090)][int]$Port,
  [Parameter(Mandatory = $true)][string]$Elf
)
$bytes = [IO.File]::ReadAllBytes((Resolve-Path $Elf))
if ($bytes.Length -lt 4 -or $bytes[0] -ne 0x7F -or $bytes[1] -ne 0x45 -or $bytes[2] -ne 0x4C -or $bytes[3] -ne 0x46) {
  throw "$Elf n'est pas un fichier ELF"
}
$c = New-Object System.Net.Sockets.TcpClient
if (-not $c.ConnectAsync($Ip, $Port).Wait(3000)) { throw "le port $Port de $Ip ne répond pas" }
$s = $c.GetStream()
$s.Write($bytes, 0, $bytes.Length)
$s.Flush()
$c.Client.Shutdown([System.Net.Sockets.SocketShutdown]::Send)
Write-Host "envoyé : $($bytes.Length) octets vers ${Ip}:$Port"
# elfldr renvoie la sortie du programme sur la même connexion : on l'affiche quelques secondes.
$s.ReadTimeout = 5000
$buf = New-Object byte[] 4096
try {
  while (($n = $s.Read($buf, 0, $buf.Length)) -gt 0) { [Console]::Write([Text.Encoding]::UTF8.GetString($buf, 0, $n)) }
} catch { }
$c.Close()
