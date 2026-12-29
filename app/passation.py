"""Dossier de passation : ce qu'un syndic remet à son successeur, en un fichier compressé.

Cadre : loi du 10 juillet 1965, article 18-2 (délais et contenu) et décret du 17 mars 1967, article 33-1 (bordereau, copie au conseil syndical).
Rien n'est changé dans la base. Le dossier contient des données personnelles, mais ni mot de passe ni réglage de messagerie.
"""

import calendar
import collections
import csv
import datetime
import io
import os
import re
import shutil
import tempfile
import zipfile

import base
import etat_date
import metier as m
import releves
from documents import entete, feuille, fr, h, ou_vide, page, params, table
from extranet import generaux, nom_sur
from metier import Erreur, euros, lignes, un

BORDEREAU, LISEZ_MOI = "Bordereau récapitulatif.pdf", "LISEZ-MOI.txt"
ETAPES = {
    1: dict(
        dossier="1 Trésorerie et banque",
        titre="Trésorerie et banque",
        delai="15 jours après la fin du mandat",
        contenu="Situation de trésorerie, références des comptes bancaires, coordonnées de la banque.",
    ),
    2: dict(
        dossier="2 Documents et archives",
        titre="Documents et archives",
        delai="1 mois après la fin du mandat",
        contenu="Tous les documents et archives du syndicat, avec un bordereau. Une copie du bordereau est remise au conseil syndical.",
    ),
    3: dict(
        dossier="3 État des comptes",
        titre="État des comptes",
        delai="2 mois après l'échéance précédente",
        contenu="État des comptes de chaque copropriétaire et du syndicat, après apurement et clôture.",
    ),
}
DONNEES = "4 Données réutilisables"
A_COMPLETER = [  # ce que l'application n'a pas : clé, intitulé dans le bordereau
    ("reglement", "Règlement de copropriété, état descriptif de division et leurs modificatifs"),
    ("plans", "Plans de l'immeuble"),
    ("diagnostics", "Diagnostics, plan pluriannuel de travaux, dossiers de travaux et garanties"),
    ("contrats", "Contrats en cours (entretien, énergie, eau, honoraires)"),
    ("assurances", "Contrats d'assurance et sinistres en cours"),
    ("releves", "Relevés bancaires en PDF, chéquiers"),
    ("factures", "Factures et archives sur papier"),
    ("assemblees", "Procès-verbaux signés, feuilles de présence et pouvoirs d'origine"),
    ("etats_dates", "États datés déjà remis aux notaires"),
    ("litiges", "Litiges et procédures en cours, coordonnées de l'avocat ou du commissaire de justice"),
    ("immatriculation", "Numéro d'immatriculation au registre national des copropriétés, dernière déclaration"),
    ("personnel", "Personnel employé : contrats, paie, déclarations sociales"),
    ("cles", "Clés et badges de l'immeuble"),
    ("autres", "Autres documents de l'immeuble"),
]
MOTS_SECRETS = re.compile(r"mots? de passe|\bmdp\b|password|code (secret|d'accès|confidentiel|pin)\b", re.I)
TRAVAUX = {}  # dossiers en cours de création : ils sont faits en plusieurs requêtes, car les PDF sont longs


# --- Échéances et période ------------------------------------------------------------


def _mois_apres(date, n):
    """Même jour, n mois plus tard, ou le dernier jour de ce mois."""
    d = datetime.date.fromisoformat(date)
    a, mois = divmod(d.month - 1 + n, 12)
    return datetime.date(d.year + a, mois + 1, min(d.day, calendar.monthrange(d.year + a, mois + 1)[1])).isoformat()


def echeances(fin):
    mois = _mois_apres(fin, 1)
    return {
        1: (datetime.date.fromisoformat(fin) + datetime.timedelta(15)).isoformat(),
        2: mois,
        3: _mois_apres(mois, 2),
    }


def exercices(db, fin, nombre):
    """Derniers exercices commencés à la fin du mandat, le plus ancien d'abord. nombre : 0 pour tous."""
    ls = lignes(db, "SELECT * FROM exercice WHERE debut<=? ORDER BY annee", fin)
    if not ls:
        raise Erreur("Aucun exercice n'a commencé à cette date.")
    return ls[-nombre:] if nombre else ls


def _choix(d):
    fin, nombre = m.date_valide(d.get("fin") or m.aujourdhui()), int(d.get("annees") or 0)
    if nombre < 0:
        raise Erreur("Le nombre d'années n'est pas valide.")
    return fin, nombre


# --- Contrôles ------------------------------------------------------------------------


def textes_a_relire(db):
    """Endroits où un mot de passe ou un code a peut-être été noté à la main."""
    res = []
    for table_, cols, nom in (
        ("carnet", ("objet", "prestataire", "notes"), "Carnet d'entretien"),
        ("coproprietaire", ("notes",), "Fiche d'un copropriétaire"),
        ("ecriture", ("libelle", "reference"), "Écriture"),
        ("assemblee", ("precisions", "consultation", "autres_pieces"), "Assemblée générale"),
    ):
        for l in lignes(db, f"SELECT rowid _l, {','.join(cols)} FROM {table_}"):
            if any(MOTS_SECRETS.search(str(l[c] or "")) for c in cols):
                res.append(f"{nom}, ligne {l['_l']}")
    return res + [
        f"Réglage « {r['nom']} »"
        for r in lignes(
            db,
            """SELECT nom, valeur FROM parametre WHERE nom NOT LIKE 'smtp!_%' ESCAPE '!'
            AND nom NOT LIKE 'extranet!_%' ESCAPE '!'""",
        )
        if MOTS_SECRETS.search(r["valeur"])
    ]


def _pluriel(n, un_, plusieurs):
    return f"{n} {plusieurs if n > 1 else un_}"


