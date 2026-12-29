"""Documents imprimables (HTML ; le navigateur les imprime ou les enregistre en PDF)."""

import collections
import datetime
import re
import textwrap
import unicodedata
from html import escape as h

import configuration
import metier as m
from metier import Erreur, euros, lignes, un

MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
TRAVAUX = ("661", "67", "68")  # charges pour travaux et opérations exceptionnelles
PRODUITS_TRAVAUX = ("702", "703", "704", "705", "712", "718")


def fr(d):
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else ""


def long(d):
    j = int(d[8:10])
    return f"{'1er' if j == 1 else j} {MOIS[int(d[5:7]) - 1]} {d[:4]}"


def nb(v):
    return f"{v:g}".replace(".", ",")


def ou_vide(c):
    return euros(c) if c else ""


def table(entetes, corps, gauche=1, classe=""):
    """corps : lignes de cellules ; une ligne ('total', [...]), ('somme', [...]), ('general', [...]), ('titre',
    texte) ou ('compte', texte) est mise en forme.
    """
    n = len(entetes)
    al = lambda i: "" if i < gauche else ' class="n"'
    t = [
        f'<table class="{classe}"><thead><tr>',
        *(f"<th{al(i)}>{h(str(e))}</th>" for i, e in enumerate(entetes)),
        "</tr></thead><tbody>",
    ]
    for l in corps:
        if isinstance(l, tuple) and l[0] == "titre":
            t.append(f'<tr class="titre"><td colspan="{n}">{h(l[1])}</td></tr>')
            continue
        if isinstance(l, tuple) and l[0] == "compte":
            t.append(f'<tr class="compte"><td colspan="{n}">{h(l[1])}</td></tr>')
            continue
        # Intitulé calé à gauche, sur toutes les colonnes de texte.
        if isinstance(l, tuple) and l[0] in (
            "somme",
            "general",
        ):
            t.append(
                f'<tr class="{"general" if l[0] == "general" else "total"}"><td colspan="{gauche}">{h(l[1][0])}</td>'
                + "".join(f'<td class="n">{h(str(x))}</td>' for x in l[1][1:])
                + "</tr>"
            )
            continue
        c, cells = (f' class="{l[0]}"', l[1]) if isinstance(l, tuple) else ("", l)
        t.append(f"<tr{c}>" + "".join(f"<td{al(i)}>{h(str(x))}</td>" for i, x in enumerate(cells)) + "</tr>")
    return "".join(t) + "</tbody></table>"


def page(titre, corps, paysage=False, style=""):
    """Page HTML complète, avec les boutons d'impression."""
    # Lettres : la marge gauche est faite par la feuille, car le navigateur n'imprime pas les repères de pliage placés dans la marge de page.
    marges = "14mm 14mm 14mm 0" if 'class="feuille lettre"' in corps else "14mm"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{h(titre)}</title><link rel="stylesheet" href="/static/document.css">
<style>@page{{size:A4 {'landscape' if paysage else 'portrait'};margin:{marges}}}{'.feuille{max-width:270mm}' if paysage else ''}{style}</style></head><body>
<div class="barre"><button id="imprimer">Imprimer ou enregistrer en PDF</button> <button id="fermer">Fermer</button><span id="fermer-aide" hidden>Votre navigateur garde cette page ouverte : fermez l'onglet avec sa croix, ou Ctrl + W.</span></div>{corps}<script src="/static/document.js"></script></body></html>"""


def params(db):
    return configuration.fusionner({r["nom"]: r["valeur"] for r in lignes(db, "SELECT * FROM parametre")})


def entete(p, titre, sous=""):
    """Haut d'un état : nom de la copropriété et date d'édition."""
    return (
        f'<header class="etat"><div><b>{h(p.get("syndicat", ""))}</b><br>{h(p.get("immeuble", ""))}, {h(p.get("immeuble_adresse", ""))}, {h(p.get("cp", ""))} {h(p.get("ville", ""))}</div><div class="n">Édité le {fr(m.aujourdhui())}</div></header><h1>{h(titre)}</h1>'
        + (f'<p class="sous">{h(sous)}</p>' if sous else "")
    )


def feuille(html):
    return f'<section class="feuille">{html}</section>'


# Position de l'adresse, en mm depuis le coin de la feuille. Par défaut : enveloppe DL (110 x 220) à fenêtre de 35 x 100 mm
# placée à 20 mm du bord droit et du bas. La feuille pliée peut glisser d'environ 1 cm dans l'enveloppe ; la zone commune à
# toutes ses positions va de 100 à 190 mm du bord gauche et de 55 à 79 mm du haut.
ENVELOPPE = dict(adresse_gauche="104", adresse_haut="56", plis="3")
MARGE = 14  # marge des pages, voir page()
PLIS = {"3": (99, 198), "2": (148.5,), "0": ()}


def adresse_postale(c):
    """Bloc d'adresse d'après la norme NF Z 10-011 : 6 lignes de 38 caractères au plus, dernière ligne en capitales
    sans ponctuation.
    """
    nom = c["intitule"]
    noms = (
        [nom]
        if len(nom) <= 38 or not c["nom2"]
        else [f"{c['civilite']} {c['nom']} et".strip(), f"{c['civilite2']} {c['nom2']}".strip()]
    )
    ville = unicodedata.normalize("NFD", f"{c['cp']} {c['ville']}".upper().replace("\u0152", "OE"))
    ville = re.sub(r"[^A-Z0-9]+", " ", "".join(x for x in ville if not unicodedata.combining(x))).strip()
    return [x for l in (*noms, c["adresse1"], c["adresse2"], ville) if l for x in textwrap.wrap(l, 38)]


def courrier(p, c, titre, corps, montant=None, date=None, sous=""):
    """Lettre pliable.

    Rien d'autre que l'adresse ne doit apparaître dans la fenêtre, où que la feuille glisse dans l'enveloppe.
    """
    exp = "<br>".join(
        h(x)
        for x in (p.get("syndicat"), p.get("adresse"), f'{p.get("cp", "")} {p.get("ville", "")}', p.get("email"))
        if x
    )
    refs = f'Immeuble {h(p.get("immeuble", ""))}<br>Copropriétaire n° {h(c["numero"])}'
    lieu = f'{h(p.get("ville", ""))}, le {long(date or m.aujourdhui())}'
    coupon = ""
    if montant is not None and montant > 0:
        blancs = "&nbsp;" * 3
        compte = blancs.join(f"{t} : {h(p[k])}" for t, k in (("IBAN", "iban"), ("BIC", "bic")) if p.get(k))
        coupon = (
            f'<div class="reserve"></div><div class="bas"><p><b>Règlement</b>{blancs}Compte : {h(p.get("ordre") or p.get("syndicat", ""))}{"<br>" + compte if compte else ""}</p>'
            f'<div class="coupon"><div><b>Coupon à joindre au règlement</b><br>{h(c["nom_complet"])}<br>Référence {h(c["numero"])}</div><div class="n"><b>Net à payer : {euros(montant)} €</b></div></div></div>'
        )
    r = ENVELOPPE | {k: p[k] for k in ENVELOPPE if p.get(k)}
    gauche, haut = float(r["adresse_gauche"]), float(r["adresse_haut"])
    droite = gauche >= 90  # fenêtre à droite : références et date tiennent à gauche de l'adresse ; sinon, à droite
    # Le bas de la fenêtre ne descend pas plus bas que 90 mm : le titre est dessous, sur toute la largeur.
    fin = max(91, haut + 35)
    plis = "".join(f'<i class="pli" style="top:{y - MARGE}mm"></i>' for y in PLIS.get(r["plis"], ()))
    debut = max(haut, 52)  # sous l'expéditeur, à la hauteur de l'adresse
    tete = (
        f'<div class="tete{"" if droite else " inverse"}" style="min-height:{fin - MARGE:g}mm">{plis}<div class="exp">{exp}</div>'
        f'<address style="left:{gauche - MARGE:g}mm;top:{haut - MARGE:g}mm">{"<br>".join(map(h, adresse_postale(c)))}</address>'
        f'<div class="face" style="padding-top:{debut - MARGE:g}mm"><div class="refs">{refs}</div><p class="lieu">{lieu}</p></div></div>'
        f'<h1 style="font-size:{min(13, 800 / max(len(titre), 1)):.3g}pt">{h(titre)}</h1><p class="periode">{h(sous)}</p>'
    )
    return f'<section class="feuille lettre">{tete}{corps}{coupon}</section>'


