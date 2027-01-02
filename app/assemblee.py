"""Assemblées générales : ordre du jour, présences, votes et calcul des majorités (loi du 10 juillet 1965).

Tant qu'une assemblée est en préparation, les voix sont calculées d'après les lots possédés à sa date. Quand elle est
terminée, les voix, les noms et les adresses sont figés : une vente ultérieure ne change pas son procès-verbal.
"""

import datetime
import json
import re

import metier as m
from metier import Erreur, lignes, un
from releves import majuscules

MAJORITES = {
    "24": "majorité art. 24",
    "25": "majorité art. 25",
    "26": "majorité art. 26",
    "unanimite": "unanimité",
    "sans": "sans vote",
}
SECOND = {"25": "24", "26": "25"}  # articles 25-1 et 26-1
MODES = {
    "absent": "Absent",
    "present": "Présent",
    "visio": "Présent à distance",
    "represente": "Représenté",
    "correspondance": "Vote par correspondance",
}
SUR_PLACE = ("present", "visio", "represente")
CHOIX = ("pour", "contre", "abstention", "absent")
NATURES = ("annuelle", "ordinaire", "extraordinaire")
# Pièces que l'application sait éditer : titre, document, paramètres.
PIECES = {
    "annexe1": ("État financier (annexe 1)", "annexe", dict(numero="1")),
    "annexe2": ("Compte de gestion général (annexe 2)", "annexe", dict(numero="2")),
    "annexe3": ("Opérations courantes par clé (annexe 3)", "annexe", dict(numero="3")),
    "annexe4": ("Travaux et opérations exceptionnelles (annexe 4)", "annexe", dict(numero="4")),
    "annexe5": ("Travaux votés non clôturés (annexe 5)", "annexe", dict(numero="5")),
    "depenses": ("Relevé général des dépenses", "depenses", {}),
    "budget": ("Projet de budget prévisionnel", "budget", {}),
    "repartition": ("Répartition individuelle", "repartition", {}),
}
CHAMPS = (
    "date",
    "heure",
    "lieu",
    "precisions",
    "nature",
    "cle",
    "annee",
    "convoquee_le",
    "consultation",
    "pieces",
    "autres_pieces",
    "president",
    "scrutateurs",
    "secretaire",
    "ouverture",
    "cloture",
)

CANDIDAT = "Élection de "  # début de l'intitulé du vote sur un membre du conseil syndical

# Résolutions courantes : code, titre, majorité, texte. {président}, {scrutateurs} et {secrétaire} sont remplacés à l'édition ;
# {exercice}, {fin}, {suivant}, {budget} et {fonds} le sont quand la résolution est ajoutée.
MODELES = [
    (
        "president",
        "Désignation du président de séance",
        "24",
        "L'assemblée désigne {président} en qualité de président de séance.",
    ),
    ("scrutateurs", "Désignation des scrutateurs", "24", "L'assemblée désigne {scrutateurs} en qualité de scrutateur."),
    ("secretaire", "Secrétariat de l'assemblée", "24", "L'assemblée désigne {secrétaire} en qualité de secrétaire."),
    ("rapport", "Compte rendu du conseil syndical sur l'exécution de sa mission", "sans", ""),
    (
        "comptes",
        "Approbation des comptes de l'exercice {exercice}",
        "24",
        "L'assemblée, connaissance prise des états comptables joints à la convocation et des observations du conseil syndical, approuve les comptes présentés par le syndic au titre de l'exercice {exercice}, tant en ce qui concerne les charges que leur répartition.",
    ),
    (
        "quitus",
        "Quitus au syndic pour l'exercice {exercice}",
        "24",
        "L'assemblée donne au syndic quitus plein et entier de sa gestion pour l'exercice arrêté au {fin}.",
    ),
    (
        "syndic",
        "Désignation du syndic",
        "25",
        "L'assemblée désigne … en qualité de syndic, du … au …, selon le projet de contrat joint à la convocation.",
    ),
    (
        "conseil",
        "Élection des membres du conseil syndical",
        "sans",
        "Les membres du conseil syndical sont élus par votes séparés. Leur mandat prend fin en même temps que celui du syndic.",
    ),
    ("candidat", "Élection de …", "25", "L'assemblée élit … membre du conseil syndical."),
    (
        "delegation",
        "Délégation au conseil syndical",
        "25",
        "L'assemblée délègue au conseil syndical, pour une durée de …, le pouvoir de décider les mesures et travaux urgents de sauvegarde ou d'entretien des parties communes et des équipements communs. Elle fixe à … € TTC le plafond de chaque intervention, sans que le total puisse dépasser … € TTC par exercice.",
    ),
    (
        "tiers",
        "Délégation de certaines opérations administratives",
        "25",
        "L'assemblée autorise … à effectuer, au nom et pour le compte du syndicat et sous l'autorité du syndic, les opérations suivantes : …",
    ),
    (
        "budget",
        "Budget prévisionnel de l'exercice {suivant}",
        "24",
        "L'assemblée fixe à {budget} € le budget prévisionnel de l'exercice {suivant}.",
    ),
    (
        "fonds",
        "Fonds de travaux de l'exercice {suivant}",
        "25",
        "L'assemblée fixe à {fonds} € la cotisation au fonds de travaux pour l'exercice {suivant}.",
    ),
    (
        "distance",
        "Participation à distance aux assemblées",
        "24",
        "L'assemblée décide que les copropriétaires peuvent participer aux assemblées par visioconférence, au moyen de …, pour un coût de … € à la charge du syndicat.",
    ),
    (
        "entretien",
        "Travaux d'entretien : …",
        "24",
        "L'assemblée, après examen des devis joints à la convocation, décide de faire réaliser … par l'entreprise … pour un montant de … € TTC. Les sommes seront appelées le …, selon la clé …",
    ),
    (
        "amelioration",
        "Travaux d'amélioration : …",
        "25",
        "L'assemblée, après examen des devis joints à la convocation, décide de faire réaliser … par l'entreprise … pour un montant de … € TTC. Les sommes seront appelées le …, selon la clé …",
    ),
    (
        "concurrence",
        "Consultation du conseil syndical et mise en concurrence",
        "25",
        "L'assemblée fixe à … € le montant des marchés et contrats à partir duquel le conseil syndical est consulté, et à … € celui à partir duquel une mise en concurrence est obligatoire.",
    ),
    (
        "justice",
        "Autorisation d'agir en justice",
        "24",
        "L'assemblée autorise le syndic à agir en justice contre …, pour …",
    ),
    (
        "reglement",
        "Modification du règlement de copropriété",
        "26",
        "L'assemblée décide de modifier ainsi le règlement de copropriété, pour la jouissance, l'usage ou l'administration des parties communes : …",
    ),
    ("libre", "", "24", ""),
]
HABITUEL = (
    "president",
    "scrutateurs",
    "secretaire",
    "rapport",
    "comptes",
    "quitus",
    "syndic",
    "conseil",
    "delegation",
    "budget",
    "fonds",
)
# Mots qui font reconnaître un point classique dont l'intitulé a été écrit autrement.
RECONNAITRE = {
    "rapport": r"COMPTE RENDU DU CONSEIL",
    "comptes": r"(APPROBATION|VERIFICATION) DES COMPTES",
    "quitus": r"\bQUITUS\b",
    "syndic": r"(DESIGNATION|ELECTION|RENOUVELLEMENT) DU SYNDIC\b",
    "budget": r"BUDGET PREVISIONNEL",
    "fonds": r"FONDS DE TRAVAUX",
}
# Questions souvent soumises par erreur à la majorité de l'article 24.
CONSEILS = [
    (r"d[ée]l[ée]gation", "Une délégation de pouvoir"),
    (r"fonds? de travaux", "Le montant du fonds de travaux"),
    (
        r"([ée]lection|d[ée]signation).*(conseil syndical|\bsyndic\b)",
        "La désignation du syndic ou des membres du conseil syndical",
    ),
]


