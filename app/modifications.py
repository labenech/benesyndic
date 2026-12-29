"""Corrections d'écritures déjà enregistrées, et historique de toutes les modifications faites à la main, pour
pouvoir les annuler.
"""

import datetime
import json

import metier as m
from metier import Erreur, lignes, un

ECRITURE, UTILITAIRES = "ecriture", "utilitaires"


def colonnes(db, table):
    """Colonnes enregistrées de la table ; celles que la base calcule elle-même ne se modifient pas."""
    return [r["name"] for r in db.execute(f'PRAGMA table_xinfo("{table}")') if not r["hidden"]]


def rangee(db, table, ident):
    """La ligne telle qu'elle est enregistrée, ou None. ident : son numéro interne, qui existe pour toutes les
    tables.
    """
    r = db.execute(f'SELECT {",".join(colonnes(db, table))} FROM "{table}" WHERE rowid=?', (ident,)).fetchone()
    return dict(r) if r else None


def nouveau_groupe(db):
    return (un(db, "SELECT max(groupe) FROM modification") or 0) + 1


def noter(db, groupe, table, ident, avant, apres, origine):
    """Garde l'ancienne et la nouvelle valeur d'une ligne. avant vide : ligne ajoutée ; apres vide : ligne supprimée."""
    j = lambda r: None if r is None else json.dumps(r, ensure_ascii=False)
    db.execute(
        "INSERT INTO modification(groupe,le,tbl,ligne,avant,apres,origine) VALUES(?,?,?,?,?,?,?)",
        (groupe, f"{datetime.datetime.now():%Y-%m-%d %H:%M}", table, ident, j(avant), j(apres), origine),
    )


def _numero(db, table):
    """Colonne qui sert aussi de numéro interne, par exemple « id », ou None."""
    clefs = [r for r in db.execute(f'PRAGMA table_xinfo("{table}")') if r["pk"]]
    return clefs[0]["name"] if len(clefs) == 1 and clefs[0]["type"] == "INTEGER" else None


def ecrire(db, table, ident, valeurs):
    """Met une ligne dans l'état voulu : la crée, la modifie ou la supprime (valeurs None).

    Renvoie son numéro interne.
    """
    if valeurs is None:
        db.execute(f'DELETE FROM "{table}" WHERE rowid=?', (ident,))
        return ident
    numero = _numero(db, table)
    if ident is not None and rangee(db, table, ident) is not None:
        db.execute(
            f'UPDATE "{table}" SET {",".join(c + "=?" for c in valeurs)} WHERE rowid=?', (*valeurs.values(), ident)
        )
        return valeurs.get(numero, ident) if numero else ident
    if ident is not None and not numero:  # une ligne remise reprend son numéro interne
        valeurs = dict(rowid=ident) | valeurs
    return db.execute(
        f'INSERT INTO "{table}"({",".join(valeurs)}) VALUES({",".join("?" * len(valeurs))})', tuple(valeurs.values())
    ).lastrowid


def historique(db, limite=200):
    """Changements faits par l'application ou par la page « Utilitaires », les plus récents d'abord."""
    res = {}
    for r in lignes(
        db,
        """SELECT * FROM modification
        WHERE groupe IN (SELECT DISTINCT groupe FROM modification ORDER BY groupe DESC LIMIT ?)
        ORDER BY groupe DESC, id""",
        limite,
    ):
        g = res.setdefault(
            r["groupe"],
            dict(groupe=r["groupe"], le=r["le"], origine=r["origine"], annulee_le=r["annulee_le"], lignes=[]),
        )
        g["lignes"].append(
            dict(
                table=r["tbl"],
                ligne=r["ligne"],
                avant=json.loads(r["avant"] or "null"),
                apres=json.loads(r["apres"] or "null"),
            )
        )
    return list(res.values())


def annuler(db, groupe):
    """Remet les anciennes valeurs, à condition que rien n'ait changé depuis.

    Renvoie les lignes touchées [(table, avant, apres)].
    """
    ls = lignes(db, "SELECT * FROM modification WHERE groupe=? AND annulee_le IS NULL ORDER BY id DESC", groupe)
    if not ls:
        raise Erreur("Cette modification est introuvable ou déjà annulée.")
    touchees = []
    for r in ls:
        avant, apres = json.loads(r["avant"] or "null"), json.loads(r["apres"] or "null")
        actuelle = rangee(db, r["tbl"], r["ligne"])
        # Une colonne ajoutée par une mise à jour n'était pas dans l'historique : elle ne compte pas.
        if (
            (actuelle is None) != (apres is None)
            or apres is not None
            and any(actuelle.get(c) != v for c, v in apres.items())
        ):
            raise Erreur(
                "La ligne a changé depuis cette modification : annulez d'abord les plus récentes, ou corrigez-la directement."
            )
        ecrire(db, r["tbl"], r["ligne"], avant)
        touchees.append((r["tbl"], apres, avant))
    db.execute(
        "UPDATE modification SET annulee_le=? WHERE groupe=?", (f"{datetime.datetime.now():%Y-%m-%d %H:%M}", groupe)
    )
    return touchees