def gabarit(db):
    """Page d'essai : l'adresse la plus longue et le contour de la fenêtre, à plier et à glisser dans une enveloppe."""
    copros = lignes(db, "SELECT * FROM coproprietaire")
    c = (
        max(copros, key=lambda x: (len(adresse_postale(x)), max(map(len, adresse_postale(x)))))
        if copros
        else dict(
            numero="20001",
            civilite="Mme",
            nom="EXEMPLE Claire",
            civilite2="",
            nom2="",
            intitule="Mme EXEMPLE Claire",
            nom_complet="EXEMPLE Claire",
            adresse1="1 rue de l'Exemple",
            adresse2="",
            cp="99999",
            ville="Ville Exemple",
        )
    )
    corps = (
        "<p>Imprimez cette page à la taille réelle (échelle 100 %, sans ajustement à la page), pliez-la sur les repères du bord gauche, l'adresse vers l'extérieur, puis glissez-la dans votre enveloppe.</p>"
        "<p>L'adresse doit rester entièrement visible quand vous secouez l'enveloppe, et rien d'autre ne doit apparaître. Sinon, modifiez sa position dans « Coordonnées et courriers ».</p>"
    )
    return page(
        "Page d'essai pour l'enveloppe", courrier(params(db), c, "Page d'essai pour l'enveloppe à fenêtre", corps)
    )


def _copros(db, copro=None):
    r = {c["numero"]: c for c in lignes(db, "SELECT * FROM coproprietaire ORDER BY numero")}
    if copro and copro not in r:
        raise Erreur("Copropriétaire introuvable.")
    return r


def _cles(db):
    return {c["id"]: c["libelle"] for c in lignes(db, "SELECT * FROM cle")}


def net(montant, lib="Net à payer"):
    return ("total", ["Solde en votre faveur" if montant < 0 else lib, euros(abs(montant)) + " €"])


def solde_affiche(lib, solde):
    """Dans les courriers, un solde encore dû est négatif et un trop perçu positif : c'est le signe inverse de la
    comptabilité.
    """
    return [
        lib + (" (restait dû, à ajouter)" if solde > 0 else " (trop perçu, à déduire)" if solde < 0 else ""),
        euros(-solde),
    ]


def intro(p, nom):
    return f"<p>{h(p[nom])}</p>" if p.get(nom, "").strip() else ""


def _cadres_appel(ls, cles, principal, sur_budget, libelle):
    """Un cadre pour l'appel sur budget, un autre pour le fonds de travaux appelé en même temps.

    Renvoie le HTML et le total de chacun.
    """
    html, totaux = "", []
    for fonds in (False, True):
        gs = [l for l in ls if (l["compte"] != principal) == fonds]
        if not gs:
            continue
        titre = m.titre_fonds(libelle) if fonds else libelle
        somme = euros(sum(l["montant"] for l in gs))
        totaux.append([titre, somme])
        html += (
            '<div class="cadre-appel">'
            + f"<h2>{h(titre)}</h2>"
            + table(
                ["Clé de répartition", "Lot", "À répartir", "Tantièmes", "Votre part", "Montant"],
                [
                    [
                        cles[l["cle"]],
                        l["lot"],
                        euros(l["a_repartir"]),
                        nb(l["total"]),
                        nb(l["base"]),
                        euros(l["montant"]),
                    ]
                    for l in gs
                ]
                + [
                    (
                        "total",
                        [
                            "Total du fonds de travaux" if fonds else "Total sur budget" if sur_budget else "Total",
                            "",
                            "",
                            "",
                            "",
                            somme,
                        ],
                    )
                ],
                1,
            )
            + "</div>"
        )
    return html, totaux


def appel(db, id, copro=None, copie=False):
    """Avec copie, le courrier garde la date de l'appel d'origine au lieu de celle du jour."""
    a = db.execute("SELECT * FROM appel WHERE id=?", (id,)).fetchone()
    if not a:
        raise Erreur("Appel introuvable.")
    p, copros, cles = params(db), _copros(db, copro), _cles(db)
    premier = un(db, "SELECT min(id) FROM ecriture WHERE piece=?", a["piece"])
    pages = []
    for num in (
        [copro]
        if copro
        else sorted({r[0] for r in db.execute("SELECT coproprietaire FROM appel_ligne WHERE appel=?", (id,))})
    ):
        ls = lignes(
            db,
            "SELECT * FROM appel_ligne WHERE appel=? AND coproprietaire=? ORDER BY compte<>?, compte, cle, lot",
            id,
            num,
            a["compte_credit"],
        )
        total = sum(l["montant"] for l in ls)
        avant = un(
            db,
            "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND id<?",
            copros[num]["compte"],
            premier,
        )
        cadres, totaux = _cadres_appel(ls, cles, a["compte_credit"], a["nature"] == "budget", a["libelle"])
        corps = intro(p, "texte_appel") + cadres
        corps += table(
            ["Récapitulatif", ""],
            [
                *(totaux if len(totaux) > 1 else []),
                ["Total de l'appel", euros(total)],
                solde_affiche("Solde précédent", avant),
                net(avant + total),
            ],
            classe="recap",
        )
        pages.append(
            courrier(
                p,
                copros[num],
                f"Période du {fr(a['date'])} au {fr(a['fin'])}",
                corps,
                avant + total,
                a["edite_le"] if copie else None,
            )
        )
    return page(m.titre_appel(db, a), "".join(pages))


