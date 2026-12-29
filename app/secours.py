"""Dossier de secours : de quoi continuer à gérer la copropriété si le gestionnaire n'est plus là.

    <extranet>/3 Dossier de secours (ne pas partager avec tous)/
        À LIRE EN PREMIER.pdf
        Copie du AAAA-MM-JJ à HHhMM/   l'application et ses données, le dossier de passation, la base seule

Désactivé tant que l'utilisateur ne l'active pas. L'application ne partage rien elle-même. Les mots de passe et les réglages de messagerie
sont retirés de la copie de la base, qui est relue avant d'être rangée. Seules les copies créées ici sont remplacées, jamais un autre fichier.
"""

import datetime
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile

import base
import configuration
import courriel
import extranet
import metier as m
import passation
from documents import entete, feuille, fr, h, page, params
from metier import Erreur, lignes

DOSSIER, GUIDE = "3 Dossier de secours (ne pas partager avec tous)", "À LIRE EN PREMIER.pdf"
APPLICATION, PASSATION, SAUVEGARDE = (
    "1 BeneSyndic avec ses donnees.zip",
    "2 Dossier de passation.zip",
    "3 Base seule.sqlite",
)
GARDER, RAPPEL = 3, 31  # nombre de copies, et âge en jours à partir duquel un rappel s'affiche
CODE = (
    "app",
    "docs",
    "tests",
    "LICENSE",
    "LISEZMOI.txt",
    "README.md",
    "Lancer BeneSyndic.bat",
    "lancer.sh",
)  # rien d'autre : l'utilisateur a pu poser ses fichiers à côté
VIDE = dict(actif=False, prevenir="", acces="", personnes=[], partage=[], guide=False, copies=[])
SECRET = re.compile(r"secret|passe|password|token|smtp|^imap_", re.I)


def _lire(db):
    return VIDE | extranet._lire(db, "secours", {})


def actif(db):
    """Le dossier de secours est tenu à jour. Il est désactivé tant que l'utilisateur ne l'a pas demandé."""
    return _lire(db)["actif"]


def _ecrire(db, v):
    extranet._ecrire(db, "secours", v)


# --- Réglages et partage ----------------------------------------------------------------


def regler(db, d):
    """Active ou désactive le dossier de secours et choisit ce qu'il contient."""
    v = _lire(db)
    if d.get("actif") and not extranet._lire(db, "dossier", ""):
        raise Erreur("Choisissez d'abord le dossier de l'extranet.")
    adresses = courriel.adresses("\n".join(str(x) for x in d.get("mails") or []))
    if len({a.lower() for a in adresses}) > 2:
        raise Erreur("Deux personnes au plus : ce dossier contient toutes les données de la copropriété.")
    for k in ("prevenir", "acces"):
        v[k] = str(d.get(k) or "").strip()[:1000]
        if re.search(r"(mots? de passe|mdp|password|code)[^:=\n]{0,40}[:=]\s*\S", v[k], re.I):
            raise Erreur("N'écrivez pas de mot de passe ni de code ici : indiquez seulement où ils se trouvent.")
    # Un copropriétaire est retenu par son numéro : une vente ou un changement d'adresse sera alors signalé.
    v["personnes"] = [
        dict(mail=a, coproprietaire=next((n for n, mails in _actuels(db).items() if a.lower() in mails), None))
        for a in adresses
    ]
    v["actif"] = bool(d.get("actif"))
    _ecrire(db, v)


def _actuels(db):
    return {c["numero"]: {a.lower() for a in extranet._adresses(c)} for c in extranet.actuels(db)}


def noter_partage(db):
    v = _lire(db)
    v["partage"] = [p["mail"] for p in v["personnes"]]
    _ecrire(db, v)


def _partage(db, v):
    actuels, mails = _actuels(db), [p["mail"] for p in v["personnes"]]
    faits, voulus = {a.lower() for a in v["partage"]}, {a.lower() for a in mails}
    noms = {r["numero"]: r["nom_complet"] for r in lignes(db, "SELECT numero, nom_complet FROM coproprietaire")}
    alertes = []
    for p in v["personnes"]:
        n = p.get("coproprietaire")
        if n and n not in actuels:
            alertes.append(
                f"{noms.get(n, n)} n'a plus de lot : choisissez une autre personne, puis retirez-lui l'accès ({p['mail']})."
            )
        elif n and p["mail"].lower() not in actuels[n]:
            alertes.append(f"L'adresse de {noms.get(n, n)} a changé : {p['mail']} n'est plus dans sa fiche.")
    return dict(
        mails=mails,
        ajouter=[a for a in mails if a.lower() not in faits],
        retirer=[a for a in v["partage"] if a.lower() not in voulus],
        alertes=alertes,
    )


