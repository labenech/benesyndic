"""Mise à jour d'une base créée par une version précédente."""

import avances
import base
import configuration
import metier as m
from metier import lignes

ECHECS = {}  # {copropriété: messages}, montrés sur le tableau de bord jusqu'au prochain démarrage


def _dater_ventes(db):
    """Les ventes déjà enregistrées dans l'application donnent aussi les dates d'entrée et de sortie."""
    for v in lignes(db, "SELECT * FROM mutation ORDER BY date, id"):
        m.dater_vente(db, v["vendeur"], v["acquereur"], v["date"])


def _convertir_avances(db):
    """Avant la version 1.27, les avances étaient calculées par une règle : elles deviennent des montants par lot.

    Renvoie les messages à montrer si la conversion échoue. Elle est essayée à chaque démarrage.
    """
    db.execute("BEGIN")
    try:
        avances.convertir(db)
        db.execute("COMMIT")
        return []
    except Exception as e:  # la règle reste en place, l'application reste utilisable
        db.execute("ROLLBACK")
        print(f"Avances par lot non reprises : {e}")
        return [
            "Les avances de trésorerie de chaque lot n'ont pas pu être reprises de l'ancienne version. Vos écritures ne sont pas touchées. Vérifiez ces avances dans « États datés » avant d'établir un état daté. Un nouvel essai est fait à chaque démarrage."
        ]


def evoluer(db):
    """Fait évoluer une base créée par une version précédente, sans toucher aux saisies.

    Renvoie ce qui n'a pas pu être repris, en phrases à montrer.
    """
    avant, echecs = base.version(db), []
    if avant < len(base.MISES_A_JOUR):
        base.mettre_a_niveau(db)
        etapes = [lambda: m.reconstruire_appels(db)] if not avant else []
        if avant < 3:
            etapes.append(lambda: _dater_ventes(db))
        for etape in etapes:
            try:
                db.execute("BEGIN")
                etape()
                db.execute("COMMIT")
            except Exception as e:  # complément facultatif : l'application reste utilisable
                db.execute("ROLLBACK")
                print(f"Complément non repris : {e}")
                echecs.append(
                    "Un complément de la mise à jour n'a pas pu être repris. Vos écritures ne sont pas touchées."
                )
    return echecs + _convertir_avances(db)


def evoluer_et_signaler(db):
    """Comme evoluer, pour la copropriété ouverte : un échec est écrit dans la fenêtre noire et sur le tableau de bord."""
    ECHECS[base.copropriete()] = evoluer(db)
    for x in ECHECS[base.copropriete()]:
        print(x)


def mettre_a_jour():
    """Au démarrage : copie la base si elle doit changer, puis la met à niveau."""
    with base.connexion() as db:
        if base.version(db) < len(base.MISES_A_JOUR):
            print(
                f"Vos données vont être mises à jour. Une copie d'avant est dans {base.sauvegardes()} : {base.sauvegarder('avant-mise-a-jour')}"
            )
        evoluer_et_signaler(db)
        configuration.deplacer(db)
