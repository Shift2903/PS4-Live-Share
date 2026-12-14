# PS4 Live Share — installe la tâche planifiée Windows qui essaie de créer la VM Oracle.
#
# Usage (PowerShell, dans le dossier du dépôt) :
#   .\tools\oracle\installer-tache.ps1               essai à blanc, puis installation (toutes les 5 min)
#   .\tools\oracle\installer-tache.ps1 -Minutes 10    autre intervalle (5 minimum)
#   .\tools\oracle\installer-tache.ps1 -Desinstaller  supprime la tâche
#
# La tâche tourne uniquement quand ta session Windows est ouverte (aucun mot de passe
# demandé ni enregistré). Elle se désactive seule dès que la VM existe.
# Journal : %USERPROFILE%\.ps4-live-share\creer-vm.log

param(
    [ValidateRange(5, 60)] [int] $Minutes = 5,
    [switch] $Desinstaller
)
$ErrorActionPreference = 'Stop'
$Nom = 'PS4 Live Share - creer la VM Oracle'   # doit rester identique à TASK_NAME dans creer_vm.py

if ($Desinstaller) {
    if (Get-ScheduledTask -TaskName $Nom -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $Nom -Confirm:$false
        Write-Host "Tâche « $Nom » supprimée."
    } else { Write-Host "Aucune tâche « $Nom » à supprimer." }
    return
}

$Script = Join-Path $PSScriptRoot 'creer_vm.py'
$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Python) { throw 'Python introuvable dans le PATH.' }
$PythonW = Join-Path (Split-Path $Python) 'pythonw.exe'
if (-not (Test-Path $PythonW)) { $PythonW = $Python }
if (-not (Test-Path "$env:USERPROFILE\.oci\config")) {
    throw "Fichier $env:USERPROFILE\.oci\config absent : crée d'abord la clé d'API (tools\oracle\LISEZMOI.md, étape 1)."
}

Write-Host '1/2 Essai à blanc (lecture seule, rien n''est créé)…'
& $Python -I $Script --essai-a-blanc
if ($LASTEXITCODE -ne 0) { throw "L'essai à blanc a échoué (code $LASTEXITCODE) : corrige la configuration avant d'installer la tâche." }

Write-Host "2/2 Installation de la tâche (toutes les $Minutes min)…"
$Action   = New-ScheduledTaskAction -Execute $PythonW -Argument "-I `"$Script`" --attente-aleatoire 45" -WorkingDirectory $PSScriptRoot
$Trigger  = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $Minutes)
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
            -ExecutionTimeLimit (New-TimeSpan -Minutes 25) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $Nom -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal `
    -Description 'Essaie de créer la VM Oracle Always Free du projet PS4 Live Share. Se désactive seule une fois la VM créée.' -Force | Out-Null
Write-Host "Tâche « $Nom » installée. Premier essai dans environ 1 minute."
Write-Host "Suivre : Get-Content `"$env:USERPROFILE\.ps4-live-share\creer-vm.log`" -Tail 20 -Wait"