# --- La base a-t-elle changé ? ---------------------------------------------------------------


def _fichiers(sous_dossier):
    """Fichiers joints de la copropriété.

    Les dossiers de passation déjà créés n'y sont pas : le dossier de secours a le sien.
    """
    racine = os.path.join(base.dossier(), sous_dossier)
    for d, ds, fs in os.walk(racine):
        ds[:] = sorted(x for x in ds if not (sous_dossier == "documents" and d == racine and x == "Passation"))
        for f in sorted(fs):
            chemin = os.path.join(d, f)
            yield chemin, os.path.relpath(chemin, base.dossier()).replace(os.sep, "/")


def empreinte(db):
    """Change dès qu'une donnée, un fichier joint, le guide ou l'application change ; pas quand l'extranet ou la
    messagerie change.
    """
    s, v = hashlib.sha256(base.VERSION.encode()), _lire(db)
    s.update(json.dumps([v["prevenir"], v["acces"], len(base.MISES_A_JOUR)]).encode())
    for (t,) in db.execute("""SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite!_%' ESCAPE '!'
        AND name NOT IN ('extranet','modification') ORDER BY name""").fetchall():
        s.update(t.encode())
        for r in db.execute(f'SELECT * FROM "{t}" ORDER BY rowid'):
            if t != "parametre" or not (r["nom"].startswith("extranet_") or SECRET.search(r["nom"])):
                s.update(repr(tuple(r)).encode())
    for d in ("factures", "documents"):
        for chemin, nom in _fichiers(d):
            s.update(f"{nom}:{os.path.getsize(chemin)}".encode())
    return s.hexdigest()


def etat(db):
    """Ce que montre la page du dossier de secours."""
    v, racine = _lire(db), extranet._lire(db, "dossier", "")
    if not v["actif"]:
        return dict(
            actif=False,
            dossier=DOSSIER,
            personnes=[p["mail"] for p in v["personnes"]],
            prevenir=v["prevenir"],
            acces=v["acces"],
            copies=_copies(v, racine),
            a_relire=[],
        )
    copies = _copies(v, racine)
    a_jour = bool(copies) and copies[0]["empreinte"] == empreinte(db)
    return dict(
        actif=True,
        dossier=DOSSIER,
        personnes=[p["mail"] for p in v["personnes"]],
        prevenir=v["prevenir"],
        acces=v["acces"],
        copies=copies,
        a_jour=a_jour,
        vieille=not a_jour and (not copies or _age(copies[0]) > RAPPEL),
        partage=_partage(db, v),
        a_relire=passation.textes_a_relire(db),
    )


def _age(copie):
    return (datetime.date.fromisoformat(m.aujourdhui()) - datetime.date.fromisoformat(copie["le"][:10])).days


def _copies(v, racine):
    return (
        [c for c in v["copies"] if c["racine"] == racine and os.path.isdir(os.path.join(racine, DOSSIER, c["nom"]))]
        if racine
        else []
    )


def rappel(db):
    """Phrase pour le tableau de bord, ou rien."""
    v, racine = _lire(db), extranet._lire(db, "dossier", "")
    if not v["actif"]:
        return ""
    p = _partage(db, v)
    if p["alertes"] or p["retirer"]:
        return "Le partage du dossier de secours est à revoir."
    copies = _copies(v, racine)
    if copies and _age(copies[0]) <= RAPPEL:  # la base entière n'est relue que si la copie est ancienne
        return ""
    e = etat(db)
    if e["vieille"]:
        return (
            f"Le dossier de secours n'a pas été mis à jour depuis le {fr(e['copies'][0]['le'][:10])}."
            if e["copies"]
            else "Le dossier de secours est activé, mais aucune copie n'est encore faite."
        )
    return ""


# --- Copie sans mot de passe --------------------------------------------------------------------


def _est_secret(nom):
    return bool(SECRET.search(nom)) or nom in configuration.GROUPES["messagerie"] or nom == "messagerie_propre"


