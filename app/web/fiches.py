"""Enregistrement des fiches : copropriétaires, fournisseurs, comptes, clés, lots, ventes, carnet."""

import re

import avances
import base
import courriel
import creation
import documents
import metier as m
from metier import Erreur, un
from web.commun import entier, nombre

# Fiches modifiables : table -> (clé, colonnes)
FICHES = {
    "coproprietaire": (
        "numero",
        [
            "civilite",
            "nom",
            "civilite2",
            "nom2",
            "entree",
            "sortie",
            "occupation",
            "adresse1",
            "adresse2",
            "cp",
            "ville",
            "email",
            "emails",
            "telephone",
            "notes",
        ],
    ),
    "fournisseur": ("numero", ["nom", "adresse", "cp", "ville", "telephone", "email"]),
    "compte": ("numero", ["libelle", "recuperable", "deductible", "sans_tva"]),
    "cle": ("id", ["libelle", "active"]),
    "lot": ("numero", ["type", "batiment", "etage", "surface", "coef_nature", "coef_niveau"]),
    "carnet": ("id", ["rubrique", "objet", "prestataire", "debut", "fin", "notes", "decision", "montant"]),
}

# Pour information seulement : non renseigné, habite sur place, loue ses lots, ou les deux.
OCCUPATIONS = ("", "habite", "loue", "mixte")
# À la place d'un numéro de copropriétaire, dans une vente ou un nouveau lot.
SYNDICAT = "syndicat"
OBLIGATOIRE = {"coproprietaire": "nom", "fournisseur": "nom", "compte": "libelle", "cle": "libelle", "carnet": "objet"}


def _verifier_copro(db, v, ident):
    """Contrôle les noms, les civilités et les dates d'un copropriétaire."""
    for k in ("nom", "nom2", "civilite", "civilite2"):
        if k in v:
            v[k] = str(v[k]).strip()
    if v.get("nom2") and v.get("civilite") == "M. et Mme":
        raise Erreur("Pour deux noms différents, choisissez une civilité par personne, par exemple M. puis Mme.")
    if v.get("civilite2") and not v.get("nom2"):
        raise Erreur("Indiquez le nom de la seconde personne, ou effacez sa civilité.")
    if "occupation" in v:
        if v["occupation"] not in OCCUPATIONS:
            raise Erreur("Occupation inconnue.")
        if ident is not None and un(db, "SELECT syndicat FROM coproprietaire WHERE numero=?", ident):
            v["occupation"] = ""
    for k in ("entree", "sortie"):
        if v.get(k):
            m.date_valide(v[k])
    if v.get("sortie"):
        if v.get("entree", "") > v["sortie"]:
            raise Erreur("La date de sortie précède la date d'entrée.")
        if ident is not None and un(db, "SELECT 1 FROM lot WHERE coproprietaire=?", ident):
            raise Erreur(
                "Ce copropriétaire possède encore un lot : enregistrez d'abord la vente dans « Lots et tantièmes »."
            )


def _verifier_carnet(v):
    if v.get("rubrique") not in documents.RUBRIQUES:
        raise Erreur("Rubrique inconnue.")
    if v["rubrique"].startswith("Travaux") and not re.fullmatch(r"(\d{4})?", v.get("debut", "")):
        raise Erreur("Une année comporte 4 chiffres.")
    if "montant" in v and entier(v["montant"]) < 0:
        raise Erreur("Le coût ne peut pas être négatif.")


