# Émetteur PS4 (en cours)

Programme qui tournera sur la PS4 : il lit le H.264 produit localement par PBS-Payload,
le met en MPEG-TS et l'envoie en SRT chiffré au serveur. Architecture et raisons :
[`docs/AUDIT-PS4.md`](../docs/AUDIT-PS4.md). Contrat du flux : [`docs/SPEC-SOURCE.md`](../docs/SPEC-SOURCE.md).

**État : seuls les modules H.264 et MPEG-TS existent, testés sur Windows. Rien n'a tourné
sur la console.**

## Contenu

| Fichier | Rôle |
| --- | --- |
| `src/h264.c`, `src/h264.h` | Découpe Annex B, unités d'accès, lecture du SPS, type des tranches, SPS/PPS remis devant chaque IDR |
| `src/tsmux.c`, `src/tsmux.h` | MPEG-TS : PAT/PMT devant chaque IDR, PES vidéo, PCR, paquets de 188 octets |
| `tests/h264_to_ts.c` | Outil de test : fichier `.h264` vers `.ts` avec ces modules |
| `tests/test_h264_ts.py` | Tests : génère des flux de référence avec ffmpeg et vérifie le TS produit |

Le code est du C11 sans dépendance ni allocation dynamique, pour se compiler tel quel avec
le SDK de la console.

## Lancer les tests (Windows)

Prérequis : MSYS2 avec `gcc` (dans `C:\msys64\ucrt64\bin`), Python 3, `ffmpeg` et `ffprobe` dans le PATH.

```powershell
python emitter\tests\test_h264_ts.py
```

Le script compile l'outil dans `emitter/build/host/` (ignoré par Git), génère les flux de
référence (mêmes réglages x264 que `tests/local/simuler-source.ps1`) et vérifie :

1. flux conforme : structure TS (synchro, continuité, CRC, PCR, PTS à 1500 tops), 1280×720,
   60 i/s, IDR toutes les 60 images, aucune image B, une seule piste, décodage sans erreur,
   **images identiques à l'original** (framemd5) ;
2. même TS au bit près, quel que soit le découpage des données à l'entrée ;
3. source qui n'envoie SPS/PPS qu'au début : ils sont remis devant chaque IDR, et une
   lecture prise au 4e IDR se décode ;
4. images B détectées ;
5. flux pris en plein milieu : tout est écarté jusqu'au premier IDR ;
6. SPS 1080p avec rognage et profil Baseline lu correctement.

Le code de sortie est le nombre d'échecs.