def repartition(db, annee, copro=None):
    """Répartition des charges : une lettre par copropriétaire, ou celle d'un seul."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    det = lignes(db, "SELECT * FROM cloture_ligne WHERE annee=?", annee)
    soldes = lignes(db, "SELECT * FROM cloture_solde WHERE annee=? ORDER BY coproprietaire", annee)
    if not soldes:
        if ex and ex["cloture_le"]:
            raise Erreur(f"La répartition {annee} vient de la reprise : consultez son archive PDF.")
        r = m.calculer_repartition(db, annee)
        if r["problemes"]:
            raise Erreur(" ".join(r["problemes"]))
        det, soldes = r["detail"], r["copros"]
    p, copros, cles, pages = params(db), _copros(db, copro), _cles(db), []
    for s in soldes:
        num = s["coproprietaire"]
        if copro and num != copro:
            continue
        ls = [d for d in det if d["coproprietaire"] == num]
        total, recup = sum(d["montant"] for d in ls), sum(d["recuperable"] for d in ls)
        final = s["solde_avant"] - s["appele"] + total
        corps = intro(p, "texte_repartition") + table(
            ["Clé de répartition", "Dépenses", "Tantièmes", "Votre part", "Quote-part", "Dont récupérable"],
            [
                [
                    cles[d["cle"]],
                    euros(d["a_repartir"]),
                    *(nb(d[k]) + (" m³" if d["cle"] in m.CLES_EAU else "") for k in ("total", "base")),
                    euros(d["montant"]),
                    euros(d["recuperable"]),
                ]
                for d in ls
            ]
            + [("total", ["Total de vos charges", "", "", "", euros(total), euros(recup)])],
        )
        mouv = lignes(
            db,
            "SELECT * FROM ecriture WHERE compte=? AND date BETWEEN ? AND ? AND journal<>'RP' ORDER BY date, id",
            copros[num]["compte"],
            ex["debut"],
            ex["fin"],
        )
        ouverture = s["solde_avant"] - sum(e["debit"] - e["credit"] for e in mouv)
        corps += "<h2>Votre compte sur l'exercice</h2>" + table(
            ["Date", "Opération", "Débit", "Crédit"],
            [[fr(ex["debut"]), "Solde précédent", ou_vide(max(ouverture, 0)), ou_vide(max(-ouverture, 0))]]
            + [[fr(e["date"]), e["libelle"], ou_vide(e["debit"]), ou_vide(e["credit"])] for e in mouv],
            2,
        )
        corps += table(
            ["Régularisation", ""],
            [
                ["Total de vos charges", euros(total)],
                ["Provisions déjà appelées, à déduire", euros(s["appele"])],
                solde_affiche("Solde avant répartition", s["solde_avant"]),
                net(final),
            ],
            classe="recap",
        )
        pages.append(
            courrier(
                p,
                copros[num],
                f"Répartition des charges {annee}",
                corps,
                final,
                ex["cloture_le"],
                sous=f"Exercice du {fr(ex['debut'])} au {fr(ex['fin'])}",
            )
        )
    return page(f"Répartition des charges {annee}", "".join(pages))


def relance(db, date, niveaux, copro=None):
    """niveaux : {copropriétaire: niveau}. Seuls ces copropriétaires ont un courrier."""
    p, copros, pages = params(db), _copros(db, copro), []
    for c in copros.values():
        niveau = niveaux.get(c["numero"])
        if copro and c["numero"] != copro or not niveau:
            continue
        ds = m.impayes(db, c["compte"], date)
        reste = sum(d["reste"] for d in ds)
        if reste <= 0:
            continue
        corps = f"<p>{h(p.get('texte_relance', ''))}</p>" + table(
            ["Date", "Opération", "Montant", "Reste dû"],
            [[fr(d["date"]), d["libelle"], euros(d["montant"]), euros(d["reste"])] for d in ds]
            + [("total", ["Net à payer", "", "", euros(reste) + " €"])],
            2,
        )
        titre = m.NIVEAUX[niveau]
        if niveau == 3:
            corps += "<p>Par la présente, nous vous mettons en demeure de régler cette somme.</p>"
        pages.append(courrier(p, c, titre, corps + "<p>Nous vous remercions de votre règlement.</p>", reste, date))
    if not pages:
        raise Erreur("Aucun impayé à cette date.")
    return page(f"Relance {fr(date)}", "".join(pages))


def balance(db, date):
    """Balance des comptes à une date."""
    corps, tot = [], [0, 0, 0, 0]
    rs = lignes(
        db,
        """SELECT e.compte, c.libelle, sum(debit) d, sum(credit) c FROM ecriture e
        JOIN compte c ON c.numero=e.compte WHERE date<=? GROUP BY e.compte ORDER BY e.compte""",
        date,
    )
    for k in sorted({r["compte"][0] for r in rs}):
        st = [0, 0, 0, 0]
        for r in (r for r in rs if r["compte"][0] == k):
            s = r["d"] - r["c"]
            v = [r["d"], r["c"], max(s, 0), max(-s, 0)]
            st = [a + b for a, b in zip(st, v)]
            corps.append([r["compte"], r["libelle"], *map(ou_vide, v)])
        s = st[0] - st[1]  # solde net de la classe, en débit ou en crédit
        corps.append(
            ("total", ["", f"Total de la classe {k}", *map(euros, st[:2]), ou_vide(max(s, 0)), ou_vide(max(-s, 0))])
        )
        tot = [a + b for a, b in zip(tot, st)]
    corps.append(("general", ["Total général", *map(euros, tot)]))
    alerte = (
        ""
        if tot[0] == tot[1]
        else f'<p class="alerte">Écart entre débits et crédits : {euros(tot[0] - tot[1])} €, issu des écritures de la reprise.</p>'
    )
    return page(
        "Balance générale",
        feuille(
            entete(params(db), "Balance générale", f"Au {fr(date)}")
            + alerte
            + table(["Compte", "Intitulé", "Débit", "Crédit", "Solde débiteur", "Solde créditeur"], corps, 2)
        ),
    )


def grand_livre(db, debut, fin, compte=None, tri="asc"):
    """Grand livre, ou relevé d'un seul compte."""
    corps, f, cles = [], (compte or "") + "%", _cles(db)
    cotes = lambda s: [ou_vide(max(s, 0)), ou_vide(max(-s, 0))]  # un solde, en débit ou en crédit
    # Le solde après chaque ligne n'est utile que sur le relevé d'un seul compte.
    courant = lambda s: (cotes(s) if compte else ["", ""])
    for c in lignes(
        db,
        """SELECT DISTINCT c.numero, c.libelle FROM compte c JOIN ecriture e ON e.compte=c.numero
        WHERE c.numero LIKE ? AND e.date<=? ORDER BY 1""",
        f,
        fin,
    ):
        s = un(db, "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND date<?", c["numero"], debut)
        es = lignes(
            db,
            "SELECT * FROM ecriture WHERE compte=? AND date BETWEEN ? AND ? ORDER BY date, id",
            c["numero"],
            debut,
            fin,
        )
        if not es and not s:
            continue
        corps.append(("titre", f"{c['numero']}  {c['libelle']}"))
        detail = [[fr(debut), "", "Solde antérieur", "", *cotes(s), *courant(s)]] if s or compte else []
        debits, credits = max(s, 0) + sum(e["debit"] for e in es), max(-s, 0) + sum(e["credit"] for e in es)
        for e in es:
            s += e["debit"] - e["credit"]
            detail.append(
                [
                    fr(e["date"]),
                    e["journal"],
                    e["libelle"],
                    cles.get(e["cle"], ""),
                    ou_vide(e["debit"]),
                    ou_vide(e["credit"]),
                    *courant(s),
                ]
            )
        corps += trier(detail, tri)
        corps.append(
            ("total", ["", "", "Total", "", euros(debits), euros(credits), *(cotes(s) if s else ["0,00", ""])])
        )
    tetes, gauche = ["Date", "Jal", "Libellé", "Clé", "Débit", "Crédit", "Solde débiteur", "Solde créditeur"], 4
    # Le relevé d'un copropriétaire, par exemple, n'a pas de clé.
    if not any(isinstance(l, list) and l[3] for l in corps):
        sans = lambda l: l[:3] + l[4:]
        tetes, gauche, corps = (
            sans(tetes),
            3,
            [(l[0], sans(l[1])) if l[0] == "total" else l if isinstance(l, tuple) else sans(l) for l in corps],
        )
    return page(
        "Grand livre",
        feuille(
            entete(params(db), "Relevé de compte" if compte else "Grand livre", f"Du {fr(debut)} au {fr(fin)}")
            + table(tetes, corps, gauche)
        ),
    )