# --- Dates --------------------------------------------------------------------


def _decaler(d, jours):
    return (datetime.date.fromisoformat(d) + datetime.timedelta(days=jours)).isoformat()


def limite_convocation(date):
    """Dernier jour de remise ou de première présentation : le délai de 21 jours part du lendemain et doit être
    écoulé.
    """
    return _decaler(date, -22)


def limite_vote(date):
    """Dernier jour de réception d'un vote par correspondance : trois jours francs avant l'assemblée (décret de
    1967, art. 9 bis).
    """
    return _decaler(date, -4)


def limite_notification(date):
    """Un mois après l'assemblée."""
    a, mois = int(date[:4]), int(date[5:7]) + 1
    a, mois = (a + 1, 1) if mois > 12 else (a, mois)
    for j in range(int(date[8:]), 0, -1):
        try:
            return datetime.date(a, mois, j).isoformat()
        except ValueError:
            continue


# --- Lecture ------------------------------------------------------------------


def lire(db, ident):
    """L'assemblée demandée, ou une erreur si elle n'existe pas."""
    a = db.execute("SELECT * FROM assemblee WHERE id=?", (ident,)).fetchone()
    if not a:
        raise Erreur("Assemblée introuvable.")
    return dict(a)


def adresse(c):
    return ", ".join(x for x in (c["adresse1"], c["adresse2"], f"{c['cp']} {c['ville']}".strip()) if x)


def electeurs(db, a, cle=None):
    """Copropriétaires qui votent sur une clé, avec leurs voix.

    Les lots du syndicat n'en ont pas et sortent du total (loi, art. 16).
    """
    cle = cle or a["cle"]
    if a["terminee_le"]:
        return {
            r["coproprietaire"]: dict(
                numero=r["coproprietaire"],
                nom=r["nom"],
                adresse=r["adresse"],
                lots=json.loads(r["lots"]),
                voix=r["voix"],
                reduit=r["reduit"],
            )
            for r in lignes(
                db, "SELECT * FROM assemblee_voix WHERE assemblee=? AND cle=? ORDER BY coproprietaire", a["id"], cle
            )
        }
    copros, qui, res = (
        {c["numero"]: c for c in lignes(db, "SELECT * FROM coproprietaire")},
        m.proprietaires(db, a["date"]),
        {},
    )
    for t in lignes(db, "SELECT lot, valeur FROM tantieme WHERE cle=? AND valeur>0 ORDER BY lot", cle):
        c = copros[qui[t["lot"]]]
        if c["syndicat"]:
            continue
        e = res.setdefault(
            c["numero"], dict(numero=c["numero"], nom=c["intitule"], adresse=adresse(c), lots=[], voix=0, reduit=0)
        )
        e["lots"].append(t["lot"])
        e["voix"] = round(e["voix"] + t["valeur"], 6)
    # Un copropriétaire qui a plus de la moitié des voix est ramené à la somme des voix des autres (loi, art. 22).
    total = sum(e["voix"] for e in res.values())
    for e in res.values():
        if len(res) > 1 and e["voix"] * 2 > total + 1e-6:
            e["voix"], e["reduit"] = round(total - e["voix"], 6), 1
            break
    return dict(sorted(res.items()))


