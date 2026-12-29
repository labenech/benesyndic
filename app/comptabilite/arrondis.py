"""Arrondis : soldés avant la répartition, pour ne plus passer d'une année à l'autre."""

from comptabilite.ecritures import passer
from comptabilite.lots import cle_generale
from comptabilite.outils import Erreur, exiger_ouvert, lignes, reglage, un

PRODUIT_ARRONDI, CHARGE_ARRONDI = ("718000", "Produits exceptionnels"), ("678000", "Charges exceptionnelles")


SEUIL_ARRONDI, SEUIL_MAXI = 100, 1000  # par compte, en centimes


def arrondis(db, annee):
    """Petits écarts à solder au dernier jour de l'exercice, et écritures déjà passées pour cela."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    seuil, attente, fin = (
        int(un(db, "SELECT valeur FROM parametre WHERE nom='seuil_arrondis'") or SEUIL_ARRONDI),
        reglage(db, "compte_attente"),
        ex["fin"],
    )
    res = dict(
        annee=annee,
        seuil=seuil,
        cle=cle_generale(db, annee),
        comptes=[],
        desequilibre=0,
        trop_grand=0,
        faites=lignes(
            db, "SELECT * FROM ecriture WHERE id IN (SELECT ecriture FROM arrondi WHERE annee=?) ORDER BY id", annee
        ),
    )
    res["possible"] = not ex["cloture_le"] and not un(
        db, "SELECT 1 FROM exercice WHERE annee<? AND cloture_le IS NULL", annee
    )
    if not res["possible"]:
        return res
    ecart = un(db, "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE date<=?", fin)
    res["desequilibre" if abs(ecart) <= seuil else "trop_grand"] = ecart
    for r in lignes(
        db,
        """SELECT e.compte, c.libelle, sum(e.debit-e.credit) solde FROM ecriture e
        JOIN compte c ON c.numero=e.compte WHERE e.date<=?
        AND (e.compte=? OR e.compte LIKE '40%' OR e.compte LIKE '45%') GROUP BY e.compte
        ORDER BY e.compte<>?, e.compte""",
        fin,
        attente,
        attente,
    ):
        r["solde"] -= res["desequilibre"] if r["compte"] == attente else 0  # après la ligne qui rétablit l'équilibre
        if 0 < abs(r["solde"]) <= seuil:
            res["comptes"].append(r | dict(propose=r["compte"] == attente))
    return res


def ecritures_arrondis(db, annee, comptes):
    """Écritures qui soldent les arrondis choisis : [(équilibrée, lignes)]. comptes : numéros à solder ; "" pour le
    déséquilibre.
    """
    a, attente, res = arrondis(db, annee), reglage(db, "compte_attente"), []
    if not a["possible"]:
        raise Erreur("Les arrondis se soldent dans le plus ancien exercice ouvert.")
    connus = {c["compte"]: c["solde"] for c in a["comptes"]}
    if not comptes or set(comptes) - {*connus, ""} or "" in comptes and not a["desequilibre"]:
        raise Erreur("Les arrondis ont changé : affichez à nouveau les écritures.")
    if a["desequilibre"] and attente in comptes and "" not in comptes:
        raise Erreur("Le compte d'attente se solde après la ligne qui rétablit l'équilibre : gardez les deux.")
    ligne = lambda compte, contre, cle, v, lib: dict(
        compte=compte, contrepartie=contre, cle=cle, debit=max(v, 0), credit=max(-v, 0), libelle=lib
    )
    if "" in comptes:
        res.append((False, [ligne(attente, "", 0, -a["desequilibre"], "Arrondis des années précédentes")]))
    if any(comptes) and not a["cle"]:
        raise Erreur("Aucune clé de répartition n'a de tantièmes : les arrondis ne peuvent pas être répartis.")
    for c in (c for c in connus if c in comptes):
        v = connus[c]
        contre = (CHARGE_ARRONDI if v > 0 else PRODUIT_ARRONDI)[0]
        res.append((True, [ligne(c, contre, 0, -v, "Arrondi soldé"), ligne(contre, c, a["cle"], v, "Arrondi soldé")]))
    return res


def passer_arrondis(db, annee, comptes):
    """Enregistre les écritures d'arrondi choisies."""
    if arrondis(db, annee)["faites"]:
        raise Erreur("Les arrondis de cet exercice sont déjà soldés : annulez d'abord les écritures.")
    fin, avant = un(db, "SELECT fin FROM exercice WHERE annee=?", annee), un(
        db, "SELECT coalesce(max(id),0) FROM ecriture"
    )
    for equilibree, ls in ecritures_arrondis(db, annee, comptes):
        for l in ls:
            for numero, libelle in (PRODUIT_ARRONDI, CHARGE_ARRONDI):
                if l["compte"] == numero:
                    db.execute("INSERT OR IGNORE INTO compte(numero,libelle) VALUES(?,?)", (numero, libelle))
        if equilibree:
            passer(db, fin, "OD", ls)
        else:  # l'écart vient de lignes sans contrepartie : celle qui les compense n'en a pas non plus
            l = ls[0]
            db.execute(
                "INSERT INTO ecriture(date,journal,libelle,compte,debit,credit) VALUES(?,'OD',?,?,?,?)",
                (fin, l["libelle"], l["compte"], l["debit"], l["credit"]),
            )
    db.execute("INSERT INTO arrondi SELECT id, ? FROM ecriture WHERE id>?", (annee, avant))


def annuler_arrondis(db, annee):
    """Retire les écritures d'arrondi de l'exercice."""
    exiger_ouvert(db, un(db, "SELECT fin FROM exercice WHERE annee=?", annee))
    if not db.execute(
        "DELETE FROM ecriture WHERE id IN (SELECT ecriture FROM arrondi WHERE annee=?)", (annee,)
    ).rowcount:
        raise Erreur("Aucune écriture d'arrondi à annuler.")
