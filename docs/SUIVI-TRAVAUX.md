# Suivi des travaux : refonte « application Windows » (commencée le 17/12/2026)

| Tâche | État |
|---|---|
| Audit du dépôt et choix de l'architecture | fait : Python + fenêtre WebView2 (pywebview), MediaMTX gardé, programmes PS4 inchangés |
| Moteur : réglages, réception, console, réseau, journaux, avancement | fait, 34 tests automatiques |
| Interface (6 onglets) et lecteur intégré | fait, vérifiée dans un navigateur avec une fausse console |
| Exécutable Windows (PyInstaller) | fait : `dist/`, 37 Mo, lancé et fermé proprement |
| Campagne de 5 heures (réseau simulé A/B) | faite : 171/171, + relevé de 30 min ([TESTS.md](TESTS.md)) |
| Analyse des risques pour la console | fait : [RISQUES-CONSOLE.md](RISQUES-CONSOLE.md) |
| Documentation (guide, développeurs, schémas, contribution, sécurité) | fait |
| Audits de confidentialité et de licences | faits : `tools/verifier_publication.py`, [LICENCES.md](LICENCES.md) |
| Rapport de tests et bilan | fait |
| Commit, push, nettoyage de l'historique, release bêta | faits avec l'accord du propriétaire (18/12/2026) |
| Essai réel sur la PS4 | fait le 18/12/2026 : nouvel utilisateur, puis ouverture en premier après redémarrage ([TESTS.md](TESTS.md#7-essais-réels-avec-la-ps4)) |
