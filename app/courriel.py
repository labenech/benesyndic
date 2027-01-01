"""Envoi des documents par mail, avec le compte de messagerie du syndic."""

import base64
import binascii
import contextlib
import ctypes
import imaplib
import os
import pathlib
import re
import shutil
import smtplib
import ssl
import subprocess
import time
import unicodedata
import urllib.parse
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

import base
from metier import Erreur

ADRESSE = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\".]+")
_memoire = {}  # hors Windows, le mot de passe de chaque copropriété n'est gardé que le temps de la session


def adresses(texte):
    """Découpe une liste d'adresses (une par ligne, ou séparées par des virgules) et refuse les adresses mal écrites."""
    res = []
    for a in re.split(r"[\s,;]+", texte or ""):
        if not a:
            continue
        if not ADRESSE.fullmatch(a):
            raise Erreur(f"« {a} » n'est pas une adresse mail valide.")
        if a.lower() not in (x.lower() for x in res):
            res.append(a)
    return res


def _dpapi(donnees, fonction):
    """Chiffrement de Windows : seul le compte Windows de l'utilisateur peut relire le résultat."""

    class Bloc(ctypes.Structure):
        _fields_ = [("taille", ctypes.c_uint32), ("donnees", ctypes.POINTER(ctypes.c_char))]

    tampon = ctypes.create_string_buffer(donnees, len(donnees))
    entree, sortie = Bloc(len(donnees), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), Bloc()
    f = getattr(ctypes.windll.crypt32, fonction)
    if not f(ctypes.byref(entree), None, None, None, None, 1, ctypes.byref(sortie)):
        raise Erreur(
            "Windows n'a pas pu protéger ou relire le mot de passe. Saisissez-le à nouveau dans « Messagerie »."
        )
    try:
        return ctypes.string_at(sortie.donnees, sortie.taille)
    finally:
        liberer = ctypes.windll.kernel32.LocalFree
        liberer.argtypes = [ctypes.c_void_p]
        liberer(ctypes.cast(sortie.donnees, ctypes.c_void_p))


def proteger(mot, propre=False):
    """Mot de passe à enregistrer. Hors de Windows, il reste en mémoire et seul un repère est enregistré."""
    if os.name != "nt":
        repere = f"session-{base.copropriete()}" if propre else "session"
        _memoire[repere] = mot
        return repere
    return base64.b64encode(_dpapi(mot.encode(), "CryptProtectData")).decode()


def relire(secret):
    """Mot de passe déchiffré par Windows."""
    if not secret:
        raise Erreur("Le mot de passe de messagerie n'est pas enregistré (page Messagerie).")
    if os.name != "nt":
        if secret not in _memoire:
            raise Erreur("Saisissez à nouveau le mot de passe dans « Messagerie ».")
        return _memoire[secret]
    return _dpapi(base64.b64decode(secret), "CryptUnprotectData").decode()


FORMULES = re.compile(
    r"\W*((bien |tr[eè]s )?(cordialement|respectueusement|sinc[eè]rement)|(sinc[eè]res |meilleures )?salutations|(bonne|belle) (journée|soirée)|bien à vous)\W*",
    re.I,
)


def objet(p, titre):
    """Objet d'un mail, avec le début choisi dans « Coordonnées et courriers » ; à défaut, le nom de l'immeuble."""
    debut = " ".join(p.get("objet_mail", "").split())
    return f"{debut} {titre}" if debut else f"{p.get('immeuble', '')} : {titre}"


def signer(p, texte):
    """Ajoute la signature au bas d'un message, sauf si le texte la contient déjà."""
    signature, texte = "\n".join(l.rstrip() for l in p.get("signature_mail", "").strip().splitlines()), texte.rstrip()
    if not signature:
        return texte
    lignes = lambda t: [" ".join(l.split()).strip(" ,.").lower() for l in t.splitlines() if l.strip()]
    fin, propres = lignes(texte)[-8:], [l for l in lignes(signature) if not FORMULES.fullmatch(l)]
    if any(l in fin for l in propres):
        return texte
    derniere = texte.splitlines()[-1] if texte else ""
    if FORMULES.fullmatch(derniere.strip()):
        if FORMULES.fullmatch(signature.splitlines()[0].strip()):  # la formule de politesse est déjà dans la signature
            return texte[: len(texte) - len(derniere)].rstrip() + "\n\n" + signature
        return texte + "\n" + signature
    return texte + "\n\n" + signature


