"""Démo en ligne : fait répondre l'application, sans réseau, aux demandes de la page du visiteur.

Python tourne dans le navigateur, avec Pyodide. Il n'y a donc ni port à écouter, ni autre programme à lancer : chaque demande
est donnée telle quelle au serveur de l'application, et sa réponse est rendue à la page. L'application elle-même n'est pas
modifiée. Ce qu'elle ne peut pas faire ici (mails, dossiers de l'ordinateur) est refusé avec une explication.
"""

import contextvars
import email.parser
import io
import json
import os
import re

import base
import creation
from web import commun, pdf, requetes

INDISPONIBLES = {
    "envoyer": "La démo n'envoie aucun mail.",
    "essai_mail": "La démo n'envoie aucun mail.",
    "extranet_ranger": "La démo n'a pas d'extranet : elle ne peut pas écrire dans vos dossiers.",
    "passation_creer": "Le dossier de passation n'est pas créé dans la démo : elle ne peut pas écrire dans vos dossiers.",
    "secours_copier": "Le dossier de secours n'est pas créé dans la démo : elle ne peut pas écrire dans vos dossiers.",
    "courriers_ouvrir": "La démo n'écrit pas dans vos dossiers. Utilisez « Imprimer tous les courriers ».",
}
MESSAGERIE = "Dans la démo, la messagerie ne peut pas être réglée : aucun mail ne part."
DOCUMENT = b"<!doctype html"

# Adresses écrites dans les pages de l'application. Elles partent de la racine du site, alors que la démo est dans un dossier.
_ADRESSES = re.compile(r"""(["'`]|href ?= ?")/(?=c/|static/|(?<=href="/)"|(?<=href = "/)")""")
# outils/serveur.js : la copropriété est au début de l'adresse, et sans elle les demandes partent de la racine du site.
_ANCRE, _SANS_COPROPRIETE = r"/^\/c\/", '`/c/${ICI}` : ""'


def adapter(texte, racine):
    """Fait passer les adresses de l'application par le dossier de la démo."""
    texte = texte.replace(_ANCRE, r"/\/c\/").replace(_SANS_COPROPRIETE, _SANS_COPROPRIETE[:-1] + racine + '"')
    return _ADRESSES.sub(lambda r: f"{r[1]}{racine}/", texte)


class _Prise:
    """Tient lieu de connexion : la demande d'un côté, la réponse de l'autre."""

    def __init__(self, demande):
        self.demande, self.reponse = demande, bytearray()

    def makefile(self, *a, **k):
        return io.BytesIO(self.demande)

    def sendall(self, octets):
        self.reponse += octets


def imprimer(pieces):
    """Remplace Edge et Chrome : garde le document prêt à imprimer à la place du PDF."""
    with base.connexion() as db:
        for sortie, doc, q in pieces:
            page = requetes.document(db, doc, {k: str(v) for k, v in q.items()})
            with open(sortie, "w", encoding="utf-8") as f:
                f.write(page + "<!-- %%EOF -->")  # repère d'un fichier entier, voir courriers.complet


def _refus(chemin, corps):
    """Raison de refuser cette demande, ou None."""
    nom = chemin.rsplit("/api/", 1)[-1]
    if nom == "parametres" and any(k.startswith(("smtp_", "imap_")) for k in json.loads(corps).get("valeurs", {})):
        return MESSAGERIE
    return INDISPONIBLES.get(nom)


def repondre(methode, chemin, corps, racine):
    """Réponse de l'application : (code, en-têtes, octets). racine : dossier de la démo, à mettre devant les adresses."""
    if methode == "POST" and (raison := _refus(chemin, corps)):
        return 400, {"Content-Type": "application/json; charset=utf-8"}, json.dumps(dict(erreur=raison)).encode()
    tete = (
        f"{methode} {chemin} HTTP/1.0\r\nHost: 127.0.0.1:{commun.PORT}\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(corps)}\r\n\r\n"
    )
    prise = _Prise(tete.encode() + corps)
    # Comme sur l'ordinateur, chaque demande choisit sa copropriété sans changer celle des autres.
    contextvars.copy_context().run(requetes.Requete, prise, ("127.0.0.1", 0), None)
    debut, _, contenu = bytes(prise.reponse).partition(b"\r\n\r\n")
    ligne, _, champs = debut.decode("latin-1").partition("\r\n")
    entetes = dict(email.parser.Parser().parsestr(champs).items())
    genre = entetes.get("Content-Type", "")
    if genre == "application/pdf" and contenu.startswith(DOCUMENT):  # écrit par imprimer()
        genre = entetes["Content-Type"] = requetes.HTML
        entetes.pop("Content-Disposition", None)
    if genre.startswith("text/javascript"):
        contenu = adapter(contenu.decode(), racine).encode()
    elif genre.startswith("text/html"):
        contenu = contenu.replace(b'"/static/', f'"{racine}/static/'.encode())
    # La démo montre l'application dans un cadre de sa propre page.
    entetes["Content-Security-Policy"] = entetes["Content-Security-Policy"].replace(
        "frame-ancestors 'none'", "frame-ancestors 'self'"
    )
    entetes.pop("Content-Length", None)
    return int(ligne.split()[1]), entetes, contenu


def demarrer():
    """Ouvre la copropriété fictive fournie avec l'application."""
    pdf.imprimer = imprimer
    if not base.existe():
        os.makedirs(base.dossier(), exist_ok=True)
        creation.creer_exemple(base.fichier())
