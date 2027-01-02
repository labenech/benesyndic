"""Réception des requêtes du navigateur : contrôle d'accès, choix de la copropriété, transaction."""

import json
import mimetypes
import os
import re
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import base
import courriers
import documents
import extranet
import factures
import utilitaires
from metier import Erreur
from web import commun
from web.catalogue import document, lire_niveaux, lot_de_documents
from web.commun import APERCUS, STATIQUE, VERROU
from web.coproprietes import ajouter_copropriete
from web.lectures import export_csv
from web.routes import BASE_ENTIERE, DIRECT, ECRITURE, LECTURE

INCONNUE = "Cette copropriété n'existe pas sur ce PC. Revenez à l'accueil de BénéSyndic."
AUTOMATIQUES = ("/favicon", "/apple-touch-icon", "/robots.txt", "/.well-known/")  # demandés par le navigateur lui-même
LIMITE = 1 << 30  # octets : une sauvegarde complète, avec ses factures, passe largement
HTML = "text/html; charset=utf-8"
TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".html": "text/html"}


class Requete(BaseHTTPRequestHandler):
    server_version, sys_version = "BeneSyndic", ""

    def log_message(self, *a):
        pass

    def repondre(self, code, corps, genre="application/json; charset=utf-8", **ent):
        """Envoie des octets, un texte, ou des données converties en JSON."""
        if not isinstance(corps, (bytes, str)):
            corps = json.dumps(corps, ensure_ascii=False)
        b = corps if isinstance(corps, bytes) else corps.encode()
        self.send_response(code)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
        )
        for k, v in ent.items():
            self.send_header(k.replace("_", "-"), v)
        try:
            self.end_headers()
            self.wfile.write(b)
        except ConnectionError:  # le navigateur est parti sans attendre la réponse
            self.close_connection = True

    def autorise(self):
        """Refuse les pages web tierces qui viseraient ce serveur local."""
        permis = {f"127.0.0.1:{commun.PORT}", f"localhost:{commun.PORT}"}
        origine = self.headers.get("Origin")
        return self.headers.get("Host") in permis and (origine is None or origine.split("://")[-1] in permis)

    def executer(self, f, html=False):
        """Répond à la requête, et traduit les erreurs en messages pour l'utilisateur."""
        try:
            if not self.autorise():
                return self.repondre(403, dict(erreur="Accès refusé."))
            f()
        except Erreur as e:
            self.erreur(400, str(e), html)
        except (KeyError, ValueError, TypeError) as e:
            traceback.print_exc()
            self.erreur(400, f"Saisie incomplète ou invalide ({e}).", html)
        except ConnectionError:
            pass
        except Exception:
            traceback.print_exc()
            self.erreur(500, "Erreur interne : le détail est affiché dans la fenêtre noire de l'application.", html)

    def erreur(self, code, texte, html):
        if html:
            alerte = documents.feuille(f'<p class="alerte">{documents.h(texte)}</p>')
            self.repondre(code, documents.page("Document indisponible", alerte), HTML)
        else:
            self.repondre(code, dict(erreur=texte))

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path.startswith(AUTOMATIQUES):
            return self.repondre(404, dict(erreur="Introuvable."))
        self.executer(lambda: self.lire(self.copropriete(u.path), q), "/doc/" in u.path)

    def copropriete(self, chemin):
        """Choisit la copropriété désignée par l'adresse (/c/2/api/…) et renvoie le reste du chemin.

        Un onglet ne peut donc pas écrire dans la copropriété d'un autre onglet.
        """
        self.nouvelle = False
        r = re.fullmatch(r"/c/([1-9]\d{0,5}|nouvelle)(/.*)", chemin)
        if r and r[1] == "nouvelle":
            self.nouvelle = True
        elif r:
            base.choisir(r[1])
        elif chemin != "/" and chemin != "/api/ping" and not chemin.startswith("/static/"):
            raise Erreur("BénéSyndic a été mis à jour : rechargez la page.")
        return r[2] if r else chemin

    def lire(self, chemin, q):
        """Répond à une requête GET : fichier de l'application, document, PDF, tableau CSV ou données d'une page."""
        if chemin == "/" or chemin.startswith("/static/"):
            return self.fichier_statique("index.html" if chemin == "/" else chemin[8:])
        if chemin == "/api/ping":
            reponse = dict(application="syndic", version=base.VERSION, coproprietes=base.coproprietes())
            return self.repondre(200, reponse)
        if self.nouvelle or not base.existe():
            raise Erreur(INCONNUE)
        with base.connexion() as db:
            if chemin == "/doc/apercu":
                return self.repondre(200, self.apercu(q.get("jeton")), HTML)
            if chemin.startswith("/doc/"):
                return self.repondre(200, document(db, chemin[5:], q), HTML)
            if chemin == "/courrier.pdf":
                return self.courrier(db, q)
            if chemin == "/eau.pdf":
                return self.original(courriers.pdf_eau(int(q["annee"])))
            if chemin.startswith("/facture/"):
                return self.repondre(200, factures.ouvrir(db, chemin[9:]), "application/pdf")
            if chemin == "/document-general":
                return self.document_general(db, q["chemin"])
            if chemin == "/export.csv":
                return self.tableur("ecritures", export_csv(db, q))
            if chemin == "/utilitaires.csv":
                tri = q.get("tri", ""), q.get("sens", "asc")
                return self.tableur(q["table"], utilitaires.exporter(db, q["table"], q.get("texte", ""), *tri))
            if chemin.startswith("/api/") and chemin[5:] in LECTURE:
                return self.repondre(200, LECTURE[chemin[5:]](db, q))
            self.repondre(404, dict(erreur="Introuvable."))

    def fichier_statique(self, nom):
        """Un fichier du dossier static, et rien au-dessus de ce dossier."""
        f = os.path.normpath(os.path.join(STATIQUE, nom))
        if not f.startswith(STATIQUE + os.sep) or not os.path.isfile(f):
            return self.repondre(404, dict(erreur="Introuvable."))
        # Windows associe parfois un autre type aux fichiers .js : le navigateur refuserait alors de les lire.
        genre = TYPES.get(os.path.splitext(f)[1]) or mimetypes.guess_type(f)[0]
        with open(f, "rb") as x:
            return self.repondre(200, x.read(), genre + "; charset=utf-8")

    def tableur(self, nom, contenu):
        """Tableau CSV à enregistrer."""
        self.repondre(200, contenu, "text/csv; charset=utf-8", Content_Disposition=f"attachment; filename={nom}.csv")

    def apercu(self, jeton):
        """Page gardée en mémoire par « Prévisualiser »."""
        copro, page = APERCUS.get(jeton, ("", ""))
        if copro != base.copropriete():
            raise Erreur("Cet aperçu n'est plus disponible : cliquez à nouveau sur « Prévisualiser ».")
        return page

    def courrier(self, db, q):
        """Un courrier tel qu'il a été créé : celui d'un copropriétaire, ou le fichier qui les contient tous."""
        d = q | dict(niveaux=lire_niveaux(q["niveaux"])) if q["genre"] == "relance" else q
        lot = lot_de_documents(db, d)
        if q.get("copro") and q["copro"] not in lot["nums"]:
            raise Erreur("Ce copropriétaire n'est pas concerné par ce document.")
        nom = lot["pieces"][q["copro"]][0][0] if q.get("copro") else lot["tous"]
        chemin = os.path.join(courriers.etat(db, d, lot)["dossier"], nom)
        self.original(chemin if courriers.complet(chemin) else None)

    def original(self, chemin):
        """Un PDF gardé sur ce PC."""
        if not chemin:
            raise Erreur("Ce fichier n'existe plus : fermez cette page, puis créez-le à nouveau.")
        with open(chemin, "rb") as f:
            return self.repondre(
                200,
                f.read(),
                "application/pdf",
                Content_Disposition=f"inline; filename*=UTF-8''{urllib.parse.quote(os.path.basename(chemin))}",
            )

    def document_general(self, db, chemin):
        """Ouvre un fichier du dossier commun.

        Seuls ceux de la liste sont servis, et seuls les PDF et les images s'affichent dans la page.
        """
        f = next((f for f in extranet.generaux(db)["fichiers"] if f["chemin"] == chemin), None)
        if not f:
            raise Erreur("Fichier introuvable. Vérifiez que Google Drive est ouvert et connecté.")
        genre = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(
            os.path.splitext(chemin)[1].lower()
        )
        try:
            with open(f["source"], "rb") as x:
                contenu = x.read()
        except OSError:
            raise Erreur("Fichier illisible. Vérifiez que Google Drive est ouvert et connecté.")
        nom = urllib.parse.quote(chemin.rsplit("/", 1)[-1])
        return self.repondre(
            200,
            contenu,
            genre or "application/octet-stream",
            Content_Disposition=f"{'inline' if genre else 'attachment'}; filename*=UTF-8''{nom}",
        )

    def do_POST(self):
        self.executer(self.modifier)

    def corps(self):
        """Contenu de la requête. Au-delà de la limite, il est reçu sans être gardé, pour que le navigateur affiche le refus."""
        try:
            reste = int(self.headers.get("Content-Length", 0))
        except ValueError:
            reste = -1
        if reste < 0:
            raise Erreur("Requête invalide.")
        if reste <= LIMITE:
            return self.rfile.read(reste)
        while reste > 0 and (lu := len(self.rfile.read(min(reste, 1 << 20)))):
            reste -= lu
        raise Erreur(f"Envoi trop volumineux : la limite est de {LIMITE >> 20} Mo.")

    def modifier(self):
        """Répond à une requête POST : une action longue, une action sur la base entière, ou un enregistrement."""
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise Erreur("Requête invalide.")
        d = json.loads(self.corps())
        chemin = self.copropriete(self.path)
        nom = chemin[5:]
        if self.nouvelle:
            with VERROU:
                return self.repondre(200, ajouter_copropriete(nom, d))
        if not base.existe():
            raise Erreur(INCONNUE)
        if nom in BASE_ENTIERE:
            with VERROU:
                return self.repondre(200, BASE_ENTIERE[nom](d))
        if nom in DIRECT:
            return self.repondre(200, DIRECT[nom](d))
        if not chemin.startswith("/api/") or nom not in ECRITURE:
            return self.repondre(404, dict(erreur="Introuvable."))
        with VERROU:
            r = enregistrer(ECRITURE[nom], d)
        self.repondre(200, r or {})


def enregistrer(fonction, d):
    """Appelle une fonction post_x dans une transaction : tout est enregistré, ou rien."""
    with base.connexion() as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            r = fonction(db, d)
            db.execute("COMMIT")
            return r
        except base.sqlite3.IntegrityError:
            db.execute("ROLLBACK")
            raise Erreur("Référence inexistante ou déjà utilisée.")
        except BaseException:
            db.execute("ROLLBACK")
            raise


class Serveur(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # sous Windows, ce réglage permettrait deux instances
    daemon_threads = True
    request_queue_size = 64
