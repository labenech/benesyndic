"""Répartition des charges de l'exercice, clôture et ouverture."""

import collections
import datetime

from comptabilite.arrondis import arrondis
from comptabilite.eau import abonnement_eau, choix_eau, eau_validee, gestion_eau
from comptabilite.ecritures import mouvements_exercice, passer, propositions, supprimer_piece
from comptabilite.lots import CLE_EAU, poids_lots, proprietaires
from comptabilite.outils import (
    Erreur,
    aujourdhui,
    date_fr,
    euros,
    exiger_ouvert,
    fin_exercice,
    lignes,
    reglage,
    repartir,
    un,
)
from comptabilite.transferts import retirer_transferts

PROVISIONS = "70"  # comptes des provisions appelées aux copropriétaires


def _charges_par_cle(db, ex):
    """Charges de l'exercice, moins les produits qui ne sont pas des provisions.

    Renvoie {clé: montant}, {clé: part récupérable} et {compte: montant}.
    """
    charges, recup, par_compte = (collections.defaultdict(int) for _ in range(3))
    for e in mouvements_exercice(db, ex, "6") + mouvements_exercice(db, ex, "7"):
        if e["compte"].startswith(PROVISIONS):
            continue
        montant = e["debit"] - e["credit"]
        charges[e["cle"]] += montant
        recup[e["cle"]] += montant * e["recuperable"] / 100
        par_compte[e["compte"]] += montant
    return charges, recup, par_compte


def _parts(db, annee, charges, recup, proprio, problemes):
    """Part de chaque copropriétaire dans chaque clé. Les lots d'un même copropriétaire sont réunis."""
    detail = []
    for cle, montant in sorted(charges.items()):
        if not montant:
            continue
        try:
            poids = {k: v for k, v in poids_lots(db, cle, annee).items() if v}
            parts = repartir(montant, poids)
            recuperables = repartir(round(recup[cle]), poids)
        except Erreur as e:
            problemes.append(f"Clé {cle} : {e}")
            continue
        total, reunis = sum(poids.values()), {}
        for lot in parts:
            x = reunis.setdefault(proprio[lot], dict(base=0, montant=0, recuperable=0))
            x["base"] += poids[lot]
            x["montant"] += parts[lot]
            x["recuperable"] += recuperables[lot]
        for copro, x in sorted(reunis.items()):
            detail.append(dict(coproprietaire=copro, cle=cle, a_repartir=montant, total=total, **x))
    return detail


def _provisions_appelees(db, ex, proprio, problemes):
    """Provisions appelées à chacun : {copropriétaire: montant}.

    La régularisation revient au propriétaire du lot à la fin de l'exercice, même si le vendeur a payé les appels.
    """
    appele, pieces = collections.defaultdict(int), set()
    for a in lignes(
        db,
        """SELECT a.piece, l.lot, l.montant FROM appel a JOIN appel_ligne l ON l.appel=a.id
        WHERE a.date BETWEEN ? AND ? AND substr(l.compte,1,2)='70'""",
        ex["debut"],
        ex["fin"],
    ):
        pieces.add(a["piece"])
        appele[proprio[a["lot"]]] += a["montant"]
    # Appels sans détail par lot, saisis avant l'application : ils sont au nom d'un copropriétaire.
    numeros = {r["compte"]: r["numero"] for r in lignes(db, "SELECT numero, compte FROM coproprietaire")}
    actuels = set(proprio.values())
    for e in lignes(
        db,
        """SELECT piece, compte, debit-credit m FROM ecriture WHERE date BETWEEN ? AND ? AND journal<>'RP'
        AND substr(contrepartie,1,2)='70' AND substr(compte,1,2)='45'""",
        ex["debut"],
        ex["fin"],
    ):
        if e["piece"] in pieces:
            continue
        copro = numeros[e["compte"]]
        if copro not in actuels:
            acquereurs = lignes(
                db,
                "SELECT DISTINCT acquereur FROM mutation WHERE vendeur=? AND date BETWEEN ? AND ?",
                copro,
                ex["debut"],
                ex["fin"],
            )
            if len(acquereurs) != 1:
                problemes.append(
                    f"Le copropriétaire {copro} a reçu des appels mais n'a plus de lot :"
                    " enregistrez la vente de ses lots."
                )
                continue
            copro = acquereurs[0]["acquereur"]
        appele[copro] += e["m"]
    return appele