def lots_sans_voix(db, a):
    """Lots du syndicat des copropriétaires : ils ne votent pas."""
    qui, syndicat = m.proprietaires(db, a["date"]), {
        r[0] for r in db.execute("SELECT numero FROM coproprietaire WHERE syndicat")
    }
    return sorted(l for l, c in qui.items() if c in syndicat)


def presences(db, a):
    """Présence, pouvoirs et vote par correspondance de chacun."""
    vide = dict(
        mode="absent", mandataire="", mandataire_nom="", en_blanc=0, recu_le="", second_vote=0, arrivee="", depart=""
    )
    lus = {r["coproprietaire"]: r for r in lignes(db, "SELECT * FROM assemblee_presence WHERE assemblee=?", a["id"])}
    return {n: {k: lus.get(n, vide)[k] for k in vide} for n in electeurs(db, a)}


def reperes(resolutions, style="lettres"):
    """A, B, C… ou 1, 2, 3… ; un vote séparé prend le repère de la question précédente : I.1, I.2…"""
    n = sous = 0
    for r in resolutions:
        if r["sous"] and n:
            sous += 1
        else:
            n, sous = n + 1, 0
        lettres, x = "", n
        while x:
            x, reste = divmod(x - 1, 26)
            lettres = chr(65 + reste) + lettres
        r["repere"] = (str(n) if style == "chiffres" else lettres) + (f".{sous}" if sous else "")
    return resolutions


def resolutions(db, a):
    """Questions de l'ordre du jour, dans l'ordre."""
    return reperes(
        lignes(db, "SELECT * FROM resolution WHERE assemblee=? ORDER BY rang, id", a["id"]),
        un(db, "SELECT valeur FROM parametre WHERE nom='ag_numerotation'") or "lettres",
    )


def amendee(r):
    return bool(r["texte_adopte"].strip()) and r["texte_adopte"].strip() != r["texte"].strip()


# --- Calcul des majorités --------------------------------------------------------


def adoptee(majorite, pour, contre, total, nombre_pour, nombre_total):
    """Applique les articles 24, 25 et 26 ; une égalité ne suffit jamais."""
    e = 1e-6
    if majorite == "24":  # voix exprimées : les abstentions ne comptent pas
        return pour > contre + e
    if majorite == "25":  # voix de tous les copropriétaires, absents compris
        return pour * 2 > total + e
    if majorite == "26":  # majorité en nombre et deux tiers des voix
        return nombre_pour * 2 > nombre_total and pour * 3 >= total * 2 - e
    if majorite == "unanimite":
        return nombre_total > 0 and nombre_pour == nombre_total
    raise Erreur("Majorité inconnue.")


def decompter(r, tour, voix, pres, votes):
    """Résultat d'un vote. votes : {(copropriétaire, tour): choix}."""
    groupes, manquants = dict(pour=[], contre=[], abstention=[], defaillant=[], absent=[]), []
    for n in voix:
        mode = pres.get(n, {}).get("mode", "absent")
        if mode == "absent":
            groupes["absent"].append(n)
        elif mode == "correspondance":
            c = votes.get((n, 1))
            if not c:
                manquants.append(n)
            elif c == "absent":
                groupes["absent"].append(n)
            elif (c == "pour" and amendee(r)) or (tour == 2 and not pres[n]["second_vote"]):
                groupes["defaillant"].append(n)  # loi, art. 17-1 A, et second vote non prévu par son formulaire
            else:
                groupes[c].append(n)
        else:
            c = votes.get((n, tour))
            groupes[c].append(n) if c else manquants.append(n)
    s = {k: round(sum(voix[n]["voix"] for n in g), 6) for k, g in groupes.items()}
    total, majorite = round(sum(v["voix"] for v in voix.values()), 6), (
        r["majorite"] if tour == 1 else SECOND[r["majorite"]]
    )
    ok = adoptee(majorite, s["pour"], s["contre"], total, len(groupes["pour"]), len(voix))
    votants = sum(len(groupes[k]) for k in ("pour", "contre", "abstention"))
    second = (
        tour == 1
        and not ok
        and s["pour"] * 3 >= total - 1e-6 > 0
        and (r["majorite"] == "25" or (r["majorite"] == "26" and votants > 0 and len(groupes["pour"]) * 2 >= votants))
    )
    return dict(
        tour=tour,
        majorite=majorite,
        total=total,
        nombre=len(voix),
        voix=s,
        qui=groupes,
        manquants=manquants,
        en_attente=bool(manquants) or all(pres.get(n, {}).get("mode", "absent") == "absent" for n in voix),
        adoptee=ok and not manquants,
        second_possible=second and not manquants,
    )


