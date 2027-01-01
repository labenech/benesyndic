"""Eau : gestion choisie, relevés des compteurs, prix du m³ et écritures de répartition."""

import collections
import json
import re

from comptabilite.ecritures import mouvements_exercice, passer, supprimer_piece
from comptabilite.lots import CLE_EAU, poids_lots
from comptabilite.outils import Erreur, euros, exiger_ouvert, lignes, reglage, repartir, un

GESTIONS_EAU = ("compteurs", "commune", "individuel")


def gestion_eau(db):
    """compteurs : relevés et répartis par le syndic ; commune : facture répartie aux tantièmes ; individuel : chacun paie son fournisseur.

    Sans choix enregistré, des compteurs déclarés disent qu'ils sont utilisés.
    """
    return un(db, "SELECT valeur FROM parametre WHERE nom='gestion_eau'") or (
        "compteurs"
        if un(db, "SELECT 1 FROM tantieme WHERE cle=?", CLE_EAU) or un(db, "SELECT 1 FROM releve_eau")
        else "commune"
    )


def choisir_gestion_eau(db, choix):
    """Change ce que l'application affiche pour l'eau. Aucune donnée n'est effacée."""
    if choix not in GESTIONS_EAU:
        raise Erreur("Mode de gestion de l'eau inconnu.")
    if choix != "compteurs":
        for ex in db.execute("SELECT * FROM exercice WHERE cloture_le IS NULL ORDER BY annee").fetchall():
            if eau_validee(db, ex):
                raise Erreur(
                    f"L'eau de {ex['annee']} est déjà répartie selon les compteurs. Annulez d'abord ses écritures dans « Relevés d'eau », ou attendez la clôture de l'exercice."
                )
    db.execute("INSERT OR REPLACE INTO parametre VALUES('gestion_eau',?)", (choix,))


def abonnement_separe(db):
    """Vrai si la copropriété répartit l'abonnement d'eau aux tantièmes. Par défaut, tout suit la consommation."""
    return un(db, "SELECT valeur FROM parametre WHERE nom='eau_abonnement'") == "tantiemes"


def abonnement_eau(db, annee):
    """Abonnement laissé aux tantièmes lors du relevé de l'exercice, en centimes par clé."""
    return {
        int(k): v
        for k, v in json.loads(
            un(db, "SELECT valeur FROM parametre WHERE nom=?", f"abonnement_eau_{annee}") or "{}"
        ).items()
    }


def factures_eau(db, ex):
    """Factures d'eau de l'exercice par clé, sans le virement vers les consommations individuelles."""
    return {
        r["cle"]: r["m"]
        for r in lignes(
            db,
            """SELECT cle, sum(debit-credit) m FROM ecriture WHERE compte=? AND date BETWEEN ? AND ?
            AND journal<>'RP' AND NOT (journal='OD' AND contrepartie=?) GROUP BY cle HAVING m<>0""",
            reglage(db, "compte_eau"),
            ex["debut"],
            ex["fin"],
            reglage(db, "compte_eau_indiv"),
        )
    }


def releves_eau(db, annee):
    """{lot: relevé avec sa consommation en m³}."""
    return {
        r["lot"]: r | dict(conso=round(r["nouveau"] - r["ancien"], 3))
        for r in lignes(db, "SELECT lot, ancien, nouveau FROM releve_eau WHERE annee=? ORDER BY lot", annee)
    }


def eau_validee(db, ex):
    """Vrai si les écritures qui passent l'eau sur la clé des consommations existent dans l'exercice."""
    return bool(
        un(
            db,
            "SELECT 1 FROM ecriture WHERE compte=? AND journal='OD' AND contrepartie=? AND date BETWEEN ? AND ?",
            reglage(db, "compte_eau_indiv"),
            reglage(db, "compte_eau"),
            ex["debut"],
            ex["fin"],
        )
    )


