"""Factures PDF : lecture, reconnaissance du fournisseur et conservation du fichier avec l'écriture.

La lecture ne fait que préremplir le formulaire de saisie : rien n'est enregistré sans validation.
Le fournisseur est retenu par son numéro SIREN dès la première facture validée.
"""

import base64
import collections
import datetime
import hashlib
import os
import re

import base
from metier import CLES_EAU, Erreur, aujourdhui, lignes, semblables, suivi_tva, un
from releves import _date, _rangees, en_centimes, majuscules

NOMBRE = re.compile(r"(?<![\d,.])(-?\d{1,3}(?:[ .\u00a0\u202f]\d{3})+|-?\d+),(\d{2,3})(?!\d)(?!\s*%)")
MOIS = "JANVIER FEVRIER MARS AVRIL MAI JUIN JUILLET AOUT SEPTEMBRE OCTOBRE NOVEMBRE DECEMBRE".split()
JOUR = rf"(?:\d{{2}}[./-]\d{{2}}[./-](?:\d{{4}}|\d{{2}})(?!\d)|\b\d{{1,2}}(?:ER)? (?:{'|'.join(MOIS)}) \d{{4}})"
DATES = (
    r"FACTURE DU",
    r"DATE (?:DE |D')?(?:LA )?(?:FACTURE|FACTURATION|EMISSION)",
    r"EMISE? LE",
    r"FAITE? LE",
    r"\bDATE ?:",
    r"^DATE\b",
)
NUMEROS = (
    r"(?:N[°ºO]|NUMERO)\.? ?(?:DE )?(?:LA )?FACTURE",
    r"\bFACTURE ?(?:N[°ºO]|NUMERO)\.?",
    r"\bFACTURE DU \S+ N[°º]",
    r"REF(?:ERENCE|\.)? ?(?:DE )?(?:LA )?FACTURE",
    r"^N[°º](?= ?\S*\d)",
)
PRELEVEMENTS = (r"PRELEV\w* (?:LE|AU|A PARTIR DU)\b", r"^A PARTIR DU ?:", r"DATE (?:DE|DU) PRELEVEMENT")
NUMERO = r"(?!\d{2}[./-]\d{2}[./-](?:\d{4}|\d{2})(?![\w/-]))[A-Z0-9][A-Z0-9/_.-]*\d[A-Z0-9/_.-]*"


def _jour(t):
    """Date ISO écrite « 14/04/2030 » ou « 14 avril 2030 »."""
    r = re.match(r"(\d{1,2})(?:ER)? ([A-Z]+) (\d{4})", t)
    if not r:
        return _date(t)
    try:
        return datetime.date(int(r[3]), MOIS.index(r[2]) + 1, int(r[1])).isoformat()
    except ValueError:
        return None


def _apres(rangees, etiquettes, valeur):
    """Première valeur placée à droite d'une étiquette, ou en dessous dans la même colonne."""
    for etiquette in etiquettes:
        for k, (page, _, cs) in enumerate(rangees):
            for i, (x0, x1, t) in enumerate(cs):
                r = re.search(etiquette, t)
                if not r:
                    continue
                suite = re.match(rf"[\s:.]*({valeur})", t[r.end() :]) or (
                    i + 1 < len(cs) and re.match(rf"[\s:.]*({valeur})", cs[i + 1][2])
                )
                if suite:
                    return suite[1]
                for p, _, dessous in rangees[k + 1 : k + 3]:
                    for a, b, u in dessous:
                        v = re.search(rf"(?:^|(?<=\s))({valeur})", u)
                        if p == page and v and a < x1 + 5 and b > x0 - 5:
                            return v[1]
    return ""


def _montants(t):
    """Montants d'une rangée. Un troisième chiffre après la virgule, laissé par un calcul, est arrondi."""
    res = []
    for r in NOMBRE.finditer(t):
        v = en_centimes(f"{r[1]},{r[2][:2]}")
        res.append(v + (1 if v >= 0 else -1) * (len(r[2]) == 3 and r[2][2] >= "5"))
    return res


