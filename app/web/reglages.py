"""Enregistrement des réglages, de l'extranet, du dossier de secours et des sauvegardes."""

import os
import re

import base
import configuration
import courriel
import documents
import etat_date
import extranet
import metier as m
import secours
from metier import Erreur, un
from web.catalogue import document
from web.commun import ANCIEN_LANCEUR, entier


def post_parametres(db, d):
    """Contrôle puis enregistre des réglages. Le mot de passe de messagerie est chiffré par Windows."""
    communs, propre = {}, d.get("propre") is True
    for k, v in d["valeurs"].items():
        if k in m.COMPTES and not un(db, "SELECT 1 FROM compte WHERE numero=?", v):
            raise Erreur(f"Le compte {v} n'existe pas dans le plan comptable.")
        if k in ("signature_mail", "nom_expediteur", "objet_mail") and len(str(v)) > (
            1000 if k == "signature_mail" else 100
        ):
            raise Erreur("Ce texte est trop long.")
        if k == "tva_depuis" and not re.fullmatch(r"(\d{4})?", str(v)):
            raise Erreur("Une année comporte 4 chiffres.")
        if k == "eau_abonnement" and v not in ("", "tantiemes"):
            raise Erreur("Mode de répartition inconnu.")
        if k == "ag_numerotation" and v not in ("lettres", "chiffres"):
            raise Erreur("Numérotation inconnue.")
        if k == "carnet_annexe_valeurs":
            documents.valeurs_annexe(v)
        if k in ("adresse_gauche", "adresse_haut"):
            v = str(v).replace(",", ".")
            if not re.fullmatch(r"\d{1,3}(\.\d+)?", v) or not (
                15 <= float(v) <= (120 if k == "adresse_gauche" else 110)
            ):
                raise Erreur(
                    "L'adresse se place entre 15 et 120 mm du bord gauche, et entre 15 et 110 mm du haut de la feuille."
                )
        if k in (
            "smtp_secret",
            "smtp_pret",
            "dossier_reprise",
            "repris_le",
            "essai",
            "ag_reprises",
            "messagerie_propre",
            "enveloppe_propre",
            "thunderbird",
            "mail_exemple",
            "ordre_cles",
            "reprise_derniere_ecriture",
            "seuil_arrondis",
            "courriers_depuis",
            "gestion_eau",
        ):
            continue
        if k == "smtp_mot":  # chiffré par Windows avant d'être enregistré
            if not v:
                continue
            k, v = "smtp_secret", courriel.proteger(v, propre)
        if k == "smtp_expediteur" and v:
            v = courriel.adresses(v)[0]
        if k == "smtp_mode" and v not in ("direct", "thunderbird"):
            raise Erreur("Mode d'envoi inconnu.")
        if k == "imap_copie" and v not in ("oui", "non"):
            raise Erreur("Choix inconnu pour la copie dans les messages envoyés.")
        if k == "imap_port" and not (str(v).isdigit() and 0 < int(v) < 65536):
            raise Erreur("Le port IMAP est un nombre, en général 993.")
        if k == "smtp_port" and not (str(v).isdigit() and 0 < int(v) < 65536):
            raise Erreur("Le port est un nombre, par exemple 465.")
        if g := configuration.groupe(k):
            communs.setdefault(g, {})[k] = str(v)
            continue
        db.execute(
            "INSERT INTO parametre VALUES(?,?) ON CONFLICT(nom) DO UPDATE SET valeur=excluded.valeur", (str(k), str(v))
        )
    for g, valeurs in communs.items():
        configuration.enregistrer(db, g, valeurs, propre)


def post_etat_date_reglages(db, d):
    etat_date.enregistrer_reglages(db, d)


def post_extranet_reglages(db, d):
    extranet.regler(db, d["dossier"], entier(int(d["depuis"]), "année"))


def post_extranet_choix(db, d):
    for cle in d["cles"]:
        extranet.choisir(db, cle, d["valeur"])


def post_extranet_remplacer(db, d):
    extranet.remplacer(db, d["cle"], document)


def post_extranet_partage(db, d):
    extranet.noter_partage(db, d["cle"], d["mails"])


def post_secours_reglages(db, d):
    secours.regler(db, d)


def post_secours_partage(db, d):
    secours.noter_partage(db)


def post_retirer_ancien_lanceur(db, d):
    """Supprime l'ancien lanceur, seulement s'il vient bien de l'application."""
    try:
        with open(ANCIEN_LANCEUR, "rb") as f:
            if b"serveur.py" not in f.read():
                raise Erreur("Ce fichier ne vient pas de BénéSyndic : il est gardé.")
        os.remove(ANCIEN_LANCEUR)
    except FileNotFoundError:
        pass
    except OSError:
        raise Erreur(f"Le fichier {ANCIEN_LANCEUR} n'a pas pu être retiré. Supprimez-le à la main.")


def post_sauvegarder(db, d):
    return dict(nom=base.sauvegarder("manuelle"))