def journal(db, debut, fin, code=None, tri="asc"):
    """Journaux d'une période."""
    es = lignes(
        db,
        "SELECT * FROM ecriture WHERE date BETWEEN ? AND ? AND journal LIKE ? ORDER BY journal, date, id",
        debut,
        fin,
        code or "%",
    )
    corps, courant, cles = [], None, _cles(db)
    noms = {j["code"]: j["libelle"] for j in lignes(db, "SELECT * FROM journal")}
    for e in es if tri != "desc" else sorted(es[::-1], key=lambda e: e["journal"]):
        if e["journal"] != courant:
            courant = e["journal"]
            corps.append(("titre", f"{courant}  {noms[courant]}"))
        corps.append(
            [
                fr(e["date"]),
                e["compte"],
                e["libelle"],
                cles.get(e["cle"], ""),
                ou_vide(e["debit"]),
                ou_vide(e["credit"]),
            ]
        )
    corps.append(
        ("total", ["", "", "Total", "", euros(sum(e["debit"] for e in es)), euros(sum(e["credit"] for e in es))])
    )
    return page(
        "Journaux",
        feuille(
            entete(params(db), "Journaux", f"Du {fr(debut)} au {fr(fin)}")
            + table(["Date", "Compte", "Libellé", "Clé", "Débit", "Crédit"], corps, 4)
        ),
    )


def _en_cours(ex):
    """L'année n'est pas finie : le document le dit, car il manque des opérations.

    Ensuite, seul l'écran rappelle qu'elle n'est pas clôturée.
    """
    return not ex["cloture_le"] and ex["fin"] >= m.aujourdhui()


def _exercice(db, annee):
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur(f"L'exercice {annee} n'existe pas.")
    return ex


def trier(es, tri):
    """Écritures déjà rangées par date croissante, à présenter dans l'ordre demandé."""
    return es[::-1] if tri == "desc" else es


def depenses(db, annee, tri="asc"):
    """Relevé général des dépenses."""
    ex, cles, corps = _exercice(db, annee), _cles(db), []
    es, avec_tva = m.mouvements_exercice(db, ex, "6"), m.suivi_tva(db, annee)
    tvas = m.depenses_tva(db, ex)
    manquantes, somme_tva = list(tvas.values()).count(None), lambda ls: euros(sum(tvas[e["id"]] or 0 for e in ls))
    tot = [0, 0]

    # Sans suivi de la TVA, elle n'est affichée que si elle est connue : jamais de faux zéro.
    def total_tva(ls):
        return (
            ""
            if ls and all(tvas[e["id"]] is None for e in ls)
            else (
                somme_tva(ls)
                if avec_tva or not manquantes
                else "" if any(tvas[e["id"]] is None or m.est_transfert_eau(db, e) for e in ls) else somme_tva(ls)
            )
        )

    def tva_ligne(e):
        if tvas[e["id"]] is None:
            return ""  # à compléter à l'écran, vide sur le papier
        return "" if not avec_tva and manquantes and m.est_transfert_eau(db, e) else euros(tvas[e["id"]])

    for cle in sorted({e["cle"] for e in es}):
        corps.append(("titre", cles.get(cle, "Sans clé")))
        ck = [0, 0]
        for compte in sorted({e["compte"] for e in es if e["cle"] == cle}):
            ls = trier([e for e in es if e["cle"] == cle and e["compte"] == compte], tri)
            corps.append(("compte", f"{compte} {ls[0]['intitule']}"))
            t = [0, 0]
            for e in ls:
                v = e["debit"] - e["credit"]
                r = round(v * e["recuperable"] / 100)
                t = [t[0] + v, t[1] + r]
                corps.append([fr(e["date"]), e["libelle"], euros(v), ou_vide(r), tva_ligne(e)])
            corps.append(("total", ["", f"Total du compte {compte}", *map(euros, t), total_tva(ls)]))
            ck = [a + b for a, b in zip(ck, t)]
        corps.append(("somme", ["Total de la clé", *map(euros, ck), total_tva([e for e in es if e["cle"] == cle])]))
        tot = [a + b for a, b in zip(tot, ck)]
    corps.append(("general", ["Total de l'immeuble", *map(euros, tot), total_tva(es)]))
    return page(
        "Relevé général des dépenses",
        feuille(
            entete(params(db), "Relevé général des dépenses", f"Du {fr(ex['debut'])} au {fr(ex['fin'])}")
            + table(["Date", "Libellé", "Dépenses TTC", "Dont récupérable", "Dont TVA"], corps, 2, "serre")
        ),
    )


def tva(db, annee, copro=None):
    """Relevé de charges d'un copropriétaire avec sa part de TVA."""
    ex, cles, q, copros, p, pages = (
        _exercice(db, annee),
        _cles(db),
        m.quote_parts_tva(db, annee),
        _copros(db, copro),
        params(db),
        [],
    )
    noms = {c["numero"]: c["libelle"] for c in lignes(db, "SELECT * FROM compte")}
    es = sorted(
        (e for e in m.mouvements_exercice(db, ex, "6") if not m.est_transfert_eau(db, e)),
        key=lambda e: (e["date"], e["id"]),
    )
    signe = lambda e: 1 if e["debit"] >= e["credit"] else -1
    for num in sorted({d["coproprietaire"] for d in q["detail"]}):
        if copro and num != copro:
            continue
        ls = [d for d in q["detail"] if d["coproprietaire"] == num]
        corps = f"<p>Exercice du {fr(ex['debut'])} au {fr(ex['fin'])}. Immeuble : {h(p.get('immeuble_adresse', ''))}, {h(p.get('cp', ''))} {h(p.get('ville', ''))}.</p>"
        if q["projet"] and _en_cours(ex):
            corps += "<p class=\"alerte\">Relevé provisoire : l'exercice n'est pas clôturé.</p>"
        corps += table(
            ["Clé de répartition", "Dépenses TTC", "Dont TVA", "Votre part TTC", "Dont TVA"],
            [
                [
                    cles[d["cle"]],
                    *(
                        euros(d[k]) if d["tva_connue"] or "tva" not in k else ""
                        for k in ("depenses", "tva_depenses", "montant", "tva")
                    ),
                ]
                for d in ls
            ]
            + [
                (
                    "total",
                    ["Total", *(euros(sum(d[k] for d in ls)) for k in ("depenses", "tva_depenses", "montant", "tva"))],
                )
            ],
        )
        corps += "<h2>Factures et dépenses de l'exercice</h2>" + table(
            ["Date", "Fournisseur", "Libellé", "Montant TTC", "Dont TVA"],
            [
                [
                    fr(e["date"]),
                    noms.get(e["contrepartie"], "") if e["contrepartie"][:2] == "40" else "",
                    e["libelle"],
                    euros(e["debit"] - e["credit"]),
                    "" if e["tva"] is None else euros(signe(e) * e["tva"]),
                ]
                for e in es
            ],
            3,
        )
        corps += "<p>La TVA indiquée est celle des factures adressées au syndicat des copropriétaires. Elles peuvent être consultées auprès du syndic.</p>"
        pages.append(courrier(p, copros[num], f"Relevé de charges et TVA {annee}", corps))
    if not pages:
        raise Erreur("Aucune charge n'est répartie pour ce copropriétaire.")
    return page(f"Relevé de charges et TVA {annee}", "".join(pages))


