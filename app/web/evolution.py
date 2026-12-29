"""Mise à jour d'une base créée par une version précédente."""

import avances
import base
import configuration
import metier as m
from metier import lignes


def _dater_ventes(db):
    """Les ventes déjà enregistrées dans l'application donnent aussi les dates d'entrée et de sortie."""
    for v in lignes(db, "SELECT * FROM mutation ORDER BY date, id"):
        m.dater_vente(db, v["vendeur"], v["acquereur"], v["date"])


def _convertir_avances(db):
    """Avant la version 1.27, les avances étaient calculées par une règle : elles deviennent des montants par lot."""
    db.execute("BEGIN")
    try:
        avances.convertir(db)
        db.execute("COMMIT")
    except Exception as e:  # la règle reste en place, l'application reste utilisable
        db.execute("ROLLBACK")
        print(f"Avances par lot non reprises : {e}")


def evoluer(db):
    """Fait évoluer une base créée par une version précédente, sans toucher aux saisies."""
    avant = base.version(db)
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
    _convertir_avances(db)


def mettre_a_jour():
    """Au démarrage : copie la base si elle doit changer, puis la met à niveau."""
    with base.connexion() as db:
        if base.version(db) < len(base.MISES_A_JOUR):
            print(
                f"Vos données vont être mises à jour. Une copie d'avant est dans {base.sauvegardes()} : {base.sauvegarder('avant-mise-a-jour')}"
            )
        evoluer(db)
        configuration.deplacer(db)
