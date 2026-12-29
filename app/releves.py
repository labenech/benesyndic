"""Relevés bancaires : lecture (PDF, CSV, OFX) et rapprochement avec les écritures.

Le navigateur extrait le texte des PDF avec ses positions ; tout le reste se passe ici, sur l'ordinateur de l'utilisateur.
Un relevé dont les opérations n'expliquent pas exactement le passage de l'ancien au nouveau solde est refusé.
Rien n'est pointé sans validation : les rapprochements trouvés sont seulement proposés.
"""

import base64
import bisect
import collections
import csv
import datetime
import functools
import html
import io
import re
import unicodedata

import metier as m
from metier import Erreur, aujourdhui, euros, lignes, un

MONTANT = r"[-+]?\s?\d{1,3}(?:[ .\u00a0\u202f]\d{3})+,\d{2}\s?-?|[-+]?\s?\d+,\d{2}\s?-?"
FIN_MONTANT = re.compile(rf"(?:^|(?<=\s))({MONTANT})\s*(?:€|EUR|EUROS)?$")
DATE = re.compile(r"(\d{2})[./-](\d{2})(?:[./-](\d{4}|\d{2}))?(?!\d)")
IBAN_FR = re.compile(r"FR\d{2}(?: ?[0-9A-Z]{4}){5} ?[0-9A-Z]{3}(?![0-9A-Z])")
ACCENTS = re.compile("[\u0300-\u036f]+")
ECART_SUR = 31  # jours entre la banque et l'écriture pour une proposition sans réserve
ECART_MAX = 190  # un chèque peut être encaissé longtemps après


def majuscules(t):
    """Texte sans accents, en majuscules : les banques n'écrivent pas les accents."""
    return t.upper() if t.isascii() else ACCENTS.sub("", unicodedata.normalize("NFD", t)).upper()


def en_centimes(t):
    """« 1 234,56 » devient 123456."""
    t = re.sub(r"[\s\u00a0\u202f€]", "", t)
    negatif = t.startswith("-") or t.endswith("-")
    t = t.strip("+-")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d{1,2})?", t):
        raise ValueError(t)
    entiers, _, dec = t.partition(".")
    v = int(entiers) * 100 + int(dec.ljust(2, "0") or 0)
    return -v if negatif else v


def _jour(a, m, j):
    """Date, ou rien si elle n'existe pas."""
    try:
        return datetime.date(a, m, j)
    except ValueError:
        return None


def _date(texte, periode=None):
    """Date ISO. Sans année, elle est choisie pour tomber dans la période du relevé."""
    r = DATE.match(texte.strip())
    if not r:
        return None
    j, m, a = int(r[1]), int(r[2]), r[3]
    if a:
        d = _jour(int(a) + (2000 if len(a) == 2 else 0), m, j)
        return d.isoformat() if d else None
    if not periode:
        return None
    debut, fin = map(datetime.date.fromisoformat, periode)
    essais = [d for d in (_jour(x, m, j) for x in range(debut.year - 1, fin.year + 2)) if d]
    proche = min(essais, key=lambda d: max((debut - d).days, (d - fin).days, 0), default=None)
    return (
        proche.isoformat()
        if proche and debut - datetime.timedelta(45) <= proche <= fin + datetime.timedelta(45)
        else None
    )


# --- PDF ------------------------------------------------------------------------


def _rangees(pages):
    """Regroupe les morceaux de texte [x, y, largeur, texte] en rangées de cellules (x0, x1, texte)."""
    res = []
    for num, morceaux in enumerate(pages):
        rangs = []
        for x, y, l, t in sorted(
            ((float(x), float(y), float(l), str(t)) for x, y, l, t in morceaux if str(t).strip()), key=lambda m: -m[1]
        ):
            if rangs and abs(rangs[-1][0] - y) <= 2.5:
                rangs[-1][1].append((x, x + l, t))
            else:
                rangs.append((y, [(x, x + l, t)]))
        for y, cs in rangs:
            cellules = []
            for x0, x1, t in sorted(cs):
                if cellules and x0 - cellules[-1][1] < 7:
                    a = cellules[-1]
                    cellules[-1] = (a[0], max(a[1], x1), a[2] + (" " if x0 - a[1] > 1 else "") + t)
                else:
                    cellules.append((x0, x1, t))
            res.append((num, y, [(a, b, re.sub(r"\s+", " ", t).strip()) for a, b, t in cellules]))
    return res


def _colonnes(cellules):
    """Milieu des colonnes débit et crédit, ou de la colonne montant, si la rangée est un en-tête de tableau."""
    res = {}
    for x0, x1, t in cellules:
        m = majuscules(t)
        for nom in ("DEBIT", "CREDIT", "MONTANT"):
            r = re.search(rf"\b{nom}S?\b", m)
            if r and nom not in res:
                res[nom] = x0 + (x1 - x0) * (r.start() + r.end()) / 2 / len(m)
    if not any("DATE" in majuscules(t) for _, _, t in cellules):
        return None
    if "DEBIT" in res and "CREDIT" in res:
        return dict(DEBIT=res["DEBIT"], CREDIT=res["CREDIT"])
    return dict(MONTANT=res["MONTANT"]) if "MONTANT" in res else None


def _montant(cellules, cols):
    """Montant signé de la rangée et numéro de sa cellule : crédit positif, débit négatif."""
    for i in range(len(cellules) - 1, -1, -1):
        x0, x1, t = cellules[i]
        r = FIN_MONTANT.search(t)
        if not r:
            continue
        v = en_centimes(r[1])
        if cols and "DEBIT" in cols:
            largeur = (x1 - x0) * len(r[1]) / len(t)
            milieu = x1 - largeur / 2
            if milieu < min(cols.values()) - 60:  # montant cité dans un libellé
                continue
            v = -abs(v) if abs(milieu - cols["DEBIT"]) < abs(milieu - cols["CREDIT"]) else abs(v)
        return v, i
    return None, None