def controles(db, fin, nombre):
    """Ce qui manque avant de remettre le dossier. Rien n'est bloquant."""
    res, exs = [], exercices(db, fin, nombre)
    debut = exs[0]["debut"]

    def noter(titre, texte, bon, lien=""):
        res.append(dict(titre=titre, texte=texte, ok=bon, lien=lien))

    fausses = lignes(
        db,
        """SELECT piece, min(date) date, min(libelle) libelle FROM ecriture WHERE piece IS NOT NULL AND date<=?
        GROUP BY piece HAVING sum(debit)<>sum(credit) ORDER BY 2""",
        fin,
    )
    noter(
        "Pièces équilibrées",
        (
            f"{_pluriel(len(fausses), 'pièce déséquilibrée', 'pièces déséquilibrées')} : "
            + ", ".join(f"{fr(x['date'])} {x['libelle']}" for x in fausses[:5])
            + ("…" if len(fausses) > 5 else ".")
            if fausses
            else "Chaque pièce a autant au débit qu'au crédit."
        ),
        not fausses,
        "controle",
    )
    ecart = un(db, "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE date<=?", fin)
    inexplique = (
        sum(
            m.controle(db, x["annee"])["a_expliquer"]
            for x in lignes(db, "SELECT annee FROM exercice WHERE debut<=?", fin)
        )
        if ecart
        else 0
    )
    noter(
        "Balance à zéro",
        (
            "Le total des débits est égal au total des crédits."
            if not ecart
            else f"Écart de {euros(ecart)} € au {fr(fin)}"
            + (
                ", venu des soldes repris d'une comptabilité précédente : signalez-le au nouveau syndic."
                if abs(inexplique) <= 100
                else f", dont {euros(inexplique)} € à expliquer."
            )
        ),
        not ecart,
        "controle",
    )
    for b in banques(db, fin):
        if b["fin"] is None:
            texte, bon = "Aucun relevé bancaire n'a été lu dans BénéSyndic.", False
        else:
            texte = [f"Dernier relevé au {fr(b['fin'])}"]
            if b["attente"]:
                texte.append(
                    _pluriel(
                        b["attente"], "opération de la banque à rapprocher", "opérations de la banque à rapprocher"
                    )
                )
            if b["absentes"]:
                texte.append(_pluriel(b["absentes"], "écriture absente des relevés", "écritures absentes des relevés"))
            if b["reste"]:
                texte.append(f"écart restant de {euros(b['reste'])} €")
            bon = not (b["attente"] or b["absentes"] or b["reste"]) and b["fin"] >= fin
            if b["fin"] < fin:
                texte.append("il manque les relevés jusqu'à la fin du mandat")
            texte = ", ".join(texte) + "."
        noter(f"Banque : {b['libelle']}", texte, bon, "banque")
    ouverts = [str(x["annee"]) for x in exs if not x["cloture_le"]]
    noter(
        "Exercices clôturés",
        (
            f"{', '.join(ouverts)} : non clôturé. L'état des comptes définitif demande la clôture, dans « Répartition et clôture »."
            if ouverts
            else "Tous les exercices remis sont clôturés."
        ),
        not ouverts,
        "cloture",
    )
    achats = lignes(
        db,
        """SELECT DISTINCT e.piece, e.date, e.libelle FROM ecriture e WHERE e.compte LIKE '40%' AND e.credit>0
        AND e.journal<>'AN' AND e.date BETWEEN ? AND ?
        AND (e.piece IS NULL OR NOT EXISTS(SELECT 1 FROM facture f WHERE f.piece=e.piece)) ORDER BY e.date""",
        debut,
        fin,
    )
    par_annee = collections.Counter(x["date"][:4] for x in achats)
    noter(
        "Factures avec leur PDF",
        (
            "Sans PDF joint : "
            + ", ".join(f"{n} en {a}" for a, n in sorted(par_annee.items()))
            + ". Remettez les originaux à part."
            if achats
            else "Chaque facture a son PDF."
        ),
        not achats,
        "depenses",
    )
    absents = [f for f in _factures(db, debut, fin) if not os.path.isfile(f["source"])]
    if absents:
        noter(
            "Fichiers des factures",
            f"{_pluriel(len(absents), 'PDF est introuvable', 'PDF sont introuvables')} dans le dossier « factures » : "
            + ", ".join(f["fichier"] for f in absents[:5])
            + ".",
            False,
        )
    for p in etat_date.parts_par_lot(db, fin):
        if p["solde"] and (p["probleme"] or p["note"]):
            noter(p["libelle"], (p["probleme"] or p["note"]).capitalize() + ".", False, "etatdate")
    apres = un(db, "SELECT count(*) FROM ecriture WHERE date>?", fin)
    if apres:
        noter(
            "Écritures après la fin du mandat",
            f"{_pluriel(apres, 'ligne est datée', 'lignes sont datées')} d'après le {fr(fin)}. Elles sont dans les données, mais pas dans les soldes remis.",
            False,
            "journaux",
        )
    projets = lignes(
        db, "SELECT date FROM assemblee WHERE terminee_le='' AND date BETWEEN ? AND ? ORDER BY date", debut, fin
    )
    if projets:
        noter(
            "Assemblées terminées",
            "Sans procès-verbal définitif : " + ", ".join(fr(x["date"]) for x in projets) + ".",
            False,
            "assemblee",
        )
    if not params(db).get("iban"):
        noter("RIB de la copropriété", "L'IBAN n'est pas renseigné : il sera à écrire à la main.", False, "reglages")
    secrets = textes_a_relire(db) + [
        f"Fichier « {f['chemin']} »" for f in generaux(db)["fichiers"] if MOTS_SECRETS.search(f["chemin"])
    ]
    if secrets:
        noter(
            "Mots de passe",
            "Un mot de passe ou un code est peut-être noté ici : "
            + ", ".join(secrets[:8])
            + ". Retirez-le avant de créer le dossier.",
            False,
        )
    return res


# --- Documents propres à la passation ----------------------------------------------------


def banques(db, date):
    """Comptes bancaires : solde comptable à la date, dernier relevé lu et ce qui reste à rapprocher."""
    res = []
    for c in lignes(
        db,
        """SELECT numero, libelle FROM compte WHERE numero LIKE '51%'
        AND (numero IN (SELECT compte FROM ecriture) OR numero IN (SELECT compte_banque FROM journal))
        ORDER BY numero""",
    ):
        e = releves.etat(db, c["numero"])
        dernier = max((r for r in e["releves"] if r["fin"] <= date), key=lambda r: r["fin"], default=None) or max(
            e["releves"], key=lambda r: r["fin"], default=None
        )
        res.append(
            dict(
                compte=c["numero"],
                libelle=c["libelle"],
                solde=m.solde(db, c["numero"], date),
                fin=dernier and dernier["fin"],
                banque=dernier and dernier["solde_apres"],
                iban=next((r["iban"] for r in reversed(e["releves"]) if r["iban"]), ""),
                attente=sum(not o["liees"] and not o["annulee"] for o in e["operations"]),
                absentes=len(e["absentes"]),
                reste=(e["bilan"] or {}).get("reste") or 0,
            )
        )
    return res


def soldes_coproprietaires(db, date):
    """Solde de chaque copropriétaire à la date, avec ses lots ; les anciens n'y sont que s'il reste un solde."""
    lots = collections.defaultdict(list)
    for lot, num in sorted(m.proprietaires(db, date).items()):
        lots[num].append(lot)
    res = [
        c | dict(lots=lots[c["numero"]], solde=m.solde(db, c["compte"], date))
        for c in lignes(db, "SELECT * FROM coproprietaire ORDER BY nom COLLATE NOCASE, numero")
    ]
    return [c for c in res if c["lots"] or c["solde"]]


