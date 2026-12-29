"""Vente en cours d'exercice : la différence de charges passe du vendeur à l'acquéreur."""

import collections

from comptabilite.ecritures import supprimer_piece, virement
from comptabilite.lots import poids_lots, proprietaires
from comptabilite.outils import Erreur, exiger_ouvert, lignes, repartir, un


def _difference_par_lot(db, annee, copro, siens):
    """Charges moins provisions de chaque lot d'un copropriétaire qui n'en a vendu qu'une partie.

    Les charges ont été gardées par clé à la clôture : elles sont réparties à nouveau entre ses seuls lots.
    """
    res = dict.fromkeys(siens, 0)
    for x in lignes(db, "SELECT * FROM cloture_ligne WHERE annee=? AND coproprietaire=?", annee, copro):
        poids = {l: p for l, p in poids_lots(db, x["cle"], annee).items() if l in res and p}
        if abs(sum(poids.values()) - x["base"]) > 0.001:
            raise Erreur("les tantièmes ou les ventes ont changé depuis la clôture")
        for l, v in repartir(x["montant"], poids).items():
            res[l] += v
    appele = _appele(db, annee, copro)
    for a in lignes(
        db,
        """SELECT l.lot, sum(l.montant) v FROM appel a JOIN appel_ligne l ON l.appel=a.id
        JOIN exercice x ON a.date BETWEEN x.debut AND x.fin
        WHERE x.annee=? AND substr(l.compte,1,2)='70' GROUP BY l.lot""",
        annee,
    ):
        if a["lot"] in res:
            res[a["lot"]] -= a["v"]
            appele -= a["v"]
    if appele:
        raise Erreur("le détail des appels par lot manque")
    return res


def _appele(db, annee, copro):
    return un(db, "SELECT appele FROM cloture_solde WHERE annee=? AND coproprietaire=?", annee, copro) or 0


def transferts(db, annee):
    """Différences entre charges et provisions à passer du vendeur à l'acquéreur (décret du 17 mars 1967, art. 6-2, 3°).

    La répartition est faite au nom du propriétaire à la fin de l'exercice. La différence revient à celui qui est
    copropriétaire le jour où l'assemblée approuve les comptes. Seule cette différence change de compte, jamais les
    impayés du vendeur.
    """
    faits = lignes(
        db, "SELECT e.* FROM ecriture e JOIN transfert t ON t.ecriture=e.id WHERE t.annee=? ORDER BY e.id", annee
    )
    res = dict(date="", a_passer=[], problemes=[], refuse=False, faits=faits)
    r = db.execute(
        """SELECT a.assemblee, a.sans_transfert, x.fin FROM approbation a JOIN exercice x ON x.annee=a.annee
        WHERE a.annee=? AND EXISTS(SELECT 1 FROM mutation WHERE date>x.fin)
        AND EXISTS(SELECT 1 FROM cloture_solde WHERE annee=x.annee)""",
        (annee,),
    ).fetchone()
    if faits or not r:
        return res
    res |= dict(date=r["assemblee"], refuse=bool(r["sans_transfert"]))
    if not r["assemblee"]:
        if not res["refuse"]:
            res["problemes"].append(
                "Un lot a été vendu après la fin de l'exercice, et la date de l'assemblée n'est pas connue. Annulez"
                " l'approbation, puis approuvez les comptes avec cette date."
            )
        return res
    avant, apres = proprietaires(db, r["fin"]), proprietaires(db, r["assemblee"])
    noms = {c["numero"]: c for c in lignes(db, "SELECT * FROM coproprietaire")}
    for vendeur in sorted({avant[l] for l in avant if avant[l] != apres[l]}):
        siens = [l for l in avant if avant[l] == vendeur]
        par_acquereur = collections.defaultdict(lambda: [[], 0])
        if len({apres[l] for l in siens}) == 1:  # tout est passé à la même personne
            charges = un(
                db, "SELECT sum(montant) FROM cloture_ligne WHERE annee=? AND coproprietaire=?", annee, vendeur
            )
            par_acquereur[apres[siens[0]]] = [siens, (charges or 0) - _appele(db, annee, vendeur)]
        else:
            try:
                parts = _difference_par_lot(db, annee, vendeur, siens)
            except Erreur as e:
                res["problemes"].append(
                    f"{noms[vendeur]['nom_complet']} : la part de chaque lot vendu ne peut pas être retrouvée ({e})."
                    " Passez cette différence à la main."
                )
                continue
            for lot, v in parts.items():
                if apres[lot] != vendeur:
                    par_acquereur[apres[lot]][0].append(lot)
                    par_acquereur[apres[lot]][1] += v
        for acquereur, (lots, montant) in sorted(par_acquereur.items()):
            if noms[acquereur]["syndicat"]:
                res["problemes"].append(
                    f"Lot {', '.join(map(str, sorted(lots)))} : il appartient au syndicat des copropriétaires."
                    " Passez cette différence à la main s'il y a lieu."
                )
            elif montant:
                res["a_passer"].append(
                    dict(
                        vendeur=vendeur,
                        acquereur=acquereur,
                        compte_vendeur=noms[vendeur]["compte"],
                        compte_acquereur=noms[acquereur]["compte"],
                        lots=sorted(lots),
                        montant=montant,
                    )
                )
    return res


def passer_transferts(db, annee):
    """Enregistre les différences proposées, à la date de l'assemblée."""
    t = transferts(db, annee)
    if not t["a_passer"]:
        raise Erreur("Il n'y a pas de différence à passer à un acquéreur.")
    for x in t["a_passer"]:
        lib = f"Différence de charges {annee}, lot{'s' if len(x['lots']) > 1 else ''} {', '.join(map(str, x['lots']))}"
        piece = virement(
            db,
            t["date"],
            "OD",
            lib,
            *(
                (x["compte_acquereur"], x["compte_vendeur"])
                if x["montant"] > 0
                else (x["compte_vendeur"], x["compte_acquereur"])
            ),
            abs(x["montant"]),
        )
        db.execute("INSERT INTO transfert SELECT id, ? FROM ecriture WHERE piece=?", (annee, piece))


def refuser_transferts(db, annee, refuse):
    db.execute("UPDATE approbation SET sans_transfert=? WHERE annee=?", (int(refuse), annee))


def retirer_transferts(db, annee):
    """Supprime les écritures passées du vendeur à l'acquéreur."""
    for r in lignes(
        db, "SELECT DISTINCT e.piece, e.date FROM ecriture e JOIN transfert t ON t.ecriture=e.id WHERE t.annee=?", annee
    ):
        exiger_ouvert(db, r["date"])
        supprimer_piece(db, r["piece"])


def annuler_transferts(db, annee):
    """Annule les écritures passées : elles sont proposées à nouveau."""
    if not un(db, "SELECT 1 FROM transfert WHERE annee=?", annee):
        raise Erreur("Aucune écriture à annuler.")
    retirer_transferts(db, annee)