# --- Modifier une écriture --------------------------------------------------------------


def _refus(db, ls):
    """Pourquoi cette pièce ne se modifie pas ici, ou None."""
    if ls[0]["piece"] is None:
        return "Cette écriture vient d'une clôture ou de l'ancien logiciel, sans numéro de pièce. En dernier recours, passez par « Utilitaires »."
    if un(db, "SELECT 1 FROM appel WHERE piece=?", ls[0]["piece"]):
        return "Cette écriture vient d'un appel de fonds : annulez l'appel dans « Appels de fonds », puis refaites-le."
    if ls[0]["journal"] == "AN":
        return "Cette écriture donne les soldes de départ : corrigez-les dans « Soldes de départ », ou dans « Utilitaires »."
    try:
        m.exiger_ouvert(db, ls[0]["date"])
    except Erreur as e:
        return f"{e} En dernier recours, passez par « Utilitaires »."


def _cle_modifiable(ls):
    return len({l["cle"] for l in ls}) == 1 and any(l["compte"][:1] in "67" for l in ls)


def _piece(db, ident):
    e = db.execute("SELECT * FROM ecriture WHERE id=?", (ident,)).fetchone()
    if not e:
        raise Erreur("Écriture introuvable.")
    return dict(e), (
        [dict(e)] if e["piece"] is None else lignes(db, "SELECT * FROM ecriture WHERE piece=? ORDER BY id", e["piece"])
    )


def piece(db, ident):
    """La pièce d'une écriture, et ce qu'on peut y changer."""
    e, ls = _piece(db, ident)
    rapprochee = un(
        db, f"SELECT 1 FROM releve_lien WHERE ecriture IN ({','.join('?' * len(ls))})", *(l["id"] for l in ls)
    )
    return dict(
        ecriture=e,
        lignes=ls,
        refus=_refus(db, ls),
        cle_modifiable=_cle_modifiable(ls),
        rapprochee=bool(rapprochee or any(l["releve"] for l in ls)),
    )


def modifier_piece(db, ident, date, libelle, reference, cle=None):
    """Change la date, le libellé, la référence ou la clé d'une pièce.

    Les montants, le PDF joint et le rapprochement restent.
    """
    e, ls = _piece(db, ident)
    if refus := _refus(db, ls):
        raise Erreur(refus)
    m.exiger_ouvert(db, date)
    libelle, reference = libelle.strip(), reference.strip()
    if not libelle:
        raise Erreur("Le libellé est obligatoire.")
    if cle is not None and cle != e["cle"]:
        if not _cle_modifiable(ls):
            raise Erreur("La clé de cette écriture ne peut pas être changée ici.")
        for l in ls:
            m.exiger_cle(db, l["compte"], cle)
    groupe = nouveau_groupe(db)
    for l in ls:
        avant = rangee(db, "ecriture", l["id"])
        # Une pièce peut porter un libellé différent sur chaque ligne : seul celui qui est affiché change.
        apres = avant | dict(
            date=date,
            reference=reference if l["reference"] == e["reference"] else l["reference"],
            libelle=libelle if l["libelle"] == e["libelle"] else l["libelle"],
            cle=l["cle"] if cle is None else cle,
        )
        if apres != avant:
            ecrire(db, "ecriture", l["id"], apres)
            noter(db, groupe, "ecriture", l["id"], avant, apres, ECRITURE)


def date_de_la_banque(db, ligne, ident):
    """Donne à une pièce la date de l'opération bancaire qui lui correspond, dans le même exercice."""
    date = un(db, "SELECT date FROM releve_ligne WHERE id=?", ligne)
    e, _ = _piece(db, ident)
    if not date:
        raise Erreur("Opération introuvable.")
    if m.exercice_de(db, date)["annee"] != m.exercice_de(db, e["date"])["annee"]:
        raise Erreur(
            "La date de la banque est dans un autre exercice : modifiez l'écriture vous-même si c'est bien voulu."
        )
    modifier_piece(db, ident, date, e["libelle"], e["reference"] or "")
