"""Appels de fonds : part du budget et du fonds de travaux de chaque lot, à chaque échéance du calendrier."""

import collections
import datetime
import re

from comptabilite.ecritures import passer
from comptabilite.lots import poids_lots, proprietaires
from comptabilite.outils import (
    Erreur,
    aujourdhui,
    calendrier,
    exercice_de,
    exiger_ouvert,
    fin_exercice,
    lignes,
    rang_mois,
    repartir,
    un,
)


def fonds_votes(db, date, choix=None):
    """Part du fonds de travaux à appeler à cette date, pour chaque ligne de fonds votée au budget (comptes 105).

    On appelle la part cumulée prévue par le calendrier, moins ce qui a déjà été appelé dans l'année : le total
    tombe juste au dernier appel, et un fonds voté en cours d'année est rattrapé.
    choix : {"clé|compte voté": compte de centralisation, ou "" pour ne pas appeler}.
    """
    ex, res, choix = exiger_ouvert(db, date), [], choix or {}
    if inconnus := set(choix) - {
        f"{b['cle']}|{b['compte']}"
        for b in lignes(db, "SELECT cle, compte FROM budget WHERE annee=? AND compte LIKE '105%'", ex["annee"])
    }:
        raise Erreur(f"Fonds de travaux inconnu : {', '.join(sorted(inconnus))}.")
    cumul = sum(
        p for mois, p in calendrier(db, ex["annee"]).items() if rang_mois(ex, mois) <= rang_mois(ex, int(date[5:7]))
    )
    for b in lignes(db, "SELECT * FROM budget WHERE annee=? AND compte LIKE '105%' ORDER BY cle, compte", ex["annee"]):
        compte = choix.get(f"{b['cle']}|{b['compte']}", b["compte"])
        if compte and (compte[:2] != "10" or not un(db, "SELECT 1 FROM compte WHERE numero=?", compte)):
            raise Erreur("Le fonds de travaux se centralise sur un compte de fonds ou d'avances (10).")
        deja = un(
            db,
            """SELECT coalesce(sum(credit-debit),0) FROM ecriture WHERE journal='AP' AND cle=? AND date BETWEEN ? AND ?
            AND compte IN (?,?)""",
            b["cle"],
            ex["debut"],
            ex["fin"],
            b["compte"],
            compte,
        )
        res.append(
            dict(
                cle=b["cle"],
                vote=b["montant"],
                compte_vote=b["compte"],
                compte=compte,
                deja=deja,
                montant=max(round(b["montant"] * cumul / 100) - deja, 0) if compte else 0,
            )
        )
    return res


def part_budget(ex, prevus, montant, mois):
    """Part d'un montant de budget appelée ce mois-ci.

    C'est la différence entre deux cumuls arrondis, et non un arrondi par échéance : le total de l'année est donc
    exactement le budget, sans centime perdu ni ajouté.
    """
    if not prevus.get(mois):
        return 0
    rang = rang_mois(ex, mois)
    # Même calcul des deux côtés, sans les décimales parasites des sommes de pourcentages.
    cumul = lambda limite: round(sum(p for k, p in prevus.items() if rang_mois(ex, k) < limite), 6)
    return round(montant * cumul(rang + 1) / 100) - round(montant * cumul(rang) / 100)


def plan_appels(db, annee):
    """Budget de l'année par type d'appel et par clé, avec ce qui est appelé et ce qui reste prévu à chaque
    échéance du calendrier.
    """
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:  # exercice à venir : mêmes mois que le dernier
        d = un(db, "SELECT debut FROM exercice ORDER BY annee DESC LIMIT 1")
        debut = f"{annee}{d[4:]}"
        ex = dict(annee=annee, debut=debut, fin=fin_exercice(debut))
    prevus = calendrier(db, annee)
    echeances = [dict(mois=k, pourcent=v) for k, v in sorted(prevus.items(), key=lambda x: rang_mois(ex, x[0]))]
    appels = lignes(
        db,
        """SELECT CASE WHEN compte LIKE '105%' THEN 'fonds' ELSE 'budget' END type, cle, CAST(substr(date,6,2) AS INTEGER) mois, sum(credit-debit) m
        FROM ecriture WHERE journal='AP' AND (compte LIKE '105%' OR compte LIKE '701%') AND date BETWEEN ?
        AND ? GROUP BY 1,2,3 HAVING m<>0""",
        ex["debut"],
        ex["fin"],
    )
    faits = {a["mois"] for a in appels if a["type"] == "budget"} | set(appels_rattrapes(db, ex))
    votes = {
        (r["type"], r["cle"]): r["m"]
        for r in lignes(
            db,
            """SELECT CASE WHEN compte LIKE '105%' THEN 'fonds' ELSE 'budget' END type, cle, sum(montant) m FROM budget
        WHERE annee=? GROUP BY 1,2 HAVING m<>0""",
            annee,
        )
    }
    res = []
    for type_, cle in sorted(votes.keys() | {(a["type"], a["cle"]) for a in appels}):
        vote, siens = votes.get((type_, cle), 0), {
            a["mois"]: a["m"] for a in appels if (a["type"], a["cle"]) == (type_, cle)
        }
        deja = cumule = sum(siens.values())
        mois, cumul = {}, 0
        for e in echeances:
            cumul += e["pourcent"]
            if e["mois"] in faits:
                mois[e["mois"]] = siens.get(e["mois"], 0)
            else:  # même calcul que l'appel lui-même : le fonds de travaux rattrape ce qui manque
                mois[e["mois"]] = (
                    part_budget(ex, prevus, vote, e["mois"])
                    if type_ == "budget"
                    else max(round(vote * cumul / 100) - cumule, 0)
                )
                cumule += mois[e["mois"]]
        res.append(dict(type=type_, cle=cle, vote=vote, deja=deja, mois=mois))
    return dict(
        annee=annee,
        calendrier=[dict(mois=e["mois"], pourcent=e["pourcent"], fait=e["mois"] in faits) for e in echeances],
        lignes=res,
    )


