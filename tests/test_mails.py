"""Mails : adresses, envoi, copie dans les messages envoyés."""

import imaplib
import os
import pathlib
import sqlite3
import unittest.mock
import urllib.parse
import urllib.request

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

import base
import courriel
import metier as m


class TestMails(Copropriete):
    def test_adresses_mail(self):
        self.assertEqual(courriel.adresses("a@b.fr\n c@d.fr; A@b.fr"), ["a@b.fr", "c@d.fr"])
        for faux in ("a@b", "a b@c.fr", "x@y.fr\nBcc:z"):
            with self.assertRaises(m.Erreur):
                courriel.adresses(faux)

    def test_signature_et_objet_des_mails(self):
        """La signature remplace le nom du syndicat, sans jamais être doublée, et l'expéditeur a un nom."""
        base_ = dict(syndicat="Syndicat des Lilas", immeuble="Les Lilas")
        self.assertEqual(courriel.objet(base_, "Appel 1"), "Les Lilas : Appel 1")
        self.assertTrue(courriel.documents_joints(base_, "Appel 1").endswith("Cordialement,\nSyndicat des Lilas"))
        p = base_ | dict(
            objet_mail=" [Lilas] ",
            signature_mail="Camille Exemple\nSyndic bénévole\n",
            nom_expediteur="Camille, syndic",
        )
        self.assertEqual(courriel.objet(p, "Appel 1"), "[Lilas] Appel 1")
        for texte in (
            "",
            "Bonjour,\n\nVoici.\n\nCordialement,\nCamille Exemple\nSyndic bénévole",
            "Bonjour,\n\nVoici.\n\nCordialement,",
            "Voici.",
        ):
            m_ = courriel.documents_joints(p | dict(texte_mail=texte), "Appel 1")
            self.assertEqual(
                (m_.count("Camille Exemple"), m_.count("Syndicat des Lilas"), m_.count("Cordialement") <= 1),
                (1, 0, True),
                m_,
            )
        self.assertEqual(
            courriel.documents_joints(p | dict(signature_mail="Cordialement,\nCamille"), "Appel 1").count(
                "Cordialement"
            ),
            1,
        )
        i = courriel.invitation(p)
        self.assertTrue(
            i["objet"].startswith("[Lilas] ")
            and i["message"].endswith("Cordialement,\nCamille Exemple\nSyndic bénévole")
        )
        with (
            unittest.mock.patch("smtplib.SMTP_SSL") as serveur_,
            unittest.mock.patch("courriel.relire", return_value="x"),
        ):
            envoi = serveur_.return_value.send_message
            envoi.return_value = {}
            q = p | dict(
                smtp_mode="direct", smtp_serveur="smtp.invalid", smtp_expediteur="moi@x.invalid", smtp_secret="s"
            )
            self.assertEqual(courriel.essai(q), dict(destinataires=["moi@x.invalid"], avertissement=""))
            mail, options = envoi.call_args.args[0], envoi.call_args.kwargs
            self.assertEqual(
                (mail["From"], mail["Subject"], options),
                (
                    '"Camille, syndic" <moi@x.invalid>',
                    "[Lilas] essai de la messagerie",
                    dict(from_addr="moi@x.invalid", to_addrs=["moi@x.invalid"]),
                ),
            )
            self.assertEqual(list(mail.iter_attachments()), [])
            courriel.envoyer(q | dict(nom_expediteur=""), "s", ["a@x.invalid"], "o", "m", [])
            self.assertEqual(
                (envoi.call_args.args[0]["From"], envoi.call_args.kwargs["to_addrs"]),
                ("moi@x.invalid", ["a@x.invalid", "moi@x.invalid"]),
            )
        self.assertRaises(m.Erreur, courriel.essai, dict(smtp_mode="direct"))

    def test_copie_dans_les_messages_envoyes(self):
        """Le message envoyé est déposé tel quel dans le bon dossier. Un échec est signalé, sans second envoi."""
        import email.policy

        p = dict(
            smtp_mode="direct",
            smtp_serveur="smtp.invalid",
            smtp_expediteur="moi@x.invalid",
            smtp_secret="s",
            syndicat="Les Lilas",
            imap_copie="oui",
            imap_serveur="imap.invalid",
            imap_port="993",
        )
        local = lambda port: unittest.mock.patch(
            "imaplib.IMAP4_SSL", lambda h, n, ssl_context, timeout: imaplib.IMAP4("127.0.0.1", port, timeout)
        )
        with unittest.mock.patch("smtplib.SMTP_SSL") as smtp, unittest.mock.patch("courriel.relire", return_value="x"):
            envoi = smtp.return_value.send_message
            envoi.return_value = {}
            for dossiers, brut, nom in (
                (
                    ['(\\HasNoChildren) "/" "INBOX"', '(\\HasNoChildren \\Sent) "/" "Partis"', '() "/" "Sent"'],
                    "Partis",
                    "Partis",
                ),
                (
                    ['() "/" INBOX', '() "/" "&AMk-l&AOk-ments envoy&AOk-s"'],
                    "&AMk-l&AOk-ments envoy&AOk-s",
                    "Éléments envoyés",
                ),
                (['() "." INBOX', '() "." INBOX.Sent'], "INBOX.Sent", "INBOX.Sent"),
            ):
                port, recu = self._faux_imap(dossiers)
                with local(port):
                    self.assertEqual(courriel.verifier_envoyes(p), dict(dossier=nom))
                    self.assertEqual(recu, [])  # la vérification ne dépose rien
                    suite, avant = {}, envoi.call_count
                    courriel.envoyer(p, "s", ["a@x.invalid"], "Appel é", "Bonjour", [("a.pdf", b"%PDF-1")], suite)
                self.assertEqual((suite, envoi.call_count - avant, len(recu)), ({}, 1, 1))
                self.assertTrue(recu[0][0].startswith(f'"{brut}" (\\Seen)'), recu[0][0])
                copie = email.message_from_bytes(recu[0][1], policy=email.policy.default)
                self.assertEqual(
                    (
                        copie["Subject"],
                        copie["To"],
                        copie["Message-ID"],
                        [x.get_content() for x in copie.iter_attachments()],
                    ),
                    ("Appel é", "a@x.invalid", envoi.call_args.args[0]["Message-ID"], [b"%PDF-1"]),
                )
            # Dossier choisi à la main, dossier inconnu, mot de passe refusé.
            port, recu = self._faux_imap(['() "/" INBOX', '() "/" "Archives"'])
            with local(port):
                self.assertEqual(courriel.verifier_envoyes(p | dict(imap_dossier="archives"))["dossier"], "Archives")
                self.assertRaisesRegex(m.Erreur, "INBOX, Archives", courriel.verifier_envoyes, p)
                suite, avant = {}, envoi.call_count
                courriel.envoyer(p, "s", ["a@x.invalid"], "o", "m", [], suite)
                self.assertTrue(suite["copie"].startswith("Le message est parti, mais"))
                self.assertEqual((envoi.call_count - avant, recu), (1, []))
                suite = {}
                courriel.envoyer(p | dict(imap_copie="non"), "s", ["a@x.invalid"], "o", "m", [], suite)
                self.assertEqual(suite, {})
            with local(self._faux_imap([], refuser=True)[0]):
                self.assertRaisesRegex(m.Erreur, "mot de passe", courriel.verifier_envoyes, p)
            self.assertRaisesRegex(m.Erreur, "serveur IMAP", courriel.verifier_envoyes, p | dict(imap_serveur=""))

    def _faux_smtp(self, extensions):
        """Serveur d'envoi local, qui n'envoie rien : renvoie son port et les commandes reçues."""
        import socketserver
        import threading

        recu = []

        class Session(socketserver.StreamRequestHandler):
            def handle(self):
                dire = lambda t: self.wfile.write(t.encode() + b"\r\n")
                dire("220 essai")
                for l in self.rfile:
                    l = l.decode().strip()
                    recu.append(l)
                    if l.upper().startswith("EHLO"):
                        for x in ["essai", *extensions]:
                            dire(f"250-{x}")
                        dire("250 AUTH PLAIN")
                    elif l.upper() == "DATA":
                        dire("354 allez-y")
                        while (l := self.rfile.readline()) != b".\r\n":
                            recu.append(l.decode().strip())
                        dire("250 ok")
                    else:
                        dire("235 ok" if l.startswith("AUTH") else "221 fin" if l.upper() == "QUIT" else "250 ok")

        serveur = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Session)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        self.addCleanup(serveur.server_close)
        self.addCleanup(serveur.shutdown)
        return serveur.server_address[1], recu

    def test_accuses(self):
        """L'accusé de distribution n'est demandé qu'à un serveur qui le propose ; sinon le message part quand même."""
        import smtplib

        p = dict(smtp_serveur="smtp.invalid", smtp_expediteur="moi@x.invalid")
        notify = "NOTIFY=SUCCESS,DELAY,FAILURE"
        for extensions, demandes, rcpt, manque in (
            (["DSN"], dict(lecture=True, distribution=True), [f"RCPT TO:<a@x.invalid> {notify}"], False),
            (["DSN"], dict(), ["RCPT TO:<a@x.invalid>"], False),
            ([], dict(distribution=True), ["RCPT TO:<a@x.invalid>"], True),
        ):
            port, recu = self._faux_smtp(extensions)
            local = lambda h, n, timeout, context, port=port: smtplib.SMTP("127.0.0.1", port, timeout=5)
            suite = {}
            with (
                unittest.mock.patch("smtplib.SMTP_SSL", local),
                unittest.mock.patch("courriel.relire", return_value="x"),
            ):
                self.assertEqual(courriel.envoyer(p, "s", ["a@x.invalid"], "o", "m", [], suite, **demandes), [])
            commandes = [" ".join(l.split()) for l in recu]
            self.assertEqual(
                [
                    l.replace("rcpt ", "RCPT ").replace(" to:", " TO:")
                    for l in commandes
                    if l.upper().startswith("RCPT")
                ],
                [*rcpt, "RCPT TO:<moi@x.invalid>"],
            )
            self.assertEqual("Disposition-Notification-To: moi@x.invalid" in commandes, bool(demandes.get("lecture")))
            self.assertEqual("distribution" in suite, manque)
            self.assertIn("m", commandes)

    def test_message_thunderbird(self):
        """Une virgule, un guillemet ou une apostrophe ne coupe pas le message, et chaque pièce jointe reste entière."""
        fichiers = [os.path.join(base.DONNEES, n) for n in ("Été, 100%.pdf", "l'autre.pdf")]
        texte = 'Bonjour,\n\nL\'appel "3" = 50 %'
        arg = courriel.message_thunderbird({}, ["a@x.invalid", "b@x.invalid"], 'L\'objet, "ici"', texte, fichiers)
        champs = {k: urllib.parse.unquote(v) for k, v in (x.split("=") for x in arg.split(","))}
        self.assertEqual(
            (champs["to"], champs["subject"], champs["body"]), ("a@x.invalid, b@x.invalid", 'L\'objet, "ici"', texte)
        )
        liens = champs["attachment"].split(",")
        self.assertTrue(all(x.startswith("file:///") for x in liens), liens)
        # Sous Windows, le chemin comporte un lecteur (C:) et resolve() remplace les noms courts (RUNNER~1).
        self.assertEqual(
            [urllib.request.url2pathname(x.removeprefix("file://")) for x in liens],
            [str(pathlib.Path(f).resolve()) for f in fichiers],
        )
        self.assertNotIn("from", champs)

    def test_mise_a_jour_garde_les_mails(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(base.SCHEMA)
        db.execute("INSERT INTO coproprietaire(numero,compte,nom,email,email2) VALUES('1','451','X','a@b.fr','c@d.fr')")
        self.assertTrue(base.mettre_a_niveau(db))
        self.assertFalse(base.mettre_a_niveau(db))
        self.assertEqual(
            db.execute("SELECT email, emails FROM coproprietaire").fetchone(), ("a@b.fr", "a@b.fr\nc@d.fr")
        )
