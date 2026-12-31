"""Aide au pré-état daté et à l'état daté d'une vente : part de chaque lot dans l'avance et le fonds de travaux, charges et sommes dues.

Contenu suivi : article L. 721-2 du code de la construction et de l'habitation (avant la promesse de vente) et article 5 du décret
n° 67-223 du 17 mars 1967 (état daté, avant l'acte). Ce que la comptabilité ne sait pas est laissé à compléter.
"""

import collections
import re

import annexes
import avances
import metier as m
from documents import entete, euros, extrait_carnet, feuille, fr, h, page, params, table
from metier import Erreur, lignes, un

A_COMPLETER = (
    "À compléter : ............................................................................................"
)


def _reglage(db, nom):
    return un(db, "SELECT valeur FROM parametre WHERE nom=?", nom) or ""


def comptes_fonds(db):
    return [r[0] for r in db.execute("""SELECT numero FROM compte WHERE numero LIKE '105%'
            AND (numero IN (SELECT compte FROM ecriture) OR numero IN (SELECT compte FROM budget)) ORDER BY 1""")]


def enregistrer_reglages(db, d):
    """Clé de chaque compte de fonds de travaux."""

    def cle(v):
        if v in ("", None):
            return ""
        if int(v) in m.CLES_EAU or not un(db, "SELECT 1 FROM tantieme WHERE cle=?", int(v)):
            raise Erreur("Choisissez une clé qui a des tantièmes.")
        return str(int(v))

    v, connus = {}, comptes_fonds(db)
    for compte, c in (d.get("fonds") or {}).items():
        if compte not in connus:
            raise Erreur("Compte de fonds de travaux inconnu.")
        v[f"fonds_cle_{compte}"] = cle(c)
    db.executemany("INSERT OR REPLACE INTO parametre VALUES(?,?)", v.items())


def _parts(db, montant, cle):
    return m.repartir(montant, {k: x for k, x in m.poids_lots(db, cle).items() if x})


def parts_par_lot(db, date):
    """Avance de trésorerie enregistrée pour chaque lot, et part de chaque lot dans le solde de chaque fonds de
    travaux à cette date.
    """
    libelles, e = {r["numero"]: r["libelle"] for r in lignes(db, "SELECT numero, libelle FROM compte")}, avances.etat(
        db, date
    )
    res = [
        dict(
            genre="avance",
            compte=e["compte"],
            libelle=libelles.get(e["compte"], "Avances de trésorerie"),
            solde=e["solde"],
            lots=e["lots"],
            probleme="l'avance de chaque lot n'est pas encore enregistrée" if e["solde"] and not e["lots"] else "",
            note=(
                f"le total des lots et le solde du compte diffèrent de {euros(abs(e['ecart']))} €"
                if e["ecart"] and e["lots"]
                else ""
            ),
        )
    ]
    for compte in comptes_fonds(db):
        x, cle = dict(
            genre="fonds",
            compte=compte,
            libelle=libelles.get(compte, compte),
            solde=-m.solde(db, compte, date),
            lots={},
            probleme="",
            note="",
        ), _reglage(db, f"fonds_cle_{compte}")
        try:
            if x["solde"] < 0:
                raise Erreur("le solde du compte est débiteur")
            if x["solde"] and not cle:
                raise Erreur("la clé de répartition n'est pas choisie")
            x["lots"] = _parts(db, x["solde"], int(cle)) if x["solde"] else {}
        except Erreur as err:
            x["probleme"] = str(err)
        res.append(x)
    return res