def appels_sautes(db, ex, mois=None):
    """Appels sur budget prévus au calendrier et jamais passés, alors qu'un appel plus tardif l'est ou se prépare (mois).

    Renvoie (mois sautés, part du budget qui manque encore par clé). La part est vide si elle a été rattrapée.
    """
    prevus = calendrier(db, ex["annee"])
    deja, faits = collections.defaultdict(int), set()
    for e in lignes(
        db,
        """SELECT cle, CAST(substr(date,6,2) AS INTEGER) mois, credit-debit m FROM ecriture WHERE journal='AP'
        AND compte LIKE '701%' AND date BETWEEN ? AND ?
        AND (piece IS NULL OR piece NOT IN (SELECT piece FROM appel WHERE nature<>'budget'))""",
        ex["debut"],
        ex["fin"],
    ):
        deja[e["cle"]] += e["m"]
        faits.add(e["mois"])
    limite = rang_mois(ex, mois) if mois else max((rang_mois(ex, x) for x in faits), default=0)
    sautes = sorted(
        (x for x, p in prevus.items() if p and x not in faits and rang_mois(ex, x) < limite),
        key=lambda x: rang_mois(ex, x),
    )
    manque = {}
    for r in (
        lignes(
            db,
            "SELECT cle, sum(montant) m FROM budget WHERE annee=? AND compte NOT LIKE '105%' GROUP BY cle",
            ex["annee"],
        )
        if sautes
        else []
    ):
        part = lambda mois: part_budget(ex, prevus, r["m"], mois)
        reste = sum(map(part, sautes)) - max(deja[r["cle"]] - sum(map(part, faits)), 0)
        if reste > 0:
            manque[r["cle"]] = reste
    return sautes, manque if sum(manque.values()) > 100 else {}  # quelques centimes d'arrondi ne sont pas un oubli


def appels_rattrapes(db, ex):
    """Mois sautés dont la part a été ajoutée à un appel suivant : ils ne sont plus à appeler."""
    sautes, manque = appels_sautes(db, ex)
    return [] if manque or not a_un_budget(db, ex["annee"]) else sautes


def alertes_appel(db, date, nature, compte_credit=""):
    """Ce qui manque dans l'année pour cet appel, sans l'empêcher."""
    a = exiger_ouvert(db, date)["annee"]
    if not un(db, "SELECT 1 FROM budget WHERE annee=? AND compte LIKE '105%' AND montant>0", a):
        if nature == "budget":
            return [f"Aucun fonds de travaux n'est saisi pour {a} : cet appel ne contient que le budget."]
        if compte_credit.startswith("105"):
            return [f"Aucun fonds de travaux n'est saisi pour {a} : vérifiez qu'il a bien été voté avant de l'appeler."]
    if nature != "budget" and compte_credit.startswith("701") and not a_un_budget(db, a):
        return [f"Aucun budget n'est saisi pour {a}."]
    return []


def a_un_budget(db, annee):
    return bool(un(db, "SELECT 1 FROM budget WHERE annee=? AND compte NOT LIKE '105%' AND montant>0", annee))


