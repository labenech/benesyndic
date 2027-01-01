"""Création des PDF, courriers et mails. Ces actions sont longues : elles ouvrent elles-mêmes la base."""

import os
import threading
import time

import base
import courriel
import courriers
import documents
import extranet
from metier import Erreur, lignes, un
from web import pdf
from web.catalogue import deja_envoyes, destinataires, document, lot_de_documents
from web.commun import VERROU

CREATION = threading.Lock()  # deux créations de courriers ne se mélangent pas


def _montrer(dossier):
    """Ouvre un dossier dans l'explorateur de Windows."""
    if os.name == "nt":
        os.startfile(dossier)


def fabriquer(db, d, lot, nums):
    """Crée les PDF des copropriétaires demandés. Renvoie le dossier."""
    if lot["genre"] in courriers.GENRES:  # les fichiers d'origine, tels qu'ils ont été créés
        with CREATION:
            return courriers.creer(db, d, lot, document, pdf.imprimer, nums)["dossier"]
    pieces = list({p[0]: p for n in nums for p in lot["pieces"][n]}.values())
    for _, doc, q in pieces:
        document(db, doc, q)  # signale une erreur avant de lancer le navigateur
    dossier = os.path.join(base.dossier(), "documents", lot["annee"], lot["nom"])
    os.makedirs(dossier, exist_ok=True)
    pdf.imprimer([(os.path.join(dossier, nom), doc, q) for nom, doc, q in pieces])
    return dossier


def ranger_extranet(d):
    """Met à jour les dossiers de l'extranet, quelques documents par requête."""
    with VERROU:
        with base.connexion() as db:
            r = extranet.ranger(db, document, pdf.imprimer)
            racine = extranet.etat(db, document)["dossier"] if d.get("ouvrir") and not r["reste"] else None
    if racine:
        _montrer(racine)
    return r


def par_etapes(faire):
    """Création longue, en plusieurs requêtes : aucune modification ne se glisse pendant l'une d'elles."""

    def direct(d):
        with VERROU:
            with base.connexion() as db:
                r = faire(db, d, document, pdf.imprimer)
        if d.get("ouvrir") and r.get("dossier"):
            _montrer(r["dossier"])
        return r

    return direct


def creer_courriers(d):
    """Étape 2 : les PDF qui manquent, quelques-uns par requête. Aucune écriture comptable n'est passée ici."""
    with CREATION:
        with base.connexion() as db:
            lot = lot_de_documents(db, d)
            r = courriers.creer(
                db, d, lot, document, pdf.imprimer, [d["copro"]] if d.get("copro") in lot["nums"] else None
            )
            if not r["reste"] and not d.get("copro"):
                courriers.liste_envoi(r["dossier"], lot, {n: _adresses(db, n) for n in lot["nums"]})
            return r


def _adresses(db, num):
    """Adresses d'un copropriétaire, ou aucune si elles sont mal écrites."""
    try:
        return destinataires(db, num)
    except Erreur:
        return []


def ouvrir_courriers(d):
    """Montre le dossier des courriers déjà créés."""
    with base.connexion() as db:
        dossier = courriers.etat(db, d, lot_de_documents(db, d))["dossier"]
    if not os.path.isdir(dossier):
        raise Erreur("Ce dossier n'existe pas encore : créez d'abord les documents.")
    _montrer(dossier)
    return dict(dossier=dossier)


def produire_pdf(d):
    """Un PDF par copropriétaire, et la liste d'envoi au format déjà utilisé pour le publipostage."""
    with base.connexion() as db:
        lot = lot_de_documents(db, d)
        nums = [n for n in lot["nums"] if n in d["coproprietaires"]] if "coproprietaires" in d else lot["nums"]
        mails = {n: destinataires(db, n) for n in nums}
        dossier = fabriquer(db, d, lot, nums)
    courriers.liste_envoi(dossier, lot, mails)
    if d.get("ouvrir"):
        _montrer(dossier)
    return dict(dossier=dossier, nombre=len(nums), sans_mail=[n for n in nums if not mails[n]])


def post_courriers_etat(db, d):
    """Où en sont les courriers d'un appel, d'une répartition ou d'une relance : fichiers, envois, adresses."""
    lot = lot_de_documents(db, d)
    noms = {r["numero"]: r["nom"] for r in lignes(db, "SELECT numero, nom_complet nom FROM coproprietaire")}
    envoyes, copros = deja_envoyes(db, lot["titres"]), []
    for n in lot["nums"]:
        copros.append(dict(numero=n, nom=noms[n], mail=bool(_adresses(db, n)), envoye=envoyes.get(n)))
    notees = []
    if d["genre"] == "relance":
        notees = [
            r["coproprietaire"]
            for r in lignes(db, "SELECT coproprietaire, niveau FROM relance WHERE date=?", d["date"])
            if r["niveau"] == d["niveaux"].get(r["coproprietaire"])
        ]
    return courriers.etat(db, d, lot) | dict(titre=lot["titre"], copros=copros, notees=notees)