def lire_pdf(pages):
    """Lit le texte extrait d'un relevé PDF : compte, période, soldes et opérations."""
    rangees = _rangees(pages)
    if not rangees:
        raise Erreur(
            "ce PDF ne contient pas de texte, c'est sans doute une image. Téléchargez le relevé depuis le site de votre banque"
        )
    texte = "\n".join(" ".join(c[2] for c in cs) for _, _, cs in rangees)
    maj = majuscules(texte)
    date = r"(\d{2}[./-]\d{2}[./-](?:\d{4}|\d{2}))"
    r = re.search(rf"\bDU {date} AU {date}", maj)
    toutes = [d for d in (_date(m[0]) for m in re.finditer(r"\d{2}[./-]\d{2}[./-]\d{4}", texte)) if d]
    if r:
        periode = (_date(r[1]), _date(r[2]))
    elif toutes:
        repere = max(d for d in toutes if d <= aujourdhui()) if any(d <= aujourdhui() for d in toutes) else max(toutes)
        periode = ((datetime.date.fromisoformat(repere) - datetime.timedelta(120)).isoformat(), repere)
    else:
        raise Erreur("la période du relevé est introuvable")
    if None in periode:
        raise Erreur("la période du relevé est introuvable")
    cols, ops, soldes, ibans = None, [], [], []
    courante = None  # opération dont on lit la suite du libellé : (page, y)
    for page, y, cs in rangees:
        ligne = " ".join(c[2] for c in cs)
        m = majuscules(ligne)
        entete = _colonnes(cs)
        if entete:
            cols, courante = entete, None
            continue
        if not cols:
            ibans += [re.sub(" ", "", x) for x in IBAN_FR.findall(m)]
        v, i = _montant(cs, cols)
        if re.match(r"(?:[\d./-]+ )?(?:(?:VOTRE|LE|ANCIEN|NOUVEAU|DERNIER) )*SOLDE\b", m):
            if v is not None:
                soldes.append(-abs(v) if re.search(r"SOLDE (DEBITEUR|.*\bDEBITEUR\b)", m) else v)
            courante = None
            continue
        if not cols:
            continue
        if re.search(r"\bTOTA(L|UX)\b", m) and not DATE.match(ligne):
            courante = None
            continue
        d = _date(ligne, periode)
        if d and v is not None and DATE.match(cs[0][2]):
            reste = [
                (a, b, DATE.sub("", t, count=1).strip() if k == 0 else t) for k, (a, b, t) in enumerate(cs) if k != i
            ]
            montant_seul = FIN_MONTANT.sub("", cs[i][2]).strip()
            if i:
                reste.append((cs[i][0], cs[i][1], montant_seul))
            libelle = " ".join(t for _, _, t in reste if t and not re.fullmatch(DATE.pattern, t))
            ops.append(dict(date=d, libelle=libelle or "(sans libellé)", detail="", montant=v))
            courante = (page, y)
        elif (
            courante
            and v is None
            and page == courante[0]
            and courante[1] - y < 25
            and cs[0][0] < min(cols.values()) - 60
        ):
            ops[-1]["detail"] = f"{ops[-1]['detail']} {ligne}".strip()
            courante = (page, y)
    if not cols:
        raise Erreur("le tableau des opérations n'est pas reconnu. Essayez l'export CSV ou OFX de votre banque")
    total = sum(o["montant"] for o in ops)
    paires = [(a, b) for k, a in enumerate(soldes) for b in soldes[k + 1 :] if a + total == b]
    if not paires:
        raise Erreur(
            f"les {len(ops)} opérations lues n'expliquent pas le passage de l'ancien au nouveau solde. Rien n'est enregistré. Essayez l'export CSV ou OFX de votre banque"
        )
    ibans = {i for i in ibans if int("".join(str(int(c, 36)) for c in i[4:] + i[:4])) % 97 == 1}
    dates = [o["date"] for o in ops]
    debut, fin = periode if r else (min(dates, default=periode[1]), max([*dates, periode[1]]))
    return dict(
        debut=min([debut, *dates]),
        fin=max([fin, *dates]),
        solde_avant=paires[0][0],
        solde_apres=paires[0][1],
        iban=ibans.pop() if len(ibans) == 1 else "",
        lignes=ops,
    )


# --- CSV et OFX -------------------------------------------------------------------


def _texte(octets):
    """Texte d'un fichier, quel que soit son encodage."""
    for code in ("utf-8-sig", "cp1252"):
        try:
            return octets.decode(code)
        except UnicodeDecodeError:
            pass
    return octets.decode("latin-1")


def _date_csv(t):
    t = t.strip()
    r = re.match(r"(\d{4})-(\d{2})-(\d{2})", t)
    if r:
        d = _jour(*map(int, r.groups()))
        return d.isoformat() if d else None
    r = DATE.match(t)
    return _date(t) if r and r[3] else None


def lire_csv(texte):
    """Lit un export CSV de la banque, dont les colonnes sont reconnues à leur titre."""
    for sep in (";", "\t", ","):
        rangs = list(csv.reader(io.StringIO(texte), delimiter=sep))
        for n, tetes in enumerate(rangs[:30]):
            noms = [majuscules(c) for c in tetes]
            trouver = lambda *mots: next((i for mot in mots for i, c in enumerate(noms) if mot in c), None)
            d, deb, cre, mt = (
                trouver("DATE OP", "DATE DE COMPTA", "DATE"),
                trouver("DEBIT"),
                trouver("CREDIT"),
                trouver("MONTANT"),
            )
            if d is None or (mt is None and (deb is None or cre is None)) or len({d, deb, cre, mt} - {None}) < 2:
                continue
            lib = [
                i
                for i, c in enumerate(noms)
                if re.search("LIBELLE|NATURE|DESCRIPTION|DETAIL|INFORMATION|COMMUNICATION|REFERENCE", c)
                and i not in (d, deb, cre, mt)
            ]
            ops = []
            for rang in rangs[n + 1 :]:
                date = _date_csv(rang[d]) if len(rang) > d else None
                if not date:
                    continue
                lu = lambda i: en_centimes(rang[i]) if i is not None and i < len(rang) and rang[i].strip() else 0
                try:
                    v = lu(mt) if deb is None or cre is None else abs(lu(cre)) - abs(lu(deb))
                except ValueError:
                    raise Erreur(f"montant illisible à la date du {date}")
                textes = [re.sub(r"\s+", " ", rang[i]).strip() for i in lib if i < len(rang) and rang[i].strip()]
                if v:
                    ops.append(
                        dict(
                            date=date,
                            libelle=textes[0] if textes else "(sans libellé)",
                            detail=" ".join(textes[1:]),
                            montant=v,
                        )
                    )
            if ops:
                return dict(
                    debut=min(o["date"] for o in ops),
                    fin=max(o["date"] for o in ops),
                    solde_avant=None,
                    solde_apres=None,
                    iban="",
                    lignes=sorted(ops, key=lambda o: o["date"]),
                )
    raise Erreur(
        "colonnes non reconnues. Il faut une ligne de titres avec une date, un libellé, et soit un montant, soit un débit et un crédit"
    )


