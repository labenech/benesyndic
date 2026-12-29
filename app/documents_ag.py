"""Documents d'une assemblée générale : convocation, pouvoir, vote par correspondance, feuille de présence et
procès-verbal.
"""

import re

import assemblee as ag
import documents as d
from documents import courrier, feuille, fr, h, long, nb, params
from metier import Erreur, aujourdhui, lignes

JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
UNITES = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split()
DIZAINES = {
    2: "vingt",
    3: "trente",
    4: "quarante",
    5: "cinquante",
    6: "soixante",
    7: "soixante",
    8: "quatre-vingt",
    9: "quatre-vingt",
}
INTRO = "Nous avons l'honneur de vous prier de bien vouloir assister à l'assemblée générale {nature} des copropriétaires de l'immeuble situé {adresse}, qui aura lieu le :"
RAPPEL_VOTE = """<h2 class="centre">Rappel des dispositions légales et réglementaires</h2>
<p>Il s'agit du formulaire prévu par l'alinéa 2 de l'article 17-1 A de la loi n° 65-557 du 10 juillet 1965 qui précise que :</p>
<p>« Les copropriétaires peuvent, par ailleurs, voter par correspondance avant la tenue de l'assemblée générale, au moyen d'un formulaire établi conformément à un modèle fixé par arrêté. Si la résolution objet du vote par correspondance est amendée en cours d'assemblée générale, le votant par correspondance ayant voté favorablement est assimilé à un copropriétaire défaillant pour cette résolution. »</p>
<p>Ce formulaire est régi par les articles 9, alinéa 2, 9 bis, 14, alinéas 1 à 4, 14-1 et 17, alinéa 3, du décret n° 67-223 du 17 mars 1967 modifié pris pour l'application de la loi n° 65-557 du 10 juillet 1965 fixant le statut de la copropriété des immeubles bâtis, selon lesquels :</p>
<p><b>Alinéa 2 de l'article 9 :</b><br>« Le formulaire de vote par correspondance mentionné au deuxième alinéa de l'article 17-1 A est joint à la convocation. »</p>
<p><b>Article 9 bis :</b><br>« Pour être pris en compte lors de l'assemblée générale, le formulaire de vote par correspondance est réceptionné par le syndic au plus tard trois jours francs avant la date de la réunion.<br>Lorsque le formulaire de vote est transmis par courrier électronique à l'adresse indiquée par le syndic, il est présumé réceptionné à la date de l'envoi. »</p>
<p><b>Alinéas 1er à 4 de l'article 14 :</b><br>« Il est tenu une feuille de présence, pouvant comporter plusieurs feuillets, qui indique les nom et domicile de chaque copropriétaire ou associé :<br>– présent physiquement ou représenté ;<br>– participant à l'assemblée générale par visioconférence, par audioconférence ou par un autre moyen de communication électronique ;<br>– ayant voté par correspondance avec mention de la date de réception du formulaire par le syndic. »</p>
<p><b>Article 14-1 :</b><br>« Au moment du vote, le formulaire de vote par correspondance n'est pas pris en compte lorsque le copropriétaire, l'associé ou leur mandataire est présent à l'assemblée générale, quelle que soit la date à laquelle a été établi ou reçu le formulaire de vote par correspondance ou le mandat avec délégation de vote, y compris en cas de délégation de vote sans désignation d'un mandataire. »</p>
<p><b>Alinéa 3 de l'article 17 :</b><br>« Le procès-verbal comporte, sous l'intitulé de chaque question inscrite à l'ordre du jour, le résultat du vote. Il précise les noms et nombre de voix des copropriétaires ou associés qui se sont opposés à la décision, qui se sont abstenus, ou qui sont assimilés à un copropriétaire défaillant en application du deuxième alinéa de l'article 17-1 A de la loi du 10 juillet 1965. »</p>"""
CONTESTATION = (
    "Article 42, alinéa 2, de la loi du 10 juillet 1965 : « Les actions en contestation des décisions des assemblées générales doivent, à peine de déchéance, être introduites par les copropriétaires "
    "opposants ou défaillants dans un délai de deux mois à compter de la notification du procès-verbal d'assemblée, sans ses annexes. Cette notification est réalisée par le syndic dans le délai "
    "d'un mois à compter de la tenue de l'assemblée générale. »"
)
REGLE_MANDAT = "Le syndic, son conjoint, son partenaire de Pacs ou son concubin, leurs ascendants et descendants et ses préposés ne peuvent pas recevoir de pouvoir. Un mandataire peut recevoir trois pouvoirs, ou davantage si le total de ses voix et de celles de ses mandants ne dépasse pas 10 % des voix du syndicat"