def calculer_eau(db, ex, releves, choix):
    """Prix du m³ et partage des factures d'eau entre les compteurs et la clé commune. N'enregistre rien.

    choix : mode      "tout" (tout selon les compteurs) ou "commun" (une part reste sur la clé commune) ;
            montant   payé pour l'année, abonnement compris, ou None pour le total des factures ;
            m3        consommation facturée, qui donne le prix au m³ en mode "commun", ou None pour celle des factures ;
            abonnement {clé: centimes} réparti à part, aux tantièmes ;
            commun    part laissée sur la clé commune, ou None pour celle qui est proposée.
    Le montant des compteurs, l'abonnement et la part commune font toujours exactement le total des factures.
    """
    par_cle = {k: v for k, v in factures_eau(db, ex).items() if k != CLE_EAU}
    if par_cle.pop(0, 0):
        raise Erreur("Une facture d'eau n'a pas de clé de répartition : complétez-la d'abord.")
    factures, abonnement = sum(par_cle.values()), {k: v for k, v in (choix.get("abonnement") or {}).items() if v}
    if factures <= 0:
        raise Erreur(f"Aucune facture d'eau à répartir en {ex['annee']} sur le compte {reglage(db, 'compte_eau')}.")
    if any(not 0 < v <= par_cle.get(k, 0) for k, v in abonnement.items()):
        raise Erreur("L'abonnement ne peut pas dépasser le montant des factures d'eau.")
    for r in releves:
        if r["nouveau"] < r["ancien"]:
            raise Erreur(f"Lot {r['lot']} : le nouvel index est inférieur à l'ancien.")
    m3 = choix.get("m3")
    if m3 is None:
        m3 = m3_factures(db, ex)
    mode, consommation = choix.get("mode") or "tout", round(sum(r["nouveau"] - r["ancien"] for r in releves), 3)
    if mode not in ("tout", "commun"):
        raise Erreur("Mode de répartition inconnu.")
    if consommation <= 0:
        raise Erreur("La consommation totale est nulle.")
    if m3 < 0:
        raise Erreur("La consommation facturée ne peut pas être négative.")
    montant = factures if choix.get("montant") is None else choix["montant"]
    fixe = sum(abonnement.values())
    a_partager, base = factures - fixe, montant - fixe  # ce qui est en comptabilité, et ce qui sert au prix
    if base <= 0:
        raise Erreur("Le montant de l'année doit être supérieur à l'abonnement.")
    if mode == "commun" and not m3:
        raise Erreur("Indiquez les m³ facturés : ils donnent le prix du m³.")
    # Compteurs au-dessus de la facture : rien n'est proposé en commun, et le prix se calcule sur le montant total.
    individuel = round(base * consommation / m3) if mode == "commun" and consommation < m3 else base
    propose = max(a_partager - individuel, 0)
    commun = propose if choix.get("commun") is None or mode == "tout" else choix["commun"]
    if mode == "tout" and base > a_partager:
        raise Erreur(f"Le montant de l'année dépasse les factures enregistrées ({euros(factures)} €).")
    if not 0 <= commun < a_partager:
        raise Erreur("La part commune doit être inférieure au montant des factures d'eau.")
    individuel = a_partager - commun
    # La part commune reste sur la clé de chaque facture, au prorata s'il y en a plusieurs.
    reste = {k: v - abonnement.get(k, 0) for k, v in par_cle.items()}
    communs = (
        {k: v for k, v in repartir(commun, {k: v for k, v in reste.items() if v > 0}).items() if v} if commun else {}
    )
    return dict(
        mode=mode,
        montant=montant,
        m3=m3,
        factures=factures,
        par_cle=par_cle,
        abonnement=abonnement,
        consommation=consommation,
        individuel=individuel,
        commun=commun,
        communs=communs,
        propose=propose,
        prix_facture=base / 100 / m3 if m3 else None,
        prix_complet=montant / 100 / m3 if m3 else None,
        prix=individuel / 100 / consommation,
        parts=repartir(
            individuel, {r["lot"]: r["nouveau"] - r["ancien"] for r in releves if r["nouveau"] > r["ancien"]}
        ),
    )


