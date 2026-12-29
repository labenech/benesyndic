"""Dépenses par budget, et suivi de la TVA."""

import collections

from comptabilite.eau import est_transfert_eau
from comptabilite.ecritures import mouvements_exercice
from comptabilite.outils import Erreur, lignes, reglage, repartir, un
from comptabilite.repartition import calculer_repartition


def suivi_tva(db, annee):
    """Vrai si la copropriété suit la TVA pour cet exercice."""
    depuis = un(db, "SELECT valeur FROM parametre WHERE nom='tva_depuis'") or ""
    return depuis.isdigit() and annee >= int(depuis)


def depenses_par_budget(db, ex):
    """Dépenses de l'exercice, à comparer au budget : l'eau reste sur le compte et la clé de ses factures, ceux du budget,
    même quand elle est ensuite répartie selon les compteurs."""
    return [e for e in mouvements_exercice(db, ex, "6") if not est_transfert_eau(db, e)]


def verifier_tva(tva, montant):
    """Au-delà de 20 % du prix hors taxe, l'écran demande une confirmation : c'est juste quand une remise n'est pas
    soumise à la TVA.
    """
    if tva is not None and (
        isinstance(tva, bool) or not isinstance(tva, int) or tva < 0 or (tva and tva >= abs(montant))
    ):
        raise Erreur("La TVA doit être inférieure au montant TTC.")


def saisir_tva(db, ident, tva):
    """Renseigne la TVA d'une dépense. Aucun compte ne change : c'est permis aussi dans un exercice clôturé."""
    e = db.execute(
        "SELECT * FROM ecriture WHERE id=? AND substr(compte,1,1)='6' AND journal<>'RP'", (ident,)
    ).fetchone()
    if not e or est_transfert_eau(db, e):
        raise Erreur("Cette ligne n'est pas une dépense.")
    verifier_tva(tva, e["debit"] - e["credit"])
    db.execute("UPDATE ecriture SET tva=? WHERE id=?", (tva, ident))


def depenses_tva(db, ex):
    """TVA de chaque ligne de dépense {id: centimes, ou None si elle n'est pas renseignée}.

    La TVA de l'eau suit les factures d'eau quand elles passent sur la clé des consommations, au prorata des montants.
    """
    compte_eau, par_ligne, eau, sorties, entrees = (
        reglage(db, "compte_eau"),
        {},
        collections.defaultdict(lambda: [0, 0]),
        [],
        {},
    )
    for e in mouvements_exercice(db, ex, "6"):
        montant = e["debit"] - e["credit"]
        if not est_transfert_eau(db, e):
            par_ligne[e["id"]] = None if e["tva"] is None else e["tva"] * (1 if montant > 0 else -1)
            if e["compte"] == compte_eau:
                eau[e["cle"]][0] += montant
                eau[e["cle"]][1] += par_ligne[e["id"]] or 0
        elif e["compte"] == compte_eau:
            sorties.append((e["id"], e["cle"], montant))
        else:
            entrees[e["id"]] = montant
    for ident, cle, montant in sorties:
        ttc, tva = eau[cle]
        par_ligne[ident] = round(tva * montant / ttc) if ttc else 0
    transferee = -sum(par_ligne[s[0]] for s in sorties)
    par_ligne |= repartir(transferee, entrees) if transferee and entrees else dict.fromkeys(entrees, 0)
    return par_ligne


def quote_parts_tva(db, annee):
    """Part de chaque copropriétaire dans les dépenses et dans leur TVA, clé par clé."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    detail, projet, avis = lignes(db, "SELECT * FROM cloture_ligne WHERE annee=?", annee), False, []
    if not detail:
        if ex["cloture_le"]:
            raise Erreur(
                f"La répartition {annee} vient de la reprise : la part de TVA de chacun ne peut pas être calculée."
            )
        r = calculer_repartition(db, annee)
        if r["problemes"]:
            raise Erreur(" ".join(r["problemes"]))
        detail, projet, avis = r["detail"], True, r["avertissements"]
    par_ligne, par_cle, connues = depenses_tva(db, ex), collections.defaultdict(int), set()
    for e in mouvements_exercice(db, ex, "6"):
        par_cle[e["cle"]] += par_ligne[e["id"]] or 0
        if par_ligne[e["id"]] is not None:
            connues.add(e["cle"])
    res = []
    for cle in sorted({d["cle"] for d in detail}):
        ds, tva = [d for d in detail if d["cle"] == cle], par_cle.get(cle, 0)
        parts = repartir(tva, {d["coproprietaire"]: d["base"] for d in ds}) if tva else {}
        res += [
            dict(
                coproprietaire=d["coproprietaire"],
                cle=cle,
                depenses=d["a_repartir"],
                tva_depenses=tva,
                montant=d["montant"],
                tva=parts.get(d["coproprietaire"], 0),
                tva_connue=cle in connues,
            )
            for d in ds
        ]
    return dict(detail=res, projet=projet, manquantes=list(par_ligne.values()).count(None), avertissements=avis)