def tantiemes(db):
    """Tableau des lots et de leurs tantièmes."""
    cles = [c for c in lignes(db, "SELECT * FROM cle WHERE active ORDER BY id") if c["id"] not in m.CLES_EAU]
    v = {(t["lot"], t["cle"]): t["valeur"] for t in lignes(db, "SELECT * FROM tantieme")}
    ls = lignes(
        db,
        """SELECT l.*, c.nom_complet nom FROM lot l JOIN coproprietaire c ON c.numero=l.coproprietaire
        ORDER BY c.numero, l.numero""",
    )
    corps, noms = [], collections.OrderedDict()
    for l in ls:
        noms.setdefault(l["coproprietaire"], []).append(l)
    for lots in noms.values():
        corps.append(("titre", f"{lots[0]['coproprietaire']}  {lots[0]['nom']}"))
        corps += [
            [
                l["numero"],
                f"{l['type']} {l['batiment']} {l['etage']}".strip(),
                *(nb(v[l["numero"], c["id"]]) if (l["numero"], c["id"]) in v else "" for c in cles),
            ]
            for l in lots
        ]
        corps.append(("total", ["", "Total", *(nb(sum(v.get((l["numero"], c["id"]), 0) for l in lots)) for c in cles)]))
    corps.append(
        ("total", ["", "Total de l'immeuble", *(nb(sum(x for (_, k), x in v.items() if k == c["id"])) for c in cles)])
    )
    return page(
        "Tantièmes",
        feuille(
            entete(params(db), "Tantièmes par copropriétaire")
            + table(["Lot", "Type", *(c["libelle"] for c in cles)], corps, 2)
        ),
        True,
    )


# --- Annexes comptables (décret du 14 mars 2005) --------------------------------


def _realise(db, annee, classe):
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    res = collections.defaultdict(int)
    for e in (m.depenses_par_budget(db, ex) if classe == "6" else m.mouvements_exercice(db, ex, classe)) if ex else []:
        res[e["compte"], e["cle"]] += (e["debit"] - e["credit"]) * (1 if classe == "6" else -1)
    return res


def _budget(db, annee, fonds=False):
    """Budget des charges, ou fonds de travaux (comptes 105), qui ne sont pas une charge."""
    return collections.defaultdict(
        int,
        {
            (b["compte"], b["cle"]): b["montant"]
            for b in lignes(
                db, f"SELECT * FROM budget WHERE annee=? AND compte {'' if fonds else 'NOT '}LIKE '105%'", annee
            )
        },
    )


def _colonnes(db, annee):
    return [
        _realise(db, annee - 1, "6"),
        _budget(db, annee),
        _realise(db, annee, "6"),
        _budget(db, annee + 1),
        _budget(db, annee + 2),
    ]


def _tetes(annee):
    return [f"{annee - 1} approuvé", f"{annee} voté", f"{annee} réalisé", f"{annee + 1} voté", f"{annee + 2} à voter"]


def annexe(db, numero, annee):
    """Annexes comptables 1 à 5 du décret du 14 mars 2005."""
    ex, p = _exercice(db, annee), params(db)
    lib = {c["numero"]: c["libelle"] for c in lignes(db, "SELECT * FROM compte")}
    note = "" if not _en_cours(ex) else "<p class=\"alerte\">Document provisoire : l'exercice n'est pas clôturé.</p>"
    if numero == 1:
        fins = [(datetime.date.fromisoformat(ex["debut"]) - datetime.timedelta(days=1)).isoformat(), ex["fin"]]
        soldes = [
            {
                r["compte"]: r["s"]
                for r in lignes(db, "SELECT compte, sum(debit-credit) s FROM ecriture WHERE date<=? GROUP BY compte", f)
            }
            for f in fins
        ]

        def bloc(titre, prefixes, signe):
            ls = []
            for c in sorted(set(soldes[0]) | set(soldes[1])):
                if c.startswith(prefixes):
                    v = [s.get(c, 0) * signe for s in soldes]
                    v = [max(x, 0) for x in v] if c[0] == "4" else v
                    if any(v):
                        ls.append([c, lib[c], *map(euros, v)])
            tot = [
                sum(
                    max(s.get(c, 0) * signe, 0) if c[0] == "4" else s.get(c, 0) * signe
                    for c in lib
                    if c.startswith(prefixes)
                )
                for s in soldes
            ]
            return [("titre", titre), *ls, ("total", ["", "Total", *map(euros, tot)])], tot

        blocs = [
            bloc("Trésorerie", ("5",), 1),
            bloc("Provisions et avances", ("1",), -1),
            bloc("Créances", ("4",), 1),
            bloc("Dettes", ("4",), -1),
        ]
        g = [blocs[0][1][i] + blocs[2][1][i] for i in (0, 1)]
        d = [blocs[1][1][i] + blocs[3][1][i] for i in (0, 1)]
        corps = [l for b in blocs for l in b[0]] + [
            ("total", ["", "Trésorerie + créances", *map(euros, g)]),
            ("total", ["", "Provisions + dettes", *map(euros, d)]),
        ]
        if g != d:
            note += f'<p class="alerte">Écart de {euros(g[1] - d[1])} € au {fr(fins[1])}, issu des écritures de la reprise ou de charges non encore réparties.</p>'
        html = table(["Compte", "Intitulé", f"Au {fr(fins[0])}", f"Au {fr(fins[1])}"], corps, 2)
        titre = "Annexe 1 : état financier"
    elif numero == 2:
        cols, prod, corps = (
            _colonnes(db, annee),
            [_realise(db, annee - 1, "7"), None, _realise(db, annee, "7"), None, None],
            [],
        )

        def groupe(titre, filtre, sources, total):
            comptes = sorted({k[0] for s in sources if s for k, v in s.items() if v and filtre(k[0])})
            ligne = lambda c: [sum(v for k, v in (s or {}).items() if k[0] == c) for s in sources]
            corps.append(("titre", titre))
            corps.extend([c, lib[c], *map(ou_vide, ligne(c))] for c in comptes)
            t = [sum(v for k, v in (s or {}).items() if filtre(k[0])) for s in sources]
            corps.append(("total", ["", total, *map(euros, t)]))
            return t

        ch = groupe(
            "Charges pour opérations courantes",
            lambda c: not c.startswith(TRAVAUX),
            cols,
            "Total des charges courantes",
        )
        prod[1], prod[3], prod[4] = ({(m.reglage(db, "compte_appel"), 0): t} for t in (ch[1], ch[3], ch[4]))
        pr = groupe(
            "Produits pour opérations courantes",
            lambda c: not c.startswith(PRODUITS_TRAVAUX),
            prod,
            "Total des produits courants",
        )
        corps.append(("total", ["", "Solde courant (produits moins charges)", *(euros(b - a) for a, b in zip(ch, pr))]))
        ch = groupe(
            "Charges pour travaux et opérations exceptionnelles",
            lambda c: c.startswith(TRAVAUX),
            cols,
            "Total travaux et exceptionnel",
        )
        pr = groupe(
            "Produits pour travaux et opérations exceptionnelles",
            lambda c: c.startswith(PRODUITS_TRAVAUX),
            prod,
            "Total des produits travaux",
        )
        corps.append(("total", ["", "Solde travaux (produits moins charges)", *(euros(b - a) for a, b in zip(ch, pr))]))
        html, titre = table(["Compte", "Intitulé", *_tetes(annee)], corps, 2), "Annexe 2 : compte de gestion général"
    elif numero in (3, 4):
        filtre = (lambda c: not c.startswith(TRAVAUX)) if numero == 3 else (lambda c: c.startswith(TRAVAUX))
        cols, cles, corps, tot = _colonnes(db, annee), _cles(db), [], [0] * 5
        ks = sorted({k for s in cols for k, v in s.items() if v and filtre(k[0])}, key=lambda k: (k[1], k[0]))
        for cle in sorted({k[1] for k in ks}):
            corps.append(("titre", cles.get(cle, "Sans clé")))
            t = [0] * 5
            for k in (k for k in ks if k[1] == cle):
                v = [s.get(k, 0) for s in cols]
                corps.append([k[0], lib[k[0]], *map(ou_vide, v)])
                t = [a + b for a, b in zip(t, v)]
            corps.append(("total", ["", "Total de la clé", *map(euros, t)]))
            tot = [a + b for a, b in zip(tot, t)]
        corps.append(("total", ["", "Total des charges nettes", *map(euros, tot)]))
        html = table(["Compte", "Intitulé", *_tetes(annee)], corps, 2)
        titre = (
            "Annexe 3 : opérations courantes par clé"
            if numero == 3
            else "Annexe 4 : travaux et opérations exceptionnelles par clé"
        )
    elif numero == 5:
        html = table(
            ["Travaux", "Votés", "Payés", "Réalisés", "Appels reçus", "Solde en attente", "Subventions à recevoir"],
            [[" "] * 7 for _ in range(12)],
            1,
            "presence",
        )
        titre = "Annexe 5 : travaux votés non clôturés (à compléter à la main)"
    else:
        raise Erreur("Annexe inconnue.")
    return page(
        titre, feuille(entete(p, titre, f"Exercice du {fr(ex['debut'])} au {fr(ex['fin'])}") + note + html), True
    )