def resultats(db, a, rs=None):
    """{résolution: [décompte du premier vote, puis du second s'il a eu lieu]}, sans les questions qui ne sont pas
    votées.
    """
    pres, cache, res = presences(db, a), {}, {}
    for r in rs or resolutions(db, a):
        if r["majorite"] == "sans" or r["retiree"]:
            continue
        cle = r["cle"] or a["cle"]
        voix = cache.setdefault(cle, electeurs(db, a, cle))
        votes = {
            (v["coproprietaire"], v["tour"]): v["choix"]
            for v in lignes(db, "SELECT * FROM vote WHERE resolution=?", r["id"])
        }
        premier = decompter(r, 1, voix, pres, votes)
        res[r["id"]] = [premier] + (
            [decompter(r, 2, voix, pres, votes)] if r["second"] and premier["second_possible"] else []
        )
    return res


# --- Contrôles ----------------------------------------------------------------------


def _syndic(db):
    return un(db, "SELECT valeur FROM parametre WHERE nom='ag_syndic'") or ""


def verifier_mandats(db, a, pres):
    """Trois pouvoirs au plus, ou davantage si le mandataire ne dépasse pas 10 % des voix, les siennes comprises
    (loi, art. 22).
    """
    voix, par = electeurs(db, a), {}
    total = sum(e["voix"] for e in voix.values())
    for n, p in pres.items():
        if p["mode"] == "represente":
            par.setdefault(p["mandataire"] or p["mandataire_nom"].strip().lower(), []).append(n)
    for qui, mandants in par.items():
        porte = sum(voix[n]["voix"] for n in mandants) + (voix[qui]["voix"] if qui in voix else 0)
        if len(mandants) > 3 and porte * 10 > total + 1e-6:
            nom = voix[qui]["nom"] if qui in voix else pres[mandants[0]]["mandataire_nom"]
            raise Erreur(
                f"{nom} aurait {len(mandants)} pouvoirs et {porte:g} voix sur {total:g}. Au-delà de trois pouvoirs, un mandataire ne peut pas dépasser 10 % des voix, les siennes comprises."
            )


def points(db, a, rs, pres, res):
    """Ce qui reste à vérifier, en phrases pour l'écran."""
    f, L, voix = lambda d: f"{d[8:]}/{d[5:7]}/{d[:4]}", [], electeurs(db, a)
    if a["convoquee_le"] and a["convoquee_le"] > limite_convocation(a["date"]):
        L.append(
            f"Convocation du {f(a['convoquee_le'])} : elle devait être remise ou présentée au plus tard le {f(limite_convocation(a['date']))} (21 jours). Une assemblée convoquée trop tard peut être annulée, sauf urgence."
        )
    if not voix:
        L.append("Aucune voix : choisissez une clé qui a des tantièmes.")
    if len(voix) == 2:
        L.append(
            "Avec deux copropriétaires, la loi prévoit des règles de vote particulières (articles 41-13 et suivants), que l'application ne calcule pas."
        )
    for e in voix.values():
        if e["reduit"]:
            L.append(
                f"{e['nom']} a plus de la moitié des voix : elles sont ramenées à {e['voix']:g}, la somme de celles des autres (article 22)."
            )
    for r in rs:
        if r["majorite"] == "sans" or r["retiree"]:
            continue
        if not r["texte"].strip():
            L.append(f"{r['repere']}) Le projet de résolution est vide.")
        elif "…" in r["texte"] or "…" in r["titre"]:
            L.append(f"{r['repere']}) Le projet de résolution contient des « … » à compléter.")
        if r["majorite"] == "24":
            L += [
                f"{r['repere']}) {quoi} relève en principe de la majorité de l'article 25."
                for motif, quoi in CONSEILS
                if re.search(motif, r["titre"], re.I)
            ][:1]
    syndic = _syndic(db)
    noms = {e["numero"]: e["nom"] for e in voix.values()}
    famille = (
        noms.get(syndic, "")
        .split(" et ")[0]
        .replace("M. et Mme ", "")
        .replace("M. ", "")
        .replace("Mme ", "")
        .strip()
        .lower()
    )
    if famille and a["president"] and famille.split()[0] in re.split(r"\W+", a["president"].lower()):
        L.append("Le syndic ne peut pas présider l'assemblée, ni son conjoint (article 22).")
    for n, p in pres.items():
        if p["mode"] == "correspondance" and not p["recu_le"]:
            L.append(
                f"{noms[n]} : indiquez la date de réception du vote par correspondance. Elle doit figurer sur la feuille de présence."
            )
        if (
            p["mode"] == "represente"
            and p["mandataire"]
            and pres.get(p["mandataire"], {}).get("mode") not in ("present", "visio")
        ):
            L.append(f"{noms[n]} : son mandataire n'est pas noté présent.")
    if any(p["mode"] != "absent" for p in pres.values()):
        reste = [(r["repere"], d) for r in rs for d in res.get(r["id"], []) if d["manquants"]]
        if len(reste) > 3:
            L.append(f"Votes à saisir pour {len(reste)} questions : {', '.join(x for x, _ in reste)}.")
        else:
            L += [
                f"{x}) Vote à saisir{' au second tour' if d['tour'] == 2 else ''} : {', '.join(noms.get(n, n) for n in d['manquants'])}."
                for x, d in reste
            ]
        for r in rs:
            if res.get(r["id"]) and res[r["id"]][-1]["second_possible"]:
                L.append(f"{r['repere']}) La majorité n'est pas atteinte, mais un second vote immédiat est possible.")
        L += [
            f"Indiquez {quoi}."
            for k, quoi in (("president", "le président de séance"), ("secretaire", "le secrétaire"))
            if not a[k].strip()
        ]
    return L