def lire_ofx(texte):
    """Lit un export OFX de la banque."""
    if len(re.findall(r"<STMTRS>", texte, re.I)) > 1:
        raise Erreur("ce fichier contient plusieurs comptes. Exportez un seul compte à la fois")
    balise = lambda bloc, nom: html.unescape((re.search(rf"<{nom}>([^<\r\n]*)", bloc, re.I) or ["", ""])[1]).strip()
    iso = lambda t: f"{t[:4]}-{t[4:6]}-{t[6:8]}" if re.match(r"\d{8}", t) else ""
    ops = []
    for bloc in re.findall(r"<STMTTRN>(.*?)(?=<STMTTRN>|</STMTTRN>|</BANKTRANLIST>|$)", texte, re.I | re.S):
        try:
            v = en_centimes(balise(bloc, "TRNAMT").replace(".", ","))
        except ValueError:
            raise Erreur("montant illisible")
        date = iso(balise(bloc, "DTPOSTED"))
        if not date:
            raise Erreur("date illisible")
        if v:
            ops.append(
                dict(
                    date=date,
                    libelle=balise(bloc, "NAME") or balise(bloc, "MEMO") or "(sans libellé)",
                    detail=" ".join(
                        filter(None, (balise(bloc, "MEMO") if balise(bloc, "NAME") else "", balise(bloc, "CHECKNUM")))
                    ),
                    montant=v,
                )
            )
    if not ops:
        raise Erreur("aucune opération trouvée")
    dates = [o["date"] for o in ops]
    fin = max([iso(balise(texte, "DTEND")), *dates])
    solde = re.search(r"<LEDGERBAL>(.*?)(?:</LEDGERBAL>|<AVAILBAL>|$)", texte, re.I | re.S)
    apres = None
    if solde and max(dates) <= iso(balise(solde[1], "DTASOF")) <= fin:
        apres = en_centimes(balise(solde[1], "BALAMT").replace(".", ","))
    return dict(
        debut=min([iso(balise(texte, "DTSTART")) or min(dates), *dates]),
        fin=fin,
        solde_avant=None if apres is None else apres - sum(o["montant"] for o in ops),
        solde_apres=apres,
        iban="",
        lignes=sorted(ops, key=lambda o: o["date"]),
    )


# --- Enregistrement ---------------------------------------------------------------


def importer(db, compte, fichier, pages=None, contenu=None):
    """Enregistre un relevé après contrôle, et refuse celui qui est déjà chargé."""
    if not un(db, "SELECT 1 FROM compte WHERE numero=? AND numero LIKE '51%'", compte):
        raise Erreur("Ce compte n'est pas un compte bancaire.")
    try:
        if pages is not None:
            lu = lire_pdf(pages)
        else:
            texte = _texte(base64.b64decode(contenu))
            lu = lire_ofx(texte) if re.search(r"<OFX>|OFXHEADER", texte, re.I) else lire_csv(texte)
    except Erreur as e:
        raise Erreur(f"{fichier} : {e}.")
    if lu["fin"] > aujourdhui():
        lu["fin"] = max([aujourdhui(), *(o["date"] for o in lu["lignes"])])
    if lu["iban"] or pages is not None:
        connus = {r["compte"]: r["iban"] for r in lignes(db, "SELECT DISTINCT compte, iban FROM releve WHERE iban<>''")}
        if pages is not None and connus.get(compte) and not lu["iban"]:  # un relevé de livret, par exemple
            raise Erreur(
                f"{fichier} : ce relevé n'indique pas l'IBAN, alors que ceux de ce compte l'indiquent. Vérifiez le compte choisi."
            )
        autre = next((c for c, i in connus.items() if i == lu["iban"] != "" and c != compte), None)
        if autre:
            raise Erreur(f"{fichier} : ce relevé est celui du compte {autre}.")
        if connus.get(compte, lu["iban"]) != lu["iban"]:
            raise Erreur(f"{fichier} : l'IBAN n'est pas celui des relevés déjà lus pour ce compte.")
    deja = db.execute(
        "SELECT * FROM releve WHERE compte=? AND debut<=? AND fin>=?", (compte, lu["fin"], lu["debut"])
    ).fetchone()
    if deja:
        jour = lambda d: f"{d[8:]}/{d[5:7]}/{d[:4]}"
        raise Erreur(
            f"{fichier} : la période est déjà couverte par le relevé du {jour(deja['debut'])} au {jour(deja['fin'])}."
        )
    ident = db.execute(
        "INSERT INTO releve(compte,fichier,debut,fin,solde_avant,solde_apres,iban,lu_le) VALUES(?,?,?,?,?,?,?,?)",
        (compte, fichier, lu["debut"], lu["fin"], lu["solde_avant"], lu["solde_apres"], lu["iban"], aujourdhui()),
    ).lastrowid
    db.executemany(
        "INSERT INTO releve_ligne(releve,date,libelle,detail,montant) VALUES(?,?,?,?,?)",
        [(ident, o["date"], o["libelle"], o["detail"], o["montant"]) for o in lu["lignes"]],
    )
    return dict(
        id=ident, debut=lu["debut"], fin=lu["fin"], operations=len(lu["lignes"]), controle=lu["solde_apres"] is not None
    )


ECART_ADMIS = 2000  # centimes : au-delà, ce n'est plus un petit écart


def valider(db, ops, ecritures, motif=""):
    """Relie une opération à une ou plusieurs écritures, ou plusieurs opérations à une seule écriture, et pointe.

    Les totaux sont égaux, sauf petit écart accepté avec une raison. Aucune écriture ne change de montant."""
    ops, ecritures = set(ops), set(ecritures)
    if not ops or not ecritures:
        raise Erreur("Opération introuvable.")
    if len(ops) > 1 and len(ecritures) > 1:
        raise Erreur("Reliez plusieurs opérations à une seule écriture, ou une seule opération à plusieurs écritures.")
    comptes, banque, compta, fin = set(), 0, 0, ""
    for i in ops:
        l = db.execute(
            "SELECT l.montant, r.compte, r.fin FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE l.id=?", (i,)
        ).fetchone()
        if not l:
            raise Erreur("Opération introuvable.")
        if _traitee(db, i):
            raise Erreur("Cette opération est déjà rapprochée.")
        comptes.add(l["compte"])
        banque, fin = banque + l["montant"], max(fin, l["fin"])
    if len(comptes) > 1:
        raise Erreur("Ces opérations ne sont pas du même compte.")
    for i in ecritures:
        e = db.execute("SELECT * FROM ecriture WHERE id=? AND compte=?", (i, *comptes)).fetchone()
        if not e or un(db, "SELECT 1 FROM releve_lien WHERE ecriture=?", i):
            raise Erreur("Une écriture est introuvable ou déjà rapprochée.")
        if un(db, "SELECT 1 FROM regularisation WHERE ecriture=?", i):
            raise Erreur("Cette écriture est marquée comme régularisation : retirez d'abord cette marque.")
        compta += e["debit"] - e["credit"]
    ecart, motif = banque - compta, motif.strip()[:200]
    if ecart:
        texte = f"Le total des écritures ({euros(compta)} €) est différent de celui de la banque ({euros(banque)} €)."
        if abs(ecart) > ECART_ADMIS or banque * compta <= 0:
            raise Erreur(f"{texte} Seul un écart de {euros(ECART_ADMIS)} € au plus peut être accepté.")
        if not motif:
            raise Erreur(f"{texte} Indiquez la raison de l'écart pour rapprocher quand même.")
        db.execute("INSERT OR REPLACE INTO releve_ecart VALUES(?,?,?)", (min(ops), ecart, motif))
    db.executemany("INSERT INTO releve_lien VALUES(?,?)", [(l, e) for l in ops for e in ecritures])
    db.executemany("UPDATE ecriture SET releve=? WHERE id=?", [(fin, e) for e in ecritures])