def charges(db, annee, lots):
    """Quote-part des lots dans les charges d'un exercice : opérations courantes, travaux et opérations exceptionnelles.

    Renvoie aussi les notes à lire : la consommation d'eau par lot n'est connue que pour les années relevées ici ou la dernière année reprise.
    """
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        return None
    ici = un(db, "SELECT 1 FROM cloture_solde WHERE annee=?", annee) or un(
        db, "SELECT 1 FROM releve_eau WHERE annee=?", annee
    )
    derniere_reprise = annee == un(
        db,
        """SELECT max(annee) FROM exercice WHERE cloture_le IS NOT NULL
        AND annee NOT IN (SELECT annee FROM cloture_solde)""",
    )
    montants, res, notes = (
        collections.defaultdict(int),
        dict(courantes=0, travaux=0, cotisation=0, hors_budget=0, sans_eau=False),
        [],
    )
    for e in m.mouvements_exercice(db, ex, "6") + [
        p for p in m.mouvements_exercice(db, ex, "7") if p["compte"][:2] != "70"
    ]:
        travaux = annexes.est_travaux(e["compte"])
        montants["travaux" if travaux else "courantes", e["cle"]] += e["debit"] - e["credit"]
        if travaux and e["contrepartie"].startswith("105"):  # cotisation au fonds de travaux passée en charge
            montants["cotisation", e["cle"]] += e["debit"] - e["credit"]
    for (genre, cle), montant in montants.items():
        if not montant:
            continue
        if cle in m.CLES_EAU and not (ici or derniere_reprise):
            res["sans_eau"] = True
            notes.append(
                f"{annee} : la consommation d'eau de chaque lot n'est pas connue pour cette année reprise. Ajoutez-la d'après le courrier de répartition de l'époque."
            )
            continue
        try:
            poids = {k: v for k, v in m.poids_lots(db, cle, annee).items() if v}
            p = m.repartir(montant, poids)
        except Erreur as e:
            notes.append(f"{annee} : {euros(montant)} € de charges non réparties ({e}).")
            continue
        res[genre] += sum(p.get(l, 0) for l in lots)
    for r in lignes(
        db,
        """SELECT cle, sum(credit-debit) v FROM ecriture WHERE journal='AP' AND (compte LIKE '702%' OR compte LIKE '102%')
        AND date BETWEEN ? AND ? GROUP BY cle""",
        ex["debut"],
        ex["fin"],
    ):
        try:
            p = m.repartir(r["v"], {k: v for k, v in m.poids_lots(db, r["cle"], annee).items() if v}) if r["v"] else {}
            res["hors_budget"] += sum(p.get(l, 0) for l in lots)
        except Erreur as e:
            notes.append(f"{annee} : {euros(r['v'])} € d'appels hors budget non répartis ({e}).")
    if not ex["cloture_le"]:
        notes.append(f"{annee} : montants provisoires, l'exercice n'est pas clôturé.")
    budget = 0
    for r in lignes(
        db, "SELECT cle, sum(montant) v FROM budget WHERE annee=? AND compte NOT LIKE '105%' GROUP BY cle", annee
    ):
        try:
            p = _parts(db, r["v"], r["cle"])
            budget += sum(p.get(l, 0) for l in lots)
        except Erreur:
            notes.append(
                f"{annee} : une clé du budget n'a plus de tantièmes, sa part manque dans la colonne du budget."
            )
    return res | dict(annee=annee, budget=budget, notes=list(dict.fromkeys(notes)))


# Nature des sommes : code, puis libellé du pré-état daté.
GENRES = dict(
    budget="provisions exigibles du budget prévisionnel",
    hors_budget="provisions exigibles hors budget prévisionnel",
    reserve="avance de trésorerie exigible",
    avances="autres avances exigibles",
    fonds="cotisations au fonds de travaux exigibles",
    anterieurs="charges impayées des exercices antérieurs",
    autres="autres sommes",
)


def _nature_appel(db, compte):
    """Nature d'une somme appelée, d'après le compte crédité."""
    if compte.startswith("701"):
        return "budget"
    if compte.startswith("105"):
        return "fonds"
    if compte.startswith(("70", "102")):  # 102 : provisions pour travaux décidés
        return "hors_budget"
    return "reserve" if compte == m.reglage(db, "compte_avances") else "avances"


def _genre(db, dette, debut):
    e = db.execute("SELECT * FROM ecriture WHERE id=?", (dette["ecriture"],)).fetchone()
    if e["date"] < debut or e["journal"] in ("RP", "AN"):
        return "anterieurs"
    return _nature_appel(db, e["contrepartie"]) if e["journal"] == "AP" else "autres"