def preparer_appel(db, date, nature, postes=None, compte_credit="", fonds=None, rattraper=False):
    """Calcule un appel sans rien enregistrer. Chaque ligne porte son compte de centralisation.

    nature 'budget' : part du budget prévue au mois de la date, et part du fonds de travaux voté.
    nature 'autre'  : postes = [{cle, montant}].
    rattraper       : ajoute la part du budget des appels sautés avant cette date.
    """
    ex, parts = exiger_ouvert(db, date), collections.defaultdict(int)
    if nature == "budget":
        mois = int(date[5:7])
        prevus = calendrier(db, ex["annee"])
        if not prevus:
            raise Erreur(
                f"Le calendrier des appels {ex['annee']} n'est pas défini : définissez-le avant de préparer cet appel."
            )
        if not prevus.get(mois):
            raise Erreur(f"Aucun appel sur budget n'est prévu pour ce mois dans le calendrier {ex['annee']}.")
        if un(
            db,
            """SELECT count(*) FROM ecriture WHERE journal='AP' AND compte LIKE '701%' AND substr(date,1,7)=?
                 AND piece NOT IN (SELECT piece FROM appel WHERE nature<>'budget')""",
            date[:7],
        ):
            raise Erreur(f"L'appel sur budget de {date[5:7]}/{date[:4]} est déjà comptabilisé.")
        if not a_un_budget(db, ex["annee"]):
            raise Erreur(
                f"Aucun budget n'est saisi pour {ex['annee']} : saisissez-le dans « Budgets » avant de préparer cet appel."
            )
        for r in lignes(
            db,
            "SELECT cle, sum(montant) m FROM budget WHERE annee=? AND compte NOT LIKE '105%' GROUP BY cle",
            ex["annee"],
        ):
            parts[compte_credit, r["cle"]] += part_budget(ex, prevus, r["m"], mois)
        if mois in appels_rattrapes(db, ex):
            raise Erreur("La part de ce mois a déjà été ajoutée à un appel suivant.")
        if rattraper:
            for cle, montant in appels_sautes(db, ex, mois)[1].items():
                parts[compte_credit, cle] += montant
        for f in fonds_votes(db, date, fonds):
            parts[f["compte"], f["cle"]] += f["montant"]
    else:
        for p in postes or []:
            if p["montant"] <= 0:
                raise Erreur("Chaque montant appelé doit être positif.")
            parts[compte_credit, p["cle"]] += p["montant"]
    parts = {k: v for k, v in parts.items() if v}
    if not parts:
        raise Erreur("Rien à appeler : le budget ou les montants sont vides.")
    proprio, res = proprietaires(db, date), []
    # Le budget d'abord, puis les fonds de travaux.
    for (compte, cle), montant in sorted(parts.items(), key=lambda x: (x[0][0] != compte_credit, x[0])):
        poids = {k: v for k, v in poids_lots(db, cle).items() if v}
        total = sum(poids.values())
        for lot, m in sorted(repartir(montant, poids).items()):
            res.append(
                dict(
                    lot=lot,
                    coproprietaire=proprio[lot],
                    cle=cle,
                    a_repartir=montant,
                    total=total,
                    base=poids[lot],
                    montant=m,
                    compte=compte,
                )
            )
    return res


def fin_periode(db, date, nature):
    """Dernier jour couvert par un appel : la veille du suivant, ou la fin de l'exercice."""
    ex = exercice_de(db, date)
    if nature == "budget":
        mois = int(date[5:7])
        suivants = sorted(
            (rang_mois(ex, x), x) for x in calendrier(db, ex["annee"]) if rang_mois(ex, x) > rang_mois(ex, mois)
        )
        if suivants:
            suivant = suivants[0][1]
            return (
                datetime.date(int(date[:4]) + (suivant < mois), suivant, 1) - datetime.timedelta(days=1)
            ).isoformat()
    return ex["fin"]


NUMERO_APPEL = re.compile(r"\b\d{4}-\d+$")


def titre_fonds(libelle):
    """Titre de la part « fonds de travaux » d'un appel sur budget : elle garde le numéro de l'appel."""
    r = NUMERO_APPEL.search(libelle.strip())
    return f"Appel fonds de travaux {r[0]}" if r else f"{libelle}, fonds de travaux"


def titre_appel(db, a):
    """Nom de l'ensemble d'un appel, pour les mails et les fichiers : il cite le fonds de travaux s'il est appelé
    en même temps.
    """
    if a["nature"] != "budget" or not un(
        db, "SELECT 1 FROM appel_ligne WHERE appel=? AND compte<>?", a["id"], a["compte_credit"]
    ):
        return a["libelle"]
    r = NUMERO_APPEL.search(a["libelle"].strip())
    return f"{f'Appel de fonds {r[0]}' if r else a['libelle']} (budget et fonds de travaux)"


