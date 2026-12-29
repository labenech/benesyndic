"""Ce que partagent les modules du serveur : port, verrou, contrôle des nombres reçus, aperçus gardés en mémoire."""

import os
import secrets
import threading

import base
from metier import Erreur

PORT = int(os.environ.get("SYNDIC_PORT", "8765"))


STATIQUE = os.path.join(base.RACINE, "app", "static")


# Nom du lanceur avant la version 1.22 : une mise à jour par-dessus un ancien dossier le laisse en place.
ANCIEN_LANCEUR = os.path.join(base.RACINE, "Lancer Syndic.bat")


VERROU = threading.Lock()  # une seule modification à la fois


def entier(v, nom="montant"):
    """Nombre entier reçu de la page, souvent un montant en centimes."""
    if isinstance(v, bool) or not isinstance(v, int):
        raise Erreur(f"Valeur invalide : {nom}.")
    return v


def nombre(v, nom="valeur"):
    """Nombre positif reçu de la page, avec ou sans décimales."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < 1e9:
        raise Erreur(f"Valeur invalide : {nom}.")
    return v


APERCUS = {}  # courriers montrés avant la validation : {jeton: (copropriété, page)}, les derniers seulement


def garder_apercu(html):
    """Garde une page en mémoire et renvoie le jeton qui permet de l'afficher."""
    jeton = secrets.token_hex(8)
    APERCUS[jeton] = base.copropriete(), html
    for vieux in list(APERCUS)[:-10]:
        APERCUS.pop(vieux, None)
    return jeton
