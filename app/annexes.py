"""Les cinq annexes comptables de la copropriété, et les contrôles entre elles.

Modèles : décret n° 2005-240 du 14 mars 2005, modifié par les décrets n° 2016-1914 (fonds de travaux) et n° 2020-1229
(délégation au conseil syndical). Seules les lignes utilisées sont imprimées.
"""

import collections
import datetime

import metier as m
from documents import TRAVAUX, _budget, _cles, _en_cours, _exercice, _realise, entete, feuille, fr, h, ou_vide, page
from documents import params, table
from metier import Erreur, euros, lignes, un

PRODUITS_TRAVAUX = ("702", "703", "704", "705", "706", "712", "718", "78")
EXCEPTIONNEL = (
    "677",
    "678",
    "68",
    "718",
    "78",
)  # le reste des comptes de travaux va avec les travaux de l'article 14-2

TITRES = {
    1: "Annexe 1 : état financier après répartition",
    2: "Annexe 2 : compte de gestion général et budget prévisionnel",
    3: "Annexe 3 : compte de gestion pour opérations courantes et budget prévisionnel",
    4: "Annexe 4 : compte de gestion pour travaux de l'article 14-2 et opérations exceptionnelles hors budget",
    5: "Annexe 5 : état des travaux de l'article 14-2 et opérations exceptionnelles votés non encore clôturés",
}

# Annexe 1 : (début des comptes, intitulé), dans l'ordre du modèle. Un compte va à la ligne qui a le plus long début commun.
TRESORERIE = (
    ("50", "50 Fonds placés"),
    ("51", "51 Banques ou fonds disponibles en banque (1)"),
    ("53", "53 Caisse"),
    ("5", "Autres"),
)
PROVISIONS = (
    ("102", "102 Provisions pour travaux"),
    ("1031", "1031 Avances de trésorerie"),
    ("1032", "1032 Avances travaux"),
    ("103", "1033 Autres avances"),
    ("105", "105 Fonds de travaux"),
    ("106", "106 Provisions pour travaux de la délégation au conseil syndical"),
    ("13", "131 Subventions en instance d'affectation"),
    ("12", "12 Solde en attente sur travaux et opérations exceptionnelles"),
    ("1", "Autres"),
)
CREANCES = (
    ("45", "45 Copropriétaires, sommes exigibles restant à recevoir (2)"),
    ("459", "459 Copropriétaires, créances douteuses (2)"),
    ("40", "40 Fournisseurs débiteurs"),
    ("42", "42 à 44 Autres créances"),
    ("43", "42 à 44 Autres créances"),
    ("44", "42 à 44 Autres créances"),
    ("46", "46 Débiteurs divers"),
    ("47", "47 Compte d'attente"),
    ("48", "48 Comptes de régularisation"),
    ("4", "Autres"),
)
DETTES = (
    ("45", "45 Copropriétaires, excédents versés (2)"),
    ("40", "40 Fournisseurs"),
    ("42", "42 à 44 Autres dettes"),
    ("43", "42 à 44 Autres dettes"),
    ("44", "42 à 44 Autres dettes"),
    ("46", "46 Créditeurs divers"),
    ("47", "47 Compte d'attente"),
    ("48", "48 Comptes de régularisation"),
    ("49", "49 Dépréciation des comptes de tiers (2)"),
    ("4", "Autres"),
)

# Lignes absentes du modèle, imprimées seulement si un compte les demande (1032 : supprimée en 2020).
HORS_MODELE = {"1032 Avances travaux", "40 Fournisseurs débiteurs", "Autres"}

RUBRIQUES = {
    "60": "60 Achats de matières et fournitures",
    "61": "61 Services extérieurs",
    "62": "62 Frais d'administration et honoraires",
    "63": "63 Impôts, taxes et versements assimilés",
    "64": "64 Frais de personnel",
    "65": "65 Montant alloué au conseil syndical",
    "66": "66 Charges financières",
}


def est_travaux(compte):
    """Vrai pour les travaux de l'article 14-2 et les opérations exceptionnelles, faux pour les opérations courantes."""
    return compte.startswith(TRAVAUX + PRODUITS_TRAVAUX) and not compte.startswith("7061")


def _est_provision(compte):
    """Sommes demandées aux copropriétaires, à ne pas confondre avec les autres produits."""
    return compte.startswith("70")


# --- Annexe 1 -----------------------------------------------------------------------------------