def _traitee(db, ligne):
    """Opération déjà rapprochée d'une écriture, ou d'une autre opération qui l'annule."""
    return un(
        db,
        "SELECT 1 FROM releve_lien WHERE ligne=? UNION SELECT 1 FROM releve_annulation WHERE ? IN (ligne, retour)",
        ligne,
        ligne,
    )


def defaire(db, ligne):
    """Défait un rapprochement en entier, y compris les autres opérations reliées à la même écriture."""
    es = [(r[0],) for r in db.execute("SELECT ecriture FROM releve_lien WHERE ligne=?", (ligne,))]
    db.executemany("UPDATE ecriture SET releve=NULL WHERE id=?", es)
    db.executemany("DELETE FROM releve_ecart WHERE ligne IN (SELECT ligne FROM releve_lien WHERE ecriture=?)", es)
    db.executemany("DELETE FROM releve_lien WHERE ecriture=?", es)


def supprimer(db, releve):
    """Retire un relevé et les rapprochements de ses opérations."""
    for (l,) in db.execute("SELECT id FROM releve_ligne WHERE releve=?", (releve,)).fetchall():
        defaire(db, l)
    db.execute("DELETE FROM releve_ligne WHERE releve=?", (releve,))
    if not db.execute("DELETE FROM releve WHERE id=?", (releve,)).rowcount:
        raise Erreur("Relevé introuvable.")


# --- Opérations qui s'annulent, virements entre comptes ----------------------------------

ECART_VIREMENT = 10  # jours entre les deux côtés d'un virement interne


def _operation(db, ligne):
    o = db.execute(
        "SELECT l.*, r.compte banque FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE l.id=?", (ligne,)
    ).fetchone()
    if not o:
        raise Erreur("Opération introuvable.")
    if _traitee(db, ligne):
        raise Erreur("Cette opération est déjà rapprochée.")
    return dict(o)


def compenser(db, ligne, retour):
    """Rapproche deux opérations du même compte qui s'annulent, par exemple un virement parti puis revenu.

    Aucune écriture n'est passée.
    """
    a, b = _operation(db, ligne), _operation(db, retour)
    if a["banque"] != b["banque"] or not a["montant"] or a["montant"] != -b["montant"]:
        raise Erreur("Ces deux opérations ne s'annulent pas : il faut le même compte et des montants opposés.")
    db.execute("INSERT INTO releve_annulation VALUES(?,?)", (ligne, retour))


def separer(db, ligne):
    if not db.execute("DELETE FROM releve_annulation WHERE ? IN (ligne, retour)", (ligne,)).rowcount:
        raise Erreur("Rapprochement introuvable.")


def _proposer_compensations(ops):
    """Paires d'opérations de montants opposés, les plus proches d'abord. L'utilisateur décide."""
    paires = sorted(
        (abs(_ecart(a, b)), a["id"], b["id"])
        for i, a in enumerate(ops)
        for b in ops[i + 1 :]
        if a["montant"] and a["montant"] == -b["montant"] and abs(_ecart(a, b)) <= ECART_MAX
    )
    res, pris = [], set()
    for jours, a, b in paires:
        if not {a, b} & pris:
            pris |= {a, b}
            res.append(dict(lignes=[a, b], jours=jours))
    return res


def _vis_a_vis(db, o, compte, autre=None):
    """Opérations libres d'un autre compte bancaire qui peuvent être l'autre côté du virement, les plus proches
    d'abord.
    """
    ls = lignes(
        db,
        """SELECT l.*, r.compte banque FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE r.compte<>?
        AND (? IS NULL OR r.compte=?) AND l.montant=? AND l.id NOT IN (SELECT ligne FROM releve_lien)
        AND l.id NOT IN (SELECT ligne FROM releve_annulation UNION SELECT retour FROM releve_annulation)""",
        compte,
        autre,
        autre,
        -o["montant"],
    )
    return sorted((l for l in ls if abs(_ecart(o, l)) <= ECART_VIREMENT), key=lambda l: abs(_ecart(o, l)))


def virer(db, ligne, autre, libelle):
    """Passe l'unique écriture d'un virement entre deux comptes de la copropriété, à la date de la banque, et la
    rapproche des deux côtés si c'est possible.
    """
    o = _operation(db, ligne)
    if autre == o["banque"] or not un(db, "SELECT 1 FROM compte WHERE numero=? AND numero LIKE '51%'", autre):
        raise Erreur("Choisissez l'autre compte bancaire.")
    debit, credit = (o["banque"], autre) if o["montant"] > 0 else (autre, o["banque"])
    piece = m.virement(
        db,
        o["date"],
        m.journal_banque(db, o["banque"]),
        str(libelle).strip()[:120] or "Virement entre comptes",
        debit,
        credit,
        abs(o["montant"]),
    )
    cote = lambda compte: un(db, "SELECT id FROM ecriture WHERE piece=? AND compte=?", piece, compte)
    valider(db, [ligne], [cote(o["banque"])])
    en_face = _vis_a_vis(db, o, o["banque"], autre)
    if len(en_face) == 1:  # s'il y en a plusieurs, l'utilisateur choisit sur la page de l'autre compte
        valider(db, [en_face[0]["id"]], [cote(autre)])
    return dict(piece=piece, deux_cotes=len(en_face) == 1)


