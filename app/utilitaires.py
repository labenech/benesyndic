"""Utilitaires : voir toutes les tables et corriger une ligne directement, pour sortir d'un cas que les autres pages ne prévoient pas.

Rien n'est bloqué parce que c'est inhabituel, mais tout est montré : la ligne avant et après, l'exercice clôturé, les incohérences créées.
Une copie de la base est faite avant chaque enregistrement, et l'historique permet d'annuler.
"""

import collections
import csv
import io
import os
import re
import sqlite3

import avances
import base
import metier as m
import modifications
from metier import Erreur, lignes, un

PAR_PAGE = 100
LECTURE_SEULE = ("modification",)
CENTIMES = {
    "montant",
    "debit",
    "credit",
    "tva",
    "solde",
    "solde_avant",
    "solde_apres",
    "appele",
    "a_repartir",
    "recuperable",
}  # seulement si la colonne est un entier
MASQUE = "••••••"


# --- Description des tables ---------------------------------------------------------------


def _descriptions():
    """Textes de docs/base-de-donnees.md : {table: (rubrique, explication, {colonne: explication})}."""
    try:
        with open(os.path.join(base.RACINE, "docs", "base-de-donnees.md"), encoding="utf-8") as f:
            doc = f.read()
    except OSError:  # la page reste utilisable sans explications
        return {}
    propre = lambda t: re.sub(r"`|\*\*", "", t).replace("→", "voir").strip()
    res = {}
    for rubrique, corps in re.findall(r"\n## ([^\n]+)\n(.*?)(?=\n## |\Z)", doc, re.S):
        for table, texte in re.findall(r"(?:^|\n)### `(\w+)`\n(.*?)(?=\n### |\Z)", corps, re.S):
            cols = {}
            for l in texte.split("\n| Nom |")[0].splitlines():
                cases = l.split("|")
                if l.startswith("| `") and len(cases) >= 4:
                    for c in re.findall(r"`(\w+)`", cases[1]):
                        cols[c] = propre("|".join(cases[2:-1]))
            res[table] = (
                rubrique,
                propre(" ".join(l for l in texte.splitlines() if l and not l.startswith("|"))),
                cols,
            )
    return res


def _tables(db):
    return [
        r[0]
        for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite!_%' ESCAPE '!' ORDER BY name"
        )
    ]


def _exiger(db, table):
    if table not in _tables(db):
        raise Erreur("Table inconnue.")
    return table


def _colonnes(db, table):
    liens = {r["from"]: r["table"] for r in db.execute(f'PRAGMA foreign_key_list("{table}")')}
    aides, res = _descriptions().get(table, ("", "", {}))[2], []
    for r in db.execute(f'PRAGMA table_xinfo("{table}")').fetchall():
        entier = r["type"] == "INTEGER"
        genre = (
            "montant"
            if entier and r["name"] in CENTIMES
            else (
                "date"
                if r["name"] in ("date", "debut", "fin") and r["notnull"] and table != "carnet"
                else "entier" if entier else "nombre" if r["type"] == "REAL" else "texte"
            )
        )
        res.append(
            dict(
                nom=r["name"],
                genre=genre,
                aide=aides.get(r["name"], ""),
                cle=bool(r["pk"]),
                obligatoire=bool(r["notnull"]),
                calculee=bool(r["hidden"]),
                lien=liens.get(r["name"], ""),
            )
        )
    return res


def liste(db):
    """Toutes les tables, avec leur nombre de lignes."""
    d = _descriptions()
    return [
        dict(
            nom=t,
            rubrique=d.get(t, ("Autres",))[0],
            aide=d.get(t, ("", ""))[1],
            lignes=un(db, f'SELECT count(*) FROM "{t}"'),
            lecture_seule=t in LECTURE_SEULE,
        )
        for t in _tables(db)
    ]


# --- Lecture ------------------------------------------------------------------------------