def page(titre, corps, *reste, **options):
    """Page dont les nombres et la ponctuation ne sont pas séparés en fin de ligne."""
    corps = re.sub(r" (?=[;:!?€%»])|(?<=[«°]) |(?<=\d) (?=\d{3}(?!\d))", "\u00a0", corps)
    return d.page(titre, corps, *reste, **options)


def en_lettres(n, feminin=False):
    """Nombre écrit en lettres."""
    if n >= 2000:
        return "deux mille" + (f" {en_lettres(n - 2000)}" if n > 2000 else "")
    if n < 20:
        return "une" if feminin and n == 1 else UNITES[n]
    diz, u = divmod(n, 10)
    if diz in (7, 9):
        u += 10
    lien = " et " if u in (1, 11) and diz < 8 else "-"
    return DIZAINES[diz] + (f"{lien}{'une' if feminin and u == 1 else UNITES[u]}" if u else "s" if diz == 8 else "")


def jour(date):
    import datetime

    return f"{JOURS[datetime.date.fromisoformat(date).weekday()]} {long(date)}"


def heure(t):
    if not t:
        return ""
    a, b = t.split(":")
    return f"{int(a)} heure{'s' if int(a) > 1 else ''}" + (f" {b}" if b != "00" else "")


def _heure_lettres(t):
    a, b = map(int, t.split(":"))
    return f"{en_lettres(a, True)} heure{'s' if a > 1 else ''}" + (f" {en_lettres(b)}" if b else "")


def _immeuble(p):
    return f"{p.get('immeuble_adresse') or p.get('adresse', '')}, {p.get('cp', '')} {p.get('ville', '')}".strip(", ")


def _multi(t):
    """Texte saisi : une ligne qui commence par un tiret devient une puce."""
    res = []
    for l in (t or "").strip().splitlines():
        puce = re.match(r"\s*[-•]\s+(.*)", l)
        res.append(("li", puce[1]) if puce else ("p", l.strip()))
    html, liste = "", False
    for genre, l in res:
        if (genre == "li") != liste:
            html, liste = html + ("<ul>" if genre == "li" else "</ul>"), genre == "li"
        html += f"<{genre}>{h(l)}</{genre}>" if l else ""
    return html + ("</ul>" if liste else "")


def _designes(a, texte, vide):
    for cle, k in (("président", "president"), ("scrutateurs", "scrutateurs"), ("secrétaire", "secretaire")):
        texte = texte.replace("{" + cle + "}", a[k].strip() or vide)
    return texte


def _titre(r):
    return f"{r['repere']}) {h(r['titre'])} ({h(ag.MAJORITES[r['majorite']])})"


def _classe(*textes):
    """Un point court reste d'un seul tenant sur la page."""
    return "point court" if sum(map(len, textes)) < 900 else "point"


def _destinataires(db, a, copro):
    voix = ag.electeurs(db, a)
    if copro and copro not in voix:
        raise Erreur("Ce copropriétaire n'a pas de voix dans cette assemblée.")
    fiches = {c["numero"]: c for c in lignes(db, "SELECT * FROM coproprietaire")}
    if not voix:
        raise Erreur("Aucun copropriétaire n'a de voix sur la clé choisie.")
    return [(fiches[n], e) for n, e in voix.items() if (not copro or n == copro) and n in fiches]


