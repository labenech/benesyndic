"""Écritures comptables : enregistrer une pièce équilibrée, la supprimer, lire les mouvements d'un exercice."""

from comptabilite.outils import Erreur, aujourdhui, date_fr, euros, exiger_ouvert, lignes, reglage, un


def passer(db, date, journal, mouvements, reference=""):
    """Enregistre une pièce équilibrée. mouvements : dicts compte, contrepartie, cle, debit, credit, libelle."""
    exiger_ouvert(db, date)
    mouvements = [m for m in mouvements if m.get("debit") or m.get("credit")]
    if not mouvements:
        raise Erreur("Le montant doit être différent de zéro.")
    d, c = sum(m.get("debit", 0) for m in mouvements), sum(m.get("credit", 0) for m in mouvements)
    if d != c:
        raise Erreur(f"Pièce déséquilibrée : débit {euros(d)}, crédit {euros(c)}.")
    if not un(db, "SELECT 1 FROM journal WHERE code=?", journal):
        raise Erreur(f"Le journal {journal} n'existe pas.")
    piece = (un(db, "SELECT max(piece) FROM ecriture") or 0) + 1
    for m in mouvements:
        if not un(db, "SELECT 1 FROM compte WHERE numero=?", m["compte"]):
            raise Erreur(f"Le compte {m['compte']} n'existe pas dans le plan comptable.")
        if not (m.get("libelle") or "").strip():
            raise Erreur("Le libellé est obligatoire.")
        sans_tva = (
            journal != "RP"
            and m["compte"][:1] == "6"
            and un(db, "SELECT sans_tva FROM compte WHERE numero=?", m["compte"])
        )
        db.execute(
            """INSERT INTO ecriture(piece,date,journal,libelle,compte,contrepartie,cle,debit,credit,reference,tva)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                piece,
                date,
                journal,
                m["libelle"].strip(),
                m["compte"],
                m.get("contrepartie", ""),
                m.get("cle") or 0,
                m.get("debit", 0),
                m.get("credit", 0),
                reference,
                0 if sans_tva else None,
            ),
        )
    return piece


def exiger_cle(db, compte, cle):
    if compte[:1] in "67" and not un(db, "SELECT 1 FROM cle WHERE id=?", cle or 0):
        raise Erreur(f"Choisissez une clé de répartition pour le compte {compte}.")


def semblables(db, genre, tiers, montant, date, reference="", credit="", jours=20):
    """Opérations déjà saisies qui ressemblent à celle-ci : même compte et même sens, avec le même montant à une date proche ou la même référence.

    credit : pour une écriture libre (« od »), compte crédité en face de tiers, qui est alors le compte débité.
    """
    sens = "debit" if genre in ("paiement", "od") else "credit"
    ls = lignes(
        db,
        f"""SELECT piece, date, libelle, reference, {sens} montant, EXISTS(SELECT 1 FROM facture f WHERE f.piece=e.piece) facture FROM ecriture e
        WHERE compte=? AND {sens}>0 AND (?='' OR contrepartie=?) AND (({sens}=? AND abs(julianday(date)-julianday(?))<=?) OR (reference<>'' AND reference=?))
        ORDER BY abs(julianday(date)-julianday(?)), id LIMIT 5""",
        tiers,
        credit,
        credit,
        montant,
        date,
        jours,
        reference.strip(),
        date,
    )
    return ls


def virement(db, date, journal, libelle, debit, credit, montant, cle=0, reference=""):
    """Écriture simple : débite un compte, crédite l'autre."""
    if montant <= 0:
        raise Erreur("Le montant doit être positif.")
    if debit == credit:
        raise Erreur("Les deux comptes doivent être différents.")
    for c in (debit, credit):
        exiger_cle(db, c, cle)
    return passer(
        db,
        date,
        journal,
        [
            dict(compte=debit, contrepartie=credit, cle=cle, debit=montant, libelle=libelle),
            dict(compte=credit, contrepartie=debit, cle=cle, credit=montant, libelle=libelle),
        ],
        reference,
    )


def journal_banque(db, banque):
    """Journal d'un compte bancaire, ou à défaut le premier journal de banque."""
    return un(db, "SELECT code FROM journal WHERE compte_banque=?", banque) or un(
        db, "SELECT code FROM journal WHERE compte_banque IS NOT NULL"
    )


def supprimer_piece(db, piece):
    """Supprime une pièce et ce qui s'y rattache, si elle n'est ni clôturée ni rapprochée."""
    ls = lignes(db, "SELECT * FROM ecriture WHERE piece=?", piece)
    if not ls:
        raise Erreur("Pièce introuvable.")
    for l in ls:
        exiger_ouvert(db, l["date"])
        if l["releve"]:
            raise Erreur("Une ligne de cette pièce est rapprochée avec la banque : annulez d'abord le pointage.")
    for (a,) in db.execute("SELECT id FROM appel WHERE piece=?", (piece,)).fetchall():
        db.execute("DELETE FROM appel_ligne WHERE appel=?", (a,))
        db.execute("DELETE FROM appel WHERE id=?", (a,))
    db.execute("DELETE FROM avance_lot WHERE piece=?", (piece,))
    db.execute("DELETE FROM facture WHERE piece=?", (piece,))  # le PDF reste dans le dossier factures
    db.execute("DELETE FROM ecriture WHERE piece=?", (piece,))


def solde(db, compte, jusqu_au="9999-12-31"):
    return un(db, "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND date<=?", compte, jusqu_au)


def mouvements_exercice(db, ex, classe):
    """Charges (6) ou produits (7) de l'exercice, hors écritures de clôture (journal RP)."""
    return lignes(
        db,
        """SELECT e.*, c.libelle intitule, c.recuperable, c.deductible FROM ecriture e
        JOIN compte c ON c.numero=e.compte WHERE e.date BETWEEN ? AND ? AND e.journal<>'RP'
        AND substr(e.compte,1,1)=? ORDER BY e.cle, e.compte, e.date, e.id""",
        ex["debut"],
        ex["fin"],
        classe,
    )


LIBELLE_PRESCRIT = "Ancien solde prescrit, décision d'assemblée"


def propositions(db):
    """Corrections que l'application sait préparer. Rien n'est appliqué sans l'accord de l'utilisateur."""
    res, avances = [], reglage(db, "compte_avances")
    for e in lignes(
        db,
        """SELECT * FROM ecriture WHERE compte=? AND journal='RP' AND piece IS NULL AND abs(debit-credit)>100
        AND NOT EXISTS(SELECT 1 FROM approbation a JOIN exercice x ON x.annee=a.annee
        WHERE ecriture.date BETWEEN x.debut AND x.fin) ORDER BY date, id""",
        reglage(db, "compte_attente"),
    ):
        total = un(db, "SELECT sum(debit-credit) FROM ecriture")
        res.append(
            dict(
                code=f"attente:{e['id']}",
                titre=f"Retirer la ligne d'attente de {euros(abs(e['debit'] - e['credit']))} €",
                bouton="Retirer cette ligne",
                texte=f"Cette ligne du {date_fr(e['date'])}, « {e['libelle']} », n'a pas de contrepartie. Aucun copropriétaire, aucune charge et aucune banque n'est concerné. "
                f"Sur l'ensemble des exercices, l'écart entre débits et crédits passerait de {euros(total)} € à {euros(total - e['debit'] + e['credit'])} €.",
            )
        )
    ex = db.execute("SELECT * FROM exercice WHERE cloture_le IS NULL ORDER BY annee LIMIT 1").fetchone()
    if ex and un(db, "SELECT 1 FROM compte WHERE numero=?", avances):
        for c in lignes(
            db,
            """SELECT c.numero, c.nom_complet nom, c.compte, sum(e.credit-e.debit) m, max(e.date) dernier
            FROM coproprietaire c JOIN ecriture e ON e.compte=c.compte WHERE NOT c.syndicat
            AND NOT EXISTS(SELECT 1 FROM lot WHERE coproprietaire=c.numero) GROUP BY c.numero HAVING m>0
            AND dernier<? ORDER BY 1""",
            f"{ex['annee'] - 10}{ex['debut'][4:]}",
        ):
            res.append(
                dict(
                    code=f"prescrit:{c['numero']}",
                    titre=f"Solder le compte de {c['nom']} ({euros(c['m'])} € en sa faveur)",
                    bouton="Passer l'écriture",
                    texte=f"Ancien copropriétaire, aucun mouvement depuis le {date_fr(c['dernier'])}. L'écriture débite le compte {c['compte']} et crédite {avances} Avances de trésorerie de {euros(c['m'])} €, "
                    f"au {date_fr(min(aujourdhui(), ex['fin']))}. À n'appliquer que si l'assemblée générale l'a décidé.",
                )
            )
    return res


def appliquer_proposition(db, code, date=None):
    """Applique une correction. date : date souhaitée, si son exercice est encore ouvert."""
    if code not in {p["code"] for p in propositions(db)}:
        raise Erreur("Cette correction n'est plus à faire.")
    genre, ident = code.split(":")
    if genre == "attente":
        db.execute("DELETE FROM ecriture WHERE id=?", (int(ident),))
        return
    compte = un(db, "SELECT compte FROM coproprietaire WHERE numero=?", ident)
    debut, fin = db.execute(
        "SELECT debut, fin FROM exercice WHERE cloture_le IS NULL ORDER BY annee LIMIT 1"
    ).fetchone()
    date = date if date and debut <= date <= fin else max(debut, min(aujourdhui(), fin))
    virement(db, date, "OD", LIBELLE_PRESCRIT, compte, reglage(db, "compte_avances"), -solde(db, compte))
    return date