def copier_base(cible):
    """Copie cohérente de la base, sans mot de passe ni réglage de messagerie, y compris dans l'historique et
    l'espace libéré.
    """
    source, db = sqlite3.connect(base.fichier()), sqlite3.connect(cible, isolation_level=None)
    try:
        source.backup(db)
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA secure_delete=ON")
        db.execute("BEGIN")
        for (nom,) in db.execute("SELECT nom FROM parametre").fetchall():
            if _est_secret(nom):
                db.execute("DELETE FROM parametre WHERE nom=?", (nom,))
        for ident, cle, col in db.execute("SELECT rowid, cle, col FROM origine WHERE tbl='parametre'").fetchall():
            if _est_secret(str(cle)) or _est_secret(str(col)):
                db.execute("DELETE FROM origine WHERE rowid=?", (ident,))
        for ident, table, avant, apres in db.execute(
            "SELECT id, tbl, avant, apres FROM modification WHERE tbl IN ('parametre','origine')"
        ).fetchall():
            if any(
                _est_secret(str(r.get("nom") or r.get("cle") or ""))
                for r in map(json.loads, filter(None, (avant, apres)))
            ):
                db.execute("DELETE FROM modification WHERE id=?", (ident,))
        r = db.execute("SELECT valeur FROM parametre WHERE nom='extranet_secours'").fetchone()
        if r:  # chez celui qui prend la suite, rien n'est copié tant qu'il ne l'a pas décidé
            db.execute(
                "UPDATE parametre SET valeur=? WHERE nom='extranet_secours'",
                (json.dumps(json.loads(r[0]) | dict(actif=False), ensure_ascii=False),),
            )
        db.execute("COMMIT")
        db.execute("VACUUM")  # sans quoi les lignes retirées resteraient lisibles dans le fichier
    finally:
        db.close()
        source.close()


def verifier(chemin, reference=None):
    """Relit une copie : ouverture, intégrité, liens, absence de secret, et même contenu que la base d'origine."""
    db = sqlite3.connect(chemin)
    try:
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchone()
            and reference
            and not reference.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise Erreur("La copie de la base est abîmée : recommencez.")
        if any(_est_secret(n) for (n,) in db.execute("SELECT nom FROM parametre")):
            raise Erreur("Un réglage de messagerie est resté dans la copie : elle n'est pas rangée.")
        total = """SELECT (SELECT count(*) FROM ecriture), (SELECT coalesce(sum(debit),0)
        FROM ecriture), (SELECT coalesce(sum(credit),0) FROM ecriture), (SELECT count(*)
        FROM coproprietaire), (SELECT count(*) FROM lot)"""
        if reference and tuple(db.execute(total).fetchone()) != tuple(reference.execute(total).fetchone()):
            raise Erreur("La copie de la base est incomplète : recommencez.")
    except sqlite3.Error:
        raise Erreur("La copie de la base est illisible : recommencez.")
    finally:
        db.close()


def _application(cible, copie):
    """L'application et les données, prêtes à lancer après décompression."""
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED) as z:
        for nom in CODE:
            chemin = os.path.join(base.RACINE, nom)
            if os.path.isfile(chemin):
                z.write(chemin, f"BeneSyndic/{nom}")
            for d, ds, fs in os.walk(chemin):
                ds[:] = sorted(x for x in ds if x != "__pycache__" and not x.startswith("."))
                for f in sorted(fs):
                    if not f.endswith((".pyc", ".sqlite")):
                        z.write(
                            os.path.join(d, f),
                            "BeneSyndic/" + os.path.relpath(os.path.join(d, f), base.RACINE).replace(os.sep, "/"),
                        )
        donnees = "BeneSyndic/donnees/coproprietes/1/"
        z.write(copie, donnees + "syndic.sqlite")
        for sous in ("factures", "documents"):
            for chemin, nom in _fichiers(sous):
                z.write(chemin, donnees + nom)
        z.writestr(
            "BeneSyndic/donnees/configuration.json",
            json.dumps(
                {g: x for g, x in configuration.lire().items() if g != "messagerie"}, ensure_ascii=False, indent=2
            ),
        )
    with zipfile.ZipFile(cible) as z, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if z.testzip() or not {
            "BeneSyndic/app/serveur.py",
            "BeneSyndic/Lancer BeneSyndic.bat",
            donnees + "syndic.sqlite",
        } <= set(z.namelist()):
            raise Erreur("La copie de l'application est incomplète : recommencez.")
        verifier(z.extract(donnees + "syndic.sqlite", tmp))


# --- Mise à jour du dossier ----------------------------------------------------------------------


def _controler_dossier(db):
    racine = extranet._lire(db, "dossier", "")
    if not racine or not os.path.isdir(racine):
        raise Erreur(
            f"Le dossier {racine or 'de l’extranet'} est introuvable. Vérifiez que Google Drive pour ordinateur est ouvert et connecté."
        )
    cible = os.path.join(racine, DOSSIER)
    # Un raccourci vers un dossier partagé.
    if os.path.normcase(os.path.dirname(os.path.realpath(cible))) != os.path.normcase(os.path.realpath(racine)):
        raise Erreur(f"« {DOSSIER} » doit être un vrai dossier, directement dans {racine}.")
    return racine, cible