def lots_compteurs(db):
    """Lots déclarés avec un compteur d'eau individuel."""
    return [r["lot"] for r in lignes(db, "SELECT lot FROM tantieme WHERE cle=? ORDER BY lot", CLE_EAU)]


def noter_index(db, annee, lot, ancien, nouveau):
    """Garde un index dès qu'il est tapé, même si les autres ou la facture manquent. nouveau : None s'il manque encore."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    exiger_ouvert(db, ex["fin"])
    if eau_validee(db, ex):
        raise Erreur("Les écritures de l'eau sont déjà validées : annulez-les d'abord.")
    if lot not in lots_compteurs(db) and lot not in releves_eau(db, annee):
        raise Erreur("Ce lot n'a pas de compteur d'eau individuel.")
    db.execute("INSERT OR REPLACE INTO index_eau VALUES(?,?,?,?)", (annee, lot, ancien, nouveau))


def index_eau(db, annee):
    """État des relevés : index validés, remplacés par ceux qui ont été tapés depuis, lots sans relevé, et « valide » si tout est validé."""
    valides, lots = releves_eau(db, annee), lots_compteurs(db)
    notes = {r["lot"]: r for r in lignes(db, "SELECT lot, ancien, nouveau FROM index_eau WHERE annee=?", annee)}
    index = {k: v for k, v in (valides | notes).items() if not lots or k in lots}
    return dict(
        index=index,
        manquants=[l for l in lots or valides if index.get(l, {}).get("nouveau") is None],
        valide=bool(valides) and not notes and (not lots or set(lots) == set(valides)),
    )


def manque_eau(db, ex):
    """Ce qu'il reste à faire pour répartir l'eau selon les compteurs, ou rien. Pour le rappel de fin d'exercice."""
    if gestion_eau(db) != "compteurs" or eau_validee(db, ex):
        return ""
    if not lots_compteurs(db) and not releves_eau(db, ex["annee"]):
        return "indiquez les lots équipés d'un compteur dans « Lots et tantièmes »"
    e, facture = index_eau(db, ex["annee"]), any(v > 0 for v in factures_eau(db, ex).values())
    n, suite = len(e["manquants"]), [] if facture else ["la facture d'eau n'est pas enregistrée"]
    if not e["index"] or n and n == len(lots_compteurs(db)):
        suite.append("aucun compteur n'est relevé")
    elif n:
        suite.append(f"il manque le relevé {'des lots' if n > 1 else 'du lot'} {', '.join(map(str, e['manquants']))}")
    elif facture:
        suite.append("validez les écritures" if e["valide"] else "validez les consommations, puis les écritures")
    return " et ".join(suite)