BLANC = "........................................................................"


def tresorerie(db, date):
    """État de la trésorerie à une date."""
    p, bs, cs = params(db), banques(db, date), soldes_coproprietaires(db, date)
    total = sum(b["solde"] for b in bs)
    corps = entete(p, "Situation de trésorerie et références bancaires", f"Au {fr(date)}")
    corps += "<h2>Comptes bancaires</h2>" + table(
        ["Compte", "Intitulé", "Solde en comptabilité", "Dernier relevé lu", "Solde du relevé"],
        [
            [
                b["compte"],
                b["libelle"],
                euros(b["solde"]),
                fr(b["fin"]) if b["fin"] else "aucun",
                "" if b["banque"] is None else euros(b["banque"]),
            ]
            for b in bs
        ]
        + [("total", ["", "Total disponible", euros(total), "", ""])],
        2,
    )
    if any(b["attente"] or b["absentes"] for b in bs):
        corps += "<p>Il reste des opérations à rapprocher : le solde en comptabilité et celui de la banque peuvent différer.</p>"
    refs = [[b["libelle"], b["iban"]] for b in bs if b["iban"]]
    if p.get("iban") and re.sub(r"\s", "", p["iban"]) not in {re.sub(r"\s", "", x) for _, x in refs}:
        refs.insert(0, ["Compte indiqué sur les courriers", p["iban"]])
    corps += (
        "<h2>Références bancaires</h2>"
        + (table(["Compte", "IBAN"], refs, 2) if refs else "")
        + (f"<p>BIC : {h(p['bic'])}</p>" if p.get("bic") else "")
    )
    corps += "".join(
        f"<p>{t} : {BLANC}</p>"
        for t in (
            "Banque et agence",
            "Conseiller, téléphone, mail",
            "Titulaire des comptes",
            "Personnes autorisées à signer",
        )
    )
    creances, avances = sum(max(c["solde"], 0) for c in cs), sum(max(-c["solde"], 0) for c in cs)
    dettes = un(
        db,
        """SELECT coalesce(sum(s),0)
        FROM (SELECT sum(credit-debit) s FROM ecriture WHERE compte LIKE '40%' AND date<=? GROUP BY compte)""",
        date,
    )
    corps += "<h2>Sommes à recevoir et à payer</h2>" + table(
        ["Nature", "Montant"],
        [
            ["Dû par les copropriétaires", euros(creances)],
            ["Payé d'avance par les copropriétaires", euros(avances)],
            ["Dû aux fournisseurs", euros(dettes)],
        ],
    )
    fonds = [
        [f"{x['libelle']} ({x['compte']})", euros(x["solde"])] for x in etat_date.parts_par_lot(db, date) if x["solde"]
    ]
    if fonds:
        corps += "<h2>Avances et fonds de travaux</h2>" + table(["Compte", "Solde"], fonds)
    return page(
        "Situation de trésorerie",
        feuille(
            corps
            + "<p>Aucun mot de passe ni code d'accès n'est dans ce document : le nouveau syndic ouvre son propre accès auprès de la banque.</p>"
        ),
    )


def coproprietaires(db, date):
    """Liste des copropriétaires et de leurs lots."""
    corps = [
        [
            c["numero"],
            c["intitule"],
            ", ".join(map(str, c["lots"])),
            " ".join(x for x in (c["adresse1"], c["adresse2"], c["cp"], c["ville"]) if x),
            " ".join((c["emails"] or c["email"] or "").split()),
            c["telephone"] or "",
        ]
        for c in soldes_coproprietaires(db, date)
        if c["lots"]
    ]
    noms = {c["numero"]: c["nom_complet"] for c in lignes(db, "SELECT numero, nom_complet FROM coproprietaire")}
    qui = m.proprietaires(db, date)
    lots = [
        [l["numero"], noms[qui[l["numero"]]], l["type"], l["batiment"], l["etage"], l["surface"]]
        for l in lignes(db, "SELECT * FROM lot ORDER BY numero")
    ]
    return page(
        "Copropriétaires et lots",
        feuille(
            entete(params(db), "Liste des copropriétaires et des lots", f"Au {fr(date)}")
            + table(["N°", "Copropriétaire", "Lots", "Adresse", "Mails", "Téléphone"], corps, 6)
            + "<h2>Lots</h2>"
            + table(["Lot", "Propriétaire", "Type", "Bâtiment", "Étage", "Surface"], lots, 6)
        ),
        True,
    )


def comptes_coproprietaires(db, date):
    """Solde de chaque copropriétaire et ses dettes."""
    cs, parts = soldes_coproprietaires(db, date), etat_date.parts_par_lot(db, date)
    corps = entete(params(db), "État des comptes des copropriétaires", f"Au {fr(date)}")
    ouverts = [
        str(r[0])
        for r in db.execute("SELECT annee FROM exercice WHERE cloture_le IS NULL AND debut<=? ORDER BY 1", (date,))
    ]
    if ouverts:
        corps += f'<p class="alerte">Exercice non clôturé : {", ".join(ouverts)}. Ces soldes changeront avec la répartition des charges.</p>'
    corps += table(
        ["N°", "Copropriétaire", "Lots", "Doit", "A payé d'avance"],
        [
            [
                c["numero"],
                c["nom_complet"] + ("" if c["lots"] else " (parti)"),
                ", ".join(map(str, c["lots"])),
                ou_vide(max(c["solde"], 0)),
                ou_vide(max(-c["solde"], 0)),
            ]
            for c in cs
        ]
        + [
            (
                "total",
                [
                    "",
                    "Total",
                    "",
                    euros(sum(max(c["solde"], 0) for c in cs)),
                    euros(sum(max(-c["solde"], 0) for c in cs)),
                ],
            )
        ],
        3,
    )
    detail = []
    for c in cs:
        dettes = m.impayes(db, c["compte"], date)
        if dettes:
            detail += [
                ("titre", c["nom_complet"]),
                *([fr(x["date"]), x["libelle"], euros(x["montant"]), euros(x["reste"])] for x in dettes),
            ]
    corps += "<h2>Détail des impayés</h2>" + (
        table(["Date", "Libellé", "Montant", "Reste dû"], detail, 2) if detail else "<p>Aucun impayé.</p>"
    )
    utiles = [x for x in parts if x["solde"]]
    if utiles:
        noms, qui = {
            c["numero"]: c["nom_complet"] for c in lignes(db, "SELECT numero, nom_complet FROM coproprietaire")
        }, m.proprietaires(db, date)
        corps += "<h2>Avance et fonds de travaux par lot</h2>" + table(
            ["Lot", "Propriétaire", *(x["libelle"] for x in utiles)],
            [[lot, noms[n], *(ou_vide(x["lots"].get(lot, 0)) for x in utiles)] for lot, n in sorted(qui.items())]
            + [
                ("total", ["", "Total des lots", *(euros(sum(x["lots"].values())) for x in utiles)]),
                ("total", ["", "Solde du compte", *(euros(x["solde"]) for x in utiles)]),
            ],
            2,
        )
        corps += "".join(
            f"<p>{h(x['libelle'])} : {h(x['probleme'] or x['note'])}.</p>" for x in utiles if x["probleme"] or x["note"]
        )
    return page("État des comptes des copropriétaires", feuille(corps))