def etat(db, ident):
    """Tout ce que montre la page d'une assemblée : questions, présences, votes et résultats."""
    a = lire(db, ident)
    rs, pres = resolutions(db, a), presences(db, a)
    res, voix = resultats(db, a, rs), electeurs(db, a)
    votes = {}
    for v in lignes(db, "SELECT v.* FROM vote v JOIN resolution r ON r.id=v.resolution WHERE r.assemblee=?", a["id"]):
        votes.setdefault(v["resolution"], {})[f"{v['coproprietaire']}|{v['tour']}"] = v["choix"]
    return dict(
        assemblee=a,
        participants=[e | pres[n] for n, e in voix.items()],
        total=round(sum(e["voix"] for e in voix.values()), 6),
        personnes=personnes(db, set(voix)),
        sans_voix=lots_sans_voix(db, a),
        resolutions=[
            r
            | dict(
                amendee=amendee(r),
                votes=votes.get(r["id"], {}),
                resultats=res.get(r["id"], []),
                voix={n: e["voix"] for n, e in electeurs(db, a, r["cle"] or a["cle"]).items()},
            )
            for r in rs
        ],
        points=points(db, a, rs, pres, res),
        limites=dict(
            convocation=limite_convocation(a["date"]),
            vote=limite_vote(a["date"]),
            notification=limite_notification(a["date"]),
        ),
    )


# --- Modification -----------------------------------------------------------------


def _ouverte(db, ident):
    """L'assemblée, si elle n'est pas terminée : après, plus rien ne change."""
    a = lire(db, ident)
    if a["terminee_le"]:
        raise Erreur("Cette assemblée est terminée. Rouvrez-la pour la modifier.")
    return a


def _valider(db, v):
    """Contrôle les valeurs saisies dans les réglages d'une assemblée."""
    v = {k: (v[k].strip() if isinstance(v[k], str) else v[k]) for k in CHAMPS if k in v}
    if "date" in v:
        m.date_valide(v["date"])
    if v.get("convoquee_le"):
        m.date_valide(v["convoquee_le"])
    for k in ("heure", "ouverture", "cloture"):
        if v.get(k) and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v[k]):
            raise Erreur("Une heure s'écrit comme 19:00.")
    if "nature" in v and v["nature"] not in NATURES:
        raise Erreur("Nature d'assemblée inconnue.")
    if "cle" in v:
        v["cle"] = int(v["cle"])
        if v["cle"] in m.CLES_EAU or not un(db, "SELECT 1 FROM tantieme WHERE cle=?", v["cle"]):
            raise Erreur("Cette clé n'a pas de tantièmes.")
    if "annee" in v:
        v["annee"] = int(v["annee"])
    if "pieces" in v:
        v["pieces"] = ",".join(x for x in PIECES if x in str(v["pieces"]).split(","))
    return v


def _valeurs_modele(db, annee):
    """Montants et dates à mettre dans les modèles, d'après l'exercice à approuver et le budget de l'année à voter."""
    total = lambda signe: un(db, f"SELECT sum(montant) FROM budget WHERE annee=? AND compte {signe} '105%'", annee + 2)
    montant = lambda c: (m.euros(c)[:-3] if c % 100 == 0 else m.euros(c)) if c else "…"
    fin = un(db, "SELECT fin FROM exercice WHERE annee=?", annee) or f"{annee}-12-31"
    return {
        "exercice": str(annee),
        "suivant": str(annee + 2),
        "fin": f"{fin[8:]}/{fin[5:7]}/{fin[:4]}",
        "budget": montant(total("NOT LIKE")),
        "fonds": montant(total("LIKE")),
    }


def _remplir(texte, valeurs):
    return re.sub(r"\{(\w+)\}", lambda x: valeurs.get(x[1], x[0]), texte)


def modeles(db, annee):
    v = _valeurs_modele(db, annee)
    return [dict(code=c, titre=_remplir(t, v), majorite=j, texte=_remplir(x, v)) for c, t, j, x in MODELES]


def _modeles_de(titre):
    """Codes des modèles que couvre une question, d'après son intitulé, quelle que soit l'année.

    Une question écrite autrement est reconnue à ses mots : « Budget prévisionnel et fonds de travaux » en couvre deux.
    """
    net = lambda t: " ".join(majuscules(t).replace("’", "'").split())
    for code, t, _, _ in MODELES:
        motif = re.sub(r"\\\{\w+\\\}", r"\\d{4}", re.escape(net(t)))
        if t and re.fullmatch(motif.replace("…", ".*"), net(titre)):
            return [code]
    return [code for code, mots in RECONNAITRE.items() if re.search(mots, net(titre))]


def points_classiques(db, annee, questions):
    """Liste à cocher : les points classiques, avec ceux qui sont déjà à l'ordre du jour et ceux proposés d'avance.

    Un intitulé à compléter, comme celui de travaux, peut servir plusieurs fois.
    """
    deja = {code for r in questions for code in _modeles_de(r["titre"])}
    return [
        dict(
            code=x["code"],
            titre=x["titre"],
            majorite=x["majorite"],
            present=x["code"] in deja and "…" not in x["titre"],
            propose=not questions and x["code"] in HABITUEL,
        )
        for x in modeles(db, annee)
        if x["code"] not in ("candidat", "libre")
    ]