def regulariser(db, ecriture, motif):
    """Marque une écriture de banque qui n'aura jamais d'opération en face. motif None retire la marque.

    Aucun montant ne change.
    """
    if motif is None:
        db.execute("DELETE FROM regularisation WHERE ecriture=?", (ecriture,))
        return
    if not un(db, "SELECT 1 FROM ecriture WHERE id=? AND compte LIKE '51%'", ecriture):
        raise Erreur("Écriture bancaire introuvable.")
    if un(db, "SELECT 1 FROM releve_lien WHERE ecriture=?", ecriture):
        raise Erreur("Cette écriture est rapprochée avec une opération de la banque.")
    db.execute("INSERT OR REPLACE INTO regularisation VALUES(?,?)", (ecriture, str(motif).strip()[:200]))


# --- Règlements des copropriétaires ----------------------------------------------------

ANTICIPE = 45  # jours : un appel peut être payé un peu avant sa date


def correspond(restes, montant):
    """Ce que solde exactement ce montant : tout le reste dû, les plus anciennes dettes, ou un appel entier.

    Vide si rien ne correspond.
    """
    somme = 0
    for k, x in enumerate(restes):
        somme += x["reste"]
        if somme == montant:
            return restes[: k + 1]
    return next(([x] for x in restes if x["reste"] == montant), [])


def libelle_reglement(dettes):
    numeros = [r[0] for x in dettes if (r := m.NUMERO_APPEL.search(x["libelle"].strip()))]
    return "Règlement appel de fonds" + (
        f" {', '.join(dict.fromkeys(numeros))}" if numeros and len(numeros) == len(dettes) else ""
    )


def _reconnaitre(db, ops):
    """Pour chaque encaissement absent de la comptabilité, le copropriétaire dont le reste dû est exactement ce
    montant.
    """
    copros = lignes(db, "SELECT numero, compte, nom_complet nom FROM coproprietaire WHERE NOT syndicat ORDER BY numero")
    clos = lignes(db, "SELECT debut, fin FROM exercice WHERE cloture_le IS NOT NULL")
    # Règlements déjà proposés plus haut : la dette suivante est comparée à ce qui reste.
    verses = collections.defaultdict(int)
    ops = [o for o in ops if o["montant"] > 0 and not any(x["debut"] <= o["date"] <= x["fin"] for x in clos)]
    for o in sorted(ops, key=lambda o: (not o["tiers"], o["date"], o["id"])):  # les noms reconnus d'abord
        limite = (datetime.date.fromisoformat(o["date"]) + datetime.timedelta(ANTICIPE)).isoformat()
        trouves = []
        for c in copros:
            dettes = correspond(m.impayes(db, c["compte"], limite, verses[c["compte"]]), o["montant"])
            if dettes:
                deja = m.semblables(db, "encaissement", c["compte"], o["montant"], o["date"])
                trouves.append(
                    dict(
                        compte=c["compte"],
                        nom=c["nom"],
                        libelle=libelle_reglement(dettes),
                        dettes=[x["libelle"] for x in dettes],
                        deja=deja[0] if deja else None,
                    )
                )
        if o["tiers"]:
            trouves = [t for t in trouves if t["compte"] == o["tiers"]]
        if trouves:
            seul = trouves[0] if len(trouves) == 1 else None
            o["reglement"] = dict(
                choix=trouves, sur=bool(seul and o["tiers"] and not seul["deja"] and not o["voisine"])
            )
            if seul:
                verses[seul["compte"]] += o["montant"]


def enregistrer_reglements(db, reglements):
    """Enregistre les encaissements validés et les rapproche aussitôt de leur ligne de banque."""
    if not reglements:
        raise Erreur("Cochez au moins un règlement.")
    for r in reglements:
        o = db.execute(
            "SELECT l.*, r.compte banque FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE l.id=?", (r["ligne"],)
        ).fetchone()
        if not o or o["montant"] <= 0 or _traitee(db, r["ligne"]):
            raise Erreur("Une opération est introuvable ou déjà rapprochée.")
        if not un(db, "SELECT 1 FROM coproprietaire WHERE compte=?", r["tiers"]):
            raise Erreur("Choisissez le copropriétaire de chaque règlement coché.")
        piece = m.virement(
            db,
            o["date"],
            m.journal_banque(db, o["banque"]),
            str(r["libelle"]).strip()[:120] or "Règlement appel de fonds",
            o["banque"],
            r["tiers"],
            o["montant"],
        )
        valider(db, [o["id"]], [un(db, "SELECT id FROM ecriture WHERE piece=? AND compte=?", piece, o["banque"])])


# --- Intérêts d'un livret ------------------------------------------------------------


def _interets(db, compte, ops, es):
    """Prépare la saisie des intérêts lus sur le relevé : compte de fonds et clé choisis pour ce compte, sinon ceux
    des derniers intérêts enregistrés.
    """
    ops = [
        o for o in ops if o["montant"] > 0 and re.search(r"\bINTERETS?\b", majuscules(f"{o['libelle']} {o['detail']}"))
    ]
    if not ops:
        return
    produit = m.reglage(db, "compte_interets")
    choisi = lambda nom: un(db, "SELECT valeur FROM parametre WHERE nom=?", f"interets_{nom}_{compte}")
    dernier = db.execute(
        """SELECT date, cle, debit FROM ecriture WHERE compte=? AND contrepartie=? AND debit>0
        ORDER BY date DESC, id DESC LIMIT 1""",
        (compte, produit),
    ).fetchone()
    fonds, cle = choisi("fonds"), choisi("cle")
    if fonds is None and dernier:
        fonds = un(
            db,
            """SELECT compte FROM ecriture WHERE compte LIKE '105%' AND contrepartie=? AND credit=? AND date>=?
            ORDER BY date, id LIMIT 1""",
            produit,
            dernier["debit"],
            dernier["date"],
        )
    cle = int(cle) if cle else dernier["cle"] if dernier else None
    for o in ops:
        proches = [
            e for e in es if e["contrepartie"] == produit and e["montant"] > 0 and abs(_ecart(o, e)) <= ECART_SUR
        ]
        proches += lignes(
            db,
            """SELECT date, libelle, debit montant FROM ecriture WHERE compte=? AND contrepartie=? AND debit=?
            AND abs(julianday(date)-julianday(?))<=?""",
            compte,
            produit,
            o["montant"],
            o["date"],
            ECART_SUR,
        )
        o["interets"] = dict(
            produit=produit,
            fonds=fonds,
            cle=cle,
            libelle=f"Intérêts {o['date'][:4]}",
            deja=proches[0] if proches else None,
        )