def bordereau(db, q):
    """Liste de ce qui est remis. Sans travail en cours, ou sans rien à montrer, le document est refusé."""
    t = TRAVAUX.get(q.get("travail"))
    if not t:
        raise Erreur("Ce bordereau n'existe que pendant la création du dossier.")
    dates, p = echeances(t["fin"]), params(db)
    corps = entete(p, "Bordereau récapitulatif des pièces remises", f"Fin du mandat du syndic sortant : {fr(t['fin'])}")
    corps += "<p>Établi en application de l'article 18-2 de la loi du 10 juillet 1965 et de l'article 33-1 du décret du 17 mars 1967. Une copie est remise au conseil syndical.</p>"
    corps += table(
        ["Étape", "Délai", "Date limite", "Dans ce dossier"],
        [[ETAPES[n]["titre"], ETAPES[n]["delai"], fr(dates[n]), "oui" if n in t["etapes"] else "non"] for n in ETAPES],
        4,
    )
    faits = [
        x["chemin"] for x in t["pieces"] if x["chemin"] not in t["manquants"] and x.get("q", {}).get("travail") is None
    ]
    parties = collections.OrderedDict()
    for c in faits:
        tete, _, reste = c.partition("/")
        if reste:
            parties.setdefault(tete, []).append(reste)
    corps += "<h2>Pièces remises par BénéSyndic</h2>"
    for tete, ls in parties.items():
        rangees = collections.OrderedDict()
        for x in ls:
            sous, _, nom = x.rpartition("/")
            rangees.setdefault(sous.replace("/", " "), []).append(nom.rsplit(".", 1)[0])
        corps += table(
            [tete, ""],
            [
                [
                    sous or "Ensemble",
                    f"{len(noms)} PDF, liste en fin de bordereau" if sous.startswith("Factures") else " ; ".join(noms),
                ]
                for sous, noms in rangees.items()
            ],
            2,
            "remises",
        )
    if t["manquants"]:
        corps += "<h2>Pièces que l'application n'a pas pu produire</h2>" + table(
            ["Pièce", "Raison"],
            [[c.split("/", 1)[-1].rsplit(".", 1)[0].replace("/", ", "), r] for c, r in t["manquants"].items()],
            2,
        )
    joints, rangees = (
        collections.Counter(
            p["copie"]["piece"] for p in t["pieces"] if "copie" in p and p["chemin"] not in t["manquants"]
        ),
        [],
    )
    for k, nom in A_COMPLETER:
        c, n = t["complements"].get(k, {}), joints[k]
        precision = "; ".join(
            x
            for x in (
                f"{_pluriel(n, 'fichier joint', 'fichiers joints')}, dans « Documents généraux »" if n else "",
                c.get("precision") or "",
            )
            if x
        )
        rangees.append([nom, c.get("remis") or ("oui" if n else "oui / non / sans objet"), precision])
    corps += "<h2>Autres pièces, à compléter par le syndic sortant</h2>" + table(
        ["Pièce", "Remise", "Précisions"], rangees, 3, "presence autres"
    )
    corps += (
        '<div class="court"><table><tr>'
        + "".join(
            f"<td><b>{x}</b><br>Nom, date et signature :<br><br><br><br></td>"
            for x in ("Syndic sortant", "Nouveau syndic", "Conseil syndical (copie reçue)")
        )
        + "</tr></table></div>"
    )
    factures = [x.split("/", 1)[1] for x in faits if "/Factures/" in x]
    if factures:
        corps += "<h2>Liste des factures</h2>" + table(
            ["Année", "Fichier"], [x.split("/")[1:] for x in factures], 2, "serre"
        )
    return page(
        "Bordereau récapitulatif",
        feuille(corps),
        style=".court{break-inside:avoid;margin-top:6mm}.court td{width:33%}.remises th:first-child{width:52mm}.autres td{height:auto}.autres th:first-child{width:78mm}.autres th:nth-child(2){width:26mm}h2{break-after:avoid}",
    )


# --- Données réutilisables ------------------------------------------------------------------


def _csv(tetes, rangees):
    f = io.StringIO()
    w = csv.writer(f, delimiter=";", lineterminator="\r\n")
    # Un texte commençant par = + - @ serait exécuté comme formule par le tableur.
    case = lambda v: (
        ""
        if v is None
        else (
            v
            if isinstance(v, _Montant)
            else (
                str(v).replace(".", ",")
                if isinstance(v, float)
                else "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v
            )
        )
    )
    w.writerow(tetes)
    w.writerows([case(v) for v in r] for r in rangees)
    return ("\ufeff" + f.getvalue()).encode("utf-8")


class _Montant(str):
    """Montant déjà mis en forme : un signe moins n'y est pas une formule."""


def _eur(c):
    return "" if c is None else _Montant(f"{c / 100:.2f}".replace(".", ","))


def _numero(v):
    return int(v) if isinstance(v, float) and v == int(v) else v