def enregistrer_eau(db, annee, releves, choix=None):
    """Valide les index et le mode de calcul. Aucune écriture n'est passée."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    exiger_ouvert(db, ex["fin"])
    if eau_validee(db, ex):
        raise Erreur("Les écritures de l'eau sont déjà validées : annulez-les d'abord.")
    c = calculer_eau(db, ex, releves, choix or {})
    db.execute("DELETE FROM releve_eau WHERE annee=?", (annee,))
    db.execute("DELETE FROM index_eau WHERE annee=?", (annee,))
    db.executemany(
        "INSERT INTO releve_eau VALUES(?,?,?,?)", [(annee, r["lot"], r["ancien"], r["nouveau"]) for r in releves]
    )
    # Une part tapée à la main est gardée telle quelle.
    commun = None if c["mode"] == "tout" or c["commun"] == c["propose"] else c["commun"]
    montant = None if c["montant"] == c["factures"] else c["montant"]  # sinon, il suit les factures
    db.execute(
        "INSERT OR REPLACE INTO eau VALUES(?,?,?,?,?,?,NULL)",
        (
            annee,
            c["mode"],
            montant,
            None if c["m3"] == m3_factures(db, ex) else c["m3"],
            commun,
            json.dumps(c["abonnement"]),
        ),
    )
    return c


def choix_eau(db, annee):
    """Mode de calcul enregistré pour une année, ou None."""
    r = db.execute("SELECT * FROM eau WHERE annee=?", (annee,)).fetchone()
    return (
        dict(r)
        | dict(
            abonnement={int(k): v for k, v in json.loads(r["abonnement"]).items()},
            communs={int(k): v for k, v in json.loads(r["communs"] or "{}").items()},
        )
        if r
        else None
    )


def ecritures_eau(db, ex):
    """Écritures qui passeront l'eau des compteurs de la clé des factures à celle des consommations, et leur calcul."""
    releves, choix = releves_eau(db, ex["annee"]), choix_eau(db, ex["annee"])
    if not releves or not choix or un(db, "SELECT 1 FROM index_eau WHERE annee=?", ex["annee"]):
        raise Erreur("Validez d'abord les consommations.")
    c, compte_eau, individuel, lib = (
        calculer_eau(db, ex, list(releves.values()), choix),
        reglage(db, "compte_eau"),
        reglage(db, "compte_eau_indiv"),
        "Consommation individuelle d'eau",
    )
    mouv = []
    for cle, v in sorted(c["par_cle"].items()):
        v -= c["abonnement"].get(cle, 0) + c["communs"].get(cle, 0)
        if v:
            mouv.append(
                dict(
                    compte=compte_eau, contrepartie=individuel, cle=cle, debit=max(-v, 0), credit=max(v, 0), libelle=lib
                )
            )
    return (
        mouv
        + [dict(compte=individuel, contrepartie=compte_eau, cle=CLE_EAU, debit=c["individuel"], credit=0, libelle=lib)],
        c,
    )


def valider_eau(db, annee):
    """Passe les écritures montrées à l'utilisateur."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    if eau_validee(db, ex):
        raise Erreur("Les écritures de l'eau sont déjà validées.")
    mouv, c = ecritures_eau(db, ex)
    passer(db, ex["fin"], "OD", mouv)
    db.execute("UPDATE eau SET communs=? WHERE annee=?", (json.dumps(c["communs"]), annee))
    if c["abonnement"]:
        db.execute(
            "INSERT OR REPLACE INTO parametre VALUES(?,?)", (f"abonnement_eau_{annee}", json.dumps(c["abonnement"]))
        )
    return c["individuel"]


def annuler_eau(db, annee):
    """Retire les écritures de l'eau. Les index et le mode de calcul restent."""
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (annee,)).fetchone()
    if not ex or not eau_validee(db, ex):
        raise Erreur("Aucune écriture d'eau à annuler.")
    exiger_ouvert(db, ex["fin"])
    for (p,) in db.execute(
        """SELECT DISTINCT piece FROM ecriture WHERE compte=? AND contrepartie=? AND journal='OD'
        AND piece IS NOT NULL AND date BETWEEN ? AND ?""",
        (reglage(db, "compte_eau_indiv"), reglage(db, "compte_eau"), ex["debut"], ex["fin"]),
    ).fetchall():
        supprimer_piece(db, p)
    # Une année validée avant la version 1.32 n'a pas de mode enregistré : tout suivait les compteurs, sauf l'abonnement.
    db.execute(
        "INSERT OR IGNORE INTO eau VALUES(?,'tout',NULL,NULL,NULL,?,NULL)",
        (annee, json.dumps(abonnement_eau(db, annee))),
    )
    db.execute("UPDATE eau SET communs=NULL WHERE annee=?", (annee,))
    db.execute("DELETE FROM parametre WHERE nom=?", (f"abonnement_eau_{annee}",))


def m3_du_libelle(libelle):
    """m³ écrits dans le libellé d'une facture, par exemple « Eau 72 m3 », ou None."""
    r = re.search(r"(\d+(?:[.,]\d+)?)\s*m(?:3|³)", libelle or "", re.I)
    return float(r[1].replace(",", ".")) if r else None