def budget(db, annee, seul=False):
    """Avec seul, uniquement le budget de l'année : ni le réalisé, ni les budgets suivants, peut-être pas encore
    votés.
    """
    cles, lib = _cles(db), {c["numero"]: c["libelle"] for c in lignes(db, "SELECT * FROM compte")}
    cols = (
        [_budget(db, annee)]
        if seul
        else [_budget(db, annee), _realise(db, annee, "6"), _budget(db, annee + 1), _budget(db, annee + 2)]
    )
    ks = sorted(
        {k for i, c in enumerate(cols) for k, v in c.items() if v and (i != 1 or not k[0].startswith(TRAVAUX))},
        key=lambda k: (k[1], k[0]),
    )
    corps, tot = [], [0] * len(cols)
    for cle in sorted({k[1] for k in ks}):
        corps.append(("titre", cles.get(cle, "Sans clé")))
        t = [0] * len(cols)
        for k in (k for k in ks if k[1] == cle):
            v = [s.get(k, 0) for s in cols]
            corps.append([k[0], lib[k[0]], *map(euros, v)])
            t = [a + b for a, b in zip(t, v)]
        corps.append(("total", ["", "Total de la clé", *map(euros, t)]))
        tot = [a + b for a, b in zip(tot, t)]
    corps.append(("somme", ["Total du budget", *map(euros, tot)]))
    appele = collections.defaultdict(
        int,
        {
            (r["compte"], r["cle"]): r["s"]
            for r in lignes(
                db,
                """SELECT compte, cle, sum(credit-debit) s FROM ecriture e JOIN exercice x
        ON e.date BETWEEN x.debut AND x.fin WHERE x.annee=? AND journal='AP' AND compte LIKE '105%' GROUP BY 1,2""",
                annee,
            )
        },
    )
    cols = (
        [_budget(db, annee, True)]
        if seul
        else [_budget(db, annee, True), appele, _budget(db, annee + 1, True), _budget(db, annee + 2, True)]
    )
    if ks := sorted({k for c in cols for k, v in c.items() if v}, key=lambda k: (k[1], k[0])):
        corps.append(
            (
                "titre",
                "Fonds de travaux" if seul else "Fonds de travaux (la colonne « Réalisé » indique les sommes appelées)",
            )
        )
        corps += [[k[0], f"{lib[k[0]]}, {cles.get(k[1], '')}", *(euros(c.get(k, 0)) for c in cols)] for k in ks]
        corps.append(("somme", ["Total du fonds de travaux", *(euros(sum(c.values())) for c in cols)]))
        corps.append(
            (
                "general",
                [
                    "Total à appeler (budget et fonds de travaux)",
                    *(euros(t + sum(c.values())) if i != 1 else "" for i, (t, c) in enumerate(zip(tot, cols))),
                ],
            )
        )
    return page(
        "Budget prévisionnel",
        feuille(
            entete(params(db), "Budget prévisionnel")
            + table(
                [
                    "Compte",
                    "Intitulé",
                    f"Budget {annee}",
                    *([] if seul else [f"Réalisé {annee}", f"Budget {annee + 1}", f"Budget {annee + 2}"]),
                ],
                corps,
                2,
            )
        ),
    )


def eau(db, annee):
    """Résultat de la répartition de l'eau selon les compteurs, lot par lot."""
    ex, p, noms = _exercice(db, annee), params(db), _cles(db)
    copros, proprio = _copros(db), m.proprietaires(db, ex["fin"])
    r = m.repartition_eau(db, ex)
    nom = lambda lot: copros[proprio[lot]]["nom_complet"]
    # Ce qui est réparti aux tantièmes, à côté de la part des compteurs : colonne, montant par clé, montant par lot.
    autres = [
        x
        for x in (
            ("Part d'abonnement (€)", r["abonnement"], r["parts_abonnement"]),
            ("Part commune (€)", r["communs"], r["parts_communes"]),
        )
        if x[1]
    ]
    fixe, corps = bool(autres), []
    for lot in sorted(r["releves"].keys() | r["parts_abonnement"].keys() | r["parts_communes"].keys()):
        x, conso, plus = r["releves"].get(lot), r["parts"].get(lot, 0), [a[2].get(lot, 0) for a in autres]
        corps.append(
            [
                lot,
                nom(lot),
                *([nb(x["ancien"]), nb(x["nouveau"]), nb(x["conso"])] if x else [""] * 3),
                euros(conso),
                *([*map(euros, plus), euros(conso + sum(plus))] if fixe else []),
            ]
        )
    total, part = r["consommation"], sum(r["parts"].values())
    abonnement, commun, choix = sum(r["abonnement"].values()), sum(r["communs"].values()), r["choix"] or {}
    corps.append(
        (
            "somme",
            [
                "Total",
                "",
                "",
                nb(total),
                euros(part),
                *([*(euros(sum(a[1].values())) for a in autres), euros(part + abonnement + commun)] if fixe else []),
            ],
        )
    )
    prix = lambda montant, m3: f"{montant / 100 / m3:.4f}".replace(".", ",") + " €" if m3 else ""
    factures = [
        [fr(e["date"]), e["libelle"], r["fournisseurs"].get(e["contrepartie"], ""), euros(e["debit"] - e["credit"])]
        for e in r["factures"]
    ]
    somme = sum(e["debit"] - e["credit"] for e in r["factures"])
    calcul = [["Factures d'eau de l'année", euros(somme) + " €"]]
    if abonnement:
        calcul += [
            [f"Abonnement réparti aux tantièmes ({noms.get(k, 'clé ' + str(k))})", euros(v) + " €"]
            for k, v in r["abonnement"].items()
        ]
    if commun:
        calcul += [
            [f"Part laissée sur la clé commune ({noms.get(k, 'clé ' + str(k))})", euros(v) + " €"]
            for k, v in r["communs"].items()
        ]
    if fixe:
        calcul.append(["Part répartie selon les compteurs", euros(part) + " €"])
    m3 = choix.get("m3") or m.m3_factures(db, ex)
    if m3 and choix:
        payee = somme if choix["montant"] is None else choix["montant"]
        calcul.append(["Consommation facturée", nb(m3) + " m³"])
        calcul.append(
            [
                "Prix du m³ d'après les factures" + (", sans l'abonnement" if abonnement else ""),
                prix(payee - abonnement, m3),
            ]
        )
    calcul += [
        ["Consommation totale des compteurs", nb(total) + " m³"],
        ["Prix du m³ appliqué aux compteurs", prix(part, total)],
    ]
    alerte = (
        ""
        if somme == part + abonnement + commun
        else "<p class=\"alerte\">Les factures d'eau ont changé depuis cette répartition : annulez les écritures dans « Relevés d'eau », puis validez-les à nouveau.</p>"
    )
    note = "" if not _en_cours(ex) else "<p>Répartition provisoire jusqu'à la clôture de l'exercice.</p>"
    titre = f"Répartition de l'eau {annee}"
    return page(
        titre,
        feuille(
            entete(p, titre, f"Exercice du {fr(ex['debut'])} au {fr(ex['fin'])}")
            + alerte
            + note
            + table(
                [
                    "Lot",
                    "Copropriétaire",
                    "Ancien index",
                    "Nouvel index",
                    "Consommation (m³)",
                    "Part selon le compteur (€)" if fixe else "Montant (€)",
                    *([*(a[0] for a in autres), "Total (€)"] if fixe else []),
                ],
                corps,
                2,
            )
            + "<h2>Calcul</h2>"
            + table(["", "Valeur"], calcul, 1)
            + "<h2>Factures d'eau de l'année</h2>"
            + table(
                ["Date", "Libellé", "Fournisseur", "Montant TTC (€)"],
                factures + [("somme", ["Total", euros(somme)])],
                3,
            )
        ),
        fixe,
    )