def message(p, texte):
    """Message terminé par la signature ; sans signature enregistrée, par le nom du syndicat."""
    return (
        signer(p, texte + "\n\nCordialement,")
        if p.get("signature_mail", "").strip()
        else f"{texte}\n\nCordialement,\n{p.get('syndicat', '')}"
    )


def documents_joints(p, titre):
    """Message proposé pour un envoi de documents."""
    libre = p.get("texte_mail", "")
    return signer(p, libre) if libre.strip() else message(p, f"Bonjour,\n\nVeuillez trouver ci-joint : {titre}.")


def invitation(p):
    """Message à copier pour annoncer l'extranet aux copropriétaires."""
    return dict(
        objet=objet(p, "vos documents en ligne"),
        message=message(
            p,
            """Bonjour,

Les documents de la copropriété sont maintenant en ligne sur Google Drive. Vous allez recevoir deux invitations de Google : une pour le dossier commun (règlement, diagnostics, carnet d'entretien, factures, dépenses et budgets), l'autre pour votre dossier privé, avec vos appels de fonds, votre répartition annuelle des charges et vos relances éventuelles.

Pour les ouvrir, connectez-vous à un compte Google portant l'adresse mail qui a reçu l'invitation. Si cette adresse n'a pas de compte Google, vous pouvez en créer un gratuitement avec elle, sans changer d'adresse : https://accounts.google.com/signup

Votre dossier privé n'est partagé qu'avec vous. Merci de ne pas transmettre ces documents.""",
        ),
    )


def essai(p):
    """Message simple envoyé à l'utilisateur lui-même, pour vérifier les réglages.

    Aucun document, aucun copropriétaire.
    """
    a = adresses(p.get("smtp_expediteur", "") or (p.get("email", "") if mode(p) == "thunderbird" else ""))[:1]
    if not a:
        raise Erreur("Indiquez d'abord votre adresse d'envoi, puis enregistrez.")
    o, texte = objet(p, "essai de la messagerie"), message(
        p, "Bonjour,\n\nCeci est un essai de BénéSyndic. Si vous lisez ce message, la messagerie est bien réglée."
    )
    if mode(p) == "thunderbird":
        ouvrir_thunderbird(p, a, o, texte, [])
        return dict(destinataires=a, ouvert=True)
    suite = {}
    envoyer(p | dict(smtp_copie="non"), p.get("smtp_secret"), a, o, texte, [], suite)
    return dict(destinataires=a, avertissement=suite.get("copie", ""))


def thunderbird():
    """Programme Thunderbird installé sur cet ordinateur, ou None."""
    if os.name == "nt":
        import winreg

        for racine in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                c = winreg.QueryValue(
                    racine, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\thunderbird.exe"
                ).strip('"')
                if os.path.isfile(c):
                    return c
            except OSError:
                pass
        for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            c = os.path.join(os.environ.get(v, "?"), "Mozilla Thunderbird", "thunderbird.exe")
            if os.path.isfile(c):
                return c
    mac = "/Applications/Thunderbird.app/Contents/MacOS/thunderbird"
    return shutil.which("thunderbird") or (mac if os.path.exists(mac) else None)


def mode(p):
    """« thunderbird » ou « direct ».

    Sans choix, Thunderbird sert s'il est installé et que rien n'est réglé pour l'envoi direct.
    """
    return p.get("smtp_mode") or ("direct" if p.get("smtp_serveur") or not thunderbird() else "thunderbird")


def message_thunderbird(p, destinataires, objet, message, fichiers):
    """Argument de « thunderbird -compose ».

    Chaque valeur est codée : ni virgule, ni guillemet, ni retour à la ligne ne peut la couper.
    """
    champs = dict(
        to=", ".join(destinataires),
        subject=" ".join(objet.split()),
        body=message,
        format="2",  # texte simple
        attachment=",".join(pathlib.Path(f).resolve().as_uri().replace(",", "%2C") for f in fichiers),
    )
    if p.get("smtp_expediteur", "").strip():
        champs["from"] = adresses(p["smtp_expediteur"])[0]
    return ",".join(f"{k}={urllib.parse.quote(v, safe='')}" for k, v in champs.items())


