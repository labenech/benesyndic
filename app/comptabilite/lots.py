"""Lots, tantièmes, clés de répartition et ventes."""

import json

from comptabilite.outils import Erreur, date_fr, date_valide, lignes, un

CLE_EAU = 199


CLES_EAU = (
    198,
    CLE_EAU,
)  # index et consommations d'eau en m³ : elles servent au calcul de fin d'exercice, ce ne sont pas des tantièmes


def lots_neutralises(db):
    """Lots appartenant au syndicat des copropriétaires : ni appelés, ni comptés dans les votes."""
    return {
        r["numero"]
        for r in lignes(
            db, "SELECT l.numero FROM lot l JOIN coproprietaire c ON c.numero=l.coproprietaire WHERE c.syndicat"
        )
    }


def poids_lots(db, cle, annee=None):
    """Tantièmes par lot ; pour la clé eau, la consommation relevée de l'exercice.

    Les lots du syndicat sont écartés, sauf dans un exercice clôturé dont la répartition est déjà faite.
    """
    if cle == CLE_EAU and annee and un(db, "SELECT 1 FROM releve_eau WHERE annee=?", annee):
        return {
            r["lot"]: r["nouveau"] - r["ancien"] for r in lignes(db, "SELECT * FROM releve_eau WHERE annee=?", annee)
        }
    if cle == CLE_EAU and annee and not un(db, "SELECT cloture_le FROM exercice WHERE annee=?", annee):
        raise Erreur(f"Les relevés d'eau {annee} ne sont pas saisis.")
    clos = annee and un(db, "SELECT cloture_le FROM exercice WHERE annee=?", annee)
    exclus = set() if clos else lots_neutralises(db)
    return {
        r["lot"]: r["valeur"]
        for r in lignes(db, "SELECT lot, valeur FROM tantieme WHERE cle=?", cle)
        if r["lot"] not in exclus
    }


def proprietaires(db, date="9999-12-31"):
    """Propriétaire de chaque lot à une date donnée (on remonte les ventes postérieures)."""
    p = {r["numero"]: r["coproprietaire"] for r in lignes(db, "SELECT numero, coproprietaire FROM lot")}
    for m in lignes(db, "SELECT * FROM mutation WHERE date>? ORDER BY date DESC, id DESC", date):
        p[m["lot"]] = m["vendeur"]
    return p


def vendre_lot(db, lot, acquereur, date):
    """Enregistre une vente : le lot change de propriétaire à cette date."""
    date_valide(date)
    vendeur = un(db, "SELECT coproprietaire FROM lot WHERE numero=?", lot)
    if vendeur is None:
        raise Erreur("Lot introuvable.")
    if not un(db, "SELECT 1 FROM coproprietaire WHERE numero=?", acquereur):
        raise Erreur("Acquéreur introuvable.")
    if vendeur == acquereur:
        raise Erreur("Ce copropriétaire possède déjà ce lot.")
    if (un(db, "SELECT max(date) FROM mutation WHERE lot=?", lot) or "") > date:
        raise Erreur("Une vente plus récente existe déjà pour ce lot.")
    db.execute("INSERT INTO mutation(date,lot,vendeur,acquereur) VALUES(?,?,?,?)", (date, lot, vendeur, acquereur))
    db.execute("UPDATE lot SET coproprietaire=? WHERE numero=?", (acquereur, lot))
    dater_vente(db, vendeur, acquereur, date)


def dater_vente(db, vendeur, acquereur, date):
    """L'acquéreur entre dans la copropriété ; le vendeur en sort s'il n'a plus aucun lot."""
    db.execute(
        """UPDATE coproprietaire SET entree=CASE WHEN entree='' OR sortie<>'' THEN ? ELSE entree END, sortie=''
        WHERE numero=? AND NOT syndicat""",
        (date, acquereur),
    )
    if not un(db, "SELECT 1 FROM lot WHERE coproprietaire=?", vendeur):
        db.execute("UPDATE coproprietaire SET sortie=? WHERE numero=?", (date, vendeur))