def provisions_a_venir(db, date, lots):
    """Ce qui reste à appeler dans l'exercice après cette date : appels déjà comptabilisés à une date ultérieure,
    puis calendrier.
    """
    ex, res, notes = m.exercice_de(db, date), [], []
    for a in lignes(
        db,
        f"""SELECT a.date, a.libelle, a.compte_credit principal, l.compte, sum(l.montant) m FROM appel a JOIN appel_ligne l ON l.appel=a.id
            WHERE a.date>? AND a.date<=? AND l.lot IN ({','.join('?' * len(lots))}) GROUP BY a.id, l.compte ORDER BY a.date, a.id""",
        date,
        ex["fin"],
        *lots,
    ):
        res.append(
            dict(
                date=a["date"],
                libelle=a["libelle"] if a["compte"] == a["principal"] else m.titre_fonds(a["libelle"]),
                montant=a["m"],
                genre=_nature_appel(db, a["compte"]),
            )
        )
    plan = m.plan_appels(db, ex["annee"])
    if not plan["calendrier"]:
        notes.append(
            f"Le calendrier des appels {ex['annee']} n'est pas défini : les provisions à venir ne sont pas calculées."
        )
    for e in plan["calendrier"]:
        jour = f"{int(ex['debut'][:4]) + (e['mois'] < int(ex['debut'][5:7]))}-{e['mois']:02d}-01"
        if e["fait"]:
            continue
        if jour <= date:
            notes.append(
                f"L'appel prévu le {fr(jour)} n'est pas comptabilisé : validez-le d'abord, il est déjà exigible."
            )
            continue
        for type_, nom in (("budget", "budget prévisionnel"), ("fonds", "fonds de travaux")):
            montant = sum(
                _parts(db, l["mois"][e["mois"]], l["cle"]).get(x, 0)
                for l in plan["lignes"]
                if l["type"] == type_ and l["mois"][e["mois"]]
                for x in lots
            )
            if montant:
                res.append(dict(date=jour, libelle=f"Appel prévu, {nom}", montant=montant, genre=type_))
    return sorted(res, key=lambda x: x["date"]), notes


def derniere_cotisation(db, date, lots):
    """Dernier appel de fonds de travaux : date et part des lots."""
    d = un(
        db, "SELECT max(date) FROM ecriture WHERE journal='AP' AND compte LIKE '105%' AND credit>0 AND date<=?", date
    )
    if not d:
        return None
    total = 0
    for e in lignes(
        db,
        """SELECT cle, sum(credit-debit) v FROM ecriture WHERE journal='AP' AND compte LIKE '105%' AND date=?
        GROUP BY cle""",
        d,
    ):
        if e["cle"] and e["v"] > 0:
            p = _parts(db, e["v"], e["cle"])
            total += sum(p.get(l, 0) for l in lots)
    return dict(date=d, montant=total)


def calculer(db, lots, date):
    """Sommes de l'état daté d'un vendeur, partie par partie."""
    m.date_valide(date)
    ex, proprio = m.exercice_de(db, date), m.proprietaires(db, date)
    if not lots or not set(lots) <= set(proprio):
        raise Erreur("Choisissez au moins un lot.")
    if len({proprio[l] for l in lots}) != 1:
        raise Erreur("Les lots choisis doivent appartenir au même copropriétaire à cette date.")
    vendeur = db.execute("SELECT * FROM coproprietaire WHERE numero=?", (proprio[lots[0]],)).fetchone()
    dettes, solde = m.impayes(db, vendeur["compte"], date), m.solde(db, vendeur["compte"], date)
    du = collections.OrderedDict((g, 0) for g in GENRES)
    for x in dettes:
        x["genre"] = _genre(db, x, ex["debut"])
        du[x["genre"]] += x["reste"]
    parts = [x | dict(part=sum(x["lots"].get(l, 0) for l in lots)) for x in parts_par_lot(db, date)]
    a_venir, notes = provisions_a_venir(db, date, lots)
    passes = [c for c in (charges(db, a, lots) for a in (ex["annee"] - 1, ex["annee"] - 2)) if c]
    autres = sorted(l for l, c in proprio.items() if c == vendeur["numero"] and l not in lots)
    if autres:
        notes.append(
            f"Le vendeur garde d'autres lots ({', '.join(map(str, autres))}) : son compte est commun à tous ses lots."
        )
    return dict(
        date=date,
        exercice=ex["annee"],
        vendeur=dict(vendeur),
        lots=lignes(db, f"SELECT * FROM lot WHERE numero IN ({','.join('?' * len(lots))}) ORDER BY numero", *lots),
        dettes=dettes,
        du=du,
        solde=solde,
        parts=parts,
        a_venir=a_venir,
        passes=passes,
        cotisation=derniere_cotisation(db, date, lots),
        autres=autres,
        impayes=sum(
            x["reste"]
            for c in lignes(db, "SELECT compte FROM coproprietaire")
            for x in m.impayes(db, c["compte"], date)
        ),
        fournisseurs=sum(
            max(-r["s"], 0)
            for r in lignes(
                db, "SELECT sum(debit-credit) s FROM ecriture WHERE compte LIKE '40%' AND date<=? GROUP BY compte", date
            )
        ),
        notes=notes
        + [n for c in passes for n in c["notes"]]
        + [
            f"{x['libelle']} ({x['compte']}) : {x['probleme']}. À régler dans « États datés »."
            for x in parts
            if x["probleme"]
        ]
        + [f"{x['libelle']} ({x['compte']}) : {x['note']}. À régler dans « États datés »." for x in parts if x["note"]],
    )


