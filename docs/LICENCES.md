# Audit des licences (17/12/2026)

Le projet est sous **GPL-3.0-or-later** ([LICENSE](../LICENSE)). Chaque composant distribué a été vérifié : sa licence permet la redistribution et est compatible.

## Dans le dépôt et dans le paquet PS4 (`.pkg`)
| Composant | Origine | Licence | Vérifié dans |
|---|---|---|---|
| Émetteur (`emitter/`), applications PS4, application Windows | ce projet | GPL-3.0-or-later | `LICENSE` |
| PBS-Payload (capture), modifié par `pbs-reprise/` | seregonwar/PBS-Payload, commit `fdfa22e14f3e` | GPL-3.0 | `LICENSE` du dépôt d'origine |
| Code de démarrage des programmes PS4 (`crt/`) | ps4-payload-dev/sdk (John Törnblom) | GPL-3.0-or-later | en-têtes des sources |
| `libc.prx`, `libSceFios2.prx`, `right.sprx`, outils de paquet | OpenOrbis PS4 Toolchain | GPL-3.0 | `LICENSE` de la chaîne d'outils |
| Images de l'icône Live Share Libre | ce projet | GPL-3.0-or-later | – |

**Aucun fichier de Sony** n'est inclus : les bibliothèques `.prx` du paquet sont les remplacements libres d'OpenOrbis. Le paquet ne contient ni jeu, ni jailbreak, ni clé.

## Dans l'application Windows (`dist/`, non versionné)
Détail : [app/LICENCES-TIERS.txt](../app/LICENCES-TIERS.txt), copié dans chaque version distribuée.

| Composant | Licence |
|---|---|
| MediaMTX 1.22.1 (`mediamtx.exe`, binaire officiel non modifié, empreinte vérifiée) | MIT (texte joint) |
| Python 3.12 et ses bibliothèques (OpenSSL, libffi, zlib, bzip2, xz) | PSF-2.0, Apache-2.0, MIT, zlib, 0BSD |
| `VCRUNTIME140.dll` | redistribuable Visual C++ de Microsoft, fourni avec Python |
| pywebview 6.2 | BSD-3-Clause |
| pythonnet 3.2, clr_loader 0.3 | MIT |
| cffi / pycparser | MIT-0 / BSD-3-Clause |
| bottle 0.13, proxy_tools 0.1 | MIT |
| typing_extensions | PSF-2.0 |
| `Microsoft.Web.WebView2.*.dll` (fournis par pywebview) | licence du SDK WebView2, qui autorise la distribution avec une application |
| Programme de lancement PyInstaller | GPL-2.0 avec exception (l'exécutable produit peut être distribué) |

Non inclus : le moteur WebView2 (installé par Microsoft), le service de test de débit (simplement appelé, speed.cloudflare.com).

## Outils de test (non distribués)
psutil (BSD-3), websockets (BSD-3), Microsoft Edge (lancé sans fenêtre, déjà installé sur le PC).