def _soldes(db, date):
    """{compte: débit moins crédit} à une date, pour les comptes de bilan et pour ce qui n'est pas encore réparti."""
    return {
        r["compte"]: r["s"]
        for r in lignes(db, "SELECT compte, sum(debit-credit) s FROM ecriture WHERE date<=? GROUP BY compte", date)
        if r["s"]
    }


def _dates(ex):
    veille = datetime.date.fromisoformat(ex["debut"]) - datetime.timedelta(days=1)
    return [veille.isoformat(), ex["fin"]]


def _bloc(soldes, modele, classe, signe):
    """Lignes d'un cadre de l'annexe 1 : {intitulé: [exercice précédent, exercice clos]}, dans l'ordre du modèle.

    Un compte de tiers va parmi les créances ou les dettes selon son solde.
    """
    res = {}
    for i, s in enumerate(soldes):
        for compte, solde in s.items():
            v = solde * signe
            if compte[0] != classe or (classe == "4" and v < 0):
                continue
            rang = max((k for k, x in enumerate(modele) if compte.startswith(x[0])), key=lambda k: len(modele[k][0]))
            res.setdefault((rang, modele[rang][1]), [0, 0])[i] += v
    reunis = {}
    for k, (_, intitule) in enumerate(modele):  # toutes les lignes du modèle, même vides
        if intitule not in HORS_MODELE:
            res.setdefault((k, intitule), [0, 0])
    for (_, intitule), v in sorted(res.items()):
        reunis[intitule] = [a + b for a, b in zip(reunis.get(intitule, (0, 0)), v)]
    return reunis


def _etat_financier(db, ex):
    """Cadres et totaux de l'annexe 1."""
    soldes = [_soldes(db, d) for d in _dates(ex)]
    blocs = dict(
        tresorerie=_bloc(soldes, TRESORERIE, "5", 1),
        provisions=_bloc(soldes, PROVISIONS, "1", -1),
        creances=_bloc(soldes, CREANCES, "4", 1),
        dettes=_bloc(soldes, DETTES, "4", -1),
    )
    total = {k: [sum(v[i] for v in b.values()) for i in (0, 1)] for k, b in blocs.items()}
    return dict(
        soldes=soldes,
        blocs=blocs,
        total=total,
        gauche=[a + b for a, b in zip(total["tresorerie"], total["creances"])],
        droite=[a + b for a, b in zip(total["provisions"], total["dettes"])],
        a_repartir=[-sum(v for c, v in s.items() if c[0] in "67") for s in soldes],
    )


def _annexe1(db, ex):
    e, corps = _etat_financier(db, ex), []

    def cadre(titre, gauche, droite, lib_gauche, lib_droite, tot_gauche, tot_droite):
        corps.append(("titre", titre))
        corps.append(("total", [lib_gauche, "", "", lib_droite, "", ""]))
        g, d = list(gauche.items()), list(droite.items())
        for i in range(max(len(g), len(d))):
            corps.append(
                [x for c in (g, d) for x in ((c[i][0], *map(ou_vide, c[i][1])) if i < len(c) else ("", "", ""))]
            )
        corps.append(("total", [f"Total {tot_gauche}", *map(euros, t[0]), f"Total {tot_droite}", *map(euros, t[1])]))

    b = e["blocs"]
    t = (e["total"]["tresorerie"], e["total"]["provisions"])
    cadre(
        "I. Situation financière et trésorerie",
        b["tresorerie"],
        b["provisions"],
        "Trésorerie",
        "Provisions et avances",
        "trésorerie disponible (I)",
        "provisions et avances (I)",
    )
    t = (e["total"]["creances"], e["total"]["dettes"])
    cadre("II. Créances et dettes", b["creances"], b["dettes"], "Créances", "Dettes", "créances (II)", "dettes (II)")
    corps.append(
        (
            "general",
            [
                "Total général (I) + (II)",
                *map(euros, e["gauche"]),
                "Total général (I) + (II)",
                *map(euros, e["droite"]),
            ],
        )
    )
    colonnes = ["Exercice précédent approuvé", "Exercice clos"]
    dates = _dates(ex)
    tetes = [f"{c}, au {fr(d)}" for c, d in zip(colonnes, dates)]
    html = table(["", *tetes, "", *tetes], corps, 1, "financier")
    emprunt = un(db, "SELECT 1 FROM ecriture WHERE compte LIKE '712%' OR compte LIKE '661%' LIMIT 1")
    html += f"<p>Emprunts, montant restant dû : {'……………… €, à compléter' if emprunt else 'néant'}."
    html += "<br>(1) Un montant négatif est un découvert en banque. (2) Le détail par copropriétaire suit.</p>"
    return html + _liste_nominative(db, e["soldes"], tetes)