def ordre_du_jour(a, rs):
    """Liste numérotée des questions."""
    corps = ""
    for r in rs:
        corps += f'<div class="{_classe(r["texte"])}"><h3>{_titre(r)}</h3>'
        texte = _designes(a, r["texte"], "la personne proposée en séance")
        if texte.strip():
            corps += (
                '<p class="projet">Projet de résolution :</p>' if r["majorite"] != "sans" else ""
            ) + f'<div class="texte">{_multi(texte)}</div>'
        corps += "</div>"
    return corps


def pieces_jointes(a):
    """Pièces jointes à la convocation."""
    noms = [
        ag.PIECES[x][0] + (f" {a['annee']}" if x != "budget" else f" {a['annee'] + 2}")
        for x in a["pieces"].split(",")
        if x
    ]
    return (
        noms
        + [x.strip() for x in a["autres_pieces"].splitlines() if x.strip()]
        + ["Pouvoir pour vous faire représenter", "Formulaire de vote par correspondance"]
    )


def _retour(p):
    return p.get("email") or f"{p.get('adresse', '')}, {p.get('cp', '')} {p.get('ville', '')}"


def convocation(db, ident, copro=None):
    """Lettres de convocation, avec l'ordre du jour et les projets de résolution."""
    a, p, pages = ag.lire(db, ident), params(db), []
    rs = ag.resolutions(db, a)
    if not rs:
        raise Erreur("L'ordre du jour est vide.")
    intro = (p.get("ag_texte_convocation") or INTRO).replace("{nature}", a["nature"]).replace("{adresse}", _immeuble(p))
    corps = (
        _multi(intro)
        + f'<p class="rendezvous">{jour(a["date"]).capitalize()}{" à " + heure(a["heure"]) if a["heure"] else ""}{"<br>" + h(a["lieu"]) if a["lieu"] else ""}</p>'
        + _multi(a["precisions"])
        + "<p>L'assemblée délibérera sur les questions inscrites à l'ordre du jour ci-après.</p>"
        + f"<p><b>Si vous ne pouvez pas venir</b>, vous pouvez vous faire représenter avec le pouvoir joint, par un copropriétaire ou par toute autre personne. {REGLE_MANDAT} (loi du 10 juillet 1965, article 22).</p>"
        + f"<p>Vous pouvez aussi <b>voter par correspondance</b> avec le formulaire joint, à renvoyer signé à {h(_retour(p))}. Il doit être reçu au plus tard le <b>{jour(ag.limite_vote(a['date']))}</b>.</p>"
        + (
            f"<p>Les pièces justificatives des charges peuvent être consultées {h(a['consultation'])} (article 18-1 de la loi du 10 juillet 1965).</p>"
            if a["consultation"]
            else ""
        )
        + "<p>Pièces jointes :</p><ul>"
        + "".join(f"<li>{h(x)}</li>" for x in pieces_jointes(a))
        + "</ul>"
        + f'<p class="signature">{h(p.get("carnet_syndic_qualite") or "Le syndic")}{"<br>" + h(p["carnet_syndic_nom"]) if p.get("carnet_syndic_nom") else ""}</p>'
        + f'<div class="odj"><h1>Ordre du jour</h1>{ordre_du_jour(a, rs)}</div>'
    )
    for c, _ in _destinataires(db, a, copro):
        pages.append(
            courrier(
                p, c, f"Convocation à l'assemblée générale {a['nature']}", corps, date=a["convoquee_le"] or aujourdhui()
            )
        )
    return page(f"Convocation à l'assemblée générale du {fr(a['date'])}", f'<main class="ag">{"".join(pages)}</main>')