def enregistrer_interets(db, ligne, fonds, cle, libelle):
    """Une seule pièce : la banque reçoit les intérêts en produits, puis les produits passent au fonds de travaux. Elle est rapprochée aussitôt.

    fonds vide : les intérêts restent en produits. Les choix sont gardés pour ce compte bancaire.
    """
    o = db.execute(
        "SELECT l.*, r.compte banque FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE l.id=?", (ligne,)
    ).fetchone()
    if not o or o["montant"] <= 0 or _traitee(db, ligne):
        raise Erreur("Cette opération est introuvable ou déjà rapprochée.")
    if fonds and not (fonds.startswith("105") and un(db, "SELECT 1 FROM compte WHERE numero=?", fonds)):
        raise Erreur("Choisissez un compte de fonds de travaux (105).")
    if not un(db, "SELECT 1 FROM cle WHERE id=?", cle or 0):
        raise Erreur("Choisissez la clé de répartition.")
    produit, libelle, v = m.reglage(db, "compte_interets"), str(libelle).strip()[:120] or "Intérêts", o["montant"]
    paires = [(o["banque"], produit)] + ([(produit, fonds)] if fonds else [])
    piece = m.passer(
        db,
        o["date"],
        m.journal_banque(db, o["banque"]),
        [
            x
            for d, c in paires
            for x in (
                dict(compte=d, contrepartie=c, cle=cle, debit=v, libelle=libelle),
                dict(compte=c, contrepartie=d, cle=cle, credit=v, libelle=libelle),
            )
        ],
    )
    db.executemany(
        "INSERT OR REPLACE INTO parametre VALUES(?,?)",
        [(f"interets_fonds_{o['banque']}", fonds), (f"interets_cle_{o['banque']}", str(cle))],
    )
    valider(db, [ligne], [un(db, "SELECT id FROM ecriture WHERE piece=? AND compte=?", piece, o["banque"])])
    return piece


# --- Rapprochement ------------------------------------------------------------------

BANALS = set(
    """VIREMENT REGLEMENT APPEL APPELS FONDS BUDGET CHARGES CHARGE SEPA INST PRLV CHEQUE COPRO COPROPRIETE COPROPRIETAIRE COPROPRIETAIRES SYNDIC SYNDICAT
CPTE COMPTE CLIENT LIBELLE MANDAT CREANCIER SOLDE FACTURE MADAME MONSIEUR MLLE SOCIETE TRAVAUX TRIMESTRE PAIEMENT POUR""".split()
)


@functools.lru_cache(maxsize=50000)
def _mots(t):
    """Mots d'au moins quatre lettres et nombres d'au moins cinq chiffres, sauf ceux que toutes les banques écrivent."""
    return frozenset(re.findall(r"[A-Z]{4,}|\d{5,}", majuscules(t))) - BANALS


@functools.lru_cache(maxsize=50000)
def _rang(date):
    """Numéro du jour, pour comparer vite un grand nombre de dates."""
    return datetime.date.fromisoformat(date).toordinal()


def _decaler(date, jours):
    return (datetime.date.fromisoformat(date) + datetime.timedelta(jours)).isoformat()


def _ecart(l, e):
    """Nombre de jours entre une écriture et l'opération de la banque : négatif si la banque est la première."""
    return _rang(l["date"]) - _rang(e["date"])


def proposer(ls, es):
    """Associe opérations et écritures de même montant, les plus proches d'abord.

    Renvoie {opération: (écriture, sûr)}.
    """
    paires, proches, par_montant = [], collections.Counter(), collections.defaultdict(list)
    for e in es:
        par_montant[e["montant"]].append(e)
    for l in ls:
        for e in par_montant[l["montant"]]:
            jours = _ecart(l, e)
            communs = len(l["mots"] & e["mots"])
            # Une écriture bien plus tardive que la banque n'est proposée que si le nom concorde :
            # sa date est sans doute à corriger.
            if not -(ECART_MAX if communs else ECART_SUR) <= jours <= ECART_MAX:
                continue
            paires.append((abs(jours) - 20 * min(communs, 3), l["id"], e["id"], abs(jours) <= ECART_SUR, communs))
            if abs(jours) <= ECART_SUR:
                proches["l", l["id"]] += 1
                proches["e", e["id"]] += 1
    res, pris = {}, set()
    for _, l, e, proche, communs in sorted(paires):
        if l in res or e in pris:
            continue
        res[l] = (e, proche and (communs > 0 or proches["l", l] == proches["e", e] == 1))
        pris.add(e)
    return res


def _ecarts(db, compte):
    """Écarts acceptés et toujours présents : {opération: (banque moins comptabilité, raison)}."""
    res = {}
    for x in lignes(
        db,
        """SELECT x.* FROM releve_ecart x JOIN releve_ligne l ON l.id=x.ligne JOIN releve r ON r.id=l.releve
        WHERE r.compte=?""",
        compte,
    ):
        es = {
            r[0]: r[1]
            for r in db.execute(
                "SELECT e.id, e.debit-e.credit FROM releve_lien k JOIN ecriture e ON e.id=k.ecriture WHERE k.ligne=?",
                (x["ligne"],),
            )
        }
        ls = {
            r[0]: r[1]
            for i in es
            for r in db.execute(
                "SELECT l.id, l.montant FROM releve_lien k JOIN releve_ligne l ON l.id=k.ligne WHERE k.ecriture=?", (i,)
            )
        }
        if es and sum(ls.values()) != sum(es.values()):  # l'écriture a pu être corrigée depuis
            res[x["ligne"]] = dict(montant=sum(ls.values()) - sum(es.values()), motif=x["motif"])
    return res


def _en_attente(db, compte, depuis, ecartees=()):
    """Écritures plus récentes que le dernier relevé, ni rapprochées, ni pointées : la banque ne les a pas encore
    montrées.
    """
    return [
        e | dict(montant=e["debit"] - e["credit"])
        for e in lignes(
            db,
            """SELECT * FROM ecriture WHERE compte=? AND date>=? AND releve IS NULL AND journal<>'AN'
            AND id NOT IN (SELECT ecriture FROM releve_lien)
            AND id NOT IN (SELECT ecriture FROM regularisation) ORDER BY date, id""",
            compte,
            depuis,
        )
        if e["id"] not in ecartees
    ]