def _montant(x):
    return A_COMPLETER[:14] + "......" if x["probleme"] else euros(x["part"])


def _texte(v):
    return f"<p>{h(v)}</p>".replace("\n", "<br>") if v else f"<p>{A_COMPLETER}</p>"


def lire_lots(q):
    try:
        return sorted({int(x) for x in q.get("lots", "").split(",") if x})
    except ValueError:
        raise Erreur("Lot inconnu.")


def pre_etat(db, q):
    """Pré-état daté : informations avant la promesse de vente, à relire et à compléter par le syndic."""
    r, p = calculer(db, lire_lots(q), q["date"]), params(db)
    avance, fonds = [x for x in r["parts"] if x["genre"] == "avance"], [
        x for x in r["parts"] if x["genre"] == "fonds" and (x["solde"] or x["part"])
    ]
    titre = "Pré-état daté : informations financières"
    corps = entete(p, titre, f"Situation au {fr(r['date'])}")
    corps += table(
        ["Vendeur", r["vendeur"]["nom_complet"]],
        [
            [
                "Lots vendus",
                ", ".join(
                    f"{l['numero']} ({' '.join(x for x in (l['type'], l['batiment'], l['etage']) if x)})"
                    for l in r["lots"]
                ),
            ]
        ],
        2,
    )
    if r["notes"]:  # pour le syndic, à l'écran seulement
        corps += (
            "<div class=\"ecran\"><b>À vérifier avant d'imprimer (ce cadre n'est pas imprimé)</b><ul>"
            + "".join(f"<li>{h(n)}</li>" for n in r["notes"])
            + "</ul></div>"
        )
    lignes_du = [[GENRES[g].capitalize(), euros(v)] for g, v in r["du"].items() if v]
    total_du = sum(r["du"].values())
    charges_ = lambda: (
        table(
            ["Exercice", "Budget prévisionnel", "Charges courantes réelles", "Travaux et hors budget, réels"],
            [
                [
                    c["annee"],
                    euros(c["budget"]),
                    euros(c["courantes"]) + (" + eau" if c["sans_eau"] else ""),
                    euros(c["travaux"]),
                ]
                for c in r["passes"]
            ],
        )
        + (
            "<p>« + eau » : la consommation d'eau du lot est à ajouter, d'après le courrier de répartition de cette année.</p>"
            if any(c["sans_eau"] for c in r["passes"])
            else ""
        )
        if r["passes"]
        else _texte("")
    )
    ligne_fonds = [[f"{x['libelle']} (solde total : {euros(x['solde'])} €)", _montant(x)] for x in fonds]
    corps += (
        "<h2>1. Charges du lot pour les deux exercices précédant la vente</h2><p>Quote-part des lots vendus.</p>"
        + charges_()
    )
    corps += "<h2>2. Sommes que l'acquéreur pourrait devoir au syndicat</h2>" + table(
        ["Nature", "Montant"],
        [
            [
                (
                    "Avance de trésorerie à reconstituer"
                    if q.get("avance") == "syndicat"
                    else "Avance de trésorerie, à rembourser directement au vendeur"
                ),
                _montant(x),
            ]
            for x in avance
        ]
        + [[f"{fr(x['date'])}, {x['libelle']}", euros(x["montant"])] for x in r["a_venir"]],
    )
    corps += "<p>Travaux votés et non encore appelés :</p>" + _texte(
        q.get("travaux") or ("Aucuns." if q.get("sans_travaux") else "")
    )
    corps += "<h2>3. Impayés et dettes de la copropriété</h2>" + table(
        ["Nature", "Montant"],
        [
            ["Total des impayés de charges au sein du syndicat", euros(r["impayes"])],
            ["Dette envers les fournisseurs", euros(r["fournisseurs"])],
        ],
    )
    c = r["cotisation"]
    corps += "<h2>4. Fonds de travaux</h2>" + table(
        ["Nature", "Montant"],
        [["Part rattachée aux lots, " + l[0], l[1]] for l in ligne_fonds]
        + ([[f"Dernière cotisation des lots, appelée le {fr(c['date'])}", euros(c["montant"])]] if c else []),
    )
    corps += "<h2>5. Sommes dues par le vendeur à ce jour</h2>" + table(
        ["Nature", "Montant"], [*lignes_du, ("total", ["Total", euros(total_du)])]
    )
    corps += f'<p class="signature">Fait à {h(p.get("ville", ""))}, le {fr(m.aujourdhui())}<br>Le syndic</p>'
    return page(
        titre,
        feuille(corps) + (extrait_carnet(db) if q.get("carnet") else ""),
        style="td{padding-top:.8mm;padding-bottom:.8mm}h2{break-after:avoid;margin:4.5mm 0 1.5mm}p{margin:1.8mm 0}.signature{margin:5mm 0 0 104mm;min-height:0;padding:0;break-before:avoid}.ecran{border:1px solid #b98a00;padding:3mm;margin:4mm 0}@media print{.ecran{display:none}}",
    )


