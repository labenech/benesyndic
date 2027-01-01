"""Avance de trésorerie de chaque lot : un historique de montants, tenu à côté du compte d'avances sans jamais modifier la comptabilité.

L'avance d'un lot est la somme de ses lignes à la date voulue : appels, montants repris d'une autre gestion, écart réparti sur une clé.
Elle suit le lot quand il est vendu. Le total des lots doit être le solde du compte ; sinon l'écart est affiché.
"""

import metier as m
from metier import Erreur, lignes, un

APPEL, REPRISE, ECART = "appel", "reprise", "ecart"


def _compte(db):
    return m.reglage(db, "compte_avances")


def _dernier_mouvement(db, date):
    return un(db, "SELECT max(date) FROM ecriture WHERE compte=? AND date<=?", _compte(db), date) or date


def _ajouter(db, date, montants, origine, piece=None):
    """Ajoute un mouvement au détail des avances par lot."""
    db.executemany(
        "INSERT INTO avance_lot(lot,date,montant,origine,piece) VALUES(?,?,?,?,?)",
        [(l, date, v, origine, piece) for l, v in sorted(montants.items()) if v],
    )


def par_lot(db, date="9999-12-31"):
    """Avance de chaque lot à une date."""
    return {
        r["lot"]: r["v"]
        for r in lignes(db, "SELECT lot, sum(montant) v FROM avance_lot WHERE date<=? GROUP BY lot HAVING v<>0", date)
    }


def etat(db, date):
    """Avances par lot, et écart avec les comptes d'avances."""
    lots, solde = par_lot(db, date), -m.solde(db, _compte(db), date)
    return dict(
        compte=_compte(db),
        solde=solde,
        lots=lots,
        ecart=solde - sum(lots.values()),
        depuis=_dernier_mouvement(db, date),
        historique=lignes(
            db,
            """SELECT date, origine, piece, sum(montant) montant, count(*) lots FROM avance_lot WHERE date<=?
            GROUP BY date, origine, piece ORDER BY date DESC, id DESC""",
            date,
        ),
    )


def enregistrer(db, date, montants):
    """Fixe l'avance des lots donnés à cette date.

    Seule la différence avec le montant connu est ajoutée à l'historique.
    """
    m.date_valide(date)
    connus, avant = {r["numero"] for r in lignes(db, "SELECT numero FROM lot")}, par_lot(db, date)
    if not montants or not set(montants) <= connus:
        raise Erreur("Lot introuvable.")
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in montants.values()):
        raise Erreur("L'avance d'un lot est un montant positif ou nul.")
    _ajouter(db, date, {l: v - avant.get(l, 0) for l, v in montants.items()}, REPRISE)


def repartir_ecart(db, date, cle):
    """Répartit entre les lots, sur une clé, la différence entre le solde du compte et le total des lots."""
    e = etat(db, m.date_valide(date))
    if not e["ecart"]:
        raise Erreur("Le total des lots est déjà égal au solde du compte.")
    if cle in m.CLES_EAU:
        raise Erreur("Choisissez une clé qui a des tantièmes.")
    _ajouter(db, e["depuis"], m.repartir(e["ecart"], {k: x for k, x in m.poids_lots(db, cle).items() if x}), ECART)


def annuler(db, date, origine):
    """Retire une saisie ou une répartition. La part d'un appel ne s'enlève qu'en annulant l'appel."""
    if (
        origine not in (REPRISE, ECART)
        or not db.execute("DELETE FROM avance_lot WHERE date=? AND origine=?", (date, origine)).rowcount
    ):
        raise Erreur("Cette ligne ne peut pas être annulée ici.")


def appeler(db, piece, date, calcul):
    """Ajoute à chaque lot sa part d'un appel crédité sur le compte d'avances."""
    parts = {}
    for l in calcul:
        if l["compte"] == _compte(db):
            parts[l["lot"]] = parts.get(l["lot"], 0) + l["montant"]
    _ajouter(db, date, parts, APPEL, piece)


