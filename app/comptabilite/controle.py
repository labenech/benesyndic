"""Contrôle d'un exercice et approbation des comptes."""

import collections
import json

from comptabilite.outils import Erreur, aujourdhui, date_fr, date_valide, euros, lignes, reglage, un
from comptabilite.transferts import retirer_transferts


def a_cheval(db):
    """Règlements dont les deux côtés sont datés d'exercices voisins : [(écriture, celle de l'exercice voisin)].

    Même journal, même montant, comptes inversés, sans pièce commune, et un libellé repris dans l'autre.
    Chaque écriture ne sert qu'une fois, et chaque règlement figure dans les deux sens.
    """
    seules = lignes(
        db,
        """SELECT * FROM ecriture WHERE piece IS NULL AND journal NOT IN ('AN','AP','RP') AND contrepartie<>''
        ORDER BY date, id""",
    )
    annees = lignes(db, "SELECT * FROM exercice ORDER BY debut")
    rang = lambda d: next((i for i, x in enumerate(annees) if x["debut"] <= d <= x["fin"]), None)
    en_face = collections.defaultdict(list)
    for v in seules:
        en_face[v["contrepartie"], v["compte"], v["journal"], v["credit"], v["debit"]].append(v)
    res, pris = [], set()
    for e in seules:
        if e["id"] in pris:
            continue
        for v in en_face[e["compte"], e["contrepartie"], e["journal"], e["debit"], e["credit"]]:
            a, b = rang(e["date"]), rang(v["date"])
            voisins = None not in (a, b) and abs(a - b) == 1
            memes_mots = e["libelle"].strip() in v["libelle"] or v["libelle"].strip() in e["libelle"]
            if voisins and memes_mots and v["id"] not in pris:
                pris |= {e["id"], v["id"]}
                res += [(e, v), (v, e)]
                break
    return res


def _reprise_de_soldes(db):
    """Écritures sans contrepartie qui viennent d'une comptabilité tenue ailleurs avant la reprise.

    Ce sont les soldes repris (journal AN), et l'arrondi où l'ancien logiciel a compté les charges d'une année
    reprise, reconnu à son montant.
    """
    soldes = lignes(
        db, "SELECT * FROM ecriture WHERE piece IS NULL AND debit<>credit AND journal='AN' ORDER BY date, id"
    )
    attente, arrondis = reglage(db, "compte_attente"), []
    for ex in lignes(db, "SELECT * FROM exercice WHERE cloture_le IS NOT NULL"):
        if not any(ex["debut"] <= e["date"] <= ex["fin"] for e in soldes):
            continue
        charges = un(
            db,
            "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte LIKE '6%' AND date BETWEEN ? AND ?",
            ex["debut"],
            ex["fin"],
        )
        if charges > 100:
            suivants = lignes(
                db,
                """SELECT * FROM ecriture WHERE piece IS NULL AND journal='RP' AND compte=? AND date>?
                AND date<=date(?,'+1 year')""",
                attente,
                ex["fin"],
                ex["fin"],
            )
            arrondis += [e for e in suivants if abs(_montant(e) - charges) <= 100]
    return soldes + arrondis


def _montant(e):
    return e["debit"] - e["credit"]


def donnees_communes(db):
    """Ce que tous les exercices ont en commun : lu une fois, même pour en contrôler vingt à la suite."""
    # Une ligne par compte et par exercice ; les écritures hors de tout exercice gardent leur date.
    mouvements = lignes(
        db,
        """SELECT e.compte, coalesce(x.debut, e.date) date, sum(e.debit) debit, sum(e.credit) credit, count(*) nombre
        FROM ecriture e LEFT JOIN exercice x ON e.date BETWEEN x.debut AND x.fin GROUP BY 1, 2 ORDER BY 1""",
    )
    return dict(mouvements=mouvements, reprises=_reprise_de_soldes(db), cheval=a_cheval(db))


def _soldes_par_compte(db, ex, mouvements):
    """Pour chaque compte : solde avant l'exercice, mouvements, solde à la fin, et marque « vérifié »."""
    comptes = {}
    for x in mouvements:
        if x["date"] > ex["fin"]:
            continue
        c = comptes.setdefault(x["compte"], dict(compte=x["compte"], avant=0, debit=0, credit=0, nombre=0))
        if x["date"] < ex["debut"]:
            c["avant"] += _montant(x)
        else:
            for k in ("debit", "credit", "nombre"):
                c[k] += x[k]
    res = [c | dict(solde=c["avant"] + _montant(c)) for c in comptes.values() if c["nombre"] or c["avant"]]
    vus = {r["compte"]: r["solde"] for r in lignes(db, "SELECT * FROM controle WHERE annee=?", ex["annee"])}
    for c in res:
        c["controle"] = "" if c["compte"] not in vus else "ok" if vus[c["compte"]] == c["solde"] else "change"
    return res