def fichiers_csv(db, fin):
    """{nom: (explication, contenu)}. Les mots de passe et les réglages n'y sont jamais lus."""
    cles, qui = lignes(db, "SELECT * FROM cle ORDER BY id"), m.proprietaires(db, fin)
    tant = {(r["lot"], r["cle"]): _numero(r["valeur"]) for r in lignes(db, "SELECT * FROM tantieme")}
    cles = [c for c in cles if any(k == c["id"] for _, k in tant)] or cles
    parts = etat_date.parts_par_lot(db, fin)
    simple = lambda sql, *a: [tuple(r) for r in db.execute(sql, a)]
    soldes = simple(
        """SELECT e.compte, c.libelle, sum(debit-credit) FROM ecriture e JOIN compte c ON c.numero=e.compte
        WHERE date<=? GROUP BY 1 HAVING sum(debit-credit)<>0 ORDER BY 1""",
        fin,
    )
    copros = lignes(db, "SELECT * FROM coproprietaire ORDER BY numero")
    lots = lignes(db, "SELECT * FROM lot ORDER BY numero")
    cols = (
        "numero",
        "compte",
        "civilite",
        "nom",
        "civilite2",
        "nom2",
        "adresse1",
        "adresse2",
        "cp",
        "ville",
        "telephone",
        "entree",
        "sortie",
    )
    annee = lambda d: next((x["annee"] for x in exs if x["debut"] <= d <= x["fin"]), "")
    exs = lignes(db, "SELECT * FROM exercice ORDER BY annee")
    fichiers = {r["piece"]: r["fichier"] for r in lignes(db, "SELECT piece, fichier FROM facture")}
    return {
        "coproprietaires": (
            "Copropriétaires actuels et anciens, mails séparés par une virgule, solde à la fin du mandat (positif : doit ; négatif : a payé d'avance).",
            _csv(
                [*cols, "mails", "lots", "solde"],
                [
                    [
                        *(c[k] or "" for k in cols),
                        ", ".join((c["emails"] or c["email"] or "").split()),
                        ", ".join(str(l) for l, n in sorted(qui.items()) if n == c["numero"]),
                        _eur(m.solde(db, c["compte"], fin)),
                    ]
                    for c in copros
                ],
            ),
        ),
        "lots": (
            "Lots, propriétaire à la fin du mandat, avance et fonds de travaux de chaque lot, puis une colonne de tantièmes par clé.",
            _csv(
                [
                    "lot",
                    "coproprietaire",
                    "type",
                    "batiment",
                    "etage",
                    "surface",
                    *(f"{x['libelle']} ({x['compte']})" for x in parts),
                    *(f"tantiemes {c['libelle']}" for c in cles),
                ],
                [
                    [
                        l["numero"],
                        qui[l["numero"]],
                        l["type"],
                        l["batiment"],
                        l["etage"],
                        l["surface"],
                        *(_eur(x["lots"].get(l["numero"], 0)) for x in parts),
                        *(tant.get((l["numero"], c["id"]), "") for c in cles),
                    ]
                    for l in lots
                ],
            ),
        ),
        "cles": (
            "Clés de répartition et total de leurs tantièmes.",
            _csv(
                ["cle", "libelle", "total"],
                [[c["id"], c["libelle"], _numero(sum(v for (_, k), v in tant.items() if k == c["id"]))] for c in cles],
            ),
        ),
        "ventes": (
            "Ventes de lots enregistrées.",
            _csv(
                ["date", "lot", "vendeur", "acquereur"],
                simple("SELECT date, lot, vendeur, acquereur FROM mutation ORDER BY date, id"),
            ),
        ),
        "fournisseurs": (
            "Fournisseurs et leur compte.",
            _csv(
                ["numero", "compte", "nom", "adresse", "cp", "ville", "telephone", "mail"],
                simple(
                    "SELECT numero, compte, nom, adresse, cp, ville, telephone, email FROM fournisseur ORDER BY numero"
                ),
            ),
        ),
        "plan_comptable": (
            "Comptes, part récupérable sur le locataire et part déductible, en pourcentage.",
            _csv(
                ["compte", "libelle", "recuperable", "deductible"],
                [
                    [a, b, _numero(c), _numero(d)]
                    for a, b, c, d in simple(
                        "SELECT numero, libelle, recuperable, deductible FROM compte ORDER BY numero"
                    )
                ],
            ),
        ),
        "journaux": (
            "Journaux comptables.",
            _csv(
                ["journal", "libelle", "compte_banque"],
                simple("SELECT code, libelle, compte_banque FROM journal ORDER BY code"),
            ),
        ),
        "exercices": (
            "Exercices comptables. « cloture_le » est vide pour un exercice ouvert.",
            _csv(
                ["exercice", "debut", "fin", "cloture_le"],
                simple("SELECT annee, debut, fin, cloture_le FROM exercice ORDER BY annee"),
            ),
        ),
        "ecritures": (
            "Toutes les écritures. Les lignes d'une même opération ont le même numéro de pièce. « RP » : répartition des charges ; « AN » : soldes de départ.",
            _csv(
                [
                    "ligne",
                    "piece",
                    "date",
                    "exercice",
                    "journal",
                    "compte",
                    "libelle",
                    "contrepartie",
                    "cle",
                    "debit",
                    "credit",
                    "reference",
                    "dont_tva",
                    "facture",
                ],
                [
                    [
                        e["id"],
                        e["piece"],
                        e["date"],
                        annee(e["date"]),
                        e["journal"],
                        e["compte"],
                        e["libelle"],
                        e["contrepartie"],
                        e["cle"] or "",
                        _eur(e["debit"]),
                        _eur(e["credit"]),
                        e["reference"],
                        _eur(e["tva"]),
                        fichiers.get(e["piece"], ""),
                    ]
                    for e in lignes(db, "SELECT * FROM ecriture ORDER BY date, id")
                ],
            ),
        ),
        "soldes_ouverture": (
            f"Solde de chaque compte au {fr(fin)} : à reprendre comme soldes de départ chez le nouveau syndic.",
            _csv(
                ["compte", "libelle", "debit", "credit"],
                [[c, l, _eur(max(s, 0)), _eur(max(-s, 0))] for c, l, s in soldes],
            ),
        ),
        "budgets": (
            "Budgets par exercice, compte et clé. Les comptes 105 sont le fonds de travaux.",
            _csv(
                ["exercice", "compte", "cle", "montant"],
                [
                    [a, b, c, _eur(d)]
                    for a, b, c, d in simple("SELECT annee, compte, cle, montant FROM budget ORDER BY 1,3,2")
                ],
            ),
        ),
        "appels": (
            "Appels de fonds, lot par lot : montant = a_repartir x base / total.",
            _csv(
                [
                    "appel",
                    "date",
                    "fin_periode",
                    "libelle",
                    "compte",
                    "coproprietaire",
                    "lot",
                    "cle",
                    "a_repartir",
                    "total",
                    "base",
                    "montant",
                ],
                [
                    [
                        r[0],
                        r[1],
                        r[2],
                        r[3],
                        r[4],
                        r[5],
                        r[6],
                        r[7],
                        _eur(r[8]),
                        _numero(r[9]),
                        _numero(r[10]),
                        _eur(r[11]),
                    ]
                    for r in simple(
                        """SELECT a.id, a.date, a.fin, a.libelle, l.compte, l.coproprietaire, l.lot, l.cle, l.a_repartir, l.total, l.base, l.montant
                        FROM appel a JOIN appel_ligne l ON l.appel=a.id ORDER BY a.date, a.id, l.rowid"""
                    )
                ],
            ),
        ),
        "releves_eau": (
            "Index des compteurs d'eau par exercice et par lot.",
            _csv(
                ["exercice", "lot", "ancien", "nouveau"],
                [
                    [a, b, _numero(c), _numero(d)]
                    for a, b, c, d in simple("SELECT annee, lot, ancien, nouveau FROM releve_eau ORDER BY 1,2")
                ],
            ),
        ),
        "operations_bancaires": (
            "Opérations lues dans les relevés bancaires, et écritures rapprochées.",
            _csv(
                ["compte", "date", "libelle", "detail", "montant", "ecritures"],
                [
                    [a, b, c, d, _eur(e), f or ""]
                    for a, b, c, d, e, f in simple(
                        """SELECT r.compte, l.date, l.libelle, l.detail, l.montant, (SELECT group_concat(ecriture, ', ')
                        FROM releve_lien WHERE ligne=l.id) FROM releve_ligne l JOIN releve r ON r.id=l.releve
                        ORDER BY 1,2,l.id"""
                    )
                ],
            ),
        ),
    }


