"""État daté remis au notaire et certificat de l'article 20.

Les rubriques suivent le modèle employé par les notaires. Il est antérieur au décret n° 2025-1292 du 22 décembre 2025, qui a
ajouté à l'état daté les sommes d'un emprunt du syndicat : elles sont ici aux lignes 8 et 9 de la première partie.
"""

import etat_date
import metier as m
from documents import entete, euros, extrait_carnet, feuille, fr, h, page, params, table
from metier import Erreur, un
from releves import en_centimes

PLAFOND = 38000  # décret n° 2020-153 du 21 février 2020 : l'état daté ne peut pas être facturé plus de 380 € TTC
POINTS = "." * 24
STYLE = """td,th{padding-top:.9mm;padding-bottom:.9mm}h2{break-after:avoid;margin:5mm 0 1.5mm}p{margin:2mm 0}
.ecran{border:1px solid #b98a00;padding:3mm;margin:4mm 0}.cadres{display:flex;margin:5mm 0}
.cadres>div{flex:1;border:1px solid #55616a;padding:2.5mm;min-height:28mm}.cadres>div+div{border-left:0}
.encart{border:1px solid #55616a;padding:2.5mm;margin:4mm 0;break-inside:avoid}.vide td{height:9mm}
@media print{.ecran{display:none}}"""


def _cases(choix):
    """« oui » et « non », cochés d'après « oui », « non » ou rien."""
    return " &nbsp; ".join(f"{'☒' if choix == k else '☐'} {k}" for k in ("oui", "non"))


def _suivi(db, date, *comptes):
    """« Néant », ou « à compléter » si la comptabilité a un solde sur l'un de ces comptes : l'application n'en connaît pas la part de chaque lot."""
    solde = any(
        un(db, "SELECT sum(debit-credit) FROM ecriture WHERE compte LIKE ? AND date<=? GROUP BY compte", c + "%", date)
        for c in comptes
    )
    return f"À compléter {POINTS}" if solde else "Néant"


def _somme(montants):
    return euros(sum(x for x in montants if isinstance(x, int)))


def _corps(lignes_):
    return [
        (l[0], [l[1][0], *map(_texte, l[1][1:])]) if isinstance(l, tuple) else [l[0], *map(_texte, l[1:])]
        for l in lignes_
    ]


def _texte(v):
    return euros(v) if isinstance(v, int) else v


def _adresse(c):
    return "<br>".join(h(x) for x in (c["adresse1"], c["adresse2"], f"{c['cp']} {c['ville']}".strip()) if x)


def _identification(p, r, q):
    """Immeuble, vendeur, lots et nature de la vente."""
    immeuble = "<br>".join(
        h(x) for x in (p.get("immeuble"), p.get("immeuble_adresse"), f"{p.get('cp', '')} {p.get('ville', '')}") if x
    )
    gratuit = q.get("mutation") == "gratuit"
    lots = "<br>".join(
        h(f"{l['numero']} ({' '.join(x for x in (l['type'], l['batiment'], l['etage']) if x)})") for l in r["lots"]
    )
    return f"""<div class="cadres"><div><b>Immeuble</b><br>{immeuble}</div>
<div><b>Copropriétaire cédant</b><br>{h(r['vendeur']['intitule'])}<br>{_adresse(r['vendeur'])}</div>
<div><b>Lots</b><br>{lots}</div>
<div><b>Mutation</b><br>{'☐' if gratuit else '☒'} à titre onéreux<br>{'☒' if gratuit else '☐'} à titre gratuit</div></div>"""


def _signataires(p, q):
    """Notaire qui a fait la demande, et syndic qui répond. Les coordonnées viennent de « Coordonnées et courriers »."""
    notaire = h(q.get("notaire", "").strip()).replace("\n", "<br>") or f"<br>Référence du dossier : {POINTS}"
    syndic = "<br>".join(
        h(x)
        for x in (p.get("syndicat"), p.get("adresse"), f"{p.get('cp', '')} {p.get('ville', '')}", p.get("email"))
        if x
    )
    return f"""<div class="cadres"><div><b>Office notarial</b><br>{notaire}</div>
<div><b>Délivré par le syndic</b><br>{syndic}</div>
<div><b>Date :</b> {fr(m.aujourdhui())}<br><b>Cachet et signature :</b></div></div>"""