def pouvoir(db, ident, copro=None):
    """Formulaire de pouvoir."""
    a, p, pages = ag.lire(db, ident), params(db), []
    trait = '<span class="trait-long"></span>'
    for c, e in _destinataires(db, a, copro):
        pages.append(
            feuille(
                f"""<p class="n"><b>{h(p.get('syndicat', ''))}</b><br>{h(_immeuble(p))}</p><h1 class="centre">Pouvoir</h1>
<p>Je soussigné(e) <b>{h(e['nom'])}</b>, {h(e['adresse'])},</p><p>copropriétaire {'du lot' if len(e['lots']) == 1 else 'des lots'} {', '.join(map(str, e['lots']))} de l'immeuble situé {h(_immeuble(p))},</p>
<p class="remplir">donne pouvoir <sup>(1)</sup> à M. / Mme {trait}</p><p class="remplir">ou, à défaut, à M. / Mme {trait}</p>
<p>pour me représenter à l'assemblée générale {a['nature']} des copropriétaires convoquée le :</p><p class="rendezvous">{jour(a['date']).capitalize()}{' à ' + heure(a['heure']) if a['heure'] else ''}</p>
<ul><li>y exercer tous les droits que je tiens du règlement de copropriété et de la loi ;</li><li>prendre part en mon nom à toutes les délibérations et à tous les votes, et faire toutes réserves ;</li>
<li>accepter toutes fonctions, signer la feuille de présence, les procès-verbaux et tous actes relatifs à l'administration des parties communes ;</li><li>se substituer toute personne et, plus généralement, faire le nécessaire pour assurer ma représentation à cette assemblée.</li></ul>
<p>Si je ne désigne pas de mandataire, ce pouvoir sera remis au président du conseil syndical ou, à défaut, au président de séance, qui désignera un mandataire.</p>
<div class="signer"><p>Fait à <span class="trait-court"></span>, le <span class="trait-court"></span></p><p>Signature, précédée de la mention manuscrite « Bon pour pouvoir »</p></div>
<p class="note"><sup>(1)</sup> {REGLE_MANDAT} (loi du 10 juillet 1965, article 22).</p>"""
            )
        )
    return page("Pouvoir", f'<main class="ag">{"".join(pages)}</main>')