COLONNES_FEC = "JournalCode JournalLib EcritureNum EcritureDate CompteNum CompteLib CompAuxNum CompAuxLib PieceRef PieceDate EcritureLib Debit Credit EcritureLet DateLet ValidDate Montantdevise Idevise".split()


def fec(db, ex, fin):
    """Écritures d'un exercice dans les 18 colonnes du fichier des écritures comptables, précédées des soldes à
    l'ouverture.
    """
    jour, propre = lambda d: (d or "").replace("-", ""), lambda t: re.sub(r"[|\t\r\n]+", " ", str(t or "")).strip()
    montant = lambda c: f"{c // 100},{c % 100:02d}" if c >= 0 else f"-{-c // 100},{-c % 100:02d}"
    comptes, journaux = (
        {r[0]: r[1] for r in db.execute(f"SELECT {a}, libelle FROM {t}")}
        for a, t in (("numero", "compte"), ("code", "journal"))
    )
    groupes = {}
    for e in lignes(
        db, "SELECT * FROM ecriture WHERE date BETWEEN ? AND ? ORDER BY date, id", ex["debut"], min(ex["fin"], fin)
    ):
        # Sans numéro de pièce : une écriture par jour et par journal.
        groupes.setdefault(("p", e["piece"]) if e["piece"] is not None else (e["journal"], e["date"]), []).append(e)
    res, valide = ["|".join(COLONNES_FEC)], jour(ex["cloture_le"])
    ajouter = lambda code, nom, num, date, compte, ref, lib, d, c: res.append(
        "|".join(
            [
                propre(code),
                propre(nom),
                str(num),
                jour(date),
                compte,
                propre(comptes.get(compte)),
                "",
                "",
                propre(ref),
                jour(date),
                propre(lib),
                montant(d),
                montant(c),
                "",
                "",
                valide,
                "",
                "",
            ]
        )
    )
    ouverture = db.execute(
        "SELECT compte, sum(debit-credit) s FROM ecriture WHERE date<? GROUP BY 1 HAVING s<>0 ORDER BY 1",
        (ex["debut"],),
    ).fetchall()
    for compte, s in ouverture:
        ajouter("AN", "À nouveaux", 1, ex["debut"], compte, "AN", f"À nouveau {ex['annee']}", max(s, 0), max(-s, 0))
    for n, es in enumerate(groupes.values(), 2 if ouverture else 1):
        for e in es:
            ajouter(
                e["journal"],
                journaux.get(e["journal"]),
                n,
                e["date"],
                e["compte"],
                e["reference"] or e["piece"] or f"L{e['id']}",
                e["libelle"],
                e["debit"],
                e["credit"],
            )
    return ("\r\n".join(res) + "\r\n").encode("utf-8")


def _documentation(fichiers, annees):
    """Explique chaque fichier CSV et ses colonnes."""
    lignes_ = [
        "DONNÉES RÉUTILISABLES",
        "",
        "Ces fichiers servent à reprendre la comptabilité dans un autre logiciel ou un tableur.",
        "Rien ne garantit qu'un logiciel donné les importe tels quels : le nouveau syndic choisit ce qui lui convient.",
        "",
        "Format des tableurs (.csv) : séparateur point-virgule, texte en UTF-8, dates AAAA-MM-JJ, montants en euros avec une virgule.",
        "",
    ]
    for nom, (texte, contenu) in fichiers.items():
        lignes_ += [
            f"{nom}.csv",
            f"  {texte}",
            f"  Colonnes : {contenu.decode('utf-8-sig').splitlines()[0].replace(';', ', ')}",
            "",
        ]
    if annees:
        lignes_ += [
            f"FEC {', '.join(map(str, annees))}",
            "  Les mêmes écritures, un fichier par exercice, dans les 18 colonnes du fichier des écritures comptables (article A47 A-1 du livre des procédures fiscales).",
            "  Séparateur « | », dates AAAAMMJJ. Ce format est une facilité de reprise : BénéSyndic ne dit pas qu'il est obligatoire pour une copropriété.",
            "  La première écriture (journal AN, « À nouveau ») reprend les soldes au premier jour. Les écritures sans numéro de pièce sont regroupées par jour et par journal.",
            "  ValidDate est la date de clôture ; elle est vide tant que l'exercice est ouvert.",
            "",
        ]
    return "\r\n".join(lignes_).encode("utf-8-sig")


# --- Contenu du dossier ------------------------------------------------------------------------


def _factures(db, debut, fin):
    """Factures PDF jointes au dossier."""
    dossier = os.path.join(base.dossier(), "factures")
    return [
        f | dict(source=os.path.join(dossier, *f["fichier"].split("/")))
        for f in lignes(
            db,
            """SELECT f.fichier, min(e.date) date, x.annee FROM facture f JOIN ecriture e ON e.piece=f.piece
            JOIN exercice x ON e.date BETWEEN x.debut AND x.fin WHERE e.date BETWEEN ? AND ? GROUP BY f.id
            ORDER BY date, f.id""",
            debut,
            fin,
        )
    ]