def _liste_nominative(db, soldes, tetes):
    """Détail des créances et des dettes des copropriétaires, demandé par la note (2) du modèle."""
    noms = {r["compte"]: r["nom_complet"] for r in lignes(db, "SELECT compte, nom_complet FROM coproprietaire")}
    intitules = {r["numero"]: r["libelle"] for r in lignes(db, "SELECT numero, libelle FROM compte")}
    comptes = {c for s in soldes for c, v in s.items() if v and c.startswith(("45", "49"))}
    corps, tot = [], [0] * 4
    for c in sorted(comptes, key=lambda c: (noms.get(c) or intitules[c]).lower()):
        v = [max(s.get(c, 0) * signe, 0) for signe in (1, -1) for s in soldes]
        tot = [a + b for a, b in zip(tot, v)]
        corps.append([noms.get(c) or intitules[c], *map(ou_vide, v)])
    if not corps:
        return ""
    corps.append(("somme", ["Total", *map(euros, tot)]))
    return '<h2 class="page-suivante">Créances et dettes des copropriétaires</h2>' + table(
        ["Copropriétaire", *tetes, *tetes],
        corps,
        1,
        "",
        [("", 1), ("Sommes restant à recevoir", 2), ("Excédents versés", 2)],
    )


# --- Annexes 2, 3 et 4 --------------------------------------------------------------------------


def _colonnes(db, annee):
    """Charges des cinq colonnes : {(compte, clé): montant}."""
    return [
        _realise(db, annee - 1, "6"),
        _budget(db, annee),
        _realise(db, annee, "6"),
        _budget(db, annee + 1),
        _budget(db, annee + 2),
    ]


def _produits(db, annee, charges):
    """Produits des cinq colonnes. Un budget est appelé en entier : ses provisions valent ses charges courantes."""
    appel = m.reglage(db, "compte_appel")
    prevu = lambda b: {(appel, 0): sum(v for (c, _), v in b.items() if not est_travaux(c))}
    return [
        _realise(db, annee - 1, "7"),
        prevu(charges[1]),
        _realise(db, annee, "7"),
        prevu(charges[3]),
        prevu(charges[4]),
    ]


def _somme(sources, garde):
    return [sum(v for (c, _), v in s.items() if garde(c)) for s in sources]


def _moins(a, b):
    return [x - y for x, y in zip(a, b)]


def _tetes(annee):
    return [
        f"Exercice précédent approuvé {annee - 1} (N-1)",
        f"Exercice clos, budget voté {annee} (N)",
        f"Exercice clos, réalisé à approuver {annee} (N)",
        f"Budget prévisionnel en cours, voté {annee + 1} (N+1)",
        f"Budget prévisionnel à voter {annee + 2} (N+2)",
    ]


GROUPES = [("", 2), ("Pour approbation des comptes", 3), ("Pour le vote du budget prévisionnel", 2)]


def _lignes_nature(sources, garde, lib):
    """Lignes d'un côté de l'annexe 2 : [(intitulé, montants, titre de rubrique ou non)], et le total."""
    res, rubrique = [], None
    for c in sorted({c for s in sources for (c, _), v in s.items() if v and garde(c)}):
        if c[0] == "6" and not est_travaux(c) and c[:2] != rubrique:
            rubrique = c[:2]
            montants = _somme(sources, lambda x: garde(x) and x[:2] == rubrique)
            res.append((RUBRIQUES.get(rubrique, f"{rubrique} Autres charges"), [*map(ou_vide, montants)], True))
        res.append((f"{c} {lib[c]}", [*map(ou_vide, _somme(sources, lambda x: x == c))], False))
    return res or [("Néant", [""] * len(sources), False)], _somme(sources, garde)