def _sommes(rangees):
    """Montant TTC, TVA, et si TTC = HT + TVA est vérifié sur la facture."""
    ttc, ht, tva, bases = collections.Counter(), set(), set(), set()
    taux = collections.defaultdict(list)
    for page, _, cs in rangees:
        t = " ".join(c[2] for c in cs)
        ms = [v for v in _montants(t) if v > 0]
        if not ms:
            continue
        if re.search(r"\bT\.?T\.?C\b|NET A PAYER|TOTAL A PAYER|MONTANT (?:DU|PRELEVE|A PAYER)\b|PRELEVE D", t):
            ttc[ms[-1]] += 3 if page == 0 else 1
        if re.search(r"\bH\.?T\b|HORS (?:TVA|TAXES?)", t):
            ht.update(ms)
        if "TVA" in t or "T.V.A" in t:
            tva.update(ms)
            if "%" in t:
                taux[page].append(ms)
                bases.update(
                    (b, float(x.replace(",", "."))) for b in ms for x in re.findall(r"(\d{1,2}(?:[.,]\d{1,2})?) ?%", t)
                )
    # La ligne d'un taux porte souvent la base et la TVA : la plus petite des deux est la TVA.
    tva.update(sum(min(ms) for ms in l) for l in taux.values())
    if not ttc:
        return None, None, False
    # Une remise ou une pénalité non soumise baisse le prix HT, pas la TVA : elle peut dépasser 20 % du HT si sa base et son taux sont écrits.
    prouvee = lambda v: any(b > v and abs(b * x / 100 - v) <= 1 for b, x in bases)
    for total, _ in ttc.most_common():
        justes = [v for v in tva if (v <= total / 6 + 2 or prouvee(v)) and any(abs(total - v - x) <= 1 for x in ht)]
        if justes:
            return total, max(justes), True
    return ttc.most_common(1)[0][0], None, False


def _sirens(t):
    """Numéros SIREN lus dans les numéros de TVA et près des mentions légales, clé de contrôle vérifiée."""
    res = set()
    for cle, n in re.findall(r"\bFR ?(\d{2}) ?((?:\d{3} ?){2}\d{3})(?!\d)", t):
        n = n.replace(" ", "")
        if (12 + 3 * (int(n) % 97)) % 97 == int(cle):
            res.add(n)
    for n in re.findall(r"(?:SIREN|SIRET|R\.?C\.?S\.?)[ A-Z:°.-]{0,25}((?:\d{3} ?){2}\d{3})(?!\d{3}[ .])", t):
        n = n.replace(" ", "")
        chiffres = [int(c) * (1 + k % 2) for k, c in enumerate(reversed(n))]
        if int(n) and sum(c - 9 * (c > 9) for c in chiffres) % 10 == 0:
            res.add(n)
    return sorted(res)


def lire(pages):
    """Lit une facture : fournisseur, numéro, dates et montants."""
    rangees = [
        (p, y, [(a, b, re.sub(r"[\ue000-\uf8ff]", "€", majuscules(t))) for a, b, t in cs])
        for p, y, cs in _rangees(pages)
    ]
    if not rangees:
        return dict(lisible=False)
    texte = "\n".join(" ".join(c[2] for c in cs) for _, _, cs in rangees)
    ttc, tva, controle = _sommes(rangees)
    date = _jour(_apres(rangees, DATES, JOUR)) or next(filter(None, map(_jour, re.findall(JOUR, texte))), None)
    if date and date > aujourdhui():
        date = None
    m3 = re.search(r"CONSOMMATION ?:? ?(\d+) ?M(?:3|³)", texte)
    return dict(
        lisible=True,
        date=date,
        numero=_apres(rangees, NUMEROS, NUMERO).strip(".-/"),
        montant=ttc,
        tva=tva,
        controle=controle,
        preleve=_jour(_apres(rangees, PRELEVEMENTS, JOUR)),
        m3=int(m3[1]) if m3 else None,
        sirens=_sirens(texte),
        texte=texte,
    )