def vote(db, ident, copro=None):
    """Formulaire conforme à l'arrêté du 2 juillet 2020 : il peut être complété, mais aucune de ses mentions ne
    peut être retirée.
    """
    a, p, pages = ag.lire(db, ident), params(db), []
    rs = [r for r in ag.resolutions(db, a) if r["majorite"] != "sans"]
    if not rs:
        raise Erreur("Aucune question de l'ordre du jour n'est soumise au vote.")
    quand = (
        f"le {long(a['date'])}{', à ' + heure(a['heure']) if a['heure'] else ''}{', ' + a['lieu'] if a['lieu'] else ''}"
    )
    second = any(r["majorite"] in ag.SECOND for r in rs)
    lignes_vote = "".join(
        f'<tr><td class="c">{r["repere"]}</td><td>{h(r["titre"])}</td>'
        + '<td class="c"><i class="caseblanche"></i></td>' * 3
        + "</tr>"
        for r in rs
    )
    for c, e in _destinataires(db, a, copro):
        pages.append(
            feuille(
                f"""<p class="note">Modèle conforme à l'arrêté du 2 juillet 2020 fixant le modèle de formulaire de vote par correspondance aux assemblées générales de copropriétaires</p>
<h1 class="centre">Formulaire de vote par correspondance</h1><p><b>Objet : assemblée générale des copropriétaires</b><br>de l'immeuble situé {h(_immeuble(p))}</p><p>Date et lieu : {h(quand)}</p>
<div class="retour">Ce formulaire doit être retourné à :<br><b>{h(_retour(p))}</b><br>Avant la date limite : <b>reçu au plus tard le {fr(ag.limite_vote(a['date']))}</b></div>
<p>Je soussigné(e) : <b>{h(e['nom'])}</b></p><p>domicilié(e) au : {h(e['adresse'])}</p>
<p>après avoir pris connaissance de l'ordre du jour et des documents annexés à la convocation,</p>
<p><b>souhaite émettre sur chacune des questions soumises à la délibération de l'assemblée générale des copropriétaires convoquée {h(quand)}, le vote exprimé dans le tableau ci-joint.</b></p>
<div class="signer"><p>Fait à <span class="trait-court"></span>, le <span class="trait-court"></span></p><p>(Signature du copropriétaire, de l'associé ou du mandataire commun)</p></div>"""
            )
            + feuille(
                f"""<p class="encadre">Adresse du ou des immeubles : {h(_immeuble(p))}<br>Nom du copropriétaire/associé/mandataire commun : <b>{h(e['nom'])}</b><br>Date de l'assemblée : {fr(a['date'])}</p>
<table class="grille bulletin"><thead><tr><th></th><th>Questions</th><th>Pour*</th><th>Contre*</th><th>Abstention*</th></tr></thead><tbody>{lignes_vote}</tbody></table>"""
                + (
                    "<p><i class=\"caseblanche\"></i> Si une décision n'atteint pas la majorité requise et qu'un second vote a lieu immédiatement (articles 25-1 et 26-1 de la loi), mon vote est le même. Si cette case n'est pas cochée, je suis considéré(e) comme défaillant(e) à ce second vote.</p>"
                    if second
                    else ""
                )
                + '<div class="signer"><p>Signature** (du copropriétaire, de l\'associé ou du mandataire commun)</p></div><p class="note">* Cocher la case correspondante<br>** Si plusieurs pages de vote, parapher les pages intermédiaires et signer la dernière page</p>'
            )
            + feuille(f'<div class="rappel">{RAPPEL_VOTE}</div>')
        )
    return page("Vote par correspondance", f'<main class="ag">{"".join(pages)}</main>')


def _participation(p, noms):
    if p["mode"] == "represente":
        return "Représenté" + (" (pouvoir en blanc)" if p["en_blanc"] else "")
    if p["mode"] == "correspondance":
        return "Vote par correspondance" + (f", reçu le {fr(p['recu_le'])}" if p["recu_le"] else "")
    return {"present": "Présent", "visio": "Présent à distance"}.get(p["mode"], "")


def _mandataire(p, noms):
    return noms.get(p["mandataire"], p["mandataire_nom"]) if p["mode"] == "represente" else ""


def presence(db, ident):
    """Avant l'assemblée, une feuille à faire signer ; ensuite, elle reprend les présences notées."""
    a, p = ag.lire(db, ident), params(db)
    voix, pres = ag.electeurs(db, a), ag.presences(db, a)
    noms, corps = {n: e["nom"] for n, e in voix.items()}, []
    for n, e in voix.items():
        q = pres[n]
        corps.append(
            [
                f"{e['nom']}, {e['adresse']}",
                ", ".join(map(str, e["lots"])),
                nb(e["voix"]),
                _participation(q, noms),
                _mandataire(q, noms),
                "",
                " / ".join(x for x in (q["arrivee"], q["depart"]) if x),
            ]
        )
    corps.append(("total", ["Total", "", nb(round(sum(e["voix"] for e in voix.values()), 6)), "", "", "", ""]))
    sans = ag.lots_sans_voix(db, a)
    signe = "".join(
        f"<div><b>{t}</b><br>{h(a[k])}</div>"
        for t, k in (
            ("Le président de séance", "president"),
            ("Les scrutateurs", "scrutateurs"),
            ("Le secrétaire", "secretaire"),
        )
    )
    return page(
        "Feuille de présence",
        '<main class="ag">'
        + feuille(
            d.entete(
                p,
                "Feuille de présence",
                f"Assemblée générale {a['nature']} du {jour(a['date'])}{' à ' + heure(a['heure']) if a['heure'] else ''}{', ' + a['lieu'] if a['lieu'] else ''}",
            )
            + d.table(
                [
                    "Copropriétaire et domicile",
                    "Lots",
                    "Voix",
                    "Participation",
                    "Mandataire",
                    "Émargement",
                    "Arrivée / départ",
                ],
                corps,
                1,
                "presence emarge",
            )
            + (
                f"<p>Sans droit de vote, car propriété du syndicat : lot{'s' if len(sans) > 1 else ''} {', '.join(map(str, sans))}.</p>"
                if sans
                else ""
            )
            + f'<div class="court certifie"><p>Certifiée exacte :</p><div class="signatures">{signe}</div></div>'
        )
        + "</main>",
        True,
    )