def _frais(q):
    texte = (q.get("frais") or "").strip()
    try:
        frais = en_centimes(texte) if texte else 0
    except ValueError:
        frais = -1
    if frais < 0:
        raise Erreur("Les frais de l'état daté s'écrivent comme 150 ou 150,00.")
    return frais


def _calculer(db, q):
    r = etat_date.calculer(db, etat_date.lire_lots(q), q["date"])
    r["frais"] = _frais(q)
    if r["frais"] > PLAFOND:
        r["notes"].append(f"Les frais de l'état daté sont plafonnés à {euros(PLAFOND)} € TTC.")
    return r


def _notes(r):
    """Rappels pour le syndic, à l'écran seulement."""
    return (
        "<div class=\"ecran\"><b>À vérifier avant d'imprimer (ce cadre n'est pas imprimé)</b><ul>"
        + "".join(f"<li>{h(n)}</li>" for n in r["notes"])
        + "</ul></div>"
        if r["notes"]
        else ""
    )


def etat(db, q):
    """État daté, à relire et à compléter par le syndic."""
    r, p, date = _calculer(db, q), params(db), q["date"]
    du, suivi = r["du"], lambda *comptes: _suivi(db, date, *comptes)
    r["notes"].append(
        "« Néant » signifie que la comptabilité ne contient rien de tel : vérifiez ces lignes, surtout si le syndicat a un emprunt."
    )
    avance = [x for x in r["parts"] if x["genre"] == "avance"][0]
    reserve = f"À compléter {POINTS}" if avance["probleme"] else avance["part"]
    direct = q.get("avance") != "syndicat"  # l'acquéreur rembourse l'avance au vendeur, sans passer par le syndicat
    autres_avances, emprunt = suivi("1032", "1033"), suivi("16")

    corps = entete(p, "État daté", f"Situation au {fr(date)}, date envisagée pour la mutation")
    corps += _notes(r) + _identification(p, r, q)
    corps += f"""<div class="encart"><b>Désignation de l'acquéreur</b> (loi du 10 juillet 1965, art. 20, II)<br><br><br><br></div>
<p>Cet état comprend trois parties et une annexe, prévues à l'article 5 du décret n° 67-223 du 17 mars 1967. Le certificat de l'article 20 est délivré à part.</p>"""
    corps += _signataires(p, q)

    # Première partie
    montants = [
        ("Provisions exigibles, budget prévisionnel (D. art. 5, 1° a)", du["budget"]),
        ("Provisions exigibles, dépenses hors budget prévisionnel (D. art. 5, 1° b)", du["hors_budget"]),
        ("Charges impayées sur les exercices antérieurs (D. art. 5, 1° c)", du["anterieurs"]),
        ("Sommes devenues exigibles du fait de la vente, article 33 de la loi (D. art. 5, 1° d)", "Néant"),
        ("Avance constituant la réserve (D. art. 5, 1° e, et 35, 1°)", du["reserve"]),
        ("Autres avances et provisions (D. art. 5, 1° e, et 35, 4° à 7°)", du["avances"]),
        ("Avances représentant un emprunt (D. art. 45-1, al. 4)", emprunt),
        ("Cotisations au fonds de travaux (loi, art. 14-2-1)", du["fonds"]),
        ("Autres sommes exigibles du fait de la vente, condamnations, frais", du["autres"]),
        ("Frais de délivrance de l'état daté", r["frais"]),
        ("Emprunt du syndicat : montant restant dû par le vendeur (D. art. 5, 1° f)", emprunt),
        ("Emprunt du syndicat : somme versée par l'organisme de caution (D. art. 5, 1° g)", emprunt),
    ]
    numeros = ("1", "", "2", "3", "4", "", "", "5", "6", "7", "8", "9")
    total_a = _somme(v for _, v in montants)
    un_ = (
        "<h2>Première partie : sommes dues par le copropriétaire cédant</h2><p>Pour les lots objets de la mutation.</p>"
    )
    un_ += table(
        ["", "A. Au syndicat, au titre", "Montant"],
        [
            *([n, t, _texte(v)] for n, (t, v) in zip(numeros, montants)),
            ("total", ["", "Total A", total_a]),
        ],
        2,
    )
    un_ += table(
        ["B. À des tiers, au titre", "Montant"],
        [["Emprunts de certains copropriétaires, gérés par le syndic", emprunt], ("total", ["Total A + B", total_a])],
    )
    if r["autres"]:
        un_ += f"<p>Le compte du vendeur est commun à tous ses lots : ces sommes comprennent aussi ce qu'il doit pour les lots qu'il garde ({', '.join(map(str, r['autres']))}).</p>"
    if r["dettes"]:
        un_ += "<h2>Détail des sommes dues</h2>" + table(
            ["Date", "Détail", "Reste dû"],
            [[fr(x["date"]), x["libelle"], euros(x["reste"])] for x in r["dettes"]],
            2,
        )

    # Deuxième partie
    credit = max(-r["solde"], 0)
    deux = f"""<h2>Deuxième partie : sommes dont le syndicat pourrait être débiteur envers le copropriétaire cédant</h2>
<p>Pour les lots objets de la mutation.</p>"""
    deux += table(
        ["Au titre", "Montant"],
        _corps(
            [
                [
                    "A1. Avance constituant la réserve (D. art. 5, 2° a, et 35, 1°)",
                    "Entre les parties" if direct else reserve,
                ],
                ["A2. Autres avances et provisions (D. art. 35, 4° à 7°)", autres_avances],
                ["A3. Avances représentant un emprunt (D. art. 45-1, al. 4)", emprunt],
                [
                    "B. Provisions encaissées pour les périodes postérieures, après déchéance du terme (loi, art. 19-2 ; D. art. 5, 2° b)",
                    "Néant",
                ],
                ["C. Solde créditeur du compte du vendeur, non imputé", credit],
                ("total", ["Total A + B + C", _somme([0 if direct else reserve, credit])]),
            ]
        ),
    )
    montant = _texte(reserve) + (" €" if isinstance(reserve, int) else "")
    regle = (
        f"L'acquéreur rembourse directement au vendeur l'avance de trésorerie des lots, soit <b>{montant}</b>. Le syndicat ne la rembourse pas au vendeur et ne la réclame pas à l'acquéreur : elle reste attachée aux lots."
        if direct
        else f"Le syndicat rembourse au vendeur l'avance de trésorerie des lots, soit <b>{montant}</b>, et la réclame à l'acquéreur."
    )
    deux += f"""<p>{regle}</p><p>Le fonds de travaux est attaché aux lots : le syndicat ne le rembourse pas (loi, art. 14-2-1).</p>"""

    # Troisième partie
    trois = """<h2>Troisième partie : sommes incombant au nouveau copropriétaire</h2>
<p>Pour les lots objets de la mutation.</p>"""
    trois += table(
        ["1. Reconstitution des avances (D. art. 5, 3° a)", "Montant"],
        _corps(
            [
                ["Avance constituant la réserve (D. art. 35, 1°)", "Entre les parties" if direct else reserve],
                ["Autres avances et provisions (D. art. 35, 4° à 7°)", autres_avances],
                ["Avances représentant un emprunt (D. art. 45-1, al. 4)", emprunt],
            ]
        ),
    )
    for titre, genres in (
        ("2. Provisions non encore exigibles, budget prévisionnel (D. art. 5, 3° b)", ("budget",)),
        ("3. Provisions non encore exigibles, dépenses hors budget (D. art. 5, 3° c)", ("hors_budget",)),
        ("4. Cotisations au fonds de travaux et avances non encore exigibles", ("fonds", "avances", "reserve")),
    ):
        liste = [x for x in r["a_venir"] if x["genre"] in genres]
        trois += table(
            ["Exigible le", titre, "Montant"],
            [[fr(x["date"]), x["libelle"], euros(x["montant"])] for x in liste] or [["", "Néant", ""]],
            2,
        )
    trois += (
        "<p>Provisions connues jusqu'à la fin de l'exercice. Travaux votés et non encore appelés : voir plus loin.</p>"
    )

    # Annexe
    procedures = q.get("procedures", "").strip()
    objet = h(procedures).replace("\n", "<br>") if procedures else "" if q.get("sans_procedure") else POINTS * 4
    annexe = "<h2>Annexe à la troisième partie : informations</h2><h2>A. Quote-part des lots objets de la mutation</h2>"
    annexe += table(
        ["Exercice", "Appelée", "Réelle", "Appelée", "Réelle"],
        [
            [
                c["annee"],
                euros(c["budget"]),
                euros(c["courantes"]) + (" + eau" if c["sans_eau"] else ""),
                euros(c["hors_budget"] + c["cotisation"]),
                euros(c["travaux"]),
            ]
            for c in r["passes"]
        ]
        or [["", "À compléter", "", "", ""]],
        groupes=[("", 1), ("Budget prévisionnel", 2), ("Dépenses hors budget", 2)],
    )
    if any(c["sans_eau"] for c in r["passes"]):
        annexe += "<p>« + eau » : la consommation d'eau du lot est à ajouter, d'après le courrier de répartition de cette année.</p>"
    if c := [c for c in r["passes"] if c["cotisation"]]:
        annees = ", ".join(f"{euros(x['cotisation'])} € en {x['annee']}" for x in c)
        annexe += f"<p>Les dépenses hors budget comprennent la cotisation au fonds de travaux : {annees}.</p>"
    annexe += f"""<h2>B. Procédures en cours</h2>
<p>Existe-t-il des procédures en cours ? {_cases('oui' if procedures else 'non' if q.get('sans_procedure') else '')}</p>
{f'<p>Objet et état des procédures :<br>{objet}</p>' if objet else ''}
<p class="encart">Dans le cadre des procédures en cours, les indemnités à recevoir ou à payer restent acquises au syndicat ou à sa charge.
Les conventions des parties dans l'acte de vente n'ont d'effet qu'entre elles et ne sont pas opposables au syndicat.</p>"""
    fonds = [x for x in r["parts"] if x["genre"] == "fonds" and (x["solde"] or x["part"])]
    cotisation = r["cotisation"]
    annexe += f"<h2>C. Fonds de travaux</h2><p>Existence d'un fonds de travaux : {_cases('oui' if fonds or cotisation else 'non')}</p>"
    if fonds or cotisation:
        annexe += table(
            ["", "Montant"],
            [
                *(
                    [
                        f"Part rattachée aux lots vendus, {x['libelle']}",
                        "À compléter" if x["probleme"] else euros(x["part"]),
                    ]
                    for x in fonds
                ),
                *(
                    [
                        [
                            f"Dernière cotisation des lots, appelée le {fr(cotisation['date'])}",
                            euros(cotisation["montant"]),
                        ]
                    ]
                    if cotisation
                    else []
                ),
            ],
        )

    # Suites de l'avant-contrat, certificat, renseignements
    travaux = q.get("travaux", "").strip()
    commentaire = h(travaux).replace("\n", "<br>") or (
        "Aucuns travaux votés et non encore appelés." if q.get("sans_travaux") else ""
    )
    suite = f"""<h2>Événements depuis le questionnaire de l'avant-contrat</h2>
<p>Nouvelle assemblée générale : {_cases(q.get('assemblee'))}. Si oui, joindre le procès-verbal.</p><p>Travaux votés :</p>"""
    suite += (
        ""
        if commentaire
        else table(
            [
                "Date",
                "Nature des travaux",
                "Avancement (1)",
                "Quote-part des lots",
                "Déjà appelé",
                "À appeler",
                "Exigible le",
            ],
            [("vide", [""] * 7)] * 2,
            7,
        )
        + '<p class="sous">(1) En cours ou non commencé.</p>'
    )
    suite += f"<p>{commentaire}</p>" if commentaire else ""
    du_net = total_du(r) - credit
    suite += "<h2>Sommes à régler pour obtenir le certificat de l'article 20</h2>" + table(
        [f"Pour une signature le {fr(date)}", "Montant"],
        [
            [
                "Lots objets de la mutation : total de la première partie, moins B et C de la deuxième",
                euros(max(du_net, 0)),
            ],
            *(
                [[f"Autres lots du vendeur ({', '.join(map(str, r['autres']))})", "Compris ci-dessus"]]
                if r["autres"]
                else []
            ),
            ("total", ["Total", euros(max(du_net, 0))]),
        ],
    )
    suite += f"<p>Certificat de l'article 20 joint : {_cases('')}. Il est valable un mois.</p>"
    assurance = h(q.get("assurance", "").strip()).replace("\n", "<br>")
    suite += f"""<h2>Renseignements complémentaires</h2>
<p>Assurance de l'immeuble (compagnie, numéro de police, garanties) :<br>{assurance or POINTS * 4}</p>
<p>Fibre optique dans les parties communes : {_cases(q.get('fibre'))}</p>
<p class="signature">Fait à {h(p.get('ville', ''))}, le {fr(m.aujourdhui())}<br>Le syndic</p>"""
    feuilles = "".join(map(feuille, (corps, un_, deux + trois, annexe, suite)))
    return page("État daté", feuilles + (extrait_carnet(db) if q.get("carnet") else ""), style=STYLE)