def _questions(db, annee, codes):
    """Questions tirées des modèles choisis, par code. L'élection du conseil est suivie d'un vote par membre noté au carnet."""
    par = {x["code"]: x for x in modeles(db, annee)}
    res = {code: [par[code]] for code in codes}
    if "conseil" in res:
        res["conseil"] += [
            dict(
                titre=CANDIDAT + nom, majorite="25", texte=f"L'assemblée élit {nom} membre du conseil syndical.", sous=1
            )
            for nom in _conseil(db)
        ]
    return res


def ajouter_points(db, ident, codes):
    """Ajoute les points classiques cochés, chacun à sa place habituelle. Les questions déjà là ne changent pas."""
    a = _ouverte(db, ident)
    actuelles = lignes(db, "SELECT * FROM resolution WHERE assemblee=? ORDER BY rang, id", ident)
    libres = [x["code"] for x in points_classiques(db, a["annee"], actuelles) if not x["present"]]
    choisis = [c for c in libres if c in codes]
    if not choisis:
        raise Erreur("Cochez au moins un point qui n'est pas déjà à l'ordre du jour.")
    place = {code: i for i, (code, *_) in enumerate(MODELES)}
    # Chaque groupe est une question suivie de ses votes séparés. Une question libre reste derrière celle qui la précède.
    groupes = []
    for r in actuelles:
        if r["sous"] and groupes:
            groupes[-1][1].append(r["id"])
        else:
            groupes.append((min((place[c] for c in _modeles_de(r["titre"])), default=None), [r["id"]]))
    titres = {r["titre"] for r in actuelles}
    for code, questions in _questions(db, a["annee"], choisis).items():
        ids = [_inserer(db, ident, 0, q) for q in questions if not q.get("sous") or q["titre"] not in titres]
        avant = [i for i, (p, _) in enumerate(groupes, 1) if p is not None and p <= place[code]]
        groupes.insert(avant[-1] if avant else 0, (place[code], ids))
    ordre = [i for _, ids in groupes for i in ids]
    db.executemany("UPDATE resolution SET rang=? WHERE id=?", [(k, x) for k, x in enumerate(ordre, 1)])
    return len(choisis)


def _inserer(db, ident, rang, r):
    return db.execute(
        "INSERT INTO resolution(assemblee,rang,titre,texte,majorite,cle,sous) VALUES(?,?,?,?,?,?,?)",
        (ident, rang, r["titre"], r.get("texte", ""), r["majorite"], r.get("cle"), r.get("sous", 0)),
    ).lastrowid


def _annee_suivante(texte, ecart):
    """Avance d'autant les années d'un texte repris (exercices, budget), sans toucher aux dates complètes passées
    ni aux montants.
    """
    return (
        re.sub(
            r"(?<![\d.,/])(20\d\d)(?![\d,.]*\d| ?€)",
            lambda x: str(int(x[1]) + ecart),
            re.sub(r"(\d\d/\d\d/)(20\d\d)", lambda x: x[1] + str(int(x[2]) + ecart), texte),
        )
        if ecart
        else texte
    )


def personnes(db, numeros=None):
    """Noms à proposer pour une assemblée, pris dans les fiches : une entrée par personne, même pour un couple.

    numeros : les copropriétaires à garder ; sinon, tous ceux qui ne sont pas partis.
    """
    res = []
    for c in lignes(db, "SELECT * FROM coproprietaire WHERE syndicat=0 ORDER BY nom, numero"):
        if c["numero"] not in numeros if numeros is not None else c["sortie"]:
            continue
        for civilite, nom in ((c["civilite"], c["nom"]), (c["civilite2"], c["nom2"])):
            if nom:  # « M. et Mme » ne désigne pas une seule personne
                res.append(nom if " et " in civilite else f"{civilite} {nom}".strip())
    return res


def _reconnaitre(noms, texte):
    """Le nom de la fiche qui correspond à un nom écrit à la main, ou None s'il n'y en a pas un seul."""
    mots = lambda t: set(re.findall(r"\w+", majuscules(t))) - {"M", "MR", "MME", "MLLE", "MONSIEUR", "MADAME", "ET"}
    dits = mots(texte)
    trouves = [nom for nom in noms if dits and mots(nom) and (dits <= mots(nom) or mots(nom) <= dits)]
    return trouves[0] if len(trouves) == 1 else None


def _conseil(db):
    """Membres du conseil syndical notés au carnet, sous le nom de leur fiche. Les autres ne sont pas proposés."""
    noms, dits = personnes(db), db.execute("SELECT objet FROM carnet WHERE rubrique='Conseil syndical' ORDER BY id")
    return list(dict.fromkeys(filter(None, (_reconnaitre(noms, objet) for (objet,) in dits))))


def _candidat(noms, r):
    """Une question « Élection de … » reprise d'une autre assemblée, avec le nom de la fiche s'il est reconnu."""
    dit = r["titre"].removeprefix(CANDIDAT).strip()
    nom = _reconnaitre(noms, dit) if r["titre"].startswith(CANDIDAT) else None
    return r | {k: r[k].replace(dit, nom) for k in ("titre", "texte")} if nom else r