# --- Procès-verbal ------------------------------------------------------------------


def _qui(nums, voix):
    return ", ".join(f"{voix[n]['nom']} ({nb(voix[n]['voix'])})" for n in nums)


def _vote_pv(t, voix):
    """Résultat d'un vote dans le procès-verbal, avec le nom des opposants et des abstentionnistes."""
    s, g = t["voix"], t["qui"]
    lignes_t = [
        ("Voix de tous les copropriétaires", nb(t["total"]), ""),
        ("Ont voté pour", nb(s["pour"]), ""),
        ("Ont voté contre", nb(s["contre"]), _qui(g["contre"], voix)),
        ("Se sont abstenus", nb(s["abstention"]), _qui(g["abstention"], voix)),
    ]
    if g["defaillant"]:
        lignes_t.append(
            ("Votes par correspondance assimilés à des défaillants", nb(s["defaillant"]), _qui(g["defaillant"], voix))
        )
    if t["majorite"] == "26":
        lignes_t.append(("Copropriétaires ayant voté pour", f"{len(g['pour'])} sur {t['nombre']}", ""))
    return (
        '<table class="grille decompte">'
        + "".join(f'<tr><td>{x}</td><td class="n">{y}</td><td>{h(z)}</td></tr>' for x, y, z in lignes_t)
        + "</table>"
    )


def _seuil(t):
    """Voix nécessaires pour la majorité demandée."""
    return {
        "24": "majorité des voix exprimées",
        "25": f"plus de la moitié des {nb(t['total'])} voix",
        "26": f"plus de la moitié des {t['nombre']} copropriétaires et deux tiers des {nb(t['total'])} voix",
        "unanimite": "accord de tous les copropriétaires",
    }[t["majorite"]]


def _point_pv(a, r, res, voix):
    """Une question dans le procès-verbal."""
    html = f'<div class="{_classe(r["texte"], r["texte_adopte"], r["commentaire"])}"><h3>{_titre(r)}</h3>'
    if r["retiree"]:
        return html + f"<p>Cette question n'a pas été soumise au vote.</p>{_multi(r['commentaire'])}</div>"
    texte = _designes(a, r["texte_adopte"].strip() or r["texte"], "…")
    html += (
        "<p>Le projet de résolution a été amendé en séance. Texte soumis au vote :</p>" if ag.amendee(r) and res else ""
    ) + f'<div class="texte">{_multi(texte)}</div>'
    if r["majorite"] == "sans":
        return html + _multi(r["commentaire"]) + "</div>"
    tableau, verdict = '<div class="vote">', ""
    for t in res:
        tableau += (
            f"<p>La majorité requise n'est pas atteinte, mais le projet a recueilli au moins le tiers des voix. L'assemblée procède immédiatement à un second vote ({ag.MAJORITES[t['majorite']]}).</p>"
            if t["tour"] == 2
            else ""
        ) + _vote_pv(t, voix)
        verdict = (
            "Vote à compléter" if t["en_attente"] else f"La résolution est {'approuvée' if t['adoptee'] else 'rejetée'}"
        )
        verdict += f" <span>({_seuil(t)})</span>"
    return (
        html
        + tableau
        + f"<p>Commentaires : {h(r['commentaire']) if r['commentaire'] else 'néant'}</p>"
        + f'<p class="verdict">{verdict}</p></div></div>'
    )