def details_factures_eau(db, ex):
    """Factures d'eau de l'exercice, avec leurs m³ et leur abonnement s'ils sont connus."""
    connus = {r["ecriture"]: r for r in lignes(db, "SELECT * FROM facture_eau")}
    res = []
    for e in mouvements_exercice(db, ex, "6"):
        if e["compte"] == reglage(db, "compte_eau") and not est_transfert_eau(db, e):
            c = connus.get(e["id"], {})
            lu = None if c.get("m3") is not None else m3_du_libelle(e["libelle"])
            res.append(
                dict(
                    id=e["id"],
                    date=e["date"],
                    libelle=e["libelle"],
                    cle=e["cle"],
                    montant=e["debit"] - e["credit"],
                    m3=c.get("m3") if lu is None else lu,
                    lu=lu is not None,
                    abonnement=c.get("abonnement"),
                )
            )
    return res


def m3_factures(db, ex):
    """Total des m³ connus sur les factures de l'exercice."""
    return round(sum(f["m3"] or 0 for f in details_factures_eau(db, ex)), 3)


def noter_facture_eau(db, ident, m3, abonnement):
    """m³ et abonnement d'une facture d'eau, facultatifs. Aucun compte ne change."""
    e = db.execute("SELECT * FROM ecriture WHERE id=? AND compte=?", (ident, reglage(db, "compte_eau"))).fetchone()
    if not e or est_transfert_eau(db, e):
        raise Erreur("Cette ligne n'est pas une facture d'eau.")
    if m3 is not None and m3 < 0:
        raise Erreur("Les m³ ne peuvent pas être négatifs.")
    if abonnement is not None and not 0 <= abonnement <= abs(e["debit"] - e["credit"]):
        raise Erreur("L'abonnement ne peut pas dépasser le montant de la facture.")
    db.execute("DELETE FROM facture_eau WHERE ecriture=?", (ident,))
    if m3 is not None or abonnement is not None:
        db.execute("INSERT INTO facture_eau VALUES(?,?,?)", (ident, m3, abonnement))


def repartition_eau(db, ex):
    """Relevés, factures et part de chaque lot, une fois les relevés validés.

    Mêmes calculs que la répartition des charges.
    """
    annee, compte_eau, individuel = ex["annee"], reglage(db, "compte_eau"), reglage(db, "compte_eau_indiv")
    releves, choix = releves_eau(db, annee), choix_eau(db, annee)
    if not releves:
        raise Erreur(f"Les relevés d'eau {annee} ne sont pas validés.")
    if not ex["cloture_le"] and not eau_validee(db, ex):
        raise Erreur(f"Les écritures de l'eau {annee} ne sont pas encore validées.")
    es = [e for e in mouvements_exercice(db, ex, "6")]
    montant = sum(e["debit"] - e["credit"] for e in es if e["compte"] == individuel and e["cle"] == CLE_EAU)
    abonnement, communs = abonnement_eau(db, annee), choix["communs"] if choix else {}

    def aux_tantiemes(sommes):
        parts = collections.defaultdict(int)
        for cle, somme in sommes.items():
            for lot, v in repartir(somme, {k: v for k, v in poids_lots(db, cle, annee).items() if v}).items():
                parts[lot] += v
        return dict(parts)

    return dict(
        releves=releves,
        consommation=round(sum(r["conso"] for r in releves.values()), 3),
        parts=repartir(montant, {k: r["conso"] for k, r in releves.items() if r["conso"]}),
        abonnement=abonnement,
        parts_abonnement=aux_tantiemes(abonnement),
        communs=communs,
        parts_communes=aux_tantiemes(communs),
        choix=choix,
        factures=[e for e in es if e["compte"] == compte_eau and not est_transfert_eau(db, e)],
        fournisseurs={r["compte"]: r["nom"] for r in lignes(db, "SELECT compte, nom FROM fournisseur")},
    )


def est_transfert_eau(db, e):
    """Virement des factures d'eau vers les consommations individuelles : ce n'est pas une dépense de plus."""
    return {e["compte"], e["contrepartie"]} == {reglage(db, "compte_eau"), reglage(db, "compte_eau_indiv")}