def cles_du_fournisseur(db):
    """Clés actives déjà employées pour les dépenses de chaque fournisseur : {compte: [clé]}."""
    res = {}
    for r in lignes(
        db,
        """SELECT DISTINCT e.contrepartie, e.cle FROM ecriture e JOIN cle c ON c.id=e.cle WHERE e.compte LIKE '6%'
        AND e.contrepartie LIKE '40%' AND e.debit>0 AND c.active ORDER BY 1, 2""",
    ):
        if r["cle"] not in CLES_EAU:
            res.setdefault(r["contrepartie"], []).append(r["cle"])
    return res


def _fournisseur(db, lu):
    """(compte, reconnu de façon certaine).

    À défaut de SIREN connu, tous les mots du nom doivent figurer sur la facture.
    """
    connus = collections.Counter(
        r["compte"] for s in lu["sirens"] for r in lignes(db, "SELECT compte FROM facture_siren WHERE siren=?", s)
    )
    if len(connus) == 1:
        return next(iter(connus)), True
    mots, trouves = set(re.findall(r"[A-Z0-9]+", lu["texte"])), []
    for f in lignes(
        db,
        """SELECT f.nom, f.compte, max(e.date) vu FROM fournisseur f LEFT JOIN ecriture e ON e.compte=f.compte
        GROUP BY f.compte""",
    ):
        nom = [x for x in re.findall(r"[A-Z0-9]+", majuscules(f["nom"])) if len(x) > 2]
        if nom and set(nom) <= mots:
            trouves.append((f["vu"] or "", len("".join(nom)), f["compte"]))
    return (max(trouves)[2], False) if trouves else ("", False)


def _libelle(modele, lu):
    """Reprend le dernier libellé du fournisseur, avec le trimestre, l'année et le volume d'eau de la facture."""
    annee, trimestre = int(lu["date"][:4]), (int(lu["date"][5:7]) + 2) // 3
    t = re.sub(r"\bT[1-4]\b", f"T{trimestre}", modele)
    t = re.sub(r"\b20\d\d\b", str(annee), t)
    if lu["m3"] is not None:
        t = re.sub(r"\d+ ?(m3|m³)", rf"{lu['m3']} \1", t, flags=re.I)
        t = re.sub(r"(?<=[A-Za-z])(\d+ m[3³])", r" \1", t)
    return t