def _point(code, titre, texte, ecritures=(), normal=False):
    """Un point à regarder. normal : il est expliqué, il n'y a rien à corriger."""
    detail = [dict(date=e["date"], libelle=e["libelle"], compte=e["compte"], montant=_montant(e)) for e in ecritures]
    return dict(code=code, titre=titre, texte=texte, ecritures=detail, normal=normal)


def controler(db, annee, communes=None):
    """Rejoue les vérifications d'un exercice : soldes compte par compte et anomalies à regarder."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    communes = communes or donnees_communes(db)
    dans = lambda e: ex["debut"] <= e["date"] <= ex["fin"]
    comptes = _soldes_par_compte(db, ex, communes["mouvements"])
    repris = [e for e in communes["reprises"] if dans(e)]
    cheval = [(e, v) for e, v in communes["cheval"] if dans(e)]
    # Ces lignes soldent exprès le déséquilibre des années précédentes.
    soldees = lignes(
        db,
        """SELECT * FROM ecriture WHERE piece IS NULL AND id IN (SELECT ecriture FROM arrondi)
        AND date BETWEEN ? AND ?""",
        ex["debut"],
        ex["fin"],
    )
    expliquees = [*repris, *(e for e, _ in cheval), *soldees]
    connues = {e["id"] for e in expliquees}
    ecart = sum(_montant(c) for c in comptes)
    a_expliquer = ecart - sum(_montant(e) for e in repris + soldees) - sum(_montant(e) for e, _ in cheval)
    points = []
    if repris:
        points.append(_point_reprise(repris))
    if cheval:
        points.append(_point_a_cheval(cheval))
    if abs(a_expliquer) > 100:  # en dessous, ce sont des arrondis de répartition
        points.append(_point_ecart(db, ex, a_expliquer, connues))
    if ex["cloture_le"]:
        points += _points_apres_cloture(db, ex, comptes, repris, connues)
    return dict(exercice=dict(ex), comptes=comptes, ecart=ecart, a_expliquer=a_expliquer, points=points, approuve=None)


def _point_reprise(repris):
    arrondis = "".join(
        f" L'arrondi de {euros(_montant(e))} € est égal aux charges de l'année reprise :"
        " l'ancien logiciel les a comptées dans son arrondi."
        for e in repris
        if e["journal"] == "RP"
    )
    return _point(
        "ancien_syndic",
        "Soldes de l'ancien syndic",
        "Ces écritures reprennent des soldes tenus auparavant par l'ancien syndic, ou les régularisent."
        f" Elles n'ont pas de contrepartie, c'est normal.{arrondis}",
        repris,
        normal=True,
    )


def _point_a_cheval(cheval):
    p = _point(
        "a_cheval",
        "Règlements à cheval sur deux exercices",
        "Ces règlements sont datés d'un exercice chez le copropriétaire ou le fournisseur, et de l'exercice voisin à"
        " la banque. Les débits et les crédits diffèrent donc dans chaque exercice, mais s'équilibrent sur les deux."
        " Rien n'est à corriger.",
        [e for e, _ in cheval],
        normal=True,
    )
    for x, (_, voisine) in zip(p["ecritures"], cheval):
        x["ailleurs"] = voisine["date"]
    return p


def _point_ecart(db, ex, ecart, connues):
    """L'exercice n'est pas équilibré : montre les écritures sans contrepartie."""
    es = lignes(
        db,
        """SELECT * FROM ecriture WHERE date BETWEEN ? AND ? AND debit<>credit
        AND (journal='AN' OR compte=? OR (piece IS NULL AND journal NOT IN ('AP','RP'))) ORDER BY date, id""",
        ex["debut"],
        ex["fin"],
        reglage(db, "compte_attente"),
    )
    return _point(
        "ecart",
        "Débits et crédits différents",
        f"L'écart de l'exercice est de {euros(ecart)} €."
        " Les écritures ci-dessous n'ont pas leur contrepartie dans l'exercice.",
        [e for e in es if e["id"] not in connues],
    )


def _points_apres_cloture(db, ex, comptes, repris, connues):
    """Exercice clôturé : charges qui ne sont pas à zéro, et écritures arrivées après la répartition."""
    points = []
    reste = [c for c in comptes if c["compte"][0] in "67" and c["solde"]]
    if reste:
        tenu_avant = any(e["journal"] == "AN" for e in repris)  # l'année a été répartie par l'ancien syndic
        detail = ", ".join(f"{c['compte']} ({euros(c['solde'])} €)" for c in reste)
        if tenu_avant:
            titre = "Charges et produits de l'ancien syndic"
            texte = "Cette année a été répartie hors de l'application. Ces comptes ne sont donc pas à zéro : "
        else:
            titre = "Charges ou produits non soldés"
            texte = "Après la répartition, ces comptes devraient être à zéro : "
        points.append(_point("non_soldes", titre, f"{texte}{detail}.", normal=tenu_avant))
    tardives = lignes(
        db,
        """SELECT * FROM ecriture WHERE date BETWEEN ? AND ? AND journal<>'RP'
        AND id>(SELECT max(id) FROM ecriture WHERE journal='RP' AND date BETWEEN ? AND ?) ORDER BY date, id""",
        ex["debut"],
        ex["fin"],
        ex["debut"],
        ex["fin"],
    )
    tardives = [e for e in tardives if e["id"] not in connues]
    if tardives:
        points.append(
            _point(
                "tardives",
                "Écritures enregistrées après la répartition",
                "Elles sont datées de cet exercice et ne figurent pas dans sa répartition. C'est courant pour une"
                " facture ou un règlement reçu plus tard : le solde de ces comptes diffère simplement des documents"
                " édités avant.",
                tardives,
            )
        )
    return points


def controle(db, annee, communes=None):
    """Résultat du contrôle : celui qui a été gardé à l'approbation des comptes, sinon il est calculé."""
    r = db.execute(
        """SELECT a.*, x.debut, x.fin, x.cloture_le FROM approbation a JOIN exercice x ON x.annee=a.annee
        WHERE a.annee=?""",
        (annee,),
    ).fetchone()
    if not r:
        return controler(db, annee, communes)
    return json.loads(r["resultat"]) | dict(
        exercice=dict(annee=annee, debut=r["debut"], fin=r["fin"], cloture_le=r["cloture_le"]),
        points=[],
        approuve=dict(assemblee=r["assemblee"], le=r["le"]),
    )


