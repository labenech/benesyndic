"""Enregistrement des étapes de fin d'exercice : eau, contrôle, approbation, arrondis, clôture, relances."""

import base
import courriers
import creation
import metier as m
import releves
from metier import Erreur, un
from web.catalogue import ecarter_courriers
from web.commun import entier, nombre
from web.lectures import texte_banque


def lire_choix_eau(db, d):
    """Relevés et mode de calcul envoyés par la page."""
    rs = [
        dict(lot=r["lot"], ancien=nombre(r["ancien"], "ancien index"), nouveau=nombre(r["nouveau"], "nouvel index"))
        for r in d["releves"]
    ]
    facultatif = lambda k, f: None if d.get(k) is None else f(d[k], k)
    return rs, dict(
        mode=d.get("mode"),
        montant=facultatif("montant", entier),
        m3=facultatif("m3", nombre),
        commun=facultatif("commun", entier),
        abonnement=(
            {int(k): entier(v, "abonnement") for k, v in d.get("abonnement", {}).items()}
            if m.abonnement_separe(db)
            else {}
        ),
    )


def post_gestion_eau(db, d):
    m.choisir_gestion_eau(db, d["choix"])


def post_compteur_eau(db, d):
    """Déclare, ou retire, le compteur d'eau individuel d'un lot."""
    lot, lots = entier(d["lot"], "lot"), m.lots_compteurs(db)
    creation.activer_eau(db, sorted({*lots, lot} if d["present"] else {*lots} - {lot}))


def post_index_eau(db, d):
    nouveau = None if d.get("nouveau") is None else nombre(d["nouveau"], "nouvel index")
    m.noter_index(db, int(d["annee"]), entier(d["lot"], "lot"), nombre(d["ancien"], "ancien index"), nouveau)


def post_eau_calcul(db, d):
    """Prix au m³ et partage, pendant la saisie. N'enregistre rien."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (int(d["annee"]),)).fetchone()
    return m.calculer_eau(db, ex, *lire_choix_eau(db, d))


def post_eau(db, d):
    """Valide les consommations, sans passer d'écriture."""
    return m.enregistrer_eau(db, int(d["annee"]), *lire_choix_eau(db, d))


def post_eau_apercu(db, d):
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (int(d["annee"]),)).fetchone()
    ecritures, calcul = m.ecritures_eau(db, ex)
    return dict(date=ex["fin"], ecritures=ecritures, calcul=calcul)


def post_eau_ecritures(db, d):
    return dict(total=m.valider_eau(db, int(d["annee"])))


def post_eau_annuler(db, d):
    m.annuler_eau(db, int(d["annee"]))
    courriers.ecarter_eau(int(d["annee"]))


def post_facture_eau(db, d):
    m.noter_facture_eau(
        db,
        entier(d["id"], "écriture"),
        None if d.get("m3") is None else nombre(d["m3"], "m³"),
        None if d.get("abonnement") is None else entier(d["abonnement"], "abonnement"),
    )


def post_controle(db, d):
    """Marque des comptes comme vérifiés, avec leur solde du moment, ou retire la marque."""
    if un(db, "SELECT 1 FROM approbation WHERE annee=?", int(d["annee"])):
        raise Erreur("Les comptes de cet exercice sont approuvés : il n'y a plus rien à vérifier.")
    a, soldes = int(d["annee"]), {c["compte"]: c["solde"] for c in m.controler(db, int(d["annee"]))["comptes"]}
    for c in d["comptes"]:
        if c not in soldes:
            raise Erreur("Compte inconnu dans cet exercice.")
        db.execute("DELETE FROM controle WHERE annee=? AND compte=?", (a, c))
        if d["valide"]:
            db.execute("INSERT INTO controle VALUES(?,?,?,?)", (a, c, soldes[c], m.aujourdhui()))


def post_approbation_apercu(db, d):
    """Exercices concernés, et ce qu'il reste à regarder dans chacun. N'enregistre rien."""
    cs = m.a_approuver(db, int(d["annee"]), d.get("seul") is True)
    banque = releves.non_rapprochees(db, [c["exercice"]["annee"] for c in cs])
    return dict(
        exercices=[
            dict(
                annee=c["exercice"]["annee"],
                points=[p["titre"] for p in c["points"] if not p["normal"]]
                + texte_banque(banque[c["exercice"]["annee"]]),
            )
            for c in cs
        ]
    )


def post_approuver(db, d):
    return dict(annees=m.approuver(db, int(d["annee"]), d.get("assemblee") or "", d.get("seul") is True))


def post_annuler_approbation(db, d):
    m.annuler_approbation(db, int(d["annee"]))


def post_transferts(db, d):
    m.passer_transferts(db, int(d["annee"]))


def post_transferts_annuler(db, d):
    m.annuler_transferts(db, int(d["annee"]))


def post_transferts_refuser(db, d):
    m.refuser_transferts(db, int(d["annee"]), d["refuse"] is True)


def post_arrondis_apercu(db, d):
    return dict(ecritures=[l for _, ls in m.ecritures_arrondis(db, int(d["annee"]), d["comptes"]) for l in ls])


def post_arrondis(db, d):
    m.passer_arrondis(db, int(d["annee"]), d["comptes"])


def post_arrondis_annuler(db, d):
    m.annuler_arrondis(db, int(d["annee"]))


def post_arrondis_seuil(db, d):
    v = entier(d["seuil"], "seuil")
    if not 0 < v <= m.SEUIL_MAXI:
        raise Erreur(
            f"Le seuil est compris entre 0,01 € et {m.euros(m.SEUIL_MAXI)} € : au-dessus, un écart n'est plus un arrondi."
        )
    db.execute("INSERT OR REPLACE INTO parametre VALUES('seuil_arrondis',?)", (str(v),))


def post_cloture(db, d):
    base.sauvegarder(f"avant-cloture-{int(d['annee'])}")
    m.cloturer(db, int(d["annee"]), d.get("anticipee") is True)


def post_annuler_cloture(db, d):
    """Annule une clôture, après une copie. Les courriers de la répartition sont mis à part."""
    base.sauvegarder(f"avant-annulation-{int(d['annee'])}")
    finir = (
        ecarter_courriers(db, dict(genre="repartition", annee=int(d["annee"])), "clôture annulée")
        if un(db, "SELECT 1 FROM cloture_solde WHERE annee=?", int(d["annee"]))
        else None
    )
    m.annuler_cloture(db, int(d["annee"]))
    if finir:
        finir()


def post_relance(db, d):
    m.noter_relance(db, m.date_valide(d["date"]), {str(k): entier(v, "niveau") for k, v in d["niveaux"].items()})