def preparer(db, pages, contenu):
    """Valeurs proposées pour le formulaire, et points à vérifier."""
    lu, notes = lire(pages), []
    deja = db.execute(
        "SELECT f.*, (SELECT min(date) FROM ecriture WHERE piece=f.piece) date FROM facture f WHERE empreinte=?",
        (_empreinte(contenu),),
    ).fetchone()
    if deja:
        notes.append(f"Ce fichier est déjà enregistré avec l'écriture du {_fr(deja['date'])}.")
    if not lu["lisible"]:
        return dict(
            valeurs={},
            semblables=[],
            sirens=[],
            notes=[
                *notes,
                "Ce PDF est une image : il faut remplir le formulaire vous-même. Le fichier sera gardé avec l'écriture.",
            ],
            sur=False,
        )
    compte, certain = _fournisseur(db, lu)
    v = dict(
        date=lu["date"],
        tiers=compte,
        montant=lu["montant"],
        reference=lu["numero"],
        tva=lu["tva"] if lu["date"] and suivi_tva(db, int(lu["date"][:4])) else None,
    )
    if not lu["date"]:
        notes.append("Date de la facture non trouvée.")
    if not lu["montant"]:
        notes.append("Montant TTC non trouvé.")
    elif not lu["controle"]:
        notes.append("Le total TTC n'a pas pu être recoupé avec le montant hors taxes et la TVA : vérifiez le montant.")
    if not compte:
        notes.append(
            "Fournisseur non reconnu : choisissez-le. Il sera reconnu la prochaine fois."
            if lu["sirens"]
            else "Fournisseur non reconnu : choisissez-le."
        )
    elif not certain:
        notes.append("Fournisseur trouvé d'après son nom : vérifiez-le.")
    if compte:
        d = db.execute(
            """SELECT compte, cle, libelle FROM ecriture WHERE contrepartie=? AND compte LIKE '6%' AND debit>0
            ORDER BY date DESC, id DESC LIMIT 1""",
            (compte,),
        ).fetchone()
        if d:
            actives = cles_du_fournisseur(db).get(compte, [])
            v |= dict(
                charge=d["compte"],
                cle=None if len(actives) > 1 else actives[0] if actives else d["cle"],
                libelle=_libelle(d["libelle"], lu) if lu["date"] else d["libelle"],
            )
            if (
                v["tva"] is None
                and un(db, "SELECT sans_tva FROM compte WHERE numero=?", d["compte"])
                and lu["date"]
                and suivi_tva(db, int(lu["date"][:4]))
            ):
                v["tva"] = 0
            if len(actives) > 1:
                notes.append(
                    "Clé de répartition à choisir : les factures de ce fournisseur sont réparties sur plusieurs clés."
                )
    if lu["tva"] and lu["tva"] * 6 > lu["montant"] + 12:
        notes.append(
            "La TVA dépasse 20 % du prix hors taxe : une remise ou une pénalité n'y est sans doute pas soumise. Le calcul écrit sur la facture est juste."
        )
    if compte and lu["date"]:
        for e in lignes(
            db,
            """SELECT date, libelle, credit, reference FROM ecriture WHERE compte=? AND credit>0
            AND (abs(julianday(date)-julianday(?))<=45 OR (reference<>'' AND reference=?)) ORDER BY date""",
            compte,
            lu["date"],
            lu["numero"],
        ):
            jours = abs((datetime.date.fromisoformat(e["date"]) - datetime.date.fromisoformat(lu["date"])).days)
            if e["credit"] == lu["montant"] or (e["reference"] and e["reference"] == lu["numero"]):
                notes.append(f"Déjà saisie ? Il existe « {e['libelle']} » du {_fr(e['date'])}, {_eur(e['credit'])} €.")
            elif jours <= 5:
                notes.append(
                    f"Montant différent d'une écriture proche : « {e['libelle']} » du {_fr(e['date'])}, {_eur(e['credit'])} €, contre {_eur(lu['montant'] or 0)} € sur cette facture."
                )
    proches = (
        semblables(db, "facture", compte, lu["montant"] or 0, lu["date"], lu["numero"] or "", jours=45)
        if compte and lu["date"]
        else []
    )
    if lu["montant"]:
        debut = lu["date"] or "0000"
        op = db.execute(
            """SELECT l.date, r.compte FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE l.montant=?
            AND l.date>=? AND julianday(l.date)-julianday(?)<=120
            AND l.id NOT IN (SELECT ligne FROM releve_lien) ORDER BY l.date LIMIT 1""",
            (-lu["montant"], debut, debut),
        ).fetchone()
        if op:
            v |= dict(banque=op["compte"], paye_le=op["date"])
            notes.append(f"Paiement du même montant trouvé sur votre relevé bancaire, le {_fr(op['date'])}.")
        elif lu["preleve"] and lu["preleve"] <= aujourdhui():
            banque = un(
                db,
                """SELECT contrepartie FROM ecriture WHERE compte=? AND debit>0 AND contrepartie LIKE '51%'
                ORDER BY date DESC LIMIT 1""",
                compte,
            )
            if banque:
                v |= dict(banque=banque, paye_le=lu["preleve"])
                notes.append(f"La facture annonce un prélèvement le {_fr(lu['preleve'])}.")
    return dict(
        valeurs={k: x for k, x in v.items() if x not in (None, "")},
        semblables=[] if deja else [x for x in proches if x["piece"] and not x["facture"]],
        sirens=lu["sirens"],
        notes=notes,
        sur=bool(certain and lu["controle"] and lu["date"]),
    )