def _annexe2(db, annee, lib):
    """Charges à gauche et produits à droite, comme dans le modèle."""
    charges = _colonnes(db, annee)
    produits, corps = _produits(db, annee, charges), []
    vide = ("", [""] * len(charges), False)

    def ligne(gauche, droite, classe=""):
        cellules = "".join(
            f'<td{" class=rubrique" if gras else ""}>{h(texte)}</td>' + "".join(f'<td class="n">{x}</td>' for x in v)
            for texte, v, gras in (gauche, droite)
        )
        corps.append(f'<tr class="{classe}">{cellules}</tr>')

    for nom, garde, numero, court in (
        ("opérations courantes", lambda c: not est_travaux(c), "I", " sur opérations courantes"),
        ("travaux et autres opérations exceptionnelles", est_travaux, "II", ""),
    ):
        k = len(charges) + 1
        corps.append(
            f'<tbody><tr class="titre"><td colspan="{k}">Charges pour {nom}</td><td colspan="{k}">Produits pour {nom}</td></tr>'
        )
        (g, ch), (d, pr) = _lignes_nature(charges, garde, lib), _lignes_nature(produits, garde, lib)
        for i in range(max(len(g), len(d))):
            ligne(g[i] if i < len(g) else vide, d[i] if i < len(d) else vide)
        ligne(("Sous-total", [*map(euros, ch)], False), ("Sous-total", [*map(euros, pr)], False), "total")
        # L'excédent s'ajoute aux charges et l'insuffisance aux produits : les deux totaux sont alors égaux.
        solde = _moins(pr, ch)
        ligne(
            (f"Solde (excédent{court})", [ou_vide(max(x, 0)) for x in solde], False),
            (f"Solde (insuffisance{court})", [ou_vide(max(-x, 0)) for x in solde], False),
            "total",
        )
        total = (f"Total {numero}", [euros(max(x)) for x in zip(ch, pr)], False)
        ligne(total, total, "total")
        corps.append("</tbody>")
    groupes = "".join(f'<th colspan="{n}">{h(x)}</th>' for x, n in [("", 1), *GROUPES[1:]] * 2)
    tetes = "".join(f"<th{c}>{h(x)}</th>" for x, c in [("", ""), *((x, ' class="n"') for x in _tetes(annee))] * 2)
    return (
        f'<table class="gestion"><thead><tr class="groupes">{groupes}</tr><tr>{tetes}</tr></thead>'
        f"{''.join(corps)}</table>"
    ) + _note_fonds(db, annee, (0, 1))


def _cotisation_en_charge(db, annee):
    """Cotisation au fonds de travaux passée en charge pendant un exercice, comme le faisaient d'anciennes comptabilités."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    return sum(
        e["debit"] - e["credit"]
        for e in (m.mouvements_exercice(db, ex, "6") if ex else [])
        if est_travaux(e["compte"]) and e["contrepartie"].startswith("105")
    )


def _cotisation_directe(db, annee):
    """Vrai si la cotisation d'un exercice est appelée directement au crédit du fonds de travaux."""
    return un(
        db,
        """SELECT 1 FROM ecriture e JOIN exercice x ON e.date BETWEEN x.debut AND x.fin
        WHERE x.annee=? AND e.journal='AP' AND e.compte LIKE '105%' AND e.credit>0 LIMIT 1""",
        annee,
    )


def _note_fonds(db, annee, recul):
    """Explique une cotisation au fonds de travaux présentée en charge dans une des colonnes réalisées."""
    notes = []
    for a in sorted(annee - r for r in recul):
        if not (s := _cotisation_en_charge(db, a)):
            continue
        # Les appels dépassent le budget courant d'au moins la cotisation : elle y était comprise.
        appels = _somme([_realise(db, a, "7")], lambda c: c.startswith("701"))[0]
        courant = _somme([_budget(db, a)], lambda c: not est_travaux(c))[0]
        comprise = not _cotisation_directe(db, a) and courant and appels >= courant + s
        note = f"En {a}, la cotisation de {euros(s)} € au fonds de travaux a été présentée en charges pour travaux"
        note += " et dans les appels de fonds sur budget." if comprise else "."
        if _cotisation_directe(db, a + 1) and not _cotisation_en_charge(db, a + 1):
            note += f" Depuis {a + 1}, elle est portée directement au fonds de travaux."
            if comprise:
                note += (
                    " Ce changement de présentation ne modifie ni le fonds de travaux, ni le solde des copropriétaires."
                )
        notes.append(f"<p>{note}</p>")
    return "".join(notes)


def _par_cle(db, sources, garde):
    """[(intitulé de la clé, clé)] où un compte retenu porte un montant."""
    cles = _cles(db)
    return [
        (cles.get(k, "Sans clé"), k) for k in sorted({k for s in sources for (c, k), v in s.items() if v and garde(c)})
    ]