def avancer(db, d, rendre, imprimer):
    """Une étape de la copie. Ne fait rien si la base n'a pas changé depuis la dernière."""
    v = _lire(db)
    if not v["actif"]:
        raise Erreur("Le dossier de secours n'est pas activé.")
    racine, cible = _controler_dossier(db)
    if d.get("travail"):
        t = passation.reprendre(d["travail"])
    else:
        copies, trace = _copies(v, racine), empreinte(db)
        if copies and copies[0]["empreinte"] == trace and os.path.isfile(os.path.join(cible, GUIDE)):
            return dict(reste=0, inchange=True, copie=copies[0]["nom"])
        if os.path.exists(os.path.join(cible, GUIDE)) and not v["guide"]:
            raise Erreur(
                f"Un fichier « {GUIDE} », qui ne vient pas de BénéSyndic, est déjà dans ce dossier : il est gardé. Déplacez-le, puis recommencez."
            )
        t = passation.commencer(db, dict(fin=m.aujourdhui(), annees=10, genre="secours"), rendre)
        t["empreinte"], t["guide"] = trace, os.path.join(t["tmp"].name, "guide.pdf")
        t["a_imprimer"].append(dict(chemin=GUIDE, doc="secours", q={}, source=t["guide"]))
    try:
        reste = passation.avancer(t, imprimer)
        if reste:
            return dict(travail=t["id"], reste=reste, total=len(t["a_imprimer"]))
        copie = _ranger(db, v, t, racine, cible)
    except PermissionError as e:
        raise Erreur(
            f"Le fichier « {os.path.basename(e.filename or '')} » est ouvert ou protégé : fermez-le, puis recommencez."
        )
    except OSError as e:
        raise Erreur(
            f"Écriture impossible dans le dossier de secours ({e.strerror or e}). Vérifiez que Google Drive est ouvert et qu'il reste de la place."
        )
    passation.abandonner(t["id"])
    return dict(reste=0, inchange=False, copie=copie)


def _somme(chemin):
    s = hashlib.sha256()
    with open(chemin, "rb") as f:
        while bloc := f.read(1 << 20):
            s.update(bloc)
    return s.digest()


def _ranger(db, v, t, racine, cible):
    prets = {n: os.path.join(t["tmp"].name, n) for n in (APPLICATION, PASSATION, SAUVEGARDE)}
    copier_base(prets[SAUVEGARDE])
    verifier(prets[SAUVEGARDE], db)
    _application(prets[APPLICATION], prets[SAUVEGARDE])
    passation.ecrire(t, prets[PASSATION])
    nom = f"Copie du {datetime.datetime.now():%Y-%m-%d à %Hh%M}"
    while os.path.exists(os.path.join(cible, nom)):
        nom += " bis"
    os.makedirs(os.path.join(cible, nom))
    faits = []
    try:
        for n, source in prets.items():
            depose = os.path.join(cible, nom, n)
            faits.append(depose)
            shutil.copyfile(source, depose)
            if _somme(depose) != _somme(source):
                raise Erreur(f"« {n} » a été mal copié dans l'extranet : recommencez.")
        verifier(os.path.join(cible, nom, SAUVEGARDE), db)
        shutil.copyfile(t["guide"], os.path.join(cible, GUIDE))
    except BaseException:  # une copie incomplète ne doit pas passer pour une bonne
        _retirer(os.path.join(cible, nom), [os.path.basename(x) for x in faits])
        raise
    v["guide"] = True
    v["copies"].insert(
        0,
        dict(
            nom=nom,
            le=f"{datetime.datetime.now():%Y-%m-%d %H:%M}",
            empreinte=t["empreinte"],
            racine=racine,
            taille=sum(os.path.getsize(x) for x in faits),
        ),
    )
    siennes = [c for c in v["copies"] if c["racine"] == racine]
    for vieille in siennes[GARDER:]:
        _retirer(os.path.join(cible, vieille["nom"]), prets)
        v["copies"].remove(vieille)
    _ecrire(db, v)
    return nom


def _retirer(dossier, noms):
    """Enlève les fichiers d'une copie faite ici, et son dossier s'il ne contient rien d'autre."""
    for n in noms:
        try:
            os.remove(os.path.join(dossier, n))
        except OSError:
            pass
    try:
        os.rmdir(dossier)
    except OSError:
        pass