# Rubriques du carnet d'entretien : titre et colonnes du tableau imprimé (celles de l'écran : pages/carnet.js).
RUBRIQUES = {
    "Équipement": ("Équipements", []),
    "Conseil syndical": ("Membres du conseil syndical", ["Nom, prénom", "Téléphone", "Mail"]),
    "Contrat": (
        "Contrats",
        ["Nature", "Entreprise (nom, adresse, téléphone)", "Caractéristiques du contrat", "Échéance du contrat"],
    ),
    "Diagnostic": ("Diagnostics", ["Nature", "Date", "Intervenants", "Résultats"]),
    "Travaux": (
        "Travaux réalisés sur les bâtiments",
        ["Nature", "Date de décision", "Année de réalisation", "Entreprise(s)", "Coût TTC"],
    ),
    "Travaux prévus": (
        "Travaux prévus (programme pluriannuel)",
        ["Nature", "Date de décision", "Année prévue", "Entreprise(s)", "Coût estimé TTC"],
    ),
    "Information": ("Autres informations", ["Date", "Décision"]),
}

DECRET = """<h2>Décret n° 2001-477 du 30 mai 2001, publié le 3 juin 2001</h2><p class="centre">(application de l'article 18 de la loi du 10 juillet 1965)</p>
<p>Sur le rapport du garde des sceaux, ministre de la justice, et du ministre de l'équipement, des transports et du logement,<br>Vu l'article 18 de la loi n° 65-557 du 10 juillet 1965 fixant le statut de la copropriété des immeubles bâtis modifié par l'article 78 de la loi n° 2000-1208 du 13 décembre 2000 relative à la solidarité et au renouvellement urbains.</p>
<p><b>Article 1<sup>er</sup></b> : Le carnet d'entretien prévu à l'article 18 de la loi du 10 juillet 1965 fixant le statut de la copropriété des immeubles bâtis contient au moins les informations mentionnées à l'article 3 et, s'il y a lieu, celles mentionnées à l'article 4.</p>
<p><b>Article 2</b> : Le carnet d'entretien est établi et mis à jour par le syndic qui actualise les informations qu'il contient.</p>
<p>Lorsque le syndicat comporte plusieurs bâtiments, le syndic ouvre dans le carnet d'entretien un chapitre par bâtiment.</p>
<p>Lorsqu'il existe un ou plusieurs syndicats secondaires, il est tenu un carnet d'entretien par syndicat. Dans ce cas, le syndic ouvre dans le carnet d'entretien du syndicat principal un chapitre pour les parties communes à l'ensemble des syndicats.</p>
<p><b>Article 3</b> : Le carnet d'entretien mentionne :</p><ul><li>l'adresse de l'immeuble pour lequel il est établi,</li><li>l'identité du syndic en exercice,</li><li>les références des contrats d'assurances de l'immeuble souscrits par le syndicat des copropriétaires, ainsi que leur date d'échéance.</li></ul>
<p><b>Article 4</b> : Le carnet d'entretien indique également :</p><ul><li>l'année de réalisation des travaux importants, tels que le ravalement des façades, la réfection des toitures, le remplacement de l'ascenseur, de la chaudière ou des canalisations, ainsi que l'identité des entreprises ayant réalisé ces travaux,</li><li>la référence des contrats d'assurance dommages ouvrage souscrits pour le compte du syndicat des copropriétaires, dont la garantie est en cours,</li><li>s'ils existent, les références des contrats d'entretien et de maintenance des équipements communs, ainsi que l'indication de leur terme,</li><li>s'il existe, l'échéancier du programme pluriannuel de travaux décidé par l'assemblée générale des copropriétaires.</li></ul>
<p><b>Article 5</b> : Le carnet d'entretien peut, en outre, sur décision de l'assemblée générale des copropriétaires, contenir des informations complémentaires portant sur l'immeuble, telles que celles relatives à sa construction ou celles relatives aux études techniques réalisées.</p>
<p class="trait">Complément : depuis le 1<sup>er</sup> janvier 2017 (décret n° 2016-1965 du 28 décembre 2016), le carnet indique aussi, si un diagnostic technique global existe, les travaux jugés nécessaires à la conservation de l'immeuble et leur échéancier recommandé.</p>"""


def _multi(t):
    return h(t or "").replace("\n", "<br>")


def _ligne_carnet(r):
    """Cellules HTML d'une ligne, dans l'ordre des colonnes de sa rubrique."""
    note = f"<br>{_multi(r['notes'])}" if r["notes"] else ""
    nom, _, suite = (r["prestataire"] or "").partition("\n")
    entreprise = f"<b>{h(nom)}</b>" + (f"<br>{_multi(suite)}" if suite else "")
    objet, cout = _multi(r["objet"]), f"{euros(r['montant'])} €" if r["montant"] else ""
    return {
        "Conseil syndical": lambda: [objet, h(nom), _multi(r["notes"])],
        "Contrat": lambda: [objet, entreprise, _multi(r["notes"]), fr(r["fin"])],
        "Diagnostic": lambda: [objet, fr(r["debut"]), entreprise, _multi(r["notes"])],
        "Information": lambda: [fr(r["debut"]), objet + note],
    }.get(r["rubrique"], lambda: [objet + note, fr(r["decision"]), h(r["debut"]), _multi(r["prestataire"]), cout])()


def _decimal(t):
    try:
        return float(str(t or "").replace(",", ".").replace(" ", ""))
    except ValueError:
        return 0.0