def _annexe3(db, annee, lib):
    charges = _colonnes(db, annee)
    produits, corps = _produits(db, annee, charges), []
    courante = lambda c: not est_travaux(c)
    affecte = lambda c: courante(c) and not _est_provision(c)
    for titre, cle in _par_cle(db, charges + produits, lambda c: courante(c) and not _est_provision(c)):
        corps.append(("titre", titre))
        ch, pr = ([{k: v for k, v in s.items() if k[1] == cle} for s in x] for x in (charges, produits))
        for sources, garde in ((ch, courante), (pr, affecte)):
            for c in sorted({c for s in sources for (c, _), v in s.items() if v and garde(c)}):
                corps.append([c, lib[c], *map(ou_vide, _somme(sources, lambda x, c=c: x == c))])
        tc, tp = _somme(ch, courante), _somme(pr, affecte)
        corps.append(("total", ["", "Charges", *map(euros, tc)]))
        if any(tp):
            corps.append(("total", ["", "Produits affectés, autres que les provisions", *map(euros, tp)]))
        corps.append(("total", ["", "Net", *map(euros, _moins(tc, tp))]))
    net = _moins(_somme(charges, courante), _somme(produits, affecte))
    provisions = _somme(produits, lambda c: courante(c) and _est_provision(c))
    corps += [
        ("somme", ["Total des charges nettes", *map(euros, net)]),
        ("somme", ["Provisions des copropriétaires", *map(euros, provisions)]),
        (
            "general",
            [
                "Solde : excédent, ou insuffisance si négatif, affecté aux copropriétaires",
                *map(euros, _moins(provisions, net)),
            ],
        ),
    ]
    return table(["Compte", "Intitulé", *_tetes(annee)], corps, 2, "", GROUPES)


def _annexe4(db, annee, lib):
    vote, charges, produits = _budget(db, annee), _realise(db, annee, "6"), _realise(db, annee, "7")
    corps, general = [], [0] * 3
    for titre, total, garde in (
        (
            "Travaux de l'article 14-2",
            "Total des travaux de l'article 14-2",
            lambda c: est_travaux(c) and not c.startswith(EXCEPTIONNEL),
        ),
        ("Opérations exceptionnelles", "Total des opérations exceptionnelles", lambda c: c.startswith(EXCEPTIONNEL)),
    ):
        corps.append(("titre", titre))
        cles, tot = _par_cle(db, (vote, charges, produits), garde), [0] * 3
        if not cles:
            corps.append(["", "Néant", "", "", "", ""])
        for nom, cle in cles:
            corps.append(("compte", nom))
            for c in sorted(
                {c for s in (vote, charges, produits) for (c, k), v in s.items() if v and k == cle and garde(c)}
            ):
                v = [s.get((c, cle), 0) for s in (vote, charges, produits)]
                tot = [a + b for a, b in zip(tot, v)]
                corps.append([c, lib[c], *map(ou_vide, v), euros(v[2] - v[1])])
        corps.append(("total", ["", total, *map(euros, tot), euros(tot[2] - tot[1])]))
        general = [a + b for a, b in zip(general, tot)]
    corps.append(
        (
            "general",
            [
                "Total des travaux de l'article 14-2 et des opérations exceptionnelles",
                *map(euros, general),
                euros(general[2] - general[1]),
            ],
        )
    )
    tetes = [
        "Compte",
        "Intitulé",
        f"Dépenses votées {annee}",
        "Dépenses",
        "Provisions appelées, emprunts et subventions reçus, affectation du fonds de travaux",
        "Solde : excédent, ou insuffisance si négatif",
    ]
    groupes = [("", 2), ("Exercice clos", 1), (f"Exercice clos, réalisé à approuver {annee}", 3)]
    return table(tetes, corps, 2, "", groupes) + _note_fonds(db, annee, (0,))


# --- Annexe 5 -----------------------------------------------------------------------------------


def _travaux_en_attente(db, ex):
    """Solde des comptes qui gardent les sommes de travaux non terminés, à la fin de l'exercice."""
    return -sum(v for c, v in _soldes(db, ex["fin"]).items() if c.startswith(("102", "1032", "106", "12", "13")))