def total_du(r):
    return sum(r["du"].values()) + r["frais"]


def certificat(db, q):
    """Certificat de l'article 20 : le vendeur est, ou n'est pas, libre de toute obligation envers le syndicat."""
    r, p = _calculer(db, q), params(db)
    du = max(total_du(r) - max(-r["solde"], 0), 0)
    if q["date"] != m.aujourdhui():
        r["notes"].append(
            f"Le certificat est daté d'aujourd'hui, mais la situation est celle du {fr(q['date'])}. Changez « Situation au » si besoin."
        )
    r["notes"].append(
        "Le certificat porte sur tous les lots du vendeur et n'est valable qu'un mois : établissez-le juste avant la vente."
    )
    corps = (
        entete(p, "Certificat de l'article 20", "Loi n° 65-557 du 10 juillet 1965")
        + _notes(r)
        + _identification(p, r, q)
    )
    fait = f"<p>Fait à {h(p.get('ville', ''))}, le {fr(m.aujourdhui())}</p>"
    if du:
        corps += f"""<h2>Le copropriétaire n'est pas à jour de ses charges</h2>
<p>Le copropriétaire susnommé, pour le ou les lots dont il est propriétaire, <b>n'est pas libre</b>, au {fr(q['date'])}, de toute
obligation à l'égard du syndicat. Il est débiteur de la somme de <b>{euros(du)} €</b>.</p>
<p>À défaut de règlement de cette somme en même temps que la notification de l'article 6 du décret du 17 mars 1967, le notaire est
tenu d'adresser au syndic l'avis de mutation prévu à l'article 20 de la loi. Le syndic pourra alors former l'opposition prévue à cet
article.</p>{fait}"""
    else:
        corps += f"""<h2>Le copropriétaire est à jour de ses charges</h2>
<p>Le copropriétaire susnommé, pour le ou les lots dont il est propriétaire, <b>est libre</b>, au {fr(q['date'])}, de toute obligation
à l'égard du syndicat.</p>
<p>En conséquence, le syndic dispense le notaire de l'envoi de l'avis de mutation prévu à l'article 20 de la loi du 10 juillet 1965,
si la vente est réalisée dans le mois qui suit ce jour. Le notaire adressera alors au syndic la notification prévue à l'article 6 du
décret du 17 mars 1967.</p>{fait}"""
    return page("Certificat de l'article 20", feuille(corps + _signataires(p, q)), style=STYLE)


def document(db, q):
    """Pré-état daté, état daté ou certificat, selon le bouton choisi."""
    return {"etat": etat, "certificat": certificat}.get(q.get("nature"), etat_date.pre_etat)(db, q)