def _niveau(e):
    e = str(e or "").strip()
    return f"{e}{'er' if e == '1' else 'e'} étage" if e.isdigit() and e != "0" else "RDC" if e == "0" else e


def valeurs_annexe(t):
    """« 17 = 3, 18 = 3 » : tantièmes d'origine à afficher dans l'annexe, par lot."""
    res = {}
    for x in re.split(r"[;\n]|,(?=\s*\d+\s*=)", t or ""):
        if not x.strip():
            continue
        r = re.fullmatch(r"\s*(\d+)\s*=\s*(\d+(?:[.,]\d+)?)\s*", x)
        if not r:
            raise Erreur("Valeurs de l'annexe : écrivez par exemple « 17 = 3, 18 = 3 ».")
        res[int(r[1])] = float(r[2].replace(",", "."))
    return res


def _annexe_tantiemes(db, p, lots, titre):
    """Tableau des tantièmes à la fin du carnet d'entretien."""
    ids = [int(p[k]) for k in ("carnet_cle1", "carnet_cle2") if p.get(k, "").isdigit()]
    noms = {r["id"]: r["libelle"] for r in lignes(db, "SELECT * FROM cle")}
    ids = [i for i in dict.fromkeys(ids) if i in noms and i not in m.CLES_EAU]
    if not ids or not lots:
        return ""
    v = {(t["lot"], t["cle"]): t["valeur"] for t in lignes(db, "SELECT * FROM tantieme")}
    for lot, valeur in valeurs_annexe(
        p.get("carnet_annexe_valeurs")
    ).items():  # affichage seul : les calculs gardent les tantièmes en vigueur
        v[lot, ids[0]] = valeur
    coefs, d2 = any(l["coef_nature"] or l["coef_niveau"] for l in lots), lambda x: (
        f"{x:.2f}".replace(".", ",") if x else ""
    )
    corps, reelle, ponderee = [], 0, 0
    for l in lots:
        s = _decimal(l["surface"])
        pond = (
            int(s * _decimal(l["coef_nature"] or 1) * _decimal(l["coef_niveau"] or 1) * 100 + 0.500001) / 100
            if coefs
            else 0
        )
        reelle, ponderee = reelle + s, ponderee + pond
        corps.append(
            [
                l["numero"],
                l["batiment"],
                _niveau(l["etage"]),
                l["type"],
                d2(s),
                *([l["coef_nature"], l["coef_niveau"], d2(pond)] if coefs else []),
                *(nb(v.get((l["numero"], i), 0)) for i in ids),
            ]
        )
    corps.append(
        (
            "total",
            [
                "",
                "",
                "",
                "Totaux",
                d2(reelle),
                *(["", "", d2(ponderee)] if coefs else []),
                *(nb(sum(v.get((l["numero"], i), 0) for l in lots)) for i in ids),
            ],
        )
    )
    tetes = [
        "Lot",
        "Bât.",
        "Niveau",
        "Désignation",
        "Superficie réelle (m²)",
        *(["Coef. nature", "Coef. niveau", "Superficie pondérée"] if coefs else []),
        *(noms[i] for i in ids),
    ]
    return feuille(
        f'<p class="cadre">Annexe 1</p><h2 class="centre">{titre}<br>Tableau de calcul des tantièmes</h2>'
        + table(tetes, corps, 4)
        + (f"<p>{_multi(p['carnet_annexe_note'])}</p>" if p.get("carnet_annexe_note") else "")
    )


def carnet(db):
    """Carnet d'entretien de l'immeuble."""
    p, fiches = params(db), lignes(
        db,
        "SELECT * FROM carnet ORDER BY CASE WHEN rubrique LIKE 'Travaux%' OR rubrique='Information' THEN debut END, id",
    )
    lots = lignes(db, "SELECT * FROM lot ORDER BY batiment, numero")
    par = {k: [f for f in fiches if f["rubrique"] == k] for k in RUBRIQUES}
    rue = p.get("immeuble_adresse") or p.get("adresse", "")
    cp_ville = f"{p.get('cp', '')} {p.get('ville', '')}".strip()
    bats = sorted({l["batiment"] for l in lots if l["batiment"]})
    car = [("Lots", str(len(lots)))]
    if bats:
        car.append(("Bâtiments", f"{len(bats)} ({', '.join(bats)})"))
    if p.get("carnet_etages"):
        car.append(("Étages", p["carnet_etages"]))
    couples = lambda l: "".join(f"<div><span>{_multi(a)}</span><span>: {_multi(b)}</span></div>" for a, b in l)
    identite = [
        ("Adresse de l'immeuble", f"{h(rue)}<br>{h(cp_ville)}"),
        ("Caractéristiques de l'immeuble", couples(car)),
        ("Équipements", couples((f["objet"], f["notes"]) for f in par["Équipement"])),
        ("Année de construction", h(p.get("carnet_construction", ""))),
        ("Règlement de copropriété", _multi(p.get("carnet_reglement", ""))),
    ]
    syndic = [
        ("Nom", p.get("carnet_syndic_nom", "")),
        ("Adresse", ", ".join(x for x in (p.get("adresse", ""), cp_ville) if x)),
        ("Téléphone", p.get("carnet_syndic_tel", "")),
        ("Mail", p.get("email", "")),
    ]
    fiche = (
        lambda l: '<table class="fiche">'
        + "".join(f"<tr><th>{h(a)}</th><td>{b}</td></tr>" for a, b in l if b)
        + "</table>"
    )

    def section(k):
        titre, tetes = RUBRIQUES[k]
        if not par[k]:
            return "" if k != "Contrat" else f"<h2>{titre}</h2><p>Aucun contrat enregistré.</p>"
        if k == "Conseil syndical" and p.get("carnet_conseil_fin"):
            titre += f" (jusqu'en {p['carnet_conseil_fin']})"
        corps = "".join(
            "<tr>"
            + "".join(
                f"<td{' class=n' if t.startswith('Coût') else ''}>{c}</td>" for t, c in zip(tetes, _ligne_carnet(f))
            )
            + "</tr>"
            for f in par[k]
        )
        return (
            f'<h2>{h(titre)}</h2><table class="grille {"infos" if k == "Information" else ""}"><thead><tr>'
            + "".join(f"<th>{h(t)}</th>" for t in tetes)
            + f"</tr></thead><tbody>{corps}</tbody></table>"
        )

    couverture = f'<div class="couverture"><h1>Carnet d\'entretien</h1><h1>{h(rue)}</h1><h1>{h(cp_ville)}</h1></div>'
    corps = (
        feuille(couverture)
        + feuille(f'<div class="decret">{DECRET}</div>')
        + feuille(
            fiche(identite)
            + f"<h2>{h(p.get('carnet_syndic_qualite') or 'Syndic bénévole')}</h2>"
            + fiche((a, h(b)) for a, b in syndic)
            + section("Conseil syndical")
        )
        + feuille("".join(section(k) for k in ("Contrat", "Diagnostic", "Travaux", "Travaux prévus", "Information")))
        + _annexe_tantiemes(db, p, lots, f"{h(rue)}, {h(cp_ville)}")
    )
    pied = "border-top:1.5px solid #000;padding-top:2mm;vertical-align:top;font:9pt Cambria,Georgia,serif"
    style = f'@page{{margin:16mm 16mm 20mm;@bottom-left{{content:"Carnet d\'entretien {fr(m.aujourdhui())}";{pied}}}@bottom-right{{content:"Page " counter(page);{pied}}}}}'
    return page("Carnet d'entretien", f'<main class="carnet">{corps}</main>', style=style)
