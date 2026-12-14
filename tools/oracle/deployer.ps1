# PS4 Live Share — installe le serveur sur la VM Oracle, depuis ce PC, en une commande.
#
# Usage (PowerShell, dans le dossier du dépôt) :
#   .\tools\oracle\deployer.ps1 -Ip 203.0.113.10
#
# Ce que fait le script (il peut être relancé sans risque) :
#   1. attend que la VM accepte la connexion SSH (jusqu'à 15 min après sa création) ;
#   2. copie les fichiers de cloud/ sur la VM (jamais de secrets : ils sont créés SUR la VM) ;
#   3. lance cloud/setup-vm.sh : paquets, pare-feu, Docker, secrets, démarrage ;
#   4. rapatrie secrets.txt dans %USERPROFILE%\.ps4-live-share\ (hors du dépôt, lisible par toi seul).
# Journal : %USERPROFILE%\.ps4-live-share\deployer.log

param(
    [Parameter(Mandatory = $true)] [string] $Ip,
    [string] $Utilisateur = 'ubuntu',
    [string] $Cle = "$env:USERPROFILE\.ssh\id_ed25519",
    [int] $AttenteMinutes = 15
)
$ErrorActionPreference = 'Stop'
if ($Ip -notmatch '^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$' -or
    ($Matches[1..4] | Where-Object { [int]$_ -gt 255 })) { throw "Adresse IP invalide : $Ip" }

$Etat = Join-Path $env:USERPROFILE '.ps4-live-share'
New-Item -ItemType Directory -Force $Etat | Out-Null
Start-Transcript -Path (Join-Path $Etat 'deployer.log') -Append | Out-Null
try {
    $Cloud = Resolve-Path (Join-Path $PSScriptRoot '..\..\cloud')
    $Fichiers = 'Caddyfile', 'docker-compose.yml', 'init-secrets.sh', 'mediamtx.template.yml', 'open-firewall.sh', 'setup-vm.sh' |
        ForEach-Object { Join-Path $Cloud $_ }
    foreach ($f in $Fichiers) { if (-not (Test-Path $f)) { throw "Fichier manquant : $f" } }
    if (-not (Test-Path $Cle)) { throw "Clé SSH introuvable : $Cle" }

    $Cible = "$Utilisateur@$Ip"
    $Opts = @('-i', $Cle, '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=accept-new', '-o', 'ConnectTimeout=10',
              '-o', 'ServerAliveInterval=30', '-o', 'LogLevel=ERROR')
    # Pas de « 2>$null » sur ssh/scp : sous PowerShell 5.1 avec ErrorAction Stop, rediriger
    # la sortie d'erreur d'un programme externe le ferait échouer au premier message.

    Write-Host "1/4 Attente de SSH sur $Ip (jusqu'à $AttenteMinutes min)…"
    $Fin = (Get-Date).AddMinutes($AttenteMinutes)
    while ($true) {
        & ssh @Opts $Cible 'true'
        if ($LASTEXITCODE -eq 0) { break }
        if ((Get-Date) -gt $Fin) { throw "La VM ne répond pas en SSH après $AttenteMinutes min (Security List, port 22 ?)." }
        Start-Sleep -Seconds 15
    }

    Write-Host '2/4 Copie des fichiers du serveur…'
    & ssh @Opts $Cible 'mkdir -p ~/ps4-live-share'
    if ($LASTEXITCODE -ne 0) { throw 'Impossible de créer le dossier sur la VM.' }
    & scp @Opts @Fichiers "${Cible}:ps4-live-share/"
    if ($LASTEXITCODE -ne 0) { throw 'La copie scp a échoué.' }

    Write-Host '3/4 Installation sur la VM (5 à 10 min)…'
    & ssh @Opts $Cible "sudo bash ~/ps4-live-share/setup-vm.sh $Ip"
    if ($LASTEXITCODE -ne 0) { throw "setup-vm.sh a échoué (code $LASTEXITCODE) : voir le journal ci-dessus." }

    Write-Host '4/4 Récupération des secrets…'
    $Secrets = Join-Path $Etat 'secrets.txt'
    & scp @Opts "${Cible}:ps4-live-share/secrets.txt" $Secrets
    if ($LASTEXITCODE -ne 0) { throw 'Impossible de récupérer secrets.txt.' }
    & icacls $Secrets /inheritance:r /grant:r "${env:USERNAME}:(R,W)" | Out-Null

    Write-Host ''
    Write-Host "Serveur installé sur $Ip. Secrets et lien spectateur : $Secrets"
    Write-Host "Reste : enregistrement DNS A « stream » -> $Ip (nuage gris), puis"
    Write-Host "        .\tests\remote\verifier-deploiement.ps1 -VmIp $Ip -SecretsFile `"$Secrets`""
} finally {
    Stop-Transcript | Out-Null
}