def _composition(a, voix, pres):
    """Présents, représentés et absents, avec leurs tantièmes."""
    par = lambda *modes: [n for n in voix if pres[n]["mode"] in modes]
    noms = {n: e["nom"] for n, e in voix.items()}
    somme = lambda ns: nb(round(sum(voix[n]["voix"] for n in ns), 6))
    total, bloc = somme(voix), ""
    for titre, ns, detail in (
        ("Étaient présents", par("present"), lambda n: ""),
        ("Participaient à distance", par("visio"), lambda n: ""),
        (
            "Étaient représentés",
            par("represente"),
            lambda n: f", par {_mandataire(pres[n], noms)}{' (pouvoir en blanc)' if pres[n]['en_blanc'] else ''}",
        ),
        (
            "Ont voté par correspondance",
            par("correspondance"),
            lambda n: f", formulaire reçu le {fr(pres[n]['recu_le'])}" if pres[n]["recu_le"] else "",
        ),
    ):
        if ns:
            horaires = lambda n: "".join(
                f", {t} à {heure(pres[n][k])}"
                for t, k in (("arrivée", "arrivee"), ("départ", "depart"))
                if re.fullmatch(r"\d\d:\d\d", pres[n][k])
            )
            bloc += (
                f"<p><b>{titre} :</b></p><ul>"
                + "".join(f"<li>{h(noms[n])} ({nb(voix[n]['voix'])}){h(detail(n) + horaires(n))}</li>" for n in ns)
                + "</ul>"
            )
    venus, absents = [n for n in voix if pres[n]["mode"] != "absent"], par("absent")
    pluriel = lambda ns, mot: f"{len(ns)} copropriétaire{'s' if len(ns) > 1 else ''} {mot}{'s' if len(ns) > 1 else ''}"
    bloc += f"<p><b>{pluriel(venus, 'participant')}, soit {somme(venus)} voix sur {total}.</b></p>"
    if absents:
        bloc += (
            "<p><b>Étaient absents :</b></p><ul>"
            + "".join(f"<li>{h(noms[n])} ({nb(voix[n]['voix'])})</li>" for n in absents)
            + f"</ul><p><b>{pluriel(absents, 'absent')}, soit {somme(absents)} voix sur {total}.</b></p>"
        )
    return bloc