def _alerte_eau(db, ex):
    """Eau encore répartie aux tantièmes alors que les compteurs devraient servir, ou rien."""
    annee = ex["annee"]
    if ex["cloture_le"] or gestion_eau(db) != "compteurs" or not un(db, "SELECT 1 FROM cle WHERE id=?", CLE_EAU):
        return []
    reste = un(
        db,
        """SELECT coalesce(sum(debit-credit),0) FROM ecriture
        WHERE compte=? AND journal<>'RP' AND date BETWEEN ? AND ?""",
        reglage(db, "compte_eau"),
        ex["debut"],
        ex["fin"],
    )
    # L'abonnement et la part commune sont laissés exprès sur leur clé.
    choix = choix_eau(db, annee)
    reste -= sum(abonnement_eau(db, annee).values()) + sum(choix["communs"].values() if choix else [])
    if not reste:
        return []
    if eau_validee(db, ex):
        suite = "les factures ont changé. Dans « Relevés d'eau », annulez les écritures, puis validez-les à nouveau."
    elif un(db, "SELECT 1 FROM releve_eau WHERE annee=?", annee):
        suite = "validez les écritures dans « Relevés d'eau »."
    else:
        suite = "faites d'abord le relevé des compteurs."
    return [f"{euros(reste)} € d'eau restent répartis aux tantièmes : {suite}"]


def _alertes_ventes(db, ex, noms):
    """Lots vendus depuis la fin de l'exercice, tant que ses comptes ne sont pas approuvés."""
    annee = ex["annee"]
    if un(db, "SELECT 1 FROM approbation WHERE annee=?", annee):
        return []
    if ex["cloture_le"] and not un(db, "SELECT 1 FROM cloture_solde WHERE annee=?", annee):
        return []
    return [
        f"Le lot {v['lot']} a été vendu le {date_fr(v['date'])}, après la fin de l'exercice. La répartition reste au"
        f" nom de {noms[v['vendeur']]['nom_complet']}. Si la vente précède l'assemblée qui approuve les comptes, la"
        f" différence entre charges et provisions revient à {noms[v['acquereur']]['nom_complet']} : l'écriture sera"
        " proposée dans « Contrôle des exercices », à l'approbation."
        for v in lignes(db, "SELECT * FROM mutation WHERE date>? ORDER BY date, id", ex["fin"])
    ]


def calculer_repartition(db, annee):
    """Répartition des charges d'un exercice, sans rien enregistrer.

    « problemes » empêche la clôture, « avertissements » non.
    """
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    problemes, avertissements, proprio = [], [], proprietaires(db, ex["fin"])
    charges, recup, par_compte = _charges_par_cle(db, ex)
    if charges.pop(0, 0):
        problemes.append("Des charges n'ont pas de clé de répartition : complétez-les avant de clôturer.")
    detail = _parts(db, annee, charges, recup, proprio, problemes)

    appele, provisions = _provisions_appelees(db, ex, proprio, problemes), collections.defaultdict(int)
    for e in mouvements_exercice(db, ex, "7"):
        if e["compte"].startswith(PROVISIONS):
            provisions[e["compte"]] += e["credit"] - e["debit"]
    ecart = sum(provisions.values()) - sum(appele.values())
    if ecart and not problemes:
        (avertissements if abs(ecart) <= 100 else problemes).append(
            f"Écart de {euros(ecart)} € entre les appels crédités et les sommes appelées aux copropriétaires."
        )
    noms = {r["numero"]: r for r in lignes(db, "SELECT * FROM coproprietaire")}
    avertissements += _alerte_eau(db, ex) + _alertes_ventes(db, ex, noms)

    charges_de, copros = collections.defaultdict(int), []
    for d in detail:
        charges_de[d["coproprietaire"]] += d["montant"]
    for c in sorted(set(charges_de) | set(appele)):
        avant = un(
            db,
            """SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND date<=?
            AND NOT(journal='RP' AND date BETWEEN ? AND ?)""",
            noms[c]["compte"],
            ex["fin"],
            ex["debut"],
            ex["fin"],
        )
        copros.append(
            dict(
                coproprietaire=c,
                nom=noms[c]["nom_complet"],
                compte=noms[c]["compte"],
                charges=charges_de[c],
                appele=appele[c],
                solde_avant=avant,
                solde_apres=avant - appele[c] + charges_de[c],
            )
        )
    return dict(
        annee=annee,
        debut=ex["debut"],
        fin=ex["fin"],
        cloture_le=ex["cloture_le"],
        detail=detail,
        copros=copros,
        charges=sum(charges.values()),
        appele=sum(appele.values()),
        par_compte=dict(par_compte),
        provisions=dict(provisions),
        ecart=ecart,
        problemes=list(dict.fromkeys(problemes)),
        avertissements=avertissements,
    )