def creer(db, d):
    """Crée une assemblée, avec les questions habituelles ou celles d'une assemblée précédente."""
    v = dict(nature="annuelle", heure="", lieu="") | _valider(db, d)
    if not v.get("date") or not v.get("cle"):
        raise Erreur("Indiquez la date et la clé de vote.")
    v.setdefault("annee", int(v["date"][:4]) - 1)
    source = str(d.get("source", "habituel"))
    ancienne = lire(db, int(source)) if source.isdigit() else None
    if ancienne:
        v = {k: ancienne[k] for k in ("precisions", "consultation", "pieces", "autres_pieces")} | v
    else:
        v = (
            dict(
                consultation="sur rendez-vous à convenir avec le syndic, pendant les heures ouvrables, jusqu'à la veille de l'assemblée",
                pieces="annexe1,annexe2,annexe3,annexe4,annexe5,depenses,budget" if v["nature"] == "annuelle" else "",
            )
            | v
        )
    ident = db.execute(
        f"INSERT INTO assemblee({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values())
    ).lastrowid
    if ancienne:
        noms = personnes(db)
        for i, r in enumerate(resolutions(db, ancienne), 1):
            r = _candidat(noms, r | dict(texte=r["texte_adopte"].strip() or r["texte"]))
            _inserer(
                db, ident, i, r | {k: _annee_suivante(r[k], v["annee"] - ancienne["annee"]) for k in ("titre", "texte")}
            )
    elif source == "habituel":
        questions = sum(_questions(db, v["annee"], HABITUEL).values(), [])
        for rang, r in enumerate(questions, 1):
            _inserer(db, ident, rang, r)
    return ident


def modifier(db, ident, valeurs):
    """Change la date, le lieu, l'exercice ou les pièces jointes."""
    a, v = _ouverte(db, ident), _valider(db, valeurs)
    if not v:
        return
    db.execute(f"UPDATE assemblee SET {','.join(k + '=?' for k in v)} WHERE id=?", (*v.values(), ident))
    if v.get("date", a["date"]) != a["date"]:
        for r in lignes(
            db,
            "SELECT recu_le FROM assemblee_presence WHERE assemblee=? AND mode='correspondance' AND recu_le>?",
            ident,
            limite_vote(v["date"]),
        ):
            raise Erreur("Un vote par correspondance déjà noté serait reçu trop tard pour cette date.")


def supprimer(db, ident):
    """Supprime une assemblée et tout ce qui en dépend."""
    lire(db, ident)
    db.execute("DELETE FROM vote WHERE resolution IN (SELECT id FROM resolution WHERE assemblee=?)", (ident,))
    for t in ("resolution", "assemblee_presence", "assemblee_voix"):
        db.execute(f"DELETE FROM {t} WHERE assemblee=?", (ident,))
    db.execute("DELETE FROM assemblee WHERE id=?", (ident,))


def _resolution(db, ident):
    """Une question, ou une erreur si elle n'existe pas."""
    r = db.execute("SELECT * FROM resolution WHERE id=?", (ident,)).fetchone()
    if not r:
        raise Erreur("Résolution introuvable.")
    _ouverte(db, r["assemblee"])
    return dict(r)


def enregistrer_resolution(db, ident, assemblee, v):
    """Ajoute une question à l'ordre du jour, ou la modifie."""
    v = {
        k: v[k]
        for k in ("titre", "texte", "majorite", "cle", "sous", "retiree", "second", "texte_adopte", "commentaire")
        if k in v
    }
    if "majorite" in v and v["majorite"] not in MAJORITES:
        raise Erreur("Majorité inconnue.")
    if ("titre" in v or not ident) and not str(v.get("titre", "")).strip():
        raise Erreur("L'intitulé est obligatoire.")
    for k in ("sous", "retiree", "second"):
        if k in v:
            v[k] = int(str(v[k]) in ("1", "True"))
    if "cle" in v:
        v["cle"] = int(v["cle"]) if v["cle"] else None
        if v["cle"] and (v["cle"] in m.CLES_EAU or not un(db, "SELECT 1 FROM tantieme WHERE cle=?", v["cle"])):
            raise Erreur("Cette clé n'a pas de tantièmes.")
    if not ident:
        _ouverte(db, assemblee)
        return _inserer(
            db,
            assemblee,
            (un(db, "SELECT max(rang) FROM resolution WHERE assemblee=?", assemblee) or 0) + 1,
            dict(majorite="24") | v,
        )
    _resolution(db, ident)
    db.execute(f"UPDATE resolution SET {','.join(k + '=?' for k in v)} WHERE id=?", (*v.values(), ident))
    if v.get("second") == 0:
        db.execute("DELETE FROM vote WHERE resolution=? AND tour=2", (ident,))
    return ident


def deplacer_resolution(db, ident, sens):
    """Monte ou descend une question d'un rang."""
    r = _resolution(db, ident)
    ids = [x["id"] for x in lignes(db, "SELECT id FROM resolution WHERE assemblee=? ORDER BY rang, id", r["assemblee"])]
    i = ids.index(ident)
    j = i + (1 if sens > 0 else -1)
    if 0 <= j < len(ids):
        ids[i], ids[j] = ids[j], ids[i]
    db.executemany("UPDATE resolution SET rang=? WHERE id=?", [(k, x) for k, x in enumerate(ids, 1)])


