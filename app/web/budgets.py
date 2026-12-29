"""Enregistrement des budgets, du calendrier et des appels de fonds."""

import documents
import metier as m
from metier import Erreur, lignes, un
from web.commun import entier, garder_apercu, nombre
from web.lectures import annee_max


def post_budget(db, d):
    """Montant voté pour un compte et une clé."""
    a, montant, cle = int(d["annee"]), entier(d["montant"]), entier(d["cle"], "clé")
    if d["compte"][:1] != "6" and d["compte"][:3] != "105":
        raise Erreur("Le budget porte sur des comptes de charges (classe 6) ou de fonds de travaux (105).")
    if un(db, "SELECT cloture_le FROM exercice WHERE annee=?", a) and not d.get("passe"):
        raise Erreur(f"L'exercice {a} est clôturé : cochez « Corriger les budgets passés ».")
    db.execute("DELETE FROM budget_doute WHERE annee=? AND cle=?", (a, cle))
    if montant < 0:
        raise Erreur("Le montant doit être positif.")
    if montant:
        db.execute(
            "INSERT INTO budget VALUES(?,?,?,?) ON CONFLICT(annee,compte,cle) DO UPDATE SET montant=excluded.montant",
            (a, d["compte"], cle, montant),
        )
    else:
        db.execute("DELETE FROM budget WHERE annee=? AND compte=? AND cle=?", (a, d["compte"], cle))


def post_budget_verifie(db, d):
    """Efface la marque « à vérifier » d'une année sans toucher aux montants."""
    a = entier(d["annee"], "année")
    if not db.execute("DELETE FROM budget_doute WHERE annee=?", (a,)).rowcount:
        raise Erreur(f"Le budget {a} n'est pas à vérifier.")
    db.execute(
        "INSERT OR REPLACE INTO budget_verifie VALUES(?,?,?)",
        (a, m.aujourdhui(), str(d.get("commentaire", "")).strip()[:300]),
    )


def post_copier_budget(db, d):
    """Reprend le budget d'une autre année, avec une hausse."""
    source, cible, hausse = int(d["source"]), int(d["cible"]), d.get("hausse", 0)
    if isinstance(hausse, bool) or not isinstance(hausse, (int, float)) or not -50 <= hausse <= 100:
        raise Erreur("La hausse doit être comprise entre -50 et 100 %.")
    if source == cible or un(db, "SELECT cloture_le FROM exercice WHERE annee=?", cible):
        raise Erreur("Ce budget ne peut pas être remplacé.")
    # Le fonds de travaux de l'année cible peut être gardé.
    quoi = "" if d.get("fonds", True) else " AND compte NOT LIKE '105%'"
    ls = lignes(db, f"SELECT * FROM budget WHERE annee=?{quoi}", source)
    if not ls:
        raise Erreur(f"Le budget {source} est vide.")
    db.execute(f"DELETE FROM budget WHERE annee=?{quoi}", (cible,))
    for l in ls:
        db.execute(
            "INSERT INTO budget VALUES(?,?,?,?)",
            (cible, l["compte"], l["cle"], round(l["montant"] * (100 + hausse) / 10000) * 100),
        )


def post_echeances(db, d):
    """Part du budget appelée chaque mois."""
    a = entier(d["annee"], "année")
    if un(db, "SELECT cloture_le FROM exercice WHERE annee=?", a) or not (
        un(db, "SELECT min(annee) FROM exercice") or a
    ) <= a <= max(un(db, "SELECT max(annee) FROM exercice") + 2, annee_max(db)):
        raise Erreur(f"Le calendrier {a} ne peut pas être modifié : cet exercice est clôturé ou trop lointain.")
    if d.get("comme"):  # reprend le calendrier d'une autre année
        d = dict(mois={k: m.calendrier(db, entier(d["comme"], "année")).get(k, 0) for k in range(1, 13)})
    v = dict.fromkeys(range(1, 13), 0) | {int(k): nombre(x, "pourcentage") for k, x in d["mois"].items()}
    if set(v) != set(range(1, 13)) or abs(sum(v.values()) - 100) > 0.001:
        raise Erreur(f"Le total des pourcentages doit faire 100 (actuellement {sum(v.values()):g}).")
    for k, x in v.items():
        db.execute("INSERT OR REPLACE INTO echeance VALUES(?,?,?)", (a, k, x))


def _postes(d):
    return [dict(cle=entier(p["cle"], "clé"), montant=entier(p["montant"])) for p in d.get("postes") or []]


def post_appel_apercu(db, d):
    """Calcule un appel et prépare ses courriers, sans rien enregistrer."""
    date, compte = m.date_valide(d["date"]), d.get("compte_credit") or m.reglage(db, "compte_appel")
    lignes_ = m.preparer_appel(db, date, d["nature"], _postes(d), compte, d.get("fonds"), d.get("rattraper") is True)
    alertes = m.alertes_appel(db, date, d["nature"], compte)
    # Les courriers montrés sont exactement ceux qui seront créés : l'appel est validé, lu, puis entièrement retiré.
    db.execute("SAVEPOINT apercu")
    try:
        html = documents.appel(db, post_appel(db, d | dict(libelle=d.get("libelle") or "Appel de fonds"))["id"])
    finally:
        db.execute("ROLLBACK TO apercu")
        db.execute("RELEASE apercu")
    return dict(lignes=lignes_, alertes=alertes, jeton=garder_apercu(html))


def post_appel(db, d):
    """Enregistre un appel de fonds."""
    if not d.get("libelle", "").strip():
        raise Erreur("Le libellé est obligatoire.")
    return dict(
        id=m.valider_appel(
            db,
            d["date"],
            d["nature"],
            d["libelle"].strip(),
            d.get("compte_credit") or m.reglage(db, "compte_appel"),
            _postes(d),
            d.get("fonds"),
            d.get("rattraper") is True,
        )
    )