def cloturer(db, annee, anticipee=False):
    """anticipee : l'utilisateur a confirmé que les comptes sont prêts, avant le dernier jour de l'exercice."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex or ex["cloture_le"]:
        raise Erreur("Cet exercice n'existe pas ou est déjà clôturé.")
    if un(db, "SELECT 1 FROM exercice WHERE annee<? AND cloture_le IS NULL", annee):
        raise Erreur("Un exercice antérieur n'est pas clôturé.")
    if ex["fin"] >= aujourdhui() and not anticipee:
        raise Erreur(
            f"L'exercice {annee} se termine le {date_fr(ex['fin'])} : confirmez que les comptes sont prêts pour le clôturer dès maintenant."
        )
    r = calculer_repartition(db, annee)
    if r["problemes"]:
        raise Erreur(" ".join(r["problemes"]))
    signe = lambda compte, m, lib, contre="": dict(
        compte=compte, contrepartie=contre, libelle=lib, debit=max(m, 0), credit=max(-m, 0)
    )
    mouv = [signe(c, m, "Annulation des appels") for c, m in sorted(r["provisions"].items())]
    for c in r["copros"]:
        mouv.append(signe(c["compte"], -c["appele"], "Annulation des appels", reglage(db, "compte_appel")))
        mouv.append(signe(c["compte"], c["charges"], "Régularisation des charges"))
    mouv += [signe(c, -m, "Régularisation des charges") for c, m in sorted(r["par_compte"].items())]
    if r["ecart"]:
        mouv.append(signe(reglage(db, "compte_attente"), -r["ecart"], "Arrondi des appels"))
    passer(db, ex["fin"], "RP", mouv)
    for d in r["detail"]:
        db.execute(
            "INSERT INTO cloture_ligne VALUES(?,?,?,?,?,?,?,?)",
            (
                annee,
                d["coproprietaire"],
                d["cle"],
                d["a_repartir"],
                d["total"],
                d["base"],
                d["montant"],
                d["recuperable"],
            ),
        )
    for c in r["copros"]:
        db.execute(
            "INSERT INTO cloture_solde VALUES(?,?,?,?)", (annee, c["coproprietaire"], c["appele"], c["solde_avant"])
        )
    db.execute("UPDATE exercice SET cloture_le=? WHERE annee=?", (aujourdhui(), annee))
    debut = (datetime.date.fromisoformat(ex["fin"]) + datetime.timedelta(days=1)).isoformat()
    db.execute("INSERT OR IGNORE INTO exercice VALUES(?,?,?,NULL)", (annee + 1, debut, fin_exercice(debut)))


def rappels_cloture(db, annee):
    """Ce qui peut encore manquer dans les comptes avant une clôture. Ce sont des rappels, pas des blocages."""
    ex, res = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone(), [
        "dernières factures et derniers règlements de l'exercice",
        "frais bancaires et intérêts du livret, souvent versés en fin d'année",
    ]
    if not mouvements_exercice(db, ex, "6"):
        res.insert(0, f"aucune dépense n'est enregistrée pour {annee}")
    for r in lignes(
        db,
        """SELECT c.libelle, max(e.date) d FROM ecriture e JOIN compte c ON c.numero=e.compte
        WHERE e.compte LIKE '51%' AND e.date BETWEEN ? AND ? GROUP BY e.compte""",
        ex["debut"],
        ex["fin"],
    ):
        res.append(f"mouvements de {r['libelle']} après le {date_fr(r['d'])}, date de la dernière écriture")
    a = arrondis(db, annee)
    if not a["faites"] and (a["desequilibre"] or any(c["propose"] for c in a["comptes"])):
        res.append("arrondis à solder, plus haut sur cette page")
    n = len(propositions(db))
    if n:
        res.append(
            f"{n} correction{'s' if n > 1 else ''} proposée{'s' if n > 1 else ''} dans « Contrôle des exercices »"
        )
    return res


def annuler_cloture(db, annee):
    """Rouvre le dernier exercice clôturé et retire ses écritures de répartition."""
    if annee != un(db, "SELECT max(annee) FROM exercice WHERE cloture_le IS NOT NULL"):
        raise Erreur("Seule la dernière clôture peut être annulée.")
    if un(db, "SELECT 1 FROM approbation WHERE annee=?", annee):
        raise Erreur(
            f"Les comptes {annee} sont approuvés en assemblée générale. Annulez d'abord l'approbation dans « Contrôle des exercices »."
        )
    if not un(db, "SELECT 1 FROM cloture_solde WHERE annee=?", annee):
        raise Erreur("Cette clôture vient de la reprise : elle ne peut pas être annulée ici.")
    retirer_transferts(db, annee)
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    db.execute("DELETE FROM ecriture WHERE journal='RP' AND date BETWEEN ? AND ?", (ex["debut"], ex["fin"]))
    db.execute("DELETE FROM cloture_ligne WHERE annee=?", (annee,))
    db.execute("DELETE FROM cloture_solde WHERE annee=?", (annee,))
    db.execute("UPDATE exercice SET cloture_le=NULL WHERE annee=?", (annee,))


def ouvrir_exercice_courant(db):
    """Permet de saisir l'année nouvelle avant la clôture de la précédente."""
    while True:
        ex = db.execute("SELECT * FROM exercice ORDER BY annee DESC LIMIT 1").fetchone()
        if ex["fin"] >= aujourdhui():
            return
        debut = (datetime.date.fromisoformat(ex["fin"]) + datetime.timedelta(days=1)).isoformat()
        db.execute("INSERT INTO exercice VALUES(?,?,?,NULL)", (ex["annee"] + 1, debut, fin_exercice(debut)))


def ouvrir_soldes(db, soldes):
    """Enregistre les soldes au premier jour du premier exercice (positif : débiteur). Remplace la saisie précédente."""
    ex = db.execute("SELECT * FROM exercice ORDER BY annee LIMIT 1").fetchone()
    exiger_ouvert(db, ex["debut"])
    for (p,) in db.execute(
        "SELECT DISTINCT piece FROM ecriture WHERE journal='AN' AND date=? AND piece IS NOT NULL", (ex["debut"],)
    ).fetchall():
        supprimer_piece(db, p)
    soldes = {c: s for c, s in soldes.items() if s}
    if any(c[0] in "67" for c in soldes):
        raise Erreur("Les soldes d'ouverture ne portent pas sur les charges ni sur les produits.")
    if ecart := sum(soldes.values()):
        raise Erreur(f"Les soldes ne s'équilibrent pas : écart de {euros(ecart)} €.")
    if soldes:
        passer(
            db,
            ex["debut"],
            "AN",
            [
                dict(compte=c, debit=max(s, 0), credit=max(-s, 0), libelle="Solde d'ouverture")
                for c, s in sorted(soldes.items())
            ],
        )