def post_fiche(db, d):
    """Crée une fiche, ou change certaines de ses valeurs."""
    t = d.get("table")
    if t not in FICHES:
        raise Erreur("Fiche inconnue.")
    cle, cols = FICHES[t]
    v = {k: d["valeurs"][k] for k in cols if k in d["valeurs"]}
    for k in ("recuperable", "deductible"):
        if k in v and not nombre(v[k], k) <= 100:
            raise Erreur("Un pourcentage est compris entre 0 et 100.")
    if "sans_tva" in v:
        v["sans_tva"] = int(v["sans_tva"] is True)
    for k in ("email", "emails"):
        if k in v:
            v[k] = "\n".join(courriel.adresses(v[k])[: 1 if k == "email" else 50])
    if t == "carnet":
        _verifier_carnet(v)
    ob, ident = OBLIGATOIRE.get(t), d.get("id")
    if "active" in v:
        v["active"] = int(v["active"] is True)
        ouvert = un(
            db,
            """SELECT annee FROM budget WHERE cle=?
            AND annee>=(SELECT min(annee) FROM exercice WHERE cloture_le IS NULL) ORDER BY 1""",
            ident,
        )
        if not v["active"] and (ouvert or ident == m.CLE_EAU and un(db, "SELECT 1 FROM tantieme WHERE cle=?", ident)):
            raise Erreur(
                f"Cette clé sert au budget {ouvert} : elle doit rester active."
                if ouvert
                else "Cette clé suit les relevés d'eau : elle doit rester active."
            )
    if t == "coproprietaire":
        _verifier_copro(db, v, ident)
    if ident is None and t in ("lot",):
        raise Erreur("Les lots se créent depuis la page Lots.")
    if ob and (ident is None or ob in v) and not str(v.get(ob, "")).strip():
        raise Erreur("Le nom ou le libellé est obligatoire.")
    if ident is not None:
        if not v:
            return {}
        n = db.execute(f"UPDATE {t} SET {','.join(k + '=?' for k in v)} WHERE {cle}=?", (*v.values(), ident)).rowcount
        if not n:
            raise Erreur("Fiche introuvable.")
        if "nom" in v or "nom2" in v:
            nom = "nom_complet" if t == "coproprietaire" else "nom"
            db.execute(
                f"UPDATE compte SET libelle=(SELECT {nom} FROM {t} WHERE {cle}=?) WHERE numero=(SELECT compte FROM {t} WHERE {cle}=?)",
                (ident, ident),
            )
        return dict(id=ident)
    if t in ("coproprietaire", "fournisseur"):
        dernier = (
            max(
                [int(r[0]) for r in db.execute(f"SELECT numero FROM {t}") if r[0].isdigit()]
                or [20000 if t == "coproprietaire" else 0]
            )
            + 1
        )
        num = str(dernier) if t == "coproprietaire" else f"{dernier:04d}"
        v |= dict(numero=num, compte=("45" + num) if t == "coproprietaire" else f"40{dernier:04d}")
        if un(db, "SELECT 1 FROM compte WHERE numero=?", v["compte"]):
            raise Erreur(f"Le compte {v['compte']} existe déjà.")
        db.execute(
            "INSERT INTO compte(numero,libelle) VALUES(?,?)",
            (v["compte"], v["nom"] + (f" et {v['nom2']}" if v.get("nom2") else "")),
        )
    elif t == "compte":
        num = str(d["valeurs"].get("numero", ""))
        if not re.fullmatch(r"[1-7]\d{5}", num):
            raise Erreur("Un numéro de compte comporte 6 chiffres.")
        if un(db, "SELECT 1 FROM compte WHERE numero=?", num):
            raise Erreur("Ce compte existe déjà.")
        v["numero"] = num
    ident = db.execute(f"INSERT INTO {t}({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values())).lastrowid
    return dict(id=v.get("numero", ident))


def post_supprimer(db, d):
    """Supprime une ligne du carnet, un compte ou une clé qui n'a jamais servi."""
    if d.get("table") == "carnet":
        db.execute("DELETE FROM carnet WHERE id=?", (d["id"],))
    elif d.get("table") == "compte":
        if un(
            db,
            """SELECT 1 FROM ecriture WHERE compte=? UNION SELECT 1 FROM budget WHERE compte=? UNION SELECT 1
            FROM coproprietaire WHERE compte=? UNION SELECT 1 FROM fournisseur WHERE compte=?""",
            *[d["id"]] * 4,
        ):
            raise Erreur("Ce compte est utilisé : il ne peut pas être supprimé.")
        db.execute("DELETE FROM facture_siren WHERE compte=?", (d["id"],))
        db.execute("DELETE FROM compte WHERE numero=?", (d["id"],))
    elif d.get("table") == "cle":
        if any(
            un(db, f"SELECT 1 FROM {t} WHERE cle=?", d["id"])
            for t in (
                "tantieme",
                "budget",
                "ecriture",
                "appel_ligne",
                "cloture_ligne",
                "assemblee",
                "resolution",
                "assemblee_voix",
            )
        ):
            raise Erreur("Cette clé a des tantièmes ou a déjà servi : décochez-la au lieu de la supprimer.")
        db.execute("DELETE FROM budget_doute WHERE cle=?", (d["id"],))
        db.execute("DELETE FROM cle WHERE id=?", (d["id"],))
    else:
        raise Erreur("Suppression impossible.")


def post_tantieme(db, d):
    v = nombre(d["valeur"], "tantièmes")
    if v:
        db.execute(
            "INSERT INTO tantieme VALUES(?,?,?) ON CONFLICT(lot,cle) DO UPDATE SET valeur=excluded.valeur",
            (d["lot"], d["cle"], v),
        )
    else:
        db.execute("DELETE FROM tantieme WHERE lot=? AND cle=?", (d["lot"], d["cle"]))


def post_lot(db, d):
    n = entier(d["numero"], "numéro de lot")
    if n <= 0 or un(db, "SELECT 1 FROM lot WHERE numero=?", n):
        raise Erreur("Ce numéro de lot est invalide ou déjà utilisé.")
    db.execute("INSERT INTO lot(numero,coproprietaire) VALUES(?,?)", (n, _proprietaire(db, d["coproprietaire"])))


def _proprietaire(db, numero):
    """Le numéro choisi, ou celui de la fiche du syndicat des copropriétaires, créée la première fois.

    Ses lots ne sont ni appelés ni comptés dans les votes.
    """
    if numero != SYNDICAT:
        return numero
    fiche = un(db, "SELECT numero FROM coproprietaire WHERE syndicat ORDER BY sortie<>'', numero")
    if not fiche:
        nom = dict(nom="Syndicat des copropriétaires")
        fiche = post_fiche(db, dict(table="coproprietaire", valeurs=nom))["id"]
        db.execute("UPDATE coproprietaire SET syndicat=1 WHERE numero=?", (fiche,))
    return fiche


def post_vente(db, d):
    m.vendre_lot(db, d["lot"], _proprietaire(db, d["acquereur"]), d["date"])
    if d.get("avance") == "syndicat":
        avances.rembourser(db, un(db, "SELECT max(id) FROM mutation"))


def post_annuler_vente(db, d):
    avances.annuler_remboursement(db, int(d["id"]))
    m.annuler_vente(db, int(d["id"]))


def post_date_vente(db, d):
    par_le_syndicat = avances.annuler_remboursement(db, int(d["id"]))
    m.corriger_date_vente(db, int(d["id"]), d["date"])
    if par_le_syndicat:
        avances.rembourser(db, int(d["id"]))


def post_proposition(db, d):
    base.sauvegarder("avant-correction")
    m.appliquer_proposition(db, d["code"])


def post_banque(db, d):
    return dict(numero=creation.ajouter_banque(db, d["libelle"]))


def post_cle_deplacer(db, d):
    m.deplacer_cle(db, entier(d["id"], "clé"), entier(d["sens"], "sens"))