def annuler_vente(db, id):
    """Rend le lot au vendeur, si rien n'a encore été fait avec l'acquéreur."""
    v = db.execute("SELECT * FROM mutation WHERE id=?", (id,)).fetchone()
    if not v:
        raise Erreur("Vente introuvable.")
    if un(db, "SELECT 1 FROM mutation WHERE lot=? AND (date>? OR date=? AND id>?)", v["lot"], v["date"], v["date"], id):
        raise Erreur("Ce lot a été revendu depuis : annulez d'abord la vente la plus récente.")
    suites = [
        f"l'appel « {r['libelle']} » du {date_fr(r['date'])}"
        for r in lignes(
            db,
            """SELECT DISTINCT a.libelle, a.date FROM appel a JOIN appel_ligne l ON l.appel=a.id
        WHERE l.lot=? AND l.coproprietaire=? AND a.date>=? ORDER BY a.date""",
            v["lot"],
            v["acquereur"],
            v["date"],
        )
    ]
    suites += [
        f"la clôture {r['annee']}"
        for r in lignes(
            db, "SELECT annee FROM exercice WHERE fin>=? AND cloture_le IS NOT NULL ORDER BY annee", v["date"]
        )
    ]
    suites += [
        f"l'assemblée du {date_fr(r['date'])}"
        for r in lignes(db, "SELECT date FROM assemblee WHERE terminee_le<>'' AND date>=? ORDER BY date", v["date"])
    ]
    comptes = [un(db, "SELECT compte FROM coproprietaire WHERE numero=?", v[k]) for k in ("vendeur", "acquereur")]
    suites += [
        f"la différence de charges {r['annee']} passée à l'acquéreur"
        for r in lignes(
            db,
            """SELECT DISTINCT t.annee FROM transfert t JOIN ecriture a ON a.id=t.ecriture
        JOIN ecriture b ON b.piece=a.piece AND b.id<>a.id WHERE a.date>=? AND a.compte=? AND b.compte=?""",
            v["date"],
            *comptes,
        )
    ]
    if suites:
        raise Erreur(
            f"Cette vente ne peut plus être annulée, car elle a déjà servi : {', '.join(suites)}. Annulez d'abord ces opérations si c'est possible, ou corrigez seulement la date de la vente."
        )
    db.execute("DELETE FROM mutation WHERE id=?", (id,))
    db.execute("UPDATE lot SET coproprietaire=? WHERE numero=?", (v["vendeur"], v["lot"]))
    db.execute("UPDATE coproprietaire SET sortie='' WHERE numero=? AND sortie=?", (v["vendeur"], v["date"]))
    # L'acquéreur retrouve ses dates d'avant : celles de ses autres ventes, ou aucune.
    if not un(db, "SELECT 1 FROM lot WHERE coproprietaire=?", v["acquereur"]):
        entree, sortie = [
            un(db, f"SELECT max(date) FROM mutation WHERE {k}=?", v["acquereur"]) or ""
            for k in ("acquereur", "vendeur")
        ]
        db.execute(
            """UPDATE coproprietaire SET entree=CASE WHEN entree=? THEN ? ELSE entree END, sortie=? WHERE numero=?
            AND NOT syndicat""",
            (v["date"], entree, sortie, v["acquereur"]),
        )
    else:
        db.execute(
            """UPDATE coproprietaire SET entree=coalesce((SELECT min(date) FROM mutation WHERE acquereur=?), '')
            WHERE numero=? AND entree=? AND NOT syndicat""",
            (v["acquereur"], v["acquereur"], v["date"]),
        )


def corriger_date_vente(db, id, date):
    """Change la date d'une cession enregistrée ; les dates d'entrée et de sortie qui en venaient suivent."""
    date_valide(date)
    v = db.execute("SELECT * FROM mutation WHERE id=?", (id,)).fetchone()
    if not v:
        raise Erreur("Vente introuvable.")
    for a in lignes(db, "SELECT id, date FROM mutation WHERE lot=? AND id<>?", v["lot"], id):
        if (a["id"] < id and a["date"] > date) or (a["id"] > id and a["date"] < date):
            raise Erreur("Cette date ne respecte pas l'ordre des ventes de ce lot.")
    db.execute("UPDATE mutation SET date=? WHERE id=?", (date, id))
    db.execute("UPDATE coproprietaire SET entree=? WHERE numero=? AND entree=?", (date, v["acquereur"], v["date"]))
    dernier = un(db, "SELECT max(date) FROM mutation WHERE vendeur=?", v["vendeur"])
    db.execute("UPDATE coproprietaire SET sortie=? WHERE numero=? AND sortie=?", (dernier, v["vendeur"], v["date"]))


def cles(db):
    """Clés de répartition dans l'ordre choisi par l'utilisateur ; les nouvelles vont à la fin."""
    try:
        ordre = json.loads(un(db, "SELECT valeur FROM parametre WHERE nom='ordre_cles'") or "[]")
    except ValueError:
        ordre = []
    rang = {k: i for i, k in enumerate(ordre)}
    return sorted(lignes(db, "SELECT * FROM cle ORDER BY id"), key=lambda c: (rang.get(c["id"], len(rang)), c["id"]))


def deplacer_cle(db, ident, sens):
    """Monte ou descend une clé d'un rang. Seul l'ordre des listes change, pas les calculs."""
    ids = [c["id"] for c in cles(db) if c["id"] not in CLES_EAU]
    if ident not in ids:
        raise Erreur("Clé inconnue.")
    i = ids.index(ident)
    j = i + (1 if sens > 0 else -1)
    if 0 <= j < len(ids):
        ids[i], ids[j] = ids[j], ids[i]
    db.execute("INSERT OR REPLACE INTO parametre VALUES('ordre_cles',?)", (json.dumps(ids),))


def cle_generale(db, annee):
    """Clé des charges générales : celle de l'assurance dans le dernier budget, sinon la première clé avec des
    tantièmes.
    """
    return un(
        db, "SELECT cle FROM budget WHERE compte='616000' AND annee<=? ORDER BY annee DESC LIMIT 1", annee
    ) or next(
        (
            c["id"]
            for c in cles(db)
            if c["active"] and c["id"] not in CLES_EAU and any(poids_lots(db, c["id"]).values())
        ),
        None,
    )
