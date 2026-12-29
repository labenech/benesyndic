"""Création, reprise et remplacement d'une copropriété entière."""

import os

import base
import creation
import restauration
import utilitaires
from metier import Erreur, un
from web.evolution import evoluer, evoluer_et_signaler
from web.lectures import verifier_lecture


def ajouter_copropriete(nom, d):
    """Crée une copropriété dans un nouveau dossier, sans toucher aux autres."""
    base.choisir(base.nouvelle())
    if nom == "apercu_sauvegarde":
        return restauration.apercu(d, evoluer)
    if nom not in ("creer", "essai", "restaurer"):
        raise Erreur("Créez d'abord votre copropriété.")
    dossier, neuf = base.dossier(), not os.path.isdir(base.dossier())
    os.makedirs(dossier, exist_ok=True)
    try:
        if nom == "restaurer":
            r = restauration.restaurer(d, evoluer_et_signaler)
        else:
            r = creation.creer(d, base.fichier()) if nom == "creer" else creation.creer_exemple(base.fichier())
    except BaseException:
        if neuf and not os.listdir(dossier):
            os.rmdir(dossier)
        raise
    return (r or {}) | dict(copropriete=base.copropriete())


def apercu_sauvegarde(d):
    """Contenu d'une sauvegarde, avant de la recharger."""
    return restauration.apercu(d, evoluer)


def restaurer(d):
    """Remplace les données de la copropriété ouverte par celles d'une sauvegarde."""
    return restauration.restaurer(d, evoluer_et_signaler)


def quitter_essai(d):
    """Retire l'exemple fictif, après une copie."""
    db = base.ouvrir()
    essai = un(db, "SELECT 1 FROM parametre WHERE nom='essai'")
    db.close()
    if not essai:
        raise Erreur("Ces données ne sont pas un essai.")
    base.sauvegarder("essai")
    os.remove(base.fichier())
    return {}


def modifier_ligne(d):
    """Page « Utilitaires » : change une ligne d'une table, après une copie."""
    return utilitaires.modifier(d, verifier_lecture)


def annuler_modification(d):
    """Page « Utilitaires » : annule un changement."""
    return utilitaires.annuler(d, verifier_lecture)
