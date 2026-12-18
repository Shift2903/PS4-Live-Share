# Contribuer à PS4 Live Share

Merci ! Le projet a surtout besoin de **retours d'essais sur d'autres consoles**, d'aide sur le **son**, et de relectures.

## Avant tout
- Lis [docs/RISQUES-CONSOLE.md](docs/RISQUES-CONSOLE.md). Ne fais jamais d'essai sur une console qui n'est pas à toi sans l'accord de son propriétaire.
- Le contrat vidéo est [docs/SPEC-SOURCE.md](docs/SPEC-SOURCE.md) : ne crée pas de deuxième spécification.
- Ne dis jamais qu'une chose marche sur PS4 si tu l'as seulement essayée sur PC.

## Proposer une modification
1. Crée une branche à partir de `main`.
2. Lance les tests : `python -m unittest tests/app/test_app.py -v` (et `python emitter/tests/run_all.py` si tu touches à l'émetteur).
3. Lance `python tools/verifier_publication.py` : aucune donnée privée ne doit partir.
4. Ouvre une *pull request* qui dit : ce qui change, comment c'est testé, **sur PC ou sur PS4**.

Règles de code : Python 3.12 sans dépendance nouvelle sans raison, messages pour l'utilisateur en français simple, aucun secret en dur, aucun programme nouveau envoyé à la console sans discussion préalable.

## Signaler un bug
Ouvre une [issue](https://github.com/Shift2903/PS4-Live-Share/issues) avec :
- modèle de PS4, firmware, version de GoldHEN ;
- version de l'application (en haut de la fenêtre) et de Windows ;
- ce que tu as fait, ce que tu attendais, ce qui s'est passé ;
- le journal (`Journaux` dans l'application). **Relis-le avant** : enlève toute adresse ou nom personnel.

Si ta console s'est éteinte : dis-le en premier, avec le moment exact (pendant le jailbreak, à l'ouverture de Live Share Libre, en jeu…).

## Licence
En contribuant, tu acceptes que ton code soit publié sous GPL-3.0, comme le reste du projet.