def ouvrir_thunderbird(p, destinataires, objet, message, fichiers):
    """Ouvre un message prêt à partir. Thunderbird ne permet pas de l'envoyer à la place de l'utilisateur."""
    programme = thunderbird()
    if not programme:
        raise Erreur("Thunderbird n'est pas trouvé sur cet ordinateur. Choisissez l'envoi direct dans « Messagerie ».")
    if not destinataires:
        raise Erreur("Aucune adresse mail.")
    options = dict(creationflags=subprocess.DETACHED_PROCESS) if os.name == "nt" else dict(start_new_session=True)
    try:
        s = subprocess.Popen(
            [programme, "-compose", message_thunderbird(p, destinataires, objet, message, fichiers)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **options,
        )
    except OSError as e:
        raise Erreur(f"Thunderbird ne s'ouvre pas ({e}).")
    try:  # si Thunderbird est déjà ouvert, la commande lui passe le message et se termine ; sinon, on lui laisse le temps de démarrer
        s.wait(timeout=8)
    except subprocess.TimeoutExpired:
        pass


def envoyer(p, secret, destinataires, objet, message, pieces, suite=None, lecture=False, distribution=False):
    """Envoie un seul message. Renvoie les adresses refusées par le serveur.

    suite : reçoit sous « copie » ce qui a empêché de ranger une copie dans les messages envoyés, et sous
    « distribution » l'absence d'accusé. Le message, lui, est parti.
    lecture, distribution : accusés demandés. Le premier dépend du destinataire, le second des serveurs (RFC 3461).
    """
    serveur, expediteur = p.get("smtp_serveur", "").strip(), p.get("smtp_expediteur", "").strip()
    if not serveur or not expediteur:
        raise Erreur("Renseignez d'abord la page Messagerie.")
    if not destinataires:
        raise Erreur("Aucune adresse mail.")
    m = EmailMessage()
    adresse, nom = adresses(expediteur)[0], " ".join(p.get("nom_expediteur", "").split())
    m["From"], m["To"], m["Subject"] = (
        formataddr((nom, adresse)) if nom else adresse,
        ", ".join(destinataires),
        " ".join(objet.split()),
    )
    m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain=adresse.split("@")[1])
    if lecture:
        m["Disposition-Notification-To"] = adresse
    m.set_content(message)
    for nom, contenu in pieces:
        m.add_attachment(contenu, maintype="application", subtype="pdf", filename=nom)
    # La copie cachée au syndic garde une trace de l'envoi dans sa boîte.
    tous = destinataires + ([adresse] if p.get("smtp_copie", "oui") == "oui" and adresse not in destinataires else [])
    contexte, port = ssl.create_default_context(), int(p.get("smtp_port") or 465)
    mot = relire(secret)
    try:
        if p.get("smtp_securite", "ssl") == "ssl":
            c = smtplib.SMTP_SSL(serveur, port, timeout=40, context=contexte)
        else:
            c = smtplib.SMTP(serveur, port, timeout=40)
        with c:
            if p.get("smtp_securite", "ssl") != "ssl":
                c.starttls(context=contexte)
            c.login(p.get("smtp_utilisateur", "").strip() or expediteur, mot)
            options = {}
            if distribution and c.has_extn("dsn"):
                options = dict(mail_options=["RET=HDRS"], rcpt_options=["NOTIFY=SUCCESS,DELAY,FAILURE"])
                poster = c.rcpt  # la copie cachée du syndic n'a pas besoin d'accusé
                c.rcpt = lambda a, o=(): poster(a, o if a in destinataires else ())
            elif distribution and suite is not None:
                suite["distribution"] = (
                    "Votre serveur d'envoi ne propose pas l'accusé de distribution : le message est parti sans cette demande."
                )
            refus = [a for a in c.send_message(m, from_addr=adresse, to_addrs=tous, **options) if a != adresse]
    except smtplib.SMTPAuthenticationError:
        raise Erreur("La messagerie refuse l'identifiant ou le mot de passe.")
    except smtplib.SMTPRecipientsRefused:
        raise Erreur("Le serveur refuse toutes les adresses de ce copropriétaire.")
    except smtplib.SMTPException as e:
        raise Erreur(f"La messagerie a refusé l'envoi ({type(e).__name__}).")
    except (OSError, UnicodeError):
        raise Erreur(
            f"Connexion impossible au serveur de messagerie {serveur}. Vérifiez le serveur, le port et la sécurité."
        )
    if p.get("imap_copie") == "oui":
        try:
            ranger_copie(p, mot, m)
        except Exception as e:  # jamais bloquant : le message est déjà parti
            if suite is not None:
                suite["copie"] = (
                    f"Le message est parti, mais sa copie n'a pas été rangée dans les messages envoyés. {e if isinstance(e, Erreur) else type(e).__name__}"
                )
    return refus


# --- Copie dans les messages envoyés (IMAP) ---------------------------------------------