def a_approuver(db, jusqu_a, seul=False):
    """Exercices clôturés pas encore approuvés, et ce qu'il reste à regarder dans chacun."""
    ls = [
        r[0]
        for r in db.execute(
            """SELECT annee FROM exercice WHERE cloture_le IS NOT NULL
            AND annee NOT IN (SELECT annee FROM approbation) AND annee<=? AND (NOT ? OR annee=?) ORDER BY annee""",
            (jusqu_a, seul, jusqu_a),
        )
    ]
    if not ls or ls[-1] != jusqu_a:
        raise Erreur(f"L'exercice {jusqu_a} n'est pas clôturé, ou ses comptes sont déjà approuvés.")
    communes = donnees_communes(db)
    return [controler(db, a, communes) for a in ls]


def approuver(db, jusqu_a, assemblee="", seul=False):
    """Garde les soldes des exercices approuvés par l'assemblée, jusqu'à cette année.

    assemblee : date de l'assemblée qui a approuvé le dernier de ces exercices, si elle est connue.
    """
    if assemblee:
        date_valide(assemblee)
    faits = a_approuver(db, jusqu_a, seul)
    if assemblee and assemblee <= faits[-1]["exercice"]["debut"]:
        raise Erreur("L'assemblée ne peut pas précéder l'exercice qu'elle approuve.")
    for c in faits:
        x = c["exercice"]
        ventes = [
            v["date"]
            for v in lignes(
                db,
                """SELECT date FROM mutation WHERE date>? AND EXISTS(SELECT 1 FROM cloture_solde WHERE annee=?)
                ORDER BY date""",
                x["fin"],
                x["annee"],
            )
        ]
        if ventes and not (assemblee and x["annee"] == jusqu_a):
            raise Erreur(
                f"Un lot a été vendu le {date_fr(ventes[0])}, après la fin de l'exercice {x['annee']}. Approuvez cet exercice seul, avec la date de l'assemblée : elle dit à qui revient la différence de charges."
            )
        garde = dict(
            comptes=[{k: v for k, v in l.items() if k != "controle"} for l in c["comptes"]],
            ecart=c["ecart"],
            a_expliquer=c["a_expliquer"],
        )
        db.execute(
            "INSERT INTO approbation(annee,assemblee,le,resultat) VALUES(?,?,?,?)",
            (x["annee"], assemblee if x["annee"] == jusqu_a else "", aujourdhui(), json.dumps(garde)),
        )
    return [c["exercice"]["annee"] for c in faits]


def annuler_approbation(db, annee):
    """Rouvre le contrôle de l'exercice, et retire les écritures passées du vendeur à l'acquéreur."""
    retirer_transferts(db, annee)
    if not db.execute("DELETE FROM approbation WHERE annee=?", (annee,)).rowcount:
        raise Erreur("Les comptes de cet exercice ne sont pas approuvés.")