def _fr(d):
    return f"{d[8:]}/{d[5:7]}/{d[:4]}" if d else "?"


def _eur(c):
    return f"{c / 100:.2f}".replace(".", ",")


# --- Conservation des fichiers -------------------------------------------------------


def _empreinte(contenu):
    return hashlib.sha256(contenu).hexdigest()


def decoder(contenu):
    """Octets d'un PDF reçu du navigateur."""
    octets = base64.b64decode(contenu)
    if b"%PDF-" not in octets[:1024]:
        raise Erreur("Ce fichier n'est pas un PDF.")
    return octets


def garder(db, piece, tiers, date, nom, octets, sirens):
    """Range le PDF dans factures/<année>, dans le dossier de la copropriété, et retient le fournisseur pour la
    prochaine fois.
    """
    if un(db, "SELECT 1 FROM facture WHERE empreinte=?", _empreinte(octets)):
        raise Erreur("Ce fichier de facture est déjà enregistré avec une autre écriture.")
    for s in sirens:
        if re.fullmatch(r"\d{9}", str(s)):
            db.execute("INSERT OR REPLACE INTO facture_siren VALUES(?,?)", (s, tiers))
    qui = re.sub(
        r"[^A-Za-z0-9]+", "-", majuscules(un(db, "SELECT libelle FROM compte WHERE numero=?", tiers) or tiers)
    ).strip("-")[:40]
    dossier, n, suffixe = os.path.join(base.dossier(), "factures", date[:4]), 1, ""
    os.makedirs(dossier, exist_ok=True)
    while True:
        court = f"{date} {qui}{suffixe}.pdf"
        try:
            with open(os.path.join(dossier, court), "xb") as f:
                f.write(octets)
            break
        except FileExistsError:
            n += 1
            suffixe = f" {n}"
    db.execute(
        "INSERT INTO facture(piece,nom,fichier,empreinte) VALUES(?,?,?,?)",
        (piece, str(nom)[:200], f"{date[:4]}/{court}", _empreinte(octets)),
    )


def joindre(db, piece, nom, octets, sirens=()):
    """Relie un PDF à une écriture déjà saisie. Les écritures ne changent pas."""
    es = lignes(db, "SELECT * FROM ecriture WHERE piece=? ORDER BY id", piece)
    if not es:
        raise Erreur("Pièce introuvable.")
    if un(db, "SELECT 1 FROM facture WHERE piece=?", piece):
        raise Erreur("Cette écriture a déjà un PDF : retirez-le d'abord.")
    tiers = next((e["compte"] for e in es if e["compte"].startswith("40")), None)
    garder(db, piece, tiers or es[0]["compte"], es[0]["date"], nom, octets, sirens if tiers else ())


def retirer(db, piece):
    if not db.execute("DELETE FROM facture WHERE piece=?", (piece,)).rowcount:
        raise Erreur("Cette écriture n'a pas de PDF.")


def emplacement(fichier):
    """Chemin complet d'un PDF, ou None s'il manque.

    Le nom vient de la base, qui peut être une sauvegarde reçue d'un tiers : hors du dossier « factures », rien
    n'est ouvert ni copié.
    """
    racine = os.path.abspath(os.path.join(base.dossier(), "factures"))
    chemin = os.path.abspath(os.path.join(racine, *fichier.split("/")))
    return chemin if chemin.startswith(racine + os.sep) and os.path.isfile(chemin) else None


def ouvrir(db, ident):
    """PDF d'une facture enregistrée."""
    f = un(db, "SELECT fichier FROM facture WHERE id=?", ident)
    chemin = f and emplacement(f)
    if not chemin:
        raise Erreur(f"Le fichier de cette facture est introuvable dans {os.path.join(base.dossier(), 'factures')}.")
    with open(chemin, "rb") as x:
        return x.read()


def par_piece(db):
    return {r["piece"]: r["id"] for r in lignes(db, "SELECT piece, id FROM facture")}