def rembourser(db, vente):
    """Écritures d'une vente quand le syndicat rembourse l'avance du lot au vendeur et la réclame à l'acquéreur.

    Le compte d'avances et l'avance du lot ne changent pas. Sans ces écritures, acheteur et vendeur s'arrangent entre eux.
    """
    v = db.execute("SELECT * FROM mutation WHERE id=?", (vente,)).fetchone()
    montant, compte = par_lot(db, v["date"]).get(v["lot"], 0), _compte(db)
    if montant <= 0:
        raise Erreur(f"L'avance du lot {v['lot']} n'est pas connue : enregistrez-la dans « États datés ».")
    comptes = {}
    for qui in ("vendeur", "acquereur"):
        c = db.execute("SELECT compte, syndicat FROM coproprietaire WHERE numero=?", (v[qui],)).fetchone()
        if c["syndicat"]:
            raise Erreur("Le syndicat est partie à cette vente : choisissez « Entre acheteur et vendeur ».")
        comptes[qui] = c["compte"]
    libelle = f"Avance de trésorerie du lot {v['lot']}, vente du {m.date_fr(v['date'])}"
    ligne = lambda c, face, **sens: dict(compte=c, contrepartie=face, libelle=libelle, **sens)
    piece = m.passer(
        db,
        v["date"],
        "OD",
        [
            ligne(compte, comptes["vendeur"], debit=montant),
            ligne(comptes["vendeur"], compte, credit=montant),
            ligne(comptes["acquereur"], compte, debit=montant),
            ligne(compte, comptes["acquereur"], credit=montant),
        ],
    )
    db.execute("INSERT INTO avance_vente SELECT id, ? FROM ecriture WHERE piece=?", (vente, piece))


def annuler_remboursement(db, vente):
    """Retire les écritures de l'avance d'une vente. Vrai s'il y en avait."""
    piece = un(
        db, "SELECT e.piece FROM avance_vente a JOIN ecriture e ON e.id=a.ecriture WHERE a.mutation=? LIMIT 1", vente
    )
    if piece:
        m.supprimer_piece(db, piece)
    return bool(piece)


def convertir(db):
    """La version 1.26 calculait l'avance d'après une règle : ses montants deviennent ceux des lots, puis la règle
    disparaît. Une seule fois, d'après le solde réel du compte.
    """
    p = {
        r["nom"]: r["valeur"]
        for r in lignes(db, "SELECT * FROM parametre WHERE nom IN ('avance_cle','avance_fixe','avance_fixe_cle')")
    }
    if not un(db, "SELECT 1 FROM parametre WHERE nom='avances_reprises'") and not un(db, "SELECT 1 FROM avance_lot"):
        if not p:
            return
        date = _dernier_mouvement(db, m.aujourdhui())
        solde, fixe, total = -m.solde(db, _compte(db), date), int(p.get("avance_fixe") or 0), {}
        for montant, cle in (
            (min(fixe, solde), p.get("avance_fixe_cle")),
            (solde - min(fixe, solde), p.get("avance_cle")),
        ):
            if solde <= 0 or montant and not cle:
                return  # rien à reprendre pour l'instant : la règle attend
            if not montant:
                continue
            for lot, v in m.repartir(montant, {k: x for k, x in m.poids_lots(db, int(cle)).items() if x}).items():
                total[lot] = total.get(lot, 0) + v
        _ajouter(db, date, total, REPRISE)
        for a in lignes(db, "SELECT * FROM appel WHERE date>? ORDER BY date, id", date):
            appeler(db, a["piece"], a["date"], lignes(db, "SELECT * FROM appel_ligne WHERE appel=?", a["id"]))
    # La clé du reste demeure : elle est proposée pour répartir un écart.
    db.execute("DELETE FROM parametre WHERE nom IN ('avance_fixe','avance_fixe_cle')")
    db.execute("INSERT OR REPLACE INTO parametre VALUES('avances_reprises','1')")