def depuis_carnet(db):
    """Réponses que le carnet d'entretien donne déjà : assurances, travaux votés et fibre optique. Elles restent à relire."""
    fiches, jour = lignes(db, "SELECT * FROM carnet ORDER BY id"), m.aujourdhui()
    plat = lambda t: ", ".join(x.strip() for x in (t or "").splitlines() if x.strip())
    joindre = lambda *l: ", ".join(x for x in l if x)
    assurances, travaux, fibre, depassees = [], [], "", []
    for f in fiches:
        objet, notes = plat(f["objet"]), plat(f["notes"])
        if f["rubrique"] == "Contrat" and f["fin"] and f["fin"] < jour:
            depassees.append(f"{objet} ({fr(f['fin'])})")
        if f["rubrique"] == "Contrat" and re.search(r"assur|multirisque|dommages?.ouvrage|juridique", objet, re.I):
            numero = f"n° {notes}" if re.fullmatch(r"[\w./-]*\d[\w./-]*", notes) else notes
            fin = f"échéance {fr(f['fin'])}" if f["fin"] >= jour else ""
            assurances.append(joindre(f"{objet} : {plat(f['prestataire'])}".rstrip(" :"), numero, fin))
        elif f["rubrique"] == "Travaux prévus" and f["decision"]:  # sans date de décision, ils ne sont pas votés
            travaux.append(
                joindre(
                    objet,
                    f"vote du {fr(f['decision'])}",
                    f["debut"] and f"année prévue : {f['debut']}",
                    plat(f["prestataire"]),
                    f["montant"] and f"coût estimé {euros(f['montant'])} €",
                    notes,
                )
            )
        elif f["rubrique"] == "Équipement" and re.search(r"\bfibre", objet, re.I):
            fibre = "non" if re.match(r"non\b", notes, re.I) else "oui" if re.match(r"oui\b", notes, re.I) else ""
    return dict(
        assurance="\n".join(assurances),
        travaux="\n".join(travaux),
        fibre=fibre,
        depassees=depassees,
        lignes=len(fiches),
    )


def etat(db, date):
    """Ce que montre la page de l'état daté."""
    return dict(
        date=date,
        parts=parts_par_lot(db, date),
        avance=avances.etat(db, date),
        proprietaires=m.proprietaires(db, date),
        fonds=comptes_fonds(db),
        carnet=depuis_carnet(db),
        suggestions={
            r["compte"]: r["cle"]
            for r in lignes(db, "SELECT compte, cle, max(annee) FROM budget WHERE compte LIKE '105%' GROUP BY compte")
        },
    )
