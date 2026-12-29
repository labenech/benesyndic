"""Sommes dues par les copropriétaires et relances."""

from comptabilite.ecritures import solde
from comptabilite.outils import Erreur, lignes, un


def impayes(db, compte, date="9999-12-31", credit=0, cloture="9999-12-31"):
    """Dettes restantes, les règlements soldant d'abord les plus anciennes. credit : règlement pas encore enregistré à compter en plus.
    cloture : les écritures de clôture passées après cette date sont ignorées."""
    dettes = []
    for e in lignes(
        db,
        """SELECT id, date, libelle, debit, credit FROM ecriture WHERE compte=? AND date<=?
        AND NOT (journal='RP' AND date>?) ORDER BY date, id""",
        compte,
        date,
        cloture,
    ):
        net = e["debit"] - e["credit"]
        if net > 0:
            dettes.append([e["date"], e["libelle"], net, e["id"]])
        else:
            credit -= net
    res = []
    for d, l, m, ident in dettes:
        pris = min(m, credit)
        credit -= pris
        if m > pris:
            res.append(dict(date=d, libelle=l, montant=m, reste=m - pris, ecriture=ident))
    return res


NIVEAUX = {1: "Rappel de règlement", 2: "Deuxième relance", 3: "Mise en demeure de payer"}


def reste_relance(db, compte, date):
    """Ce qui reste dû aujourd'hui sur les sommes relancées à cette date. La clôture remplace les appels par la répartition :
    ce n'est pas un règlement, elle ne solde donc pas une relance, sauf si le compte ne doit plus rien."""
    du = sum(x["reste"] for x in impayes(db, compte, cloture=date) if x["date"] <= date)
    return min(du, max(solde(db, compte), 0))


def relances(db):
    """Toutes les relances, les plus récentes d'abord, avec ce qui en reste dû."""
    return [
        r | dict(reste=reste_relance(db, r["compte"], r["date"]))
        for r in lignes(
            db,
            """SELECT r.*, c.nom_complet nom, c.compte FROM relance r
            JOIN coproprietaire c ON c.numero=r.coproprietaire ORDER BY r.date DESC, r.id DESC""",
        )
    ]


def niveau_propose(rs, copro, date):
    """Niveau suivant de la dernière relance encore impayée ; le même si elle est du jour, un rappel s'il n'y en a
    pas.
    """
    r = next((r for r in rs if r["coproprietaire"] == copro and r["reste"] > 0), None)
    return 1 if not r else r["niveau"] if r["date"] == date else min(r["niveau"] + 1, 3)


def noter_relance(db, date, niveaux):
    """Garde la trace des relances : {copropriétaire: niveau}."""
    for num, niveau in niveaux.items():
        c = un(db, "SELECT compte FROM coproprietaire WHERE numero=?", num)
        if not c or niveau not in NIVEAUX:
            raise Erreur("Relance inconnue.")
        # Un courrier imprimé puis envoyé par mail le même jour reste une seule relance.
        db.execute("DELETE FROM relance WHERE date=? AND coproprietaire=? AND niveau=?", (date, num, niveau))
        db.execute(
            "INSERT INTO relance(date,coproprietaire,niveau,montant) VALUES(?,?,?,?)",
            (date, num, niveau, sum(x["reste"] for x in impayes(db, c, date))),
        )