def pv(db, ident):
    """Procès-verbal de l'assemblée."""
    a, p = ag.lire(db, ident), params(db)
    rs, voix, pres = ag.resolutions(db, a), ag.electeurs(db, a), ag.presences(db, a)
    if not rs or not voix:
        raise Erreur("L'ordre du jour ou la clé de vote manque.")
    res, ouverture = ag.resultats(db, a, rs), a["ouverture"] or a["heure"]
    titre = f"Procès-verbal de l'assemblée générale {a['nature']}"
    exp = "<br>".join(
        h(x)
        for x in (p.get("syndicat"), p.get("adresse"), f'{p.get("cp", "")} {p.get("ville", "")}', p.get("email"))
        if x
    )
    j, annee = int(a["date"][8:]), int(a["date"][:4])
    corps = (
        f'<div class="tetepv"><div>{exp}</div><div>{h(p.get("ville", ""))}, le {long(a["date"])}</div></div><h1 class="centre">{h(titre)}<br>des copropriétaires</h1>'
        + (
            ""
            if a["terminee_le"]
            else "<p class=\"alerte\">Projet : l'assemblée n'est pas terminée dans l'application.</p>"
        )
        + f"<p>L'an {en_lettres(annee)},<br>le {'premier' if j == 1 else en_lettres(j)} {d.MOIS[int(a['date'][5:7]) - 1]}{' à ' + _heure_lettres(ouverture) if ouverture else ''},</p>"
        + f"<p>les copropriétaires de l'immeuble situé {h(_immeuble(p))} se sont réunis en assemblée générale{' (' + h(a['lieu']) + ')' if a['lieu'] else ''}, sur convocation du syndic{' du ' + fr(a['convoquee_le']) if a['convoquee_le'] else ''}, pour délibérer sur l'ordre du jour suivant :</p>"
        + '<ul class="sommaire">'
        + "".join(f"<li{' class=sous' if r['sous'] else ''}>{_titre(r)}</li>" for r in rs)
        + "</ul>"
    )
    # La composition de l'assemblée suit la désignation du bureau, ou ouvre la séance s'il n'y en a pas.
    bureau = max(
        (i for i, r in enumerate(rs) if re.search(r"\{(président|scrutateurs|secrétaire)\}", r["texte"])), default=-1
    )
    composition = (
        "<h2>Composition de l'assemblée</h2><p>Le président, après avoir vérifié les pouvoirs et la feuille de présence, annonce :</p>"
        + _composition(a, voix, pres)
        + "<p>L'assemblée est régulièrement constituée et peut valablement délibérer. Le président met à la disposition des copropriétaires le règlement de copropriété, la feuille de présence, les justificatifs de la convocation, les pouvoirs, les votes par correspondance et le registre des procès-verbaux.</p>"
    )
    corps += '<div class="odj">' + ("" if bureau >= 0 else composition)
    for i, r in enumerate(rs):
        corps += _point_pv(a, r, res.get(r["id"], []), ag.electeurs(db, a, r["cle"] or a["cle"]))
        corps += composition if i == bureau else ""
    signe = "".join(
        f"<div><b>{t}</b><br>{h(a[k])}</div>"
        for t, k in (
            ("Le président de séance", "president"),
            ("Les scrutateurs", "scrutateurs"),
            ("Le secrétaire", "secretaire"),
        )
    )
    corps += (
        f"</div><div class=\"court\"><p>L'ordre du jour étant épuisé, la séance est levée{' à ' + heure(a['cloture']) if a['cloture'] else ''}.</p>"
        + f'<p class="note">{h(CONTESTATION)}<br>Sauf urgence, l\'exécution par le syndic des travaux décidés en application des articles 25 et 26 est suspendue jusqu\'à la fin de ce délai de deux mois.</p><div class="signatures">{signe}</div></div>'
    )
    pied = "border-top:1.5px solid #000;padding-top:2mm;vertical-align:top;font:9pt Arial,sans-serif"
    nom = re.sub(r'[\\"<>\r\n]', "", p.get("immeuble", ""))
    style = f'@page{{margin:16mm 16mm 20mm;@bottom-left{{content:"PV AG {nom}, {fr(a["date"])}";{pied}}}@bottom-right{{content:"Page " counter(page) "/" counter(pages);{pied}}}}}'
    return page(f"Procès-verbal du {fr(a['date'])}", f'<main class="ag pv">{feuille(corps)}</main>', style=style)


def notification(db, ident, copro=None):
    """Lettre qui accompagne le procès-verbal."""
    a, p = ag.lire(db, ident), params(db)
    if not a["terminee_le"]:
        raise Erreur("Terminez d'abord l'assemblée.")
    corps = (
        f"<p>Veuillez trouver ci-joint le procès-verbal de l'assemblée générale {a['nature']} des copropriétaires du {long(a['date'])}.</p><p>Il vous est notifié conformément à l'article 42 de la loi du 10 juillet 1965.</p><p>{h(CONTESTATION)}</p>"
        + f'<p class="signature">{h(p.get("carnet_syndic_qualite") or "Le syndic")}{"<br>" + h(p["carnet_syndic_nom"]) if p.get("carnet_syndic_nom") else ""}</p>'
    )
    pages = [
        courrier(p, c, "Notification du procès-verbal d'assemblée générale", corps)
        for c, _ in _destinataires(db, a, copro)
    ]
    return page("Notification du procès-verbal", f'<main class="ag">{"".join(pages)}</main>')