# --- Guide ------------------------------------------------------------------------------------------


def guide(db):
    """Mode d'emploi à donner à la personne qui prendrait la suite."""
    p, v = params(db), _lire(db)
    multi = lambda t: "<br>".join(h(x) for x in t.splitlines())
    a_completer = "<br>".join(["." * 110] * 3)
    corps = entete(p, "À lire en premier", "Que faire si la personne qui gère la copropriété n'est plus là")
    corps += f"""<p>Ce dossier permet de continuer à gérer la copropriété, sans rien perdre. Vous n'avez pas besoin de vous y connaître en informatique : suivez les étapes dans l'ordre.
Il contient les noms, adresses et comptes de tous les copropriétaires : ne le transmettez qu'à la personne qui prend la suite.</p>
<h2>1. Prévenir</h2>
<p>{multi(v['prevenir']) if v['prevenir'] else 'Personnes à prévenir (conseil syndical, banque, assurance, entreprises) :<br>' + a_completer}</p>
<p>Il faut ensuite désigner un nouveau syndic en assemblée générale. S'il n'y a plus de syndic, tout copropriétaire peut convoquer une assemblée dans ce seul but. Les règles sont expliquées sur service-public.gouv.fr, fiche F39760, « Comment faire lorsque la copropriété n'a plus de syndic ? ».</p>
<h2>2. Choisir comment continuer</h2>
<p><b>Un syndic professionnel, ou un autre logiciel :</b> remettez-lui « {PASSATION} », dans la copie la plus récente. Il contient les comptes, les documents et un bordereau. Rien n'est à installer.</p>
<p><b>Un autre bénévole, avec BénéSyndic :</b> suivez l'étape 3.</p>
<h2>3. Installer BénéSyndic sur un autre ordinateur</h2>
<ol><li>Sur un ordinateur Windows, ouvrez www.python.org/downloads, téléchargez Python et installez-le. Si la case « Add python.exe to PATH » est proposée, cochez-la.</li>
<li>Dans ce dossier, ouvrez la copie la plus récente : c'est celle dont la date est la plus grande.</li>
<li>Copiez « {APPLICATION} » sur l'ordinateur, par exemple dans Documents. Faites un clic droit dessus, puis « Extraire tout ».</li>
<li>Ouvrez le dossier « BeneSyndic » obtenu, puis double-cliquez sur « Lancer BeneSyndic.bat ». Si Windows affiche un avertissement, choisissez « Informations complémentaires », puis « Exécuter quand même ».</li>
<li>BénéSyndic s'ouvre dans le navigateur, avec toutes les données et les factures. Vérifiez la date de la dernière écriture dans « Journaux ».</li></ol>
<p>Une fenêtre noire reste ouverte pendant l'utilisation : c'est normal. Microsoft Edge ou Google Chrome est nécessaire pour les PDF. Le mode d'emploi est dans « LISEZMOI.txt ».</p>
<p>BénéSyndic est déjà installé ? « {SAUVEGARDE} » se recharge dans « Sauvegardes », « Recharger une sauvegarde ». Ce fichier ne contient pas les factures PDF.</p>
<h2>4. Retrouver les accès</h2>
<p>Aucun mot de passe n'est dans ce dossier : ils ont été retirés. Ils se trouvent ici :</p>
<p>{multi(v['acces']) if v['acces'] else '(à compléter par le gestionnaire : endroit ou personne, jamais le mot de passe lui-même)<br>' + a_completer}</p>
<ul><li><b>Banque :</b> le nouveau syndic demande son propre accès, avec le procès-verbal qui le désigne. N'utilisez pas les codes de l'ancien.</li>
<li><b>Mail de la copropriété et compte Google :</b> la personne qui prend la suite doit pouvoir ouvrir ce mail et recevoir le code de la validation en deux étapes. Changez ensuite le mot de passe et le téléphone enregistrés.</li>
<li><b>Envoi des mails dans BénéSyndic :</b> à régler de nouveau dans « Messagerie ».</li></ul>
<h2>Pour le gestionnaire, dès maintenant</h2>
<p>Ouvrez le compte Google avec le mail de la copropriété, pas avec votre mail personnel : il restera utilisable sans vous. Ajoutez un second moyen de validation en deux étapes (codes de secours ou téléphone d'un membre du conseil syndical), et dites à une personne de confiance où trouver les accès.</p>"""
    return page("À lire en premier", feuille(corps), style="ol li,ul li{margin:1.2mm 0}h2{break-after:avoid}")