def post_envois_faits(db, d):
    """Messages que l'utilisateur dit avoir envoyés depuis Thunderbird : l'application ne peut pas le voir elle-même."""
    lot = lot_de_documents(db, d)
    for num in d["coproprietaires"]:
        if num not in lot["nums"]:
            raise Erreur("Ce copropriétaire n'est pas concerné par ce document.")
        db.execute(
            "INSERT INTO envoi(date,document,coproprietaire,destinataires,objet) VALUES(?,?,?,?,?)",
            (time.strftime("%Y-%m-%d %H:%M"), lot["titre"], num, ", ".join(destinataires(db, num)), d["objet"].strip()),
        )


def preparer_envoi(d):
    """Ce qui partirait, à qui, et ce qui est déjà parti. N'envoie rien."""
    with base.connexion() as db:
        lot, p = lot_de_documents(db, d), documents.params(db)
        noms = {r["numero"]: r["nom"] for r in lignes(db, "SELECT numero, nom_complet nom FROM coproprietaire")}
        deja = deja_envoyes(db, lot["titres"])
        # Avant la version 1.33, une répartition envoyée avant la clôture s'appelait « Projet de répartition ».
        avant = (
            deja_envoyes(db, [f"Projet de {t[0].lower()}{t[1:]}" for t in lot["titres"]])
            if lot["genre"] == "repartition"
            else {}
        )
        envois = []
        for n in lot["nums"]:
            try:
                a, probleme = destinataires(db, n), ""
            except Erreur as e:
                a, probleme = [], str(e)
            envois.append(
                dict(
                    coproprietaire=n,
                    nom=noms[n],
                    destinataires=a,
                    probleme=probleme,
                    pieces=[x[0] for x in lot["pieces"][n]],
                    deja=deja.get(n),
                    avant=avant.get(n),
                )
            )
        return dict(
            titre=lot["titre"],
            objet=courriel.objet(p, lot["titre"]),
            message=courriel.documents_joints(p, lot["titre"]),
            rappel=_rappel(db, d, lot),
            expediteur=p.get("smtp_expediteur", ""),
            mode=courriel.mode(p),
            pret=bool(
                courriel.thunderbird()
                if courriel.mode(p) == "thunderbird"
                else p.get("smtp_secret") and p.get("smtp_serveur") and p.get("smtp_expediteur")
            ),
            envois=envois,
        )


def _rappel(db, d, lot):
    """À relire avant l'envoi : des comptes joints ne sont pas encore clôturés."""
    a = None
    if lot["genre"] in ("comptes", "tva"):
        a = lot["annee"]
    elif lot["genre"] == "convocation":
        a = un(db, "SELECT annee FROM assemblee WHERE id=? AND pieces<>''", d["id"])
    if a and un(db, "SELECT 1 FROM exercice WHERE annee=? AND cloture_le IS NULL", int(a)):
        return f"L'exercice {a} n'est pas encore clôturé : ses comptes peuvent changer."
    return ""


def envoyer_mail(d):
    """Envoie les documents d'un seul copropriétaire.

    En essai, le message part uniquement au syndic. Avec Thunderbird, le message est seulement ouvert.
    """
    num, objet, message = d["coproprietaire"], d["objet"].strip(), d["message"]
    if not objet or not message.strip():
        raise Erreur("L'objet et le message sont obligatoires.")
    with base.connexion() as db:
        lot, p = lot_de_documents(db, d), documents.params(db)
        if num not in lot["nums"]:
            raise Erreur("Ce copropriétaire n'est pas concerné par ce document.")
        a = courriel.adresses(p.get("smtp_expediteur", "")) if d.get("essai") else destinataires(db, num)
        if not a:
            raise Erreur("Aucune adresse mail.")
        dossier, pieces = fabriquer(db, d, lot, [num]), []
        if courriel.mode(p) == "thunderbird":
            courriel.ouvrir_thunderbird(p, a, objet, message, [os.path.join(dossier, x[0]) for x in lot["pieces"][num]])
            return dict(destinataires=a, ouvert=True)
        for nom, _, _ in lot["pieces"][num]:
            with open(os.path.join(dossier, nom), "rb") as f:
                pieces.append((nom, f.read()))
        erreur, refus, suite = None, [], {}
        try:
            refus = courriel.envoyer(
                p,
                p.get("smtp_secret"),
                a,
                objet + (" (essai)" if d.get("essai") else ""),
                message,
                pieces,
                suite,
                lecture=bool(d.get("accuse_lecture")),
                distribution=bool(d.get("accuse_distribution")),
            )
        except Erreur as e:
            erreur = str(e)
        if refus:
            erreur = "Adresses refusées : " + ", ".join(refus) + ". Les autres ont reçu le message."
        if not d.get("essai"):
            with VERROU:
                db.execute(
                    "INSERT INTO envoi(date,document,coproprietaire,destinataires,objet,erreur) VALUES(?,?,?,?,?,?)",
                    (time.strftime("%Y-%m-%d %H:%M"), lot["titre"], num, ", ".join(a), objet, erreur),
                )
        avertissement = " ".join(suite.values())
        if erreur:
            raise Erreur(f"{erreur} {avertissement}".strip())
        return dict(destinataires=a, avertissement=avertissement)


def essai_mail(d):
    """Envoie un message d'essai au syndic, ou cherche seulement le dossier des messages envoyés."""
    with base.connexion() as db:
        p = documents.params(db)
    return courriel.verifier_envoyes(p) if d.get("envoyes") else courriel.essai(p)