def non_rapprochees(db, annees):
    """Par exercice, ce qui n'est pas rapproché sur chaque compte bancaire : {année: [compte, relevés chargés,
    attente, absentes, opérations, proposées]}.
    """
    res = {a: [] for a in annees}
    exs = lignes(db, f"SELECT * FROM exercice WHERE annee IN ({','.join('?' * len(res))})", *res)
    for c in lignes(db, "SELECT numero, libelle FROM compte WHERE numero LIKE '51%' ORDER BY numero") if exs else []:
        rs = lignes(db, "SELECT debut, fin FROM releve WHERE compte=? ORDER BY debut", c["numero"])
        couverts = {x["annee"]: [r for r in rs if r["debut"] <= x["fin"] and r["fin"] >= x["debut"]] for x in exs}
        # Rien à chercher pour les années sans relevé : l'état du compte n'est calculé que s'il sert.
        e = etat(db, c["numero"]) if any(couverts.values()) or any(not x["cloture_le"] for x in exs) else None
        for x in exs:
            dans, mien = (lambda L, x=x: [y for y in L if x["debut"] <= y["date"] <= x["fin"]]), couverts[x["annee"]]
            libres = dans([o for o in e["operations"] if not o["liees"] and not o["annulee"]]) if mien else []
            ligne = dict(
                compte=c["numero"],
                libelle=c["libelle"],
                debut=max(mien[0]["debut"], x["debut"]) if mien else None,
                fin=min(max(r["fin"] for r in mien), x["fin"]) if mien else None,
                attente=dans(e["attente"]) if mien or not x["cloture_le"] else [],
                absentes=dans(e["absentes"]) if mien else [],
                operations=[o for o in libres if not o.get("proposee")],
                proposees=sum(bool(o.get("proposee")) for o in libres),
            )
            if (
                mien
                or ligne["attente"]
                or un(
                    db,
                    "SELECT 1 FROM ecriture WHERE compte=? AND date BETWEEN ? AND ? AND journal<>'AN'",
                    c["numero"],
                    x["debut"],
                    x["fin"],
                )
            ):
                res[x["annee"]].append(ligne)
    return res


def _solde_a(db, compte):
    """Renvoie la fonction « solde comptable à une date », préparée en une seule lecture des écritures."""
    dates, cumuls, total = [], [], 0
    for date, montant in db.execute(
        "SELECT date, sum(debit-credit) FROM ecriture WHERE compte=? GROUP BY date ORDER BY date", (compte,)
    ):
        total += montant
        dates.append(date)
        cumuls.append(total)

    def solde(date):
        n = bisect.bisect_right(dates, date)
        return cumuls[n - 1] if n else 0

    return solde


def _operations(db, compte):
    """Opérations des relevés de ce compte, avec leurs écritures liées et l'opération qui les annule."""
    lies = collections.defaultdict(list)
    for x in lignes(
        db, "SELECT k.ligne, e.* FROM releve_lien k JOIN ecriture e ON e.id=k.ecriture WHERE e.compte=?", compte
    ):
        lies[x["ligne"]].append(x)
    annulees = {}
    for r in lignes(db, "SELECT * FROM releve_annulation"):
        annulees |= {r["ligne"]: r["retour"], r["retour"]: r["ligne"]}
    ecarts = _ecarts(db, compte)
    ops = lignes(
        db,
        "SELECT l.* FROM releve_ligne l JOIN releve r ON r.id=l.releve WHERE r.compte=? ORDER BY l.date, l.id",
        compte,
    )
    for o in ops:
        o["liees"], o["ecart"], o["annulee"] = lies.get(o["id"], []), ecarts.get(o["id"]), annulees.get(o["id"])
    return ops


def _ecritures_libres(db, compte, debut, fin):
    """Écritures que la banque peut encore montrer dans ces relevés, et régularisations de la même période."""
    es = lignes(
        db,
        """SELECT * FROM ecriture WHERE compte=? AND date BETWEEN ? AND ?
        AND id NOT IN (SELECT ecriture FROM releve_lien) ORDER BY date, id""",
        compte,
        _decaler(debut, -ECART_MAX),
        _decaler(fin, ECART_SUR),
    )
    motifs = {r["ecriture"]: r["motif"] for r in lignes(db, "SELECT * FROM regularisation")}
    noms = {r["numero"]: r["libelle"] for r in lignes(db, "SELECT numero, libelle FROM compte")}
    libres, regularisations = [], []
    for e in es:
        e["montant"] = e["debit"] - e["credit"]
        if e["id"] in motifs:
            if debut <= e["date"] <= fin:
                regularisations.append(e | dict(motif=motifs[e["id"]]))
            continue
        tiers = e["contrepartie"] or ""
        e["mots"] = _mots(e["libelle"])
        if tiers[:2] in ("40", "45"):
            e["mots"] |= _mots(noms.get(tiers, ""))
        if tiers[:2] == "45":  # le numéro du copropriétaire est souvent écrit sur son virement
            e["mots"] |= {tiers[2:]}
        libres.append(e)
    return libres, regularisations


def _chercher_tiers(db, ops):
    """Copropriétaire (encaissement) ou fournisseur (paiement) dont le nom est écrit sur l'opération, s'il est seul."""
    tiers = [
        (r["compte"], _mots(r["nom"]), r["numero"])
        for r in lignes(
            db,
            """SELECT compte, nom_complet nom, numero FROM coproprietaire
            UNION ALL SELECT compte, nom, numero FROM fournisseur""",
        )
    ]
    for o in ops:
        points = []
        for compte, mots, numero in tiers:
            copro = compte[:2] == "45"
            if copro == (o["montant"] > 0):
                points.append((3 * (copro and numero in o["mots"]) + len(mots & o["mots"]), compte))
        meilleur = max(points, default=(0, ""))
        seul = meilleur[0] and sum(p[0] == meilleur[0] for p in points) == 1
        o["tiers"], o["voisine"] = meilleur[1] if seul else "", None


def _ruptures(rs):
    """Relevés qui ne se suivent pas : soldes différents, ou plus de quatre jours sans relevé si un solde manque."""
    res = []
    for a, b in zip(rs, rs[1:]):
        connus = a["solde_apres"] is not None and b["solde_avant"] is not None
        if connus and a["solde_apres"] != b["solde_avant"]:
            res.append(dict(fin=a["fin"], debut=b["debut"], ecart=b["solde_avant"] - a["solde_apres"]))
        elif not connus and _rang(b["debut"]) - _rang(a["fin"]) > 4:
            res.append(dict(fin=a["fin"], debut=b["debut"], ecart=None))
    return res


def _attendu(db, compte, dernier, attente):
    """Solde que la banque affichera quand les écritures en attente y seront passées, ou None s'il est inconnu."""
    if dernier["solde_apres"] is None:
        return None
    pointees = un(  # à la main, après le dernier relevé
        db,
        """SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND date>? AND releve IS NOT NULL
        AND id NOT IN (SELECT ecriture FROM releve_lien)""",
        compte,
        dernier["fin"],
    )
    return dernier["solde_apres"] + sum(e["montant"] for e in attente) + pointees