def _secrete(table, ligne):
    """Une ligne de réglage qui porte un mot de passe : jamais affichée, jamais modifiée ici."""
    return table in ("parametre", "origine") and re.search(
        "secret|passe", str(ligne.get("nom") or ligne.get("cle") or ""), re.I
    )


def _selection(db, table, cols, texte):
    texte = texte.strip()
    if not texte:
        return "", []
    j = re.fullmatch(r"(\d\d?)/(\d\d?)/(\d{4})", texte)
    motif = "%" + re.sub(r"([!%_])", r"!\1", f"{j[3]}-{int(j[2]):02}-{int(j[1]):02}" if j else texte) + "%"
    conds, args = [], []
    centimes = re.sub(r"[\s\u202f\u00a0€]", "", texte)
    centimes = (
        round(float(centimes.replace(",", ".")) * 100) if re.fullmatch(r"-?\d+([.,]\d{1,2})?", centimes) else None
    )
    for c in cols:
        if c["genre"] == "montant":
            if centimes is not None:
                conds.append(f'abs("{c["nom"]}")=?')
                args.append(abs(centimes))
        else:
            conds.append(f'CAST("{c["nom"]}" AS TEXT) LIKE ? ESCAPE \'!\'')
            args.append(motif)
    return f" WHERE ({' OR '.join(conds)})", args


def _lire(db, table, texte="", tri="", sens="asc", debut=0, nombre=-1):
    cols = _colonnes(db, _exiger(db, table))
    if tri and tri not in {c["nom"] for c in cols}:
        raise Erreur("Colonne inconnue.")
    if table in ("parametre", "origine"):  # une recherche ne doit pas laisser deviner un mot de passe
        cols_cherchees = [c for c in cols if c["nom"] != "valeur"]
    else:
        cols_cherchees = cols
    ou, args = _selection(db, table, cols_cherchees, texte)
    ordre = f'"{tri}" COLLATE NOCASE {"DESC" if sens == "desc" else "ASC"}, rowid' if tri else "rowid"
    ls = lignes(
        db, f'SELECT rowid AS "_ligne", * FROM "{table}"{ou} ORDER BY {ordre} LIMIT ? OFFSET ?', *args, nombre, debut
    )
    for l in ls:
        if _secrete(table, l):
            l["valeur"] = MASQUE
    return cols, ls, un(db, f'SELECT count(*) FROM "{table}"{ou}', *args)