def valider_appel(db, date, nature, libelle, compte_credit, postes=None, fonds=None, rattraper=False):
    """Enregistre un appel : son écriture, le détail par lot, et les avances s'il en contient."""
    if nature == "budget" and not (compte_credit or "").startswith("701"):
        raise Erreur("Un appel sur budget se centralise sur un compte 701 (701001 par défaut).")
    if compte_credit[:1] not in ("1", "7"):
        raise Erreur("Un appel se crédite sur un compte de classe 1 ou 7.")
    calc = preparer_appel(db, date, nature, postes, compte_credit, fonds, rattraper)
    comptes = {r["numero"]: r["compte"] for r in lignes(db, "SELECT numero, compte FROM coproprietaire")}
    par_copro, par_cle = collections.defaultdict(int), collections.OrderedDict()
    for l in calc:
        par_copro[l["compte"], l["coproprietaire"]] += l["montant"]
        par_cle[l["compte"], l["cle"]] = par_cle.get((l["compte"], l["cle"]), 0) + l["montant"]
    # Le budget et chaque fonds restent sur des lignes distinctes, au débit comme au crédit.
    lib = lambda compte: libelle if compte == compte_credit else titre_fonds(libelle)
    piece = passer(
        db,
        date,
        "AP",
        [
            dict(compte=comptes[c], contrepartie=k, debit=m, libelle=lib(k))
            for (k, c), m in sorted(par_copro.items(), key=lambda x: (x[0][0] != compte_credit, x[0]))
            if m
        ]
        + [dict(compte=k, cle=cle, credit=m, libelle=lib(k)) for (k, cle), m in par_cle.items()],
    )
    a = db.execute(
        "INSERT INTO appel(piece,date,fin,nature,libelle,compte_credit,edite_le) VALUES(?,?,?,?,?,?,?)",
        (piece, date, fin_periode(db, date, nature), nature, libelle, compte_credit, aujourdhui()),
    ).lastrowid
    for l in calc:
        db.execute(
            "INSERT INTO appel_ligne VALUES(?,?,?,?,?,?,?,?,?)",
            (
                a,
                l["lot"],
                l["coproprietaire"],
                l["cle"],
                l["a_repartir"],
                l["total"],
                l["base"],
                l["montant"],
                l["compte"],
            ),
        )
    import avances  # ici seulement : ce module emploie lui-même les règles comptables

    avances.appeler(db, piece, date, calc)
    return a


def reconstruire_appels(db):
    """Retrouve le détail par lot des appels de l'exercice ouvert de la reprise.

    Un appel n'est repris que si le calcul redonne exactement les montants comptabilisés.
    """
    n = 0
    comptes = {r["compte"]: r["numero"] for r in lignes(db, "SELECT numero, compte FROM coproprietaire")}
    for p in lignes(
        db,
        """SELECT e.piece, e.date, min(e.libelle) libelle FROM ecriture e JOIN exercice x ON e.date BETWEEN x.debut
        AND x.fin WHERE e.journal='AP' AND x.cloture_le IS NULL AND e.piece IS NOT NULL
        AND e.piece NOT IN (SELECT piece FROM appel) GROUP BY e.piece, e.date""",
    ):
        es = lignes(db, "SELECT * FROM ecriture WHERE piece=?", p["piece"])
        credits = [e for e in es if e["credit"]]
        if len({e["compte"] for e in credits}) != 1 or any(not e["cle"] for e in credits):
            continue
        proprio, calc = proprietaires(db, p["date"]), []
        try:
            for e in credits:
                poids = {k: v for k, v in poids_lots(db, e["cle"]).items() if v}
                for lot, m in sorted(repartir(e["credit"], poids).items()):
                    calc.append((lot, proprio[lot], e["cle"], e["credit"], sum(poids.values()), poids[lot], m))
        except Erreur:
            continue
        attendu, obtenu = collections.Counter(), collections.Counter()
        for e in es:
            if e["debit"]:
                attendu[comptes.get(e["compte"])] += e["debit"]
        for l in calc:
            obtenu[l[1]] += l[6]
        if attendu != obtenu:
            continue
        nature = "budget" if credits[0]["compte"].startswith("701") else "autre"
        a = db.execute(
            "INSERT INTO appel(piece,date,fin,nature,libelle,compte_credit,edite_le) VALUES(?,?,?,?,?,?,?)",
            (
                p["piece"],
                p["date"],
                fin_periode(db, p["date"], nature),
                nature,
                p["libelle"],
                credits[0]["compte"],
                p["date"],
            ),
        ).lastrowid
        db.executemany(
            "INSERT INTO appel_ligne VALUES(?,?,?,?,?,?,?,?,?)", [(a, *l, credits[0]["compte"]) for l in calc]
        )
        n += 1
    return n