def _bilan(dernier, debut, compta, ruptures, ops, sans_ecriture, absentes, regularisations):
    """Explique l'écart entre la comptabilité et la banque. « reste » est ce qui n'est pas expliqué."""
    total = lambda L: sum(x["montant"] for x in L)
    b = dict(
        date=dernier["fin"],
        banque=dernier["solde_apres"],
        compta=compta,
        manque=total(sans_ecriture),
        en_trop=total(absentes),
        regularise=total(regularisations),
        admis=-total(o["ecart"] for o in ops if o["ecart"]),
        trous=sum(r["ecart"] or 0 for r in ruptures),
        debut=debut,
    )
    explique = b["banque"] - b["trous"] - b["manque"] + b["en_trop"] + b["regularise"] + b["admis"]
    return b | dict(reste=compta - explique)


def etat(db, compte, ouverts=False):
    """Opérations, écritures et contrôle du solde d'un compte bancaire.

    ouverts : ce qui date des exercices clôturés n'est pas détaillé, seulement compté (« cachees »).
    """
    rs = lignes(db, "SELECT * FROM releve WHERE compte=? ORDER BY debut", compte)
    if not rs:
        depuis = un(db, "SELECT min(debut) FROM exercice WHERE cloture_le IS NULL") or "9999"
        vides = "releves operations absentes regularisations compensations libres ruptures".split()
        return {k: [] for k in vides} | dict(
            attente=_en_attente(db, compte, depuis), attendu=None, bilan=None, cachees=0, ouverts=ouverts
        )
    solde = _solde_a(db, compte)
    for r in rs:
        r["compta"] = solde(r["fin"])
    dernier = max(rs, key=lambda r: r["fin"])
    debut, fin = rs[0]["debut"], dernier["fin"]
    ops = _operations(db, compte)
    es, regularisations = _ecritures_libres(db, compte, debut, fin)

    # Le solde d'ouverture est daté du premier jour, mais la banque le compte déjà dans l'ancien solde :
    # ce n'est pas une opération.
    anterieur = solde(_decaler(debut, -1))
    ouverture = [e for e in es if e["journal"] == "AN" and e["date"] == debut]
    if ouverture and rs[0]["solde_avant"] == anterieur + sum(e["montant"] for e in ouverture):
        es = [e for e in es if e not in ouverture]
        anterieur = rs[0]["solde_avant"]
    # Si la comptabilité est d'accord avec la banque au départ, les écritures antérieures sont en principe
    # déjà réglées : à vérifier.
    accord = rs[0]["solde_avant"] == anterieur

    # 1. Chaque opération et l'écriture de même montant qui lui ressemble le plus.
    libres = [o for o in ops if not o["liees"] and not o["annulee"]]
    for o in libres:
        o["mots"] = _mots(f"{o['libelle']} {o['detail']}")
    _chercher_tiers(db, libres)
    couples, par_id = proposer(libres, es), {e["id"]: e for e in es}
    # Les appels se ressemblent : un ancien règlement du même montant ne doit pas masquer celui de l'appel
    # suivant, encore dû.
    lointains = [o for o in libres if o["id"] in couples and abs(_ecart(o, par_id[couples[o["id"]][0]])) > ECART_SUR]
    _reconnaitre(db, lointains)
    for o in lointains:
        if o.pop("reglement", {}).get("sur"):
            del couples[o["id"]]
    prises = {e for e, _ in couples.values()}
    absentes = [e for e in es if e["id"] not in prises and debut <= e["date"] <= fin]
    seules = []
    for o in libres:
        if o["id"] not in couples:
            seules.append(o)
            continue
        ident, sur = couples[o["id"]]
        e = par_id[ident]
        o["proposee"], o["jours"] = e, abs(_ecart(o, e))
        o["sur"] = sur and not (accord and e["date"] < debut)

    # 2. Celles qui restent : écriture proche d'un autre montant, intérêts, règlement attendu, virement interne.
    for o in seules:
        voisines = [
            e for e in absentes if e["montant"] * o["montant"] > 0 and abs(_ecart(o, e)) <= 15 and o["mots"] & e["mots"]
        ]
        o["voisine"] = min(voisines, key=lambda e: abs(_ecart(o, e)), default=None)
    _interets(db, compte, seules, [e for e in es if e["id"] not in prises])
    _reconnaitre(db, [o for o in seules if "interets" not in o])
    restantes = [o for o in seules if "interets" not in o and "reglement" not in o]
    for o in restantes:
        o["en_face"] = next(iter(_vis_a_vis(db, o, compte)), None)
    compensations = _proposer_compensations(restantes)
    ruptures = _ruptures(rs)
    lisible = dernier["solde_apres"] is not None and all(r["ecart"] is not None for r in ruptures)
    attente = _en_attente(db, compte, _decaler(fin, 1), prises)
    attendu = _attendu(db, compte, dernier, attente)

    # 3. Les exercices clôturés sont retirés à la fin seulement : une opération de janvier peut correspondre
    #    à une écriture de décembre, et l'inverse.
    limite, cachees = _debut_ouvert(db) if ouverts else None, 0
    if limite:
        recent = lambda x, champ: x[champ] >= limite or (x.get("proposee") or {}).get("date", "") >= limite
        recents = lambda L, champ="date": [x for x in L if recent(x, champ)]
        tout = len(rs) + len(ops) + len(absentes) + len(regularisations)
        rs, ruptures, attente = recents(rs, "fin"), recents(ruptures, "debut"), recents(attente)
        ops, seules, absentes = recents(ops), recents(seules), recents(absentes)
        regularisations = recents(regularisations)
        cachees = tout - len(rs) - len(ops) - len(absentes) - len(regularisations)
        gardees = {o["id"] for o in ops}
        compensations = [c for c in compensations if gardees.issuperset(c["lignes"])]
    bilan = None
    if rs and lisible:
        bilan = _bilan(dernier, debut, solde(fin), ruptures, ops, seules, absentes, regularisations)
    for x in [*libres, *es]:
        x.pop("mots", None)
    return dict(
        attente=attente,
        attendu=attendu,
        releves=rs,
        operations=ops,
        absentes=absentes,
        regularisations=regularisations,
        compensations=compensations,
        libres=es,
        ruptures=ruptures,
        bilan=bilan,
        cachees=cachees,
        ouverts=bool(limite),
        ecart_admis=ECART_ADMIS,
    )


def _debut_ouvert(db):
    """Premier jour du plus ancien exercice ouvert, si un autre est déjà clôturé."""
    return un(
        db,
        """SELECT min(debut) FROM exercice WHERE cloture_le IS NULL
        AND EXISTS(SELECT 1 FROM exercice WHERE cloture_le IS NOT NULL)""",
    )