def plan(db, fin, nombre, etapes, fichiers=()):
    """Pièces du dossier : chemin, et ce qui les produit (document à imprimer, fichier à copier ou contenu)."""
    pieces, exs = [], exercices(db, fin, nombre)
    debut, pris = exs[0]["debut"], set()

    def ajouter(etape, chemin, **x):
        chemin = f"{ETAPES[etape]['dossier'] if etape else DONNEES}/{chemin}"
        racine, ext = os.path.splitext(chemin)
        while chemin.lower() in pris:
            racine += " bis"
            chemin = racine + ext
        pris.add(chemin.lower())
        pieces.append(dict(chemin=chemin, **x))

    if 1 in etapes:
        ajouter(1, "Situation de trésorerie et RIB.pdf", doc="tresorerie", q=dict(date=fin))
    if 2 in etapes:
        ajouter(2, "Copropriétaires et lots.pdf", doc="coproprietaires", q=dict(date=fin))
        ajouter(2, "Tantièmes.pdf", doc="tantiemes", q={})
        ajouter(2, "Carnet d'entretien.pdf", doc="carnet", q={})
        budgets = {r[0] for r in db.execute("SELECT annee FROM budget")}
        for x in exs:
            a, au = str(x["annee"]), min(x["fin"], fin)
            periode, partiel = dict(debut=x["debut"], fin=au), "" if x["cloture_le"] else " (non clôturé)"
            ajouter(2, f"Comptes/{a}/Relevé des dépenses{partiel}.pdf", doc="depenses", q=dict(annee=a))
            for n in range(1, 6):
                ajouter(2, f"Comptes/{a}/Annexe {n}{partiel}.pdf", doc="annexe", q=dict(annee=a, numero=str(n)))
            ajouter(2, f"Comptes/{a}/Balance au {au}.pdf", doc="balance", q=dict(date=au))
            ajouter(2, f"Comptes/{a}/Grand livre.pdf", doc="grand-livre", q=periode)
            ajouter(2, f"Comptes/{a}/Journaux.pdf", doc="journal", q=periode)
            if x["cloture_le"]:
                ajouter(2, f"Comptes/{a}/Courriers de répartition.pdf", doc="repartition", q=dict(annee=a))
        for a in sorted(b for b in budgets if b >= exs[0]["annee"]):
            ajouter(
                2,
                f"Budgets/Budget {a}{'' if a <= exs[-1]['annee'] else ' (vote à vérifier)'}.pdf",
                doc="budget",
                q=dict(annee=str(a), seul="1"),
            )
        # Y compris ceux déjà émis pour après la fin du mandat.
        for l in lignes(db, "SELECT id, date, libelle FROM appel WHERE date>=? ORDER BY date, id", debut):
            ajouter(
                2,
                f"Appels de fonds/{nom_sur(l['date'] + ' ' + l['libelle'], 60)}.pdf",
                doc="appel",
                q=dict(id=str(l["id"])),
            )
        for l in lignes(db, "SELECT id, date, terminee_le FROM assemblee WHERE date>=? ORDER BY date, id", debut):
            for nom, doc in (
                (("Procès-verbal", "pv"), ("Feuille de présence", "presence"))
                if l["terminee_le"]
                else (("Convocation", "convocation"),)
            ):
                ajouter(2, f"Assemblées générales/{l['date']} {nom}.pdf", doc=doc, q=dict(id=str(l["id"])))
        for f in _factures(db, debut, fin):
            ajouter(
                2, f"Factures/{f['annee']}/{nom_sur(f['fichier'].rsplit('/', 1)[-1][:-4], 90)}.pdf", source=f["source"]
            )
        for f in fichiers:
            ajouter(2, f"Documents généraux/{f['chemin']}", copie=f)
    if 3 in etapes:
        ajouter(3, "État des comptes des copropriétaires.pdf", doc="comptes-coproprietaires", q=dict(date=fin))
        ajouter(3, f"Balance au {fin}.pdf", doc="balance", q=dict(date=fin))
        ajouter(
            3,
            "Grand livre du dernier exercice.pdf",
            doc="grand-livre",
            q=dict(debut=exs[-1]["debut"], fin=min(fin, exs[-1]["fin"])),
        )
    if {2, 3} & set(etapes):
        fichiers = fichiers_csv(db, fin)
        for nom, (_, contenu) in fichiers.items():
            ajouter(None, f"{nom}.csv", contenu=contenu)
        for x in exs:
            ajouter(None, f"FEC {x['annee']}.txt", contenu=fec(db, x, fin))
        ajouter(None, "Explication des fichiers.txt", contenu=_documentation(fichiers, [x["annee"] for x in exs]))
    return pieces


def _lisez_moi(db, fin, etapes):
    """Premier fichier à lire du dossier de passation."""
    dates = echeances(fin)
    return "\r\n".join(
        [
            "DOSSIER DE PASSATION À UN NOUVEAU SYNDIC",
            un(db, "SELECT valeur FROM parametre WHERE nom='immeuble'") or "",
            f"Fin du mandat : {fr(fin)}",
            "",
            "Commencez par le bordereau récapitulatif : il liste les pièces remises et celles à compléter.",
            "",
            *(
                f"{e['dossier']} : {e['contenu']} À remettre au plus tard le {fr(dates[n])} ({e['delai']})."
                for n, e in ETAPES.items()
                if n in etapes
            ),
            *(
                [f"{DONNEES} : tableurs et écritures pour reprendre la comptabilité dans un autre logiciel."]
                if {2, 3} & set(etapes)
                else []
            ),
            "",
            "Textes : loi du 10 juillet 1965, article 18-2 ; décret du 17 mars 1967, article 33-1.",
            "",
            "Ce dossier contient des données personnelles (noms, adresses, mails, comptes). Remettez-le seulement au nouveau syndic, par un moyen sûr,",
            "et le bordereau au conseil syndical. Il ne contient aucun mot de passe.",
            "",
        ]
    ).encode("utf-8-sig")


# --- Création, en plusieurs fois --------------------------------------------------------------------


