"""Barre d'avancement calculée à partir de app/progression.json : jamais 100 % sans essais réels."""
import json

POINTS = {"a_faire": 0.0, "prepare": 0.3, "valide_pc": 0.7, "valide_ps4": 1.0}
LIBELLES = {"a_faire": "À faire", "prepare": "Préparé, non testé", "valide_pc": "Validé sur PC", "valide_ps4": "Validé sur PS4"}


def calculer(fichier):
    d = json.loads(open(fichier, encoding="utf-8").read())
    f = d["fonctions"]
    for x in f:
        if x["etat"] not in POINTS or not isinstance(x["poids"], int) or x["poids"] < 0:
            raise ValueError("progression.json : " + x["nom"])
        x["libelle"] = LIBELLES[x["etat"]]
    total = sum(x["poids"] for x in f)
    pct = round(100 * sum(x["poids"] * POINTS[x["etat"]] for x in f) / total)
    return {"version": d["version"], "pourcentage": pct, "fonctions": f}
