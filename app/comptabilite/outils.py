"""Fonctions employées par toutes les règles : lecture de la base, dates, montants, répartition au centime."""

import datetime
import math


class Erreur(Exception):
    """Refus expliqué à l'utilisateur."""


# Comptes employés par l'application quand la page Réglages n'en indique pas d'autres.
COMPTES = dict(
    compte_appel="701001",
    compte_fonds="105000",
    compte_avances="103100",
    compte_attente="472000",
    compte_eau="601000",
    compte_eau_indiv="601001",
    compte_interets="716000",
)


def reglage(db, nom):
    """Numéro de compte choisi dans les réglages, ou celui du plan comptable habituel."""
    return un(db, "SELECT valeur FROM parametre WHERE nom=? AND valeur<>''", nom) or COMPTES[nom]


def horloge():
    """Date du PC. Les tests remplacent cette seule fonction pour se placer à une autre date."""
    return datetime.date.today().isoformat()


def aujourdhui():
    return horloge()


def lignes(db, sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


def un(db, sql, *args):
    r = db.execute(sql, args).fetchone()
    return r[0] if r else None


def euros(c):
    s = f"{abs(c) // 100:,}".replace(",", " ") + f",{abs(c) % 100:02d}"
    return "-" + s if c < 0 else s


def date_valide(d):
    """Renvoie la date si elle existe au calendrier, au format 2030-12-31."""
    try:
        ok = datetime.date.fromisoformat(d or "").isoformat() == d
    except (ValueError, TypeError):
        ok = False
    if not ok:
        raise Erreur("La date n'est pas valide.")
    return d


def date_fr(d):
    return "/".join(reversed(d.split("-")))


def repartir(montant, poids):
    """Répartit un montant selon des poids {k: poids} ; la somme tombe toujours juste.

    Les centimes restants vont aux plus fortes décimales (méthode du plus fort reste).
    """
    total = sum(poids.values())
    if total <= 0:
        raise Erreur("Répartition impossible : aucun tantième pour cette clé.")
    signe, reste = (-1 if montant < 0 else 1), abs(montant)
    exact = {k: abs(montant) * p / total for k, p in poids.items()}
    parts = {k: math.floor(v + 1e-9) for k, v in exact.items()}
    reste -= sum(parts.values())
    for k in sorted(exact, key=lambda k: (parts[k] - exact[k], str(k)))[:reste]:
        parts[k] += 1
    return {k: signe * v for k, v in parts.items()}


def fin_exercice(debut):
    """Dernier jour d'un exercice de douze mois."""
    d = datetime.date.fromisoformat(debut)
    return (d.replace(year=d.year + 1) - datetime.timedelta(days=1)).isoformat()


def lendemain(date):
    return (datetime.date.fromisoformat(date) + datetime.timedelta(days=1)).isoformat()


def date_situation(db):
    """Date à laquelle montrer les soldes : aujourd'hui, ou la fin d'un exercice clôturé un peu avant son terme,
    pour en compter la répartition.
    """
    return max(
        aujourdhui(),
        un(
            db,
            "SELECT max(x.fin) FROM exercice x JOIN cloture_solde s ON s.annee=x.annee WHERE x.cloture_le IS NOT NULL",
        )
        or "",
    )


def calendrier(db, annee):
    """Part du budget appelée chaque mois de cet exercice : {mois: pourcentage}.

    Vide tant que le calendrier de l'année n'est pas défini.
    """
    return {
        r["mois"]: r["pourcent"]
        for r in lignes(db, "SELECT * FROM echeance WHERE annee=? AND pourcent>0 ORDER BY mois", annee)
    }


def rang_mois(ex, mois):
    """Position d'un mois dans l'exercice, de 0 à 11 : l'exercice ne commence pas toujours en janvier."""
    return (mois - int(ex["debut"][5:7])) % 12


def exercice_de(db, date):
    """Exercice qui contient cette date."""
    r = db.execute("SELECT * FROM exercice WHERE ? BETWEEN debut AND fin", (date,)).fetchone()
    if not r:
        raise Erreur(f"Aucun exercice ne contient la date {date}.")
    return r


def exiger_ouvert(db, date):
    """Exercice de cette date, ou une erreur s'il est clôturé."""
    ex = exercice_de(db, date_valide(date))
    if ex["cloture_le"]:
        suite = ""
        if un(db, "SELECT 1 FROM cloture_solde WHERE annee=?", ex["annee"]):
            suite = f" Datez l'opération du {date_fr(lendemain(ex['fin']))} ou après, ou annulez d'abord la clôture dans « Répartition et clôture »."
        raise Erreur(
            f"L'exercice {ex['annee']} est clôturé : aucune écriture ne peut y être ajoutée ou modifiée.{suite}"
        )
    return ex