def supprimer_resolution(db, ident):
    """Retire une question de l'ordre du jour."""
    _resolution(db, ident)
    db.execute("DELETE FROM vote WHERE resolution=?", (ident,))
    db.execute("DELETE FROM resolution WHERE id=?", (ident,))


def noter_presence(db, ident, num, v):
    """Note qui est présent, représenté ou vote par correspondance, en contrôlant les pouvoirs."""
    a = _ouverte(db, ident)
    pres = presences(db, a)
    if num not in pres:
        raise Erreur("Ce copropriétaire n'a pas de voix dans cette assemblée.")
    avant, mode = pres[num]["mode"], v.get("mode", pres[num]["mode"])
    if mode not in MODES:
        raise Erreur("Mode de participation inconnu.")
    p = (
        pres[num]
        | {k: str(v[k]).strip() for k in ("mandataire", "mandataire_nom", "recu_le", "arrivee", "depart") if k in v}
        | {k: int(bool(v[k])) for k in ("en_blanc", "second_vote") if k in v}
        | dict(mode=mode)
    )
    if mode != "represente":
        p |= dict(mandataire="", mandataire_nom="", en_blanc=0)
    elif p["mandataire"]:
        p["mandataire_nom"] = ""
        if p["mandataire"] == num or p["mandataire"] not in pres:
            raise Erreur("Choisissez un autre mandataire.")
        if p["mandataire"] == _syndic(db):
            raise Erreur(
                "Le syndic ne peut pas recevoir de pouvoir (loi du 10 juillet 1965, article 22). Choisissez un autre mandataire."
            )
    elif not p["mandataire_nom"]:
        raise Erreur("Indiquez le mandataire.")
    if mode != "correspondance":
        p |= dict(recu_le="", second_vote=0)
    elif p["recu_le"] and m.date_valide(p["recu_le"]) > limite_vote(a["date"]):
        d = limite_vote(a["date"])
        raise Erreur(
            f"Ce vote par correspondance est arrivé trop tard : il devait être reçu au plus tard le {d[8:]}/{d[5:7]}/{d[:4]} (trois jours francs). Il ne peut pas être pris en compte."
        )
    if mode not in SUR_PLACE:
        p |= dict(arrivee="", depart="")
    verifier_mandats(db, a, pres | {num: p})
    db.execute(
        f"INSERT OR REPLACE INTO assemblee_presence(assemblee,coproprietaire,{','.join(p)}) VALUES(?,?,{','.join('?' * len(p))})",
        (ident, num, *p.values()),
    )
    # Un vote par correspondance ne compte plus si son auteur vient ou se fait représenter, et inversement (décret, art. 14-1).
    if mode != avant and not (mode in SUR_PLACE and avant in SUR_PLACE):
        db.execute(
            "DELETE FROM vote WHERE coproprietaire=? AND resolution IN (SELECT id FROM resolution WHERE assemblee=?)",
            (num, ident),
        )


def voter(db, ident, tour, votes):
    """Enregistre les votes d'une question, pour un tour."""
    r = _resolution(db, ident)
    a = lire(db, r["assemblee"])
    voix, pres = electeurs(db, a, r["cle"] or a["cle"]), presences(db, a)
    if tour not in (1, 2) or r["majorite"] == "sans" or (tour == 2 and not r["second"]):
        raise Erreur("Ce vote n'est pas ouvert.")
    for num, choix in votes.items():
        if (
            num not in voix
            or pres.get(num, {}).get("mode", "absent") == "absent"
            or (tour == 2 and pres[num]["mode"] == "correspondance")
        ):
            raise Erreur("Ce copropriétaire ne participe pas à ce vote.")
        if choix and choix not in CHOIX:
            raise Erreur("Vote inconnu.")
        db.execute("DELETE FROM vote WHERE resolution=? AND coproprietaire=? AND tour=?", (ident, num, tour))
        if choix:
            db.execute("INSERT INTO vote VALUES(?,?,?,?)", (ident, num, tour, choix))


def terminer(db, ident):
    """Fige les voix, les noms et les résultats."""
    a = _ouverte(db, ident)
    rs = resolutions(db, a)
    if all(p["mode"] == "absent" for p in presences(db, a).values()):
        raise Erreur("Notez d'abord les présences.")
    incompletes = [r["repere"] for r in rs if any(d["manquants"] for d in resultats(db, a, [r]).get(r["id"], []))]
    if incompletes:
        raise Erreur(f"Des votes restent à saisir pour : {', '.join(incompletes)}.")
    for cle in {a["cle"], *(r["cle"] for r in rs if r["cle"])}:
        for n, e in electeurs(db, a, cle).items():
            db.execute(
                "INSERT INTO assemblee_voix VALUES(?,?,?,?,?,?,?,?)",
                (ident, cle, n, e["nom"], e["adresse"], json.dumps(e["lots"]), e["voix"], e["reduit"]),
            )
    db.execute("UPDATE assemblee SET terminee_le=? WHERE id=?", (m.aujourdhui(), ident))


def rouvrir(db, ident):
    """Permet de corriger une assemblée terminée."""
    lire(db, ident)
    db.execute("DELETE FROM assemblee_voix WHERE assemblee=?", (ident,))
    db.execute("UPDATE assemblee SET terminee_le='' WHERE id=?", (ident,))