ENVOYES = (
    "sent",
    "envoyes",
    "sent messages",
    "sent items",
    "sent mail",
    "messages envoyes",
    "elements envoyes",
    "objets envoyes",
    "courrier envoye",
    "courriers envoyes",
)


def _nom_imap(brut):
    """Nom lisible d'un dossier : les accents y sont codés en UTF-7 modifié (RFC 3501)."""

    def decoder(r):
        if not r[1]:
            return "&"
        t = r[1].replace(",", "/")
        try:
            return base64.b64decode(t + "=" * (-len(t) % 4)).decode("utf-16-be")
        except (binascii.Error, UnicodeDecodeError):
            return r[0]

    return re.sub(r"&([^-]*)-", decoder, brut)


def _dossiers_imap(c):
    """[(nom brut, nom lisible, vrai si le serveur le désigne comme dossier des messages envoyés)]."""
    res = []
    for l in c.list()[1]:
        suite = b""
        if isinstance(l, tuple):  # nom envoyé à part, quand il contient des caractères spéciaux
            l, suite = l
        r = re.match(r'\((.*?)\) (?:"(?:[^"\\]|\\.)*"|NIL) (.*)', (l or b"").decode("ascii", "replace"))
        if not r or "\\noselect" in r[1].lower():
            continue
        brut = (
            suite.decode("ascii", "replace")
            if suite
            else re.sub(r"\\(.)", r"\1", r[2][1:-1]) if r[2].startswith('"') else r[2]
        )
        res.append((brut, _nom_imap(brut), "\\sent" in r[1].lower().split()))
    return res


def _dossier_envoyes(p, c):
    """Nom du dossier des messages envoyés sur le serveur de réception."""
    simple = lambda t: "".join(
        x for x in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(x)
    ).strip()
    ds, voulu = _dossiers_imap(c), p.get("imap_dossier", "").strip()
    if voulu:
        trouves = [d for d in ds if simple(d[1]) == simple(voulu)]
    else:
        trouves = [d for d in ds if d[2]] or [
            d for n in ENVOYES for d in ds if simple(re.split(r"[./]", d[1])[-1]) == n
        ]
    if not trouves:
        raise Erreur(
            (
                "Le dossier « " + voulu + " » n'existe pas"
                if voulu
                else "Le dossier des messages envoyés n'est pas reconnu"
            )
            + ". Dossiers de cette messagerie : "
            + ", ".join(d[1] for d in ds[:40])
            + "."
        )
    return trouves[0]


@contextlib.contextmanager
def _imap(p, mot):
    serveur, port = p.get("imap_serveur", "").strip(), int(p.get("imap_port") or 993)
    if not serveur:
        raise Erreur("Indiquez le serveur IMAP dans « Messagerie ».")
    contexte, c = ssl.create_default_context(), None
    try:
        if port == 143:
            c = imaplib.IMAP4(serveur, port, timeout=20)
            c.starttls(contexte)
        else:
            c = imaplib.IMAP4_SSL(serveur, port, ssl_context=contexte, timeout=20)
        try:
            c.login(p.get("smtp_utilisateur", "").strip() or p.get("smtp_expediteur", "").strip(), mot)
        except imaplib.IMAP4.error:
            raise Erreur("Le serveur IMAP refuse l'identifiant ou le mot de passe.")
        yield c
    except (OSError, UnicodeError):
        raise Erreur(f"Connexion impossible au serveur IMAP {serveur}. Vérifiez le serveur et le port.")
    except imaplib.IMAP4.error as e:
        raise Erreur(f"Le serveur IMAP a refusé la demande ({type(e).__name__}).")
    finally:
        if c:
            try:
                c.logout()
            except (OSError, imaplib.IMAP4.error):
                pass


def ranger_copie(p, mot, m):
    """Dépose le message déjà envoyé, avec ses pièces jointes, dans le dossier des messages envoyés, marqué comme lu."""
    with _imap(p, mot) as c:
        brut, nom, _ = _dossier_envoyes(p, c)
        nom_cite = '"' + brut.replace("\\", "\\\\").replace('"', '\\"') + '"'
        if (
            c.append(
                nom_cite,
                "(\\Seen)",
                imaplib.Time2Internaldate(time.time()),
                m.as_bytes(policy=m.policy.clone(linesep="\r\n")),
            )[0]
            != "OK"
        ):
            raise Erreur(f"Le serveur a refusé la copie dans « {nom} ».")


def verifier_envoyes(p):
    """Se connecte et cherche le dossier, sans rien y déposer."""
    with _imap(p, relire(p.get("smtp_secret"))) as c:
        return dict(dossier=_dossier_envoyes(p, c)[1])