def _annexe5(db, ex, vide):
    tetes = [
        "Travaux ou opération",
        "A. Travaux votés, montant et date",
        "B. Travaux payés, montant et date",
        "C. Travaux réalisés, montant et date",
        "D. Appels travaux, emprunts et subventions reçus, affectation du fonds de travaux, montant et date",
        "E = D - C. Solde en attente sur travaux",
        "F. Subventions et emprunts à recevoir, montant et date",
    ]
    if vide or _travaux_en_attente(db, ex):
        return table(tetes, [[" "] * 7 for _ in range(12)] + [("total", ["Total", *[""] * 6])], 1, "presence")
    corps = [["Néant", *[""] * 6], ("somme", ["Total", *[euros(0)] * 6])]
    return table(tetes, corps, 1) + (
        '<p class="alerte ecran">Des travaux votés ne sont pas terminés ? '
        f'<a href="/doc/annexe?numero=5&amp;annee={ex["annee"]}&amp;vide=1">Ouvrez le tableau à compléter à la main</a>.'
        " Ce message ne s'imprime pas.</p>"
    )


# --- Contrôles et édition -----------------------------------------------------------------------


def controles(db, annee):
    """Écarts entre les annexes, ou raisons de ne pas encore les envoyer : [(annexes concernées, message)]."""
    ex, res = _exercice(db, annee), []
    if not ex["cloture_le"]:
        res.append(
            (
                (1,),
                f"L'annexe 1 présente les comptes après répartition : clôturez l'exercice {annee} avant de l'envoyer.",
            )
        )
    e = _etat_financier(db, ex)
    ecart = e["gauche"][1] - e["droite"][1]
    a_repartir = e["a_repartir"][1] if not ex["cloture_le"] else 0
    if a_repartir:
        res.append(((1,), f"{euros(a_repartir)} € restent à répartir entre les copropriétaires à la clôture."))
    if ecart != a_repartir:
        conseil = "" if ex["cloture_le"] else " Un petit écart se corrige avec « Arrondis », avant la clôture."
        res.append(
            (
                (1,),
                f"Annexe 1 : écart de {euros(ecart - a_repartir)} € entre les deux totaux au {fr(ex['fin'])}.{conseil}",
            )
        )
    # Le résultat des annexes 2 à 4 doit être celui réparti entre les copropriétaires.
    charges, produits = _realise(db, annee, "6"), _realise(db, annee, "7")
    resultat = sum(produits.values()) - sum(charges.values())
    ecritures = -un(
        db,
        """SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE journal<>'RP' AND date BETWEEN ? AND ?
        AND substr(compte,1,1) IN ('6','7')""",
        ex["debut"],
        ex["fin"],
    )
    if resultat != ecritures:
        res.append(
            (
                (2, 3, 4),
                f"Annexes 2, 3 et 4 : écart de {euros(resultat - ecritures)} € avec les écritures de l'exercice.",
            )
        )
    sans_cle = sum(abs(v) for (c, k), v in [*charges.items(), *produits.items()] if not k and not _est_provision(c))
    if sans_cle:
        res.append(((3, 4), f"Annexes 3 et 4 : {euros(sans_cle)} € n'ont pas de clé de répartition."))
    if attente := _travaux_en_attente(db, ex):
        res.append(
            (
                (5,),
                f"Annexe 5 : l'annexe 1 garde {euros(attente)} € pour des travaux non terminés. Complétez le tableau à"
                " la main. Le total de sa colonne E doit être égal au solde en attente sur travaux de l'annexe 1.",
            )
        )
    return res


def annexe(db, numero, annee, vide=False):
    """Annexe 1 à 5 d'un exercice. vide : annexe 5 à compléter à la main."""
    if numero not in TITRES:
        raise Erreur("Annexe inconnue.")
    ex, p, titre = _exercice(db, annee), params(db), TITRES[numero]
    lib = {c["numero"]: c["libelle"] for c in lignes(db, "SELECT numero, libelle FROM compte")}
    provisoire = _en_cours(ex) or (numero == 1 and not ex["cloture_le"])
    note = "<p class=\"alerte\">Document provisoire : l'exercice n'est pas clôturé.</p>" if provisoire else ""
    note += "".join(f'<p class="alerte ecran">{h(x)}</p>' for n, x in controles(db, annee) if numero in n)
    html = {
        1: lambda: _annexe1(db, ex),
        2: lambda: _annexe2(db, annee, lib),
        3: lambda: _annexe3(db, annee, lib),
        4: lambda: _annexe4(db, annee, lib),
        5: lambda: _annexe5(db, ex, vide),
    }[numero]()
    nom = p.get("carnet_syndic_nom")
    signature = f"<p>Établi le {fr(m.aujourdhui())} par le syndic{f', {h(nom)}' if nom else ''}.</p>"
    periode = f"Exercice du {fr(ex['debut'])} au {fr(ex['fin'])}"
    return page(titre, feuille(entete(p, titre, periode) + note + html + signature), True)