def commencer(db, d, rendre):
    """Prépare la liste des pièces.

    Un document que l'application ne sait pas produire est noté dans le bordereau, sans bloquer le reste.
    """
    fin, nombre = _choix(d)
    etapes = sorted({int(x) for x in d.get("etapes") or ETAPES})
    if not etapes or not set(etapes) <= set(ETAPES):
        raise Erreur("Choisissez au moins une étape.")
    connus = dict(A_COMPLETER)
    complements = {
        k: dict(remis=str(v.get("remis") or "")[:20], precision=str(v.get("precision") or "").strip()[:300])
        for k, v in (d.get("complements") or {}).items()
        if k in connus
    }
    if any(MOTS_SECRETS.search(v["precision"]) for v in complements.values()):
        raise Erreur("N'écrivez aucun mot de passe ni code dans les précisions du bordereau : transmettez-les à part.")
    for ident in [
        i
        for i, t in TRAVAUX.items()
        if t["copropriete"] == base.copropriete() and t["genre"] == d.get("genre", "passation")
    ]:
        abandonner(ident)  # un essai interrompu
    ident, genre = f"{datetime.datetime.now():%Y%m%d%H%M%S%f}", d.get("genre", "passation")
    # Le dossier de secours est déjà à côté de ces fichiers, dans l'extranet : il ne les double pas.
    fichiers = generaux(db)["fichiers"] if genre == "passation" and 2 in etapes else []
    t = TRAVAUX[ident] = dict(
        id=ident,
        genre=genre,
        copropriete=base.copropriete(),
        fin=fin,
        etapes=etapes,
        complements=complements,
        manquants={},
        faits=0,
        tmp=tempfile.TemporaryDirectory(prefix="passation_", ignore_cleanup_errors=True),
        pieces=plan(db, fin, nombre, etapes, fichiers),
    )
    for i, p in enumerate(t["pieces"]):
        try:
            if "doc" in p:
                rendre(db, p["doc"], p["q"])
            elif "source" in p and not os.path.isfile(p["source"]):
                raise Erreur("Fichier introuvable.")
            elif "copie" in p:  # copié tout de suite : Google Drive peut se fermer pendant l'impression
                if p["copie"]["lien"]:
                    raise Erreur("Document Google : exportez-le en PDF dans le même dossier.")
                p["source"] = os.path.join(t["tmp"].name, f"general-{i}")
                try:
                    shutil.copyfile(p["copie"]["source"], p["source"])
                except OSError:
                    raise Erreur("Fichier illisible : Google Drive est peut-être fermé ou hors connexion.")
        except Erreur as e:
            t["manquants"][p["chemin"]] = str(e)
    t["pieces"] = [
        dict(chemin=BORDEREAU, doc="bordereau", q=dict(travail=ident)),
        dict(chemin=LISEZ_MOI, contenu=_lisez_moi(db, fin, etapes)),
        *t["pieces"],
    ]
    t["a_imprimer"] = [p for p in t["pieces"] if "doc" in p and p["chemin"] not in t["manquants"]]
    for i, p in enumerate(t["a_imprimer"]):
        p["source"] = os.path.join(t["tmp"].name, f"{i}.pdf")
    return t


def reprendre(ident):
    t = TRAVAUX.get(ident)
    if not t or t["copropriete"] != base.copropriete():
        raise Erreur("La création du dossier a été interrompue : recommencez.")
    return t


def abandonner(ident):
    t = TRAVAUX.pop(ident, None)
    if t:
        t["tmp"].cleanup()


def avancer(t, imprimer, maximum=6):
    """Imprime quelques PDF et renvoie combien il en reste."""
    lot = t["a_imprimer"][t["faits"] : t["faits"] + maximum]
    if lot:
        imprimer([(p["source"], p["doc"], p["q"]) for p in lot])
    t["faits"] += len(lot)
    return len(t["a_imprimer"]) - t["faits"]


def ecrire(t, cible):
    """Assemble le fichier compressé, le relit, puis seulement lui donne son nom."""
    provisoire = cible + ".en-cours"
    with zipfile.ZipFile(provisoire, "w", zipfile.ZIP_DEFLATED) as z:
        for p in t["pieces"]:
            if p["chemin"] in t["manquants"]:
                continue
            if "contenu" in p:
                z.writestr(p["chemin"], p["contenu"])
            else:
                z.write(p["source"], p["chemin"])
    with zipfile.ZipFile(provisoire) as z:
        if z.testzip():
            raise Erreur("Le fichier compressé est abîmé : recommencez.")
    os.replace(provisoire, cible)
    return cible


def creer(db, d, rendre, imprimer):
    """Une étape de la création. Renvoie ce qui reste à imprimer, ou le fichier terminé."""
    t = reprendre(d["travail"]) if d.get("travail") else commencer(db, d, rendre)
    try:
        reste = avancer(t, imprimer)
        if reste:
            return dict(travail=t["id"], reste=reste, total=len(t["a_imprimer"]))
        dossier = os.path.join(base.dossier(), "documents", "Passation")
        os.makedirs(dossier, exist_ok=True)
        suffixe = "" if len(t["etapes"]) == len(ETAPES) else " étape " + " et ".join(map(str, t["etapes"]))
        cible = ecrire(t, os.path.join(dossier, f"Dossier de passation {t['fin']}{suffixe}.zip"))
    except PermissionError as e:
        raise Erreur(f"Le fichier « {os.path.basename(e.filename or '')} » est ouvert : fermez-le, puis recommencez.")
    except OSError as e:
        raise Erreur(f"Le dossier n'a pas pu être écrit ({e.strerror or e}).")
    r = dict(
        reste=0,
        fichier=cible,
        dossier=dossier,
        taille=os.path.getsize(cible),
        pieces=len(t["pieces"]) - len(t["manquants"]),
        manquants=[dict(piece=c.split("/", 1)[-1], raison=x) for c, x in t["manquants"].items()],
    )
    abandonner(t["id"])
    return r


def etat(db, d):
    """Ce que montre la page de passation."""
    fin, nombre = _choix(d)
    dates, exs = echeances(fin), exercices(db, fin, nombre)
    g = generaux(db)
    par_piece = collections.defaultdict(list)
    for f in g["fichiers"]:
        par_piece[f["piece"]].append({k: f[k] for k in ("chemin", "taille", "lien")})
    pieces = plan(db, fin, nombre, list(ETAPES), g["fichiers"])
    compte = collections.Counter(p["chemin"].split("/")[0] for p in pieces)
    return dict(
        fin=fin,
        annees=nombre,
        exercices=[x["annee"] for x in exs],
        total=un(db, "SELECT count(*) FROM exercice WHERE debut<=?", fin),
        controles=controles(db, fin, nombre),
        etapes=[
            dict(
                numero=n,
                limite=dates[n],
                pieces=compte[e["dossier"]],
                **{k: e[k] for k in ("titre", "delai", "contenu")},
            )
            for n, e in ETAPES.items()
        ],
        donnees=compte[DONNEES],
        a_completer=[dict(cle=k, titre=v, fichiers=par_piece[k]) for k, v in A_COMPLETER],
        generaux=dict(dossier=g["dossier"], present=g["present"], taille=sum(f["taille"] or 0 for f in g["fichiers"])),
        dossier=os.path.join(base.dossier(), "documents", "Passation"),
    )


DOCUMENTS = {
    "tresorerie": lambda db, q: tresorerie(db, m.date_valide(q["date"])),
    "coproprietaires": lambda db, q: coproprietaires(db, m.date_valide(q["date"])),
    "comptes-coproprietaires": lambda db, q: comptes_coproprietaires(db, m.date_valide(q["date"])),
    "bordereau": bordereau,
}
