"""Enregistrement des rapprochements bancaires."""

import metier as m
import modifications
import releves
from metier import Erreur, un
from web.commun import entier


def post_pointer(db, d):
    """Pointe ou dépointe une écriture à la main, sans relevé."""
    date = m.date_valide(d["releve"]) if d.get("releve") else None
    n = db.execute("UPDATE ecriture SET releve=? WHERE id=? AND compte LIKE '51%'", (date, d["id"])).rowcount
    if not n:
        raise Erreur("Écriture bancaire introuvable.")
    ligne = None if date else un(db, "SELECT ligne FROM releve_lien WHERE ecriture=?", d["id"])
    if ligne:
        releves.defaire(db, ligne)


def post_date_banque(db, d):
    modifications.date_de_la_banque(db, entier(d["ligne"], "ligne"), entier(d["ecriture"], "écriture"))


def post_releve_lire(db, d):
    return releves.importer(db, d["compte"], str(d["fichier"])[:200], d.get("pages"), d.get("contenu"))


def post_releve_valider(db, d):
    for x in d["liens"]:
        releves.valider(
            db,
            [entier(l, "ligne") for l in x["lignes"]],
            [entier(e, "écriture") for e in x["ecritures"]],
            str(x.get("motif") or ""),
        )


def post_releve_reglements(db, d):
    releves.enregistrer_reglements(
        db,
        [dict(ligne=entier(x["ligne"], "ligne"), tiers=str(x["tiers"]), libelle=x["libelle"]) for x in d["reglements"]],
    )


def post_releve_virement(db, d):
    return releves.virer(db, entier(d["ligne"], "ligne"), str(d["autre"]), d.get("libelle", ""))


def post_releve_compenser(db, d):
    releves.compenser(db, entier(d["ligne"], "ligne"), entier(d["retour"], "retour"))


def post_releve_separer(db, d):
    releves.separer(db, entier(d["ligne"], "ligne"))


def post_releve_interets(db, d):
    return dict(
        piece=releves.enregistrer_interets(
            db, entier(d["ligne"], "ligne"), str(d.get("fonds") or ""), entier(d["cle"], "clé"), d.get("libelle", "")
        )
    )


def post_regularisation(db, d):
    releves.regulariser(db, entier(d["ecriture"], "écriture"), d.get("motif"))


def post_releve_defaire(db, d):
    releves.defaire(db, entier(d["ligne"], "ligne"))


def post_releve_supprimer(db, d):
    releves.supprimer(db, entier(d["id"], "relevé"))