def lire(db, table, texte="", tri="", sens="asc", page=1):
    """Une page de lignes d'une table."""
    cols, ls, total = _lire(db, table, texte, tri, sens, (max(page, 1) - 1) * PAR_PAGE, PAR_PAGE)
    return dict(
        table=next(t for t in liste(db) if t["nom"] == table),
        colonnes=cols,
        lignes=ls,
        total=total,
        page=max(page, 1),
        pages=max(1, -(-total // PAR_PAGE)),
    )


def exporter(db, table, texte="", tri="", sens="asc"):
    """Une table entière, pour un tableur."""
    cols, ls, _ = _lire(db, table, texte, tri, sens)
    f = io.StringIO()
    w = csv.writer(f, delimiter=";")
    w.writerow([c["nom"] for c in cols])

    def case(c, v):
        if v is None:
            return ""
        if c["genre"] == "montant":
            return f"{v / 100:.2f}".replace(".", ",")
        if isinstance(v, (int, float)):
            return str(v).replace(".", ",")
        return "'" + v if v[:1] in ("=", "+", "-", "@") else v  # sinon le tableur l'exécuterait comme une formule

    for l in ls:
        w.writerow([case(c, l[c["nom"]]) for c in cols])
    return "\ufeff" + f.getvalue()


# --- Contrôle de cohérence ------------------------------------------------------------------

LIENS = [  # liens que la base ne vérifie pas elle-même : table, colonne, condition d'existence, explication
    ("facture", "piece", "SELECT 1 FROM ecriture e WHERE e.piece=t.piece", "désigne une pièce qui n'existe pas"),
    ("appel", "piece", "SELECT 1 FROM ecriture e WHERE e.piece=t.piece", "désigne une pièce qui n'existe pas"),
    ("avance_lot", "piece", "SELECT 1 FROM ecriture e WHERE e.piece=t.piece", "désigne une pièce qui n'existe pas"),
    ("ecriture", "cle", "SELECT 1 FROM cle c WHERE c.id=t.cle OR t.cle=0", "a une clé de répartition qui n'existe pas"),
    (
        "ecriture",
        "date",
        "SELECT 1 FROM exercice x WHERE t.date BETWEEN x.debut AND x.fin",
        "a une date hors de tous les exercices",
    ),
    (
        "ecriture",
        "contrepartie",
        "SELECT 1 FROM compte c WHERE c.numero=t.contrepartie OR t.contrepartie=''",
        "a une contrepartie qui n'existe pas",
    ),
    ("mutation", "vendeur", "SELECT 1 FROM coproprietaire c WHERE c.numero=t.vendeur", "a un vendeur inconnu"),
    ("mutation", "acquereur", "SELECT 1 FROM coproprietaire c WHERE c.numero=t.acquereur", "a un acquéreur inconnu"),
    (
        "appel_ligne",
        "coproprietaire",
        "SELECT 1 FROM coproprietaire c WHERE c.numero=t.coproprietaire",
        "a un copropriétaire inconnu",
    ),
    (
        "cloture_ligne",
        "coproprietaire",
        "SELECT 1 FROM coproprietaire c WHERE c.numero=t.coproprietaire",
        "a un copropriétaire inconnu",
    ),
]


def anomalies(db):
    """Incohérences présentes dans la base : {identifiant: phrase}. L'identifiant sert à comparer avant et après."""
    res, eur = {}, lambda v: f"{m.euros(v)} €"
    for r in lignes(
        db,
        """SELECT piece, min(date) date, min(libelle) libelle, sum(debit) d, sum(credit) c FROM ecriture
        WHERE piece IS NOT NULL GROUP BY piece HAVING d<>c""",
    ):
        res["piece", r["piece"], r["d"] - r["c"]] = (
            f"La pièce {r['piece']} ({m.date_fr(r['date'])}, {r['libelle']}) n'est pas équilibrée : débit {eur(r['d'])}, crédit {eur(r['c'])}."
        )
    for table, ident, parent, _ in db.execute("PRAGMA foreign_key_check").fetchall():
        res["lien", table, ident, parent] = (
            f"Table {table}, ligne {ident} : elle désigne une ligne de « {parent} » qui n'existe pas."
        )
    for table, colonne, existe, texte in LIENS:
        for r in lignes(
            db,
            f"SELECT t.rowid ligne, t.{colonne} v FROM {table} t WHERE t.{colonne} IS NOT NULL AND NOT EXISTS({existe})",
        ):
            res["lien", table, r["ligne"], colonne] = f"Table {table}, ligne {r['ligne']} : {texte} ({r['v']})."
    res |= _rapprochements(db)
    if un(db, "SELECT 1 FROM avance_lot"):
        e = avances.etat(db, "9999-12-31")
        if e["ecart"]:
            res["avance", e["ecart"]] = (
                f"Les avances par lot diffèrent du compte {e['compte']} de {eur(e['ecart'])}. La page « États datés » permet de répartir cet écart."
            )
    return res


def _rapprochements(db):
    """Chaque groupe d'opérations et d'écritures rapprochées doit avoir le même total, sur le même compte."""
    res, par_ligne, par_ecriture = {}, collections.defaultdict(list), collections.defaultdict(list)
    admis = {
        r["ligne"]: r["montant"] for r in lignes(db, "SELECT ligne, montant FROM releve_ecart")
    }  # écarts acceptés par l'utilisateur
    for r in lignes(
        db,
        """SELECT k.ligne, k.ecriture, l.montant, r.compte banque, e.debit-e.credit v, e.compte FROM releve_lien k
        JOIN releve_ligne l ON l.id=k.ligne JOIN releve r ON r.id=l.releve JOIN ecriture e ON e.id=k.ecriture""",
    ):
        par_ligne[r["ligne"]].append(r)
        par_ecriture[r["ecriture"]].append(r)
        if r["banque"] != r["compte"]:
            res["banque", r["ligne"], r["ecriture"]] = (
                f"L'écriture {r['ecriture']} est rapprochée avec une opération d'un autre compte bancaire."
            )
    for ident, rs in par_ligne.items():
        if len(rs) > 1 or len(par_ecriture[rs[0]["ecriture"]]) == 1:
            ecart = rs[0]["montant"] - sum(r["v"] for r in rs)
            if ecart and ecart != admis.get(ident):
                res["rapprochement", "ligne", ident, ecart] = (
                    f"L'opération bancaire {ident} ({m.euros(rs[0]['montant'])} €) ne correspond plus au montant de ses écritures ({m.euros(sum(r['v'] for r in rs))} €)."
                )
    for ident, rs in par_ecriture.items():
        if len(rs) > 1 and sum(r["montant"] for r in rs) - rs[0]["v"] not in (
            0,
            sum(admis.get(r["ligne"], 0) for r in rs),
        ):
            res["rapprochement", "ecriture", ident, rs[0]["v"]] = (
                f"L'écriture {ident} ({m.euros(rs[0]['v'])} €) ne correspond plus au total de ses opérations bancaires ({m.euros(sum(r['montant'] for r in rs))} €)."
            )
    return res


# --- Modification ---------------------------------------------------------------------------


def _convertir(c, v, ancienne, ajout):
    """Valeur tapée, dans le type de la colonne. Les montants sont tapés en euros et arrivent en centimes."""
    if v is None or isinstance(v, str) and not v.strip():
        if c["genre"] == "texte" and (c["obligatoire"] or not ajout and ancienne is not None):
            return ""
        if c["obligatoire"]:
            raise Erreur(f"La colonne « {c['nom']} » doit être remplie.")
        return None
    v = str(v)
    if c["genre"] == "texte":
        return v
    v = v.strip()
    if c["genre"] == "date":
        return m.date_valide(v)
    t = re.sub(r"[\s\u202f\u00a0]", "", v).replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?" if c["genre"] == "nombre" else r"-?\d+", t):
        raise Erreur(
            f"« {v} » ne convient pas pour la colonne « {c['nom']} » : un nombre{'' if c['genre'] == 'nombre' else ' entier'} est attendu."
        )
    return float(t) if c["genre"] == "nombre" else int(t)


def _exercices_clos(db, table, *etats):
    """Exercices clôturés que touche une ligne, dans son état d'avant ou d'après."""
    res = set()
    for r in filter(None, etats):
        a = r.get("annee") if table != "assemblee" else None
        d = r.get("date") if table in ("ecriture", "appel", "releve_ligne", "avance_lot", "mutation") else None
        if table == "appel_ligne":
            d = un(db, "SELECT date FROM appel WHERE id=?", r["appel"])
        res |= {
            x[0]
            for x in db.execute(
                "SELECT annee FROM exercice WHERE cloture_le IS NOT NULL AND (annee=? OR ? BETWEEN debut AND fin)",
                (a, d),
            )
        }
    return sorted(res)


def _essayer(db, faire, verifier):
    """Fait une modification dans la transaction ouverte et compare les contrôles avant et après."""

    def marche():
        db.execute("SAVEPOINT controle")
        try:
            verifier(db)
            return True
        except Exception:  # n'importe quelle panne compte : l'application ne s'ouvrirait plus
            return False
        finally:
            db.execute("ROLLBACK TO controle")
            db.execute("RELEASE controle")

    avant, marchait = anomalies(db), marche()
    try:
        touchees = faire()
    except sqlite3.IntegrityError as e:
        raise Erreur(
            f"La base refuse cette modification : {'cette clé est déjà utilisée par une autre ligne' if 'UNIQUE' in str(e) else 'une colonne obligatoire est vide'} ({e})."
        )
    if marchait and not marche():
        raise Erreur(
            "Avec cette modification, l'application ne pourrait plus lire vos données. Elle est refusée et rien n'a changé."
        )
    apres = anomalies(db)
    clos = sorted({a for t, x, y in touchees for a in _exercices_clos(db, t, x, y)})
    # Le résultat gardé à l'approbation ne vaut plus si une écriture de l'exercice change : le contrôle reprend.
    changes = {a for t, x, y in touchees if t in ("ecriture", "exercice") for a in _exercices_clos(db, t, x, y)}
    leves = [a for a in sorted(changes) if db.execute("DELETE FROM approbation WHERE annee=?", (a,)).rowcount]
    return dict(
        touchees=[dict(table=t, avant=x, apres=y) for t, x, y in touchees],
        clos=clos,
        approbations=leves,
        creees=[v for k, v in apres.items() if k not in avant],
        resolues=[v for k, v in avant.items() if k not in apres],
    )


def _appliquer(d, faire, verifier):
    """Sans confirmation, tout est annulé après l'essai. Avec, une copie de la base est faite avant d'enregistrer."""
    db = base.ouvrir()
    try:
        # Les liens entre tables ne bloquent pas ici : renuméroter une fiche demande plusieurs étapes. Ils sont contrôlés et signalés.
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("BEGIN IMMEDIATE")
        try:
            copie = base.sauvegarder("avant-utilitaires") if d.get("confirme") is True else None
            r = _essayer(db, lambda: faire(db), verifier)
            if copie:
                r["copie"] = copie
                db.execute("COMMIT")
            else:
                db.execute("ROLLBACK")
            return r
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    finally:
        db.close()


REPORTEES = ("date", "journal", "libelle", "reference", "cle")  # valeurs communes aux lignes d'une même pièce


def contreparties(db, e):
    """Les autres lignes de la même opération, et l'explication à montrer quand on ne peut pas les désigner sûrement."""
    if e["piece"] is not None:
        return lignes(db, "SELECT * FROM ecriture WHERE piece=? AND id<>? ORDER BY id", e["piece"], e["id"]), ""
    # Sans numéro de pièce : même date, même journal, comptes croisés et montant opposé. Deux possibilités ne se départagent pas.
    chercher = lambda *v: lignes(
        db,
        """SELECT * FROM ecriture WHERE piece IS NULL AND id<>? AND date=? AND journal=? AND compte=?
        AND contrepartie=? AND debit=? AND credit=? ORDER BY id""",
        e["id"],
        e["date"],
        e["journal"],
        *v,
    )
    trouvees = chercher(e["contrepartie"], e["compte"], e["credit"], e["debit"]) if e["contrepartie"] else []
    if len(trouvees) == 1 and not chercher(e["compte"], e["contrepartie"], e["debit"], e["credit"]):
        return trouvees, ""
    if trouvees:
        return (
            [],
            "Cette écriture n'a pas de numéro de pièce, et plusieurs lignes pourraient être sa contrepartie : aucune n'est proposée. Corrigez l'autre ligne vous-même si besoin.",
        )
    return (
        [],
        "Cette écriture n'a pas de numéro de pièce, et aucune ligne ne lui correspond (même date, comptes croisés, montant opposé).",
    )


def _reporter(avant, apres, autres):
    """Ce que deviennent les autres lignes : [(avant, apres)], et ce qui n'est pas reporté. Rien n'est deviné."""
    notes = []
    if apres is None:
        return [(a, None) for a in autres], notes
    nouvelles = [dict(a) for a in autres]
    for c in REPORTEES:
        if avant[c] != apres[c]:
            for a in nouvelles:
                if a[c] == avant[c]:
                    a[c] = apres[c]
            if any(a[c] != apres[c] for a in nouvelles):
                notes.append(
                    f"La colonne « {c} » était déjà différente sur une autre ligne de la pièce : cette ligne la garde."
                )
    if avant["compte"] != apres["compte"]:
        if any(a["compte"] == avant["compte"] for a in autres):
            notes.append(
                "Plusieurs lignes de la pièce portent ce compte : la colonne « contrepartie » des autres lignes n'est pas changée."
            )
        else:
            for a in nouvelles:
                if a["contrepartie"] == avant["compte"]:
                    a["contrepartie"] = apres["compte"]
    if avant["contrepartie"] != apres["contrepartie"]:
        notes.append("Le compte des autres lignes n'est pas changé : modifiez-le sur leur propre ligne si besoin.")
    if (avant["debit"], avant["credit"]) != (apres["debit"], apres["credit"]):
        if len(autres) > 1:
            notes.append(
                f"La pièce compte {len(autres) + 1} lignes : le nouveau montant n'est pas réparti sur les autres. Corrigez-les une par une pour que la pièce reste équilibrée."
            )
        elif (autres[0]["debit"], autres[0]["credit"]) != (avant["credit"], avant["debit"]):
            notes.append("Les deux lignes n'avaient pas le même montant : celui de la contrepartie n'est pas changé.")
        else:
            nouvelles[0] |= dict(debit=apres["credit"], credit=apres["debit"])
            if nouvelles[0]["tva"]:
                notes.append("La TVA notée sur la contrepartie n'est pas recalculée.")
    if avant["piece"] != apres["piece"]:
        notes.append("Le numéro de pièce n'est changé que sur cette ligne.")
    return [(a, n) for a, n in zip(autres, nouvelles) if n != a], notes


ATTACHEES = [  # ce qui n'a plus de sens quand toute la pièce est supprimée : table, condition, nom à montrer
    (
        "releve_ecart",
        "ligne IN (SELECT ligne FROM releve_lien WHERE ecriture IN ({ids}))",
        "l'écart accepté avec la banque",
    ),
    ("releve_lien", "ecriture IN ({ids})", "le rapprochement avec la banque"),
    ("arrondi", "ecriture IN ({ids})", "la mention « arrondi soldé »"),
    ("transfert", "ecriture IN ({ids})", "la mention « différence passée à l'acquéreur »"),
    ("avance_vente", "ecriture IN ({ids})", "la mention « avance remboursée par le syndicat » de la vente"),
    ("facture_eau", "ecriture IN ({ids})", "les m³ et l'abonnement de cette facture d'eau"),
    ("regularisation", "ecriture IN ({ids})", "la mention « sans opération bancaire »"),
    (
        "courriers",
        "appel IN (SELECT id FROM appel WHERE piece={piece})",
        "le suivi de ses courriers (les PDF restent dans le dossier « documents »)",
    ),
    ("appel_ligne", "appel IN (SELECT id FROM appel WHERE piece={piece})", "le détail de l'appel de fonds"),
    ("appel", "piece={piece}", "l'appel de fonds"),
    ("avance_lot", "piece={piece}", "les avances par lot de cette pièce"),
    ("facture", "piece={piece}", "le lien avec la facture jointe (le PDF reste dans le dossier « factures »)"),
]


def _attachees(db, e, ids):
    sql = dict(ids=",".join(map(str, ids)), piece="NULL" if e["piece"] is None else e["piece"])
    return [
        (t, r[0], nom)
        for t, ou, nom in ATTACHEES
        for r in db.execute(f"SELECT rowid FROM {t} WHERE {ou.format(**sql)}").fetchall()
    ]


def _avec_contrepartie(db, groupe, avant, apres, suivre):
    """Traite les autres lignes de l'opération, si l'utilisateur le veut.

    Renvoie les lignes touchées et ce qu'il faut lui montrer.
    """
    autres, note = contreparties(db, avant)
    prevues, notes = _reporter(avant, apres, autres) if autres else ([], [note] if note else [])
    rapprochees = {r[0] for r in db.execute("SELECT ecriture FROM releve_lien")} | {
        a["id"] for a, _ in prevues if a["releve"]
    }
    attachees = (
        _attachees(db, avant, [avant["id"], *(a["id"] for a, _ in prevues)]) if prevues and apres is None else []
    )
    for a, n in prevues:
        if a["id"] in rapprochees and (n is None or any(a[c] != n[c] for c in ("date", "debit", "credit"))):
            notes.append(
                f"La contrepartie du compte {a['compte']} ({m.euros(a['debit'] or a['credit'])} €) est rapprochée avec la banque"
                + ("." if n is None else " : vérifiez que l'opération bancaire correspond toujours.")
            )
    if attachees:
        notes.append(
            f"Avec la pièce entière, seront aussi retirés : {', '.join(dict.fromkeys(nom for _, _, nom in attachees))}."
        )
    touchees = []
    if suivre and prevues:
        for table, ident, _ in attachees:
            ancienne = modifications.rangee(db, table, ident)
            modifications.ecrire(db, table, ident, None)
            modifications.noter(db, groupe, table, ident, ancienne, None, modifications.UTILITAIRES)
            touchees.append((table, ancienne, None))
        for a, n in prevues:
            modifications.ecrire(db, "ecriture", a["id"], n)
            modifications.noter(db, groupe, "ecriture", a["id"], a, n, modifications.UTILITAIRES)
            touchees.append(("ecriture", a, n))
    return touchees, dict(
        lignes=[dict(avant=a, apres=n) for a, n in prevues], notes=notes, suivie=bool(suivre and prevues)
    )


def modifier(d, verifier):
    """d : table, action (ajouter, modifier, supprimer), ligne, valeurs, attendu (la ligne telle qu'elle était à l'écran), confirme,
    contrepartie (faire de même sur les autres lignes de la pièce)."""
    suite = {}

    def faire(db):
        table, action = _exiger(db, d["table"]), d["action"]
        if table in LECTURE_SEULE:
            raise Erreur("Cette table ne se modifie pas : elle garde l'historique.")
        ident = None if action == "ajouter" else int(d["ligne"])
        avant = None if ident is None else modifications.rangee(db, table, ident)
        if ident is not None and avant is None:
            raise Erreur("Cette ligne n'existe plus : rechargez la page.")
        if avant and any(k in avant and avant[k] != v for k, v in (d.get("attendu") or {}).items()):
            raise Erreur("Cette ligne a changé entre-temps : rechargez la page.")
        cols = {c["nom"]: c for c in _colonnes(db, table) if not c["calculee"]}
        if action == "supprimer":
            apres = None
        elif action in ("ajouter", "modifier"):
            if inconnues := set(d["valeurs"]) - set(cols):
                raise Erreur(f"Colonne inconnue : {', '.join(sorted(inconnues))}.")
            nouvelles = {k: v for k, v in d["valeurs"].items()}
            # Un numéro laissé vide est donné par la base, une autre colonne vide prend sa valeur habituelle.
            if action == "ajouter":
                nouvelles = {k: v for k, v in nouvelles.items() if v not in (None, "")}
            apres = (avant or {}) | {
                k: _convertir(cols[k], v, (avant or {}).get(k), action == "ajouter") for k, v in nouvelles.items()
            }
            if not apres:
                raise Erreur("Remplissez au moins une colonne.")
        else:
            raise Erreur("Action inconnue.")
        if any(x and _secrete(table, x) for x in (avant, apres)):
            raise Erreur("Un mot de passe ne se modifie que dans « Messagerie ».")
        if avant is not None and avant == apres:
            raise Erreur("Rien n'a changé.")
        nouveau = modifications.ecrire(db, table, ident, apres)
        if apres is not None:
            apres = modifications.rangee(db, table, nouveau)
        groupe, autres = modifications.nouveau_groupe(db), []
        modifications.noter(
            db, groupe, table, ident if apres is None else nouveau, avant, apres, modifications.UTILITAIRES
        )
        if table == "ecriture" and avant is not None:
            autres, suite["contrepartie"] = _avec_contrepartie(db, groupe, avant, apres, d.get("contrepartie") is True)
        return [(table, avant, apres), *autres]

    return _appliquer(d, faire, verifier) | suite


def annuler(d, verifier):
    return _appliquer(d, lambda db: modifications.annuler(db, int(d["groupe"])), verifier)
