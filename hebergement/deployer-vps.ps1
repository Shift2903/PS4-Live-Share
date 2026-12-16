# PS4 Live Share — installe le serveur sur un VPS Ubuntu 24.04, depuis ce PC.
# Usage : .\hebergement\deployer-vps.ps1 -Ip 51.xx.xx.xx [-Utilisateur ubuntu] [-Cle chemin]
# Aucun secret n'est envoyé : ils sont créés sur le serveur, puis rapatriés hors du dépôt.
param([Parameter(Mandatory = $true)][string]$Ip, [string]$Utilisateur = 'ubuntu', [string]$Cle = "$env:USERPROFILE\.ssh\id_ed25519")
$ErrorActionPreference = 'Stop'
if ($Ip -notmatch '^(\d{1,3}\.){3}\d{1,3}$' -or ($Ip.Split('.') | Where-Object { [int]$_ -gt 255 })) { throw "Adresse IP invalide : $Ip" }
if (-not (Test-Path $Cle)) { throw "Clé SSH introuvable : $Cle" }
$Etat = Join-Path $env:USERPROFILE '.ps4-live-share'; New-Item -ItemType Directory -Force $Etat | Out-Null
$Src = Join-Path $PSScriptRoot 'serveur'
$Noms = 'Caddyfile', 'docker-compose.yml', 'mediamtx.template.yml', 'generer.sh', 'init-secrets.sh', 'spectateurs.sh', 'serveur.sh', 'open-firewall.sh', 'setup-vps.sh'
$Fichiers = $Noms | ForEach-Object { $p = Join-Path $Src $_; if (-not (Test-Path $p)) { throw "Fichier manquant : $p" }; $p }
$Cible = "$Utilisateur@$Ip"
$Opts = @('-i', $Cle, '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=accept-new', '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=30')
# Les avertissements de ssh/scp ne doivent pas arrêter le script : seul le code de sortie compte.
function Natif([scriptblock]$Bloc) { $ErrorActionPreference = 'Continue'; & $Bloc }
function Distant([string]$Commande, [string]$Erreur) { Natif { & ssh @Opts $Cible $Commande }; if ($LASTEXITCODE -ne 0) { throw $Erreur } }
Write-Host "1/4 Connexion à $Ip"; Distant 'mkdir -p ~/ps4-live-share && chmod 700 ~/ps4-live-share' 'Connexion SSH impossible.'
Write-Host '2/4 Copie des fichiers'; Natif { & scp @Opts @Fichiers "${Cible}:ps4-live-share/" }; if ($LASTEXITCODE -ne 0) { throw 'Copie échouée.' }
Write-Host '3/4 Installation (5 à 10 min)'; Distant "sudo bash ~/ps4-live-share/setup-vps.sh $Ip" 'Installation échouée : lire les messages ci-dessus.'
Write-Host '4/4 Rapatriement des secrets'
$Dest = Join-Path $Etat 'secrets-vps.txt'
Natif { & ssh @Opts $Cible 'test -f ~/ps4-live-share/a-recuperer.txt' }
if ($LASTEXITCODE -eq 0) {
    if (Test-Path $Dest) { Copy-Item $Dest "$Dest.$(Get-Date -Format yyyyMMdd-HHmmss).ancien" }
    Natif { & scp @Opts "${Cible}:ps4-live-share/a-recuperer.txt" $Dest }; if ($LASTEXITCODE -ne 0) { throw 'Rapatriement échoué : le fichier est resté sur le serveur.' }
    & icacls $Dest /inheritance:r /grant:r "$($env:USERNAME):F" | Out-Null
    Distant 'shred -u ~/ps4-live-share/a-recuperer.txt' 'Secrets rapatriés, mais copie du serveur non effacée.'
    Write-Host "Secrets enregistrés dans $Dest (jamais dans le dépôt)."
} else { Write-Host 'Secrets déjà rapatriés lors d''une installation précédente.' }
Write-Host "Reste à faire : DNS « stream » -> $Ip (nuage gris), puis  ssh $Cible  et  cd ps4-live-share && ./spectateurs.sh ajouter <prénom>"
