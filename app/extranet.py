"""Extranet : range les documents dans un dossier que Google Drive (ou un service semblable) synchronise.

    <dossier>/1 Dossiers communs/  partagé en lecture avec tous les copropriétaires
    <dossier>/2 Dossiers privés/   un sous-dossier par copropriétaire, partagé avec lui seul

L'application ne se connecte à aucun service : le partage se fait à la main, une fois par dossier. Elle ne remplace et
ne supprime que les fichiers qu'elle a créés (table extranet) ; ceux que l'utilisateur dépose sont laissés tels quels, sauf
s'il clique sur « Remplacer ».
"""

import collections
import datetime
import hashlib
import json
import os
import re
import shutil
import string
import tempfile

import base
import courriel
import courriers
import documents
import factures
import metier as m
from metier import Erreur, lignes, un
from releves import majuscules

COMMUN, PRIVE = "1 Dossiers communs", "2 Dossiers privés"
ANCIENS_NOMS = {COMMUN: "1 Commun à tous", PRIVE: "2 Dossiers privés (ne pas partager)"}  # avant la version 1.23
GENERAUX = "Documents généraux"
A_REMPLIR = ("Règlement de copropriété", "Plans", "Diagnostics", "Assurances et contrats", "Procès-verbaux d'assemblée")


def nom_sur(texte, taille=80):
    """Nom de fichier ou de dossier accepté par Windows et par Google Drive."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", " ".join(str(texte).split()))
    return t[:taille].strip(" .") or "sans nom"


def _lire(db, nom, defaut):
    v = un(db, "SELECT valeur FROM parametre WHERE nom=?", f"extranet_{nom}")
    return json.loads(v) if v else defaut


def _ecrire(db, nom, valeur):
    db.execute(
        "INSERT INTO parametre VALUES(?,?) ON CONFLICT(nom) DO UPDATE SET valeur=excluded.valeur",
        (f"extranet_{nom}", json.dumps(valeur, ensure_ascii=False)),
    )


def _exercice_ouvert(db):
    return un(db, "SELECT min(annee) FROM exercice WHERE cloture_le IS NULL") or un(
        db, "SELECT max(annee) FROM exercice"
    )


def actuels(db):
    """Copropriétaires qui possèdent un lot, hors syndicat."""
    return lignes(
        db,
        """SELECT * FROM coproprietaire c WHERE NOT syndicat
        AND EXISTS(SELECT 1 FROM lot WHERE coproprietaire=c.numero) ORDER BY numero""",
    )


# --- Réglages -------------------------------------------------------------------


def emplacements():
    """Dossiers Google Drive trouvés sur cet ordinateur."""
    racines = [f"{l}:\\" for l in string.ascii_uppercase[3:]] if os.name == "nt" else []
    racines += [os.path.expanduser("~"), os.path.join(os.path.expanduser("~"), "Google Drive")]
    res = [os.path.join(r, n) for r in racines for n in ("Mon Drive", "My Drive")]
    return [d for d in res if os.path.isdir(d)]


def regler(db, dossier, depuis):
    """Choisit le dossier Google Drive et la première année à y ranger."""
    dossier = str(dossier).strip().strip('"')
    if not os.path.isabs(dossier):
        raise Erreur("Indiquez le chemin complet du dossier, par exemple G:\\Mon Drive\\Extranet.")
    dossier = os.path.normpath(dossier)
    a, b = (os.path.normcase(os.path.realpath(x)) for x in (dossier, base.RACINE))
    c = os.path.normcase(os.path.realpath(base.DONNEES))
    dans = lambda x, y: x == y or x.startswith(y.rstrip(os.sep) + os.sep)
    if any(dans(a, x) or dans(x, a) for x in (b, c)):
        raise Erreur(
            "Ce dossier contient BénéSyndic ou se trouve dedans : vos données pourraient être partagées. Choisissez un dossier à part."
        )
    for autre in base.coproprietes():
        if autre["id"] != base.copropriete():
            with base.dans(autre["id"]):
                x = base.ouvrir()
                try:
                    pris = _lire(x, "dossier", "")
                finally:
                    x.close()
            pris = pris and os.path.normcase(os.path.realpath(pris))
            if pris and (dans(a, pris) or dans(pris, a)):
                raise Erreur(
                    f"Ce dossier sert déjà à l'extranet de « {autre['nom']} ». Choisissez un dossier à part pour chaque copropriété."
                )
    if not os.path.isdir(dossier):
        if not os.path.isdir(os.path.dirname(dossier)):
            raise Erreur("Emplacement introuvable. Vérifiez que Google Drive pour ordinateur est ouvert et connecté.")
        os.mkdir(dossier)
    if os.path.normcase(dossier) != os.path.normcase(_lire(db, "dossier", "")):
        db.execute("DELETE FROM extranet")  # les fichiers déjà rangés ailleurs restent en place
    _ecrire(db, "dossier", dossier)
    _ecrire(db, "depuis", int(depuis))


def choisir(db, cle, valeur):
    _ecrire(db, "choix", _lire(db, "choix", {}) | {str(cle): bool(valeur)})


# --- Ce qui doit être en ligne ----------------------------------------------------


def _mots(t):
    return set(re.findall(r"[A-Z0-9]{3,}", majuscules(t)))


def _dossier_prive(racine, c):
    """(nom du dossier, problème).

    Le dossier se reconnaît à son numéro : il garde ainsi son partage si le nom est corrigé.
    """
    voulu, parent = nom_sur(f"{c['numero']} {c['nom_complet']}"), _absolu(racine, PRIVE)
    trouves = [
        d
        for d in (os.listdir(parent) if os.path.isdir(parent) else [])
        if d.split(" ")[0] == c["numero"] and os.path.isdir(os.path.join(parent, d))
    ]
    if not trouves:
        return voulu, ""
    if len(trouves) > 1:
        return None, f"Plusieurs dossiers privés portent le numéro {c['numero']} : gardez-en un seul."
    # Garde-fou : un dossier au nom d'une autre personne est peut-être partagé avec elle.
    if trouves[0] != voulu and not _mots(trouves[0].split(" ", 1)[-1]) & _mots(c["nom_complet"]):
        return (
            None,
            f"Le dossier privé « {trouves[0]} » ne correspond pas à {c['nom_complet']}. Vérifiez avec qui il est partagé, puis renommez-le « {voulu} ».",
        )
    return trouves[0], ""


def annees(db, depuis):
    """Exercices à ranger dans l'extranet."""
    fin = max(_exercice_ouvert(db) + 1, int(m.aujourdhui()[:4]))
    return [
        r[0]
        for r in db.execute("SELECT annee FROM exercice UNION SELECT annee FROM budget ORDER BY 1")
        if depuis <= r[0] <= fin
    ]


def plan(db, racine, depuis):
    """Documents possibles, avec leur chemin, et problèmes rencontrés.

    Un appel ne va que dans le dossier de son destinataire.
    """
    choix, ans, docs, problemes = _lire(db, "choix", {}), annees(db, depuis), [], []

    def ajouter(cle, groupe, titre, chemin, defaut=True, note="", fixe=False, **x):
        """fixe : toujours publié, sans case à cocher."""
        choisi = fixe or choix.get(cle, defaut)
        docs.append(dict(cle=cle, groupe=groupe, titre=titre, chemin=chemin, choisi=choisi, note=note, fixe=fixe, **x))

    ajouter(
        "carnet",
        "Documents généraux",
        "Carnet d'entretien",
        f"{COMMUN}/{GENERAUX}/Carnet d'entretien.pdf",
        doc="carnet",
        q={},
        note="Affiche les téléphones et mails du conseil syndical, s'ils y sont saisis.",
    )
    clos = {r[0] for r in db.execute("SELECT annee FROM exercice WHERE cloture_le IS NOT NULL")}
    existants = {r[0] for r in db.execute("SELECT annee FROM exercice")}
    doutes = {r[0] for r in db.execute("SELECT annee FROM budget_doute")}
    budgets = {r[0] for r in db.execute("SELECT annee FROM budget")}
    factures = {}
    for f in lignes(
        db,
        """SELECT f.*, min(e.date) date, e.libelle, x.annee FROM facture f JOIN ecriture e ON e.piece=f.piece
        JOIN exercice x ON e.date BETWEEN x.debut AND x.fin GROUP BY f.id ORDER BY date, f.id""",
    ):
        factures.setdefault(f["annee"], []).append(f)
    for a in reversed(ans):
        q = dict(annee=str(a))
        if a in budgets:
            futur = a > _exercice_ouvert(db)
            ajouter(
                f"budget:{a}",
                str(a),
                f"Budget {a}",
                f"{COMMUN}/{a}/Budget {a}.pdf",
                not futur and a not in doutes,
                doc="budget",
                q=q | dict(seul="1"),
                note=(
                    "À cocher une fois voté."
                    if futur
                    else "Certains montants sont à vérifier (page Budgets)." if a in doutes else ""
                ),
            )
        if a in existants:
            ajouter(
                f"depenses:{a}",
                str(a),
                f"Relevé général des dépenses {a}",
                f"{COMMUN}/{a}/Relevé général des dépenses {a}.pdf",
                a in clos,
                doc="depenses",
                q=q,
                note="" if a in clos else "Exercice non clôturé : relevé provisoire.",
            )
        pris = set()
        for f in factures.get(a, []):
            nom = nom_sur(f["fichier"].rsplit("/", 1)[-1][:-4], 100)
            while nom.lower() in pris:
                nom += " bis"
            pris.add(nom.lower())
            ajouter(
                f"facture:{f['empreinte']}",
                str(a),
                f"Facture du {documents.fr(f['date'])}, {f['libelle']}",
                f"{COMMUN}/{a}/Factures/{nom}.pdf",
                facture=f["id"],
                empreinte=f["empreinte"],
            )
    copros = {}
    for c in actuels(db):
        nom, probleme = _dossier_prive(racine, c) if racine else (nom_sur(f"{c['numero']} {c['nom_complet']}"), "")
        copros[c["numero"]] = c | dict(dossier=nom)
        if probleme:
            problemes.append(probleme)
    poses = {r["cle"]: r["chemin"].rsplit("/", 1)[-1] for r in lignes(db, "SELECT cle, chemin FROM extranet")}
    pris, noms = {}, collections.defaultdict(set)
    for l in lignes(
        db,
        """SELECT DISTINCT a.*, l.coproprietaire, x.annee FROM appel a JOIN appel_ligne l ON l.appel=a.id
        JOIN exercice x ON a.date BETWEEN x.debut AND x.fin ORDER BY a.date, a.id""",
    ):
        a, c = l["annee"], copros.get(l["coproprietaire"])
        if a not in ans or not c or not c["dossier"]:
            continue
        nom, titre = nom_sur(f"{l['date']} {l['libelle']}"), m.titre_appel(db, l)
        vus = pris.setdefault(c["numero"], set())
        while nom.lower() in vus:
            nom += " bis"
        vus.add(nom.lower())
        cle, debut = f"appel:{c['numero']}:{nom}", courriers.nom_operation(titre)
        fichier = poses.get(cle)  # un fichier déjà partagé garde son nom
        if not fichier:
            voisins = {v.lower() for k, v in poses.items() if k.startswith(f"appel:{c['numero']}:")} | noms[
                (c["numero"], a)
            ]
            while f"{debut}_{c['numero']}.pdf" in voisins:
                debut += "_bis"
            fichier = f"{debut}_{c['numero']}.pdf"
        noms[(c["numero"], a)].add(fichier.lower())
        ajouter(
            cle,
            c["nom_complet"],
            f"{titre}, {documents.fr(l['date'])}",
            f"{PRIVE}/{c['dossier']}/{a}/{fichier}",
            doc="appel",
            q=dict(id=str(l["id"]), copro=c["numero"], copie="1"),
            prive=c["numero"],
        )
    for r in lignes(
        db,
        """SELECT r.*, coalesce(x.annee, CAST(substr(r.date,1,4) AS INTEGER)) annee FROM relance r
        LEFT JOIN exercice x ON r.date BETWEEN x.debut AND x.fin ORDER BY r.date, r.id""",
    ):
        a, n, c = r["annee"], r["coproprietaire"], copros.get(r["coproprietaire"])
        if a < depuis or not c or not c["dossier"]:
            continue
        titre, cle = m.NIVEAUX[r["niveau"]], f"relance:{n}:{r['date']}:{r['niveau']}"
        fichiers = courriers.fichiers_relance(r["date"], n, r["niveau"])
        ajouter(
            cle,
            c["nom_complet"],
            f"{titre}, {documents.fr(r['date'])}",
            f"{PRIVE}/{c['dossier']}/{a}/{poses.get(cle, fichiers[0])}",
            doc="relance",
            q=dict(date=r["date"], niveaux=f"{n}:{r['niveau']}", copro=n),
            prive=n,
            source=courriers.original(db, dict(genre="relance", date=r["date"]), *fichiers),
        )
    # Seulement les exercices clôturés ici : l'application n'a pas le détail de ceux qui viennent d'un autre logiciel.
    for r in lignes(
        db,
        """SELECT s.annee, s.coproprietaire n FROM cloture_solde s JOIN exercice x ON x.annee=s.annee
        WHERE x.cloture_le IS NOT NULL ORDER BY 1, 2""",
    ):
        a, n, c = r["annee"], r["n"], copros.get(r["n"])
        if a < depuis or not c or not c["dossier"]:
            continue
        titre, q = f"Répartition des charges {a}", dict(annee=str(a), copro=n)
        fichier = f"{courriers.nom_operation(titre)}_{n}.pdf"
        ajouter(
            f"repartition:{n}:{a}",
            c["nom_complet"],
            titre,
            f"{PRIVE}/{c['dossier']}/{a}/{fichier}",
            fixe=True,
            doc="repartition",
            q=q,
            prive=n,
            source=courriers.original(
                db, q | dict(genre="repartition"), fichier, f"{courriers.nom_fichier(titre)}_{n}.pdf"
            ),
        )
    return docs, copros, problemes


IGNORES = re.compile(r"^(~\$|\.)|^(desktop\.ini|thumbs\.db)$|\.(tmp|part|crdownload|lnk)$", re.I)
SANS_CONTENU = (
    ".gdoc",
    ".gsheet",
    ".gslides",
    ".gform",
    ".gdraw",
    ".gmap",
    ".gsite",
)  # simples liens vers Google, sans le document
MOTS_CLES = (  # pièce du bordereau de passation, reconnue au nom du dossier, sinon à celui du fichier
    ("assemblees", r"PROCES.?VERBA|\bPV\b|ASSEMBLEE|\bAG\b"),
    ("assurances", r"ASSURANCE|SINISTRE|\bMRI\b"),
    ("diagnostics", r"DIAGNOSTIC|\bDPE\b|\bDTG\b|\bPPT\b|\bPPPT\b|AMIANTE|PLOMB|TERMITE|AUDIT"),
    ("contrats", r"CONTRAT"),
    ("reglement", r"REGLEMENT|ETAT DESCRIPTIF|\bEDD\b|\bRCP\b|MODIFICATIF"),
    ("plans", r"\bPLANS?\b"),
)


def _piece(chemin):
    *dossiers, nom = chemin.split("/")
    connus = [
        [k for k, mots in MOTS_CLES if re.search(mots, majuscules(x).replace("_", " "))]
        for x in (" ".join(dossiers), nom)
    ]
    # « Assurances et contrats » désigne deux pièces : le nom du fichier tranche.
    return next((k for k in connus[1] if k in connus[0]), None) or next(iter(connus[0] or connus[1]), "autres")


def generaux(db):
    """Fichiers que l'utilisateur a mis dans les documents généraux du dossier commun. Ils sont seulement lus."""
    racine = _lire(db, "dossier", "")
    if not racine:
        return dict(dossier="", present=False, fichiers=[])
    depart, res = _absolu(racine, f"{COMMUN}/{GENERAUX}"), []
    faits = {r["chemin"] for r in lignes(db, "SELECT chemin FROM extranet")}
    for d, sous, noms in os.walk(depart):
        sous[:] = sorted((x for x in sous if not x.startswith(".")), key=str.lower)
        for n in sorted(noms, key=str.lower):
            plein = os.path.join(d, n)
            chemin = os.path.relpath(plein, depart).replace(os.sep, "/")
            if IGNORES.search(n) or os.path.islink(plein) or f"{COMMUN}/{GENERAUX}/{chemin}" in faits:
                continue
            try:
                octets = os.path.getsize(plein)
            except OSError:
                octets = None
            res.append(
                dict(
                    chemin=chemin,
                    piece=_piece(chemin),
                    taille=octets,
                    lien=n.lower().endswith(SANS_CONTENU),
                    source=plein,
                )
            )
    return dict(dossier=depart, present=os.path.isdir(depart), fichiers=res)


def _signature(html):
    """Empreinte du contenu, sans la date d'édition : un document inchangé n'est pas refait chaque jour."""
    html = re.sub(r"(Édité le|Carnet d'entretien) \d\d/\d\d/\d{4}", r"\1", html)
    return hashlib.sha256(html.encode()).hexdigest()


def _absolu(racine, chemin):
    """Emplacement sur le disque, y compris tant que les deux grands dossiers portent leur ancien nom."""
    tete, *reste = chemin.split("/")
    if tete in _a_renommer(racine):
        tete = ANCIENS_NOMS[tete]
    return os.path.join(racine, tete, *reste)


def _a_renommer(racine):
    return [
        n
        for n, a in ANCIENS_NOMS.items()
        if racine and os.path.isdir(os.path.join(racine, a)) and not os.path.exists(os.path.join(racine, n))
    ]


def _en_double(racine):
    """Ancien et nouveau dossier présents ensemble : l'application ne choisit pas à la place de l'utilisateur, car
    chacun peut être partagé.
    """
    return [
        f"Les dossiers « {a} » et « {n} » existent tous les deux. Gardez celui que vous avez partagé, avec le nom « {n} », et déplacez-y le contenu de l'autre avant de le supprimer."
        for n, a in ANCIENS_NOMS.items()
        if racine and os.path.isdir(os.path.join(racine, a)) and os.path.exists(os.path.join(racine, n))
    ]


def _renommer(racine):
    """Le dossier est renommé, pas recréé : il garde son contenu et ses partages."""
    for n in _a_renommer(racine):
        os.rename(os.path.join(racine, ANCIENS_NOMS[n]), os.path.join(racine, n))


def comparer(db, rendre):
    """État de chaque document : « a_jour », « creer », « refaire », « bloque » ou « non » ; et fichiers à retirer."""
    racine, depuis = _lire(db, "dossier", ""), _lire(db, "depuis", _exercice_ouvert(db) - 2)
    docs, copros, problemes = plan(db, racine, depuis)
    problemes = _en_double(racine) + problemes
    faits = {r["cle"]: r for r in lignes(db, "SELECT * FROM extranet")}
    for d in docs:
        if not d["choisi"]:
            d["etat"] = "non"
            continue
        f, la = faits.get(d["cle"]), bool(racine) and os.path.isfile(_absolu(racine, d["chemin"]))
        if d.get("source"):  # le courrier envoyé, tel quel
            with open(d["source"], "rb") as x:
                d["empreinte"] = hashlib.sha256(x.read()).hexdigest()
        elif f and la and f["empreinte"] and d.get("doc") == "relance":
            d["empreinte"] = f["empreinte"]  # déjà en ligne : un règlement reçu depuis ne change pas un ancien courrier
        elif "doc" in d:
            try:
                d["empreinte"] = _signature(rendre(db, d["doc"], d["q"]))
            except Erreur as e:
                d["etat"], d["note"] = "bloque", str(e)
                continue
        # Le fichier est le nôtre s'il est à sa place connue, ou si l'utilisateur a renommé le dossier.
        notre = f and (f["chemin"] == d["chemin"] or not os.path.isfile(_absolu(racine, f["chemin"])))
        if la and not notre:
            d["etat"], d["remplacer"] = "bloque", True
            d["note"] = (
                "Un fichier du même nom, que BénéSyndic n'a pas rangé, est déjà dans le dossier : il est gardé. Cliquez sur « Remplacer » pour y mettre le document à jour."
            )
        elif not la:
            d["etat"] = "creer"
        else:
            d["etat"] = "a_jour" if f["empreinte"] == d["empreinte"] else "refaire"
    connus = {d["cle"]: d for d in docs}

    def garder(f):
        d = connus.get(f["cle"])
        if d:
            return d["etat"] == "bloque" or (
                d["choisi"] and (f["chemin"] == d["chemin"] or not os.path.isfile(_absolu(racine, f["chemin"])))
            )
        num = f["cle"].split(":")[1] if f["cle"].startswith(("appel:", "relance:", "repartition:")) else None
        # Un ancien copropriétaire garde ses propres courriers, et un dossier privé douteux n'est pas touché.
        return num is not None and not (num in copros and copros[num]["dossier"])

    retirer = [f for f in faits.values() if not garder(f)]
    return dict(racine=racine, depuis=depuis, docs=docs, copros=copros, problemes=problemes, retirer=retirer)


def remplacer(db, cle, rendre):
    """L'utilisateur accepte que l'application remplace, à la prochaine mise à jour, un fichier qu'elle n'a pas rangé."""
    d = next((d for d in comparer(db, rendre)["docs"] if d["cle"] == cle and d.get("remplacer")), None)
    if not d:
        raise Erreur("Ce document n'est plus bloqué : rechargez la page.")
    db.execute("INSERT OR REPLACE INTO extranet VALUES(?,?,'',?)", (cle, d["chemin"], m.aujourdhui()))


# --- Rangement --------------------------------------------------------------------


def _preparer_dossiers(db, racine, depuis, copros):
    """Crée les dossiers qui manquent, sans toucher à ce que l'utilisateur a déjà rangé."""
    generaux = os.path.join(racine, COMMUN, GENERAUX)
    if not os.path.isdir(generaux):  # une seule fois : l'utilisateur peut ensuite les organiser à son goût
        for n in A_REMPLIR:
            os.makedirs(os.path.join(generaux, n))
    ans = [a for a in annees(db, depuis) if a <= _exercice_ouvert(db)]
    for a in ans:
        os.makedirs(os.path.join(racine, COMMUN, str(a), "Factures"), exist_ok=True)
    for c in copros.values():
        for a in ans if c["dossier"] else []:
            os.makedirs(os.path.join(racine, PRIVE, c["dossier"], str(a)), exist_ok=True)


def ranger(db, rendre, imprimer, maximum=6):
    """Met le dossier à jour, par petits lots de PDF. Renvoie ce qui reste à faire."""
    e = comparer(db, rendre)
    racine = e["racine"]
    if not racine:
        raise Erreur("Choisissez d'abord le dossier de l'extranet.")
    if not os.path.isdir(racine):
        raise Erreur(
            f"Le dossier {racine} est introuvable. Vérifiez que Google Drive pour ordinateur est ouvert et connecté."
        )
    if _en_double(racine):
        raise Erreur(_en_double(racine)[0])
    try:
        _renommer(racine)
        _preparer_dossiers(db, racine, e["depuis"], e["copros"])
        for f in e["retirer"]:
            try:
                os.remove(_absolu(racine, f["chemin"]))
            except FileNotFoundError:
                pass
            db.execute("DELETE FROM extranet WHERE cle=?", (f["cle"],))
        a_faire = [d for d in e["docs"] if d["etat"] in ("creer", "refaire")]
        copies = [d for d in a_faire if "facture" in d or d.get("source")]
        pdf = [d for d in a_faire if d not in copies]
        manquantes = 0
        for d in copies:
            source = d.get("source") or factures.emplacement(
                un(db, "SELECT fichier FROM facture WHERE id=?", d["facture"])
            )
            if source:
                _deposer(db, racine, d, source)
            else:
                manquantes += 1
        lot = pdf[:maximum]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            pieces = [(os.path.join(tmp, f"{i}.pdf"), d["doc"], d["q"]) for i, d in enumerate(lot)]
            if pieces:
                imprimer(pieces)
            for (sortie, _, _), d in zip(pieces, lot):
                _deposer(db, racine, d, sortie)
    except PermissionError as x:
        raise Erreur(
            f"Le fichier « {os.path.basename(x.filename or '')} » est ouvert ou protégé : fermez-le, puis recommencez."
        )
    except OSError as x:
        raise Erreur(
            f"Écriture impossible dans le dossier de l'extranet ({x.strerror or x}). Vérifiez que Google Drive est ouvert et qu'il reste de la place."
        )
    return dict(
        faits=len(copies) - manquantes + len(lot),
        retires=len(e["retirer"]),
        reste=len(pdf) - len(lot),
        manquantes=manquantes,
    )


def _deposer(db, racine, d, source):
    cible = _absolu(racine, d["chemin"])
    os.makedirs(os.path.dirname(cible), exist_ok=True)
    shutil.copyfile(source, cible)  # écrit dans le fichier existant, pour qu'il garde son lien Google Drive
    db.execute(
        "INSERT OR REPLACE INTO extranet VALUES(?,?,?,?)",
        (d["cle"], d["chemin"], d["empreinte"], f"{datetime.datetime.now():%Y-%m-%d %H:%M}"),
    )


# --- Partage ------------------------------------------------------------------------


def _adresses(c):
    try:
        return courriel.adresses(c["emails"]) or courriel.adresses(c["email"])
    except Erreur:
        return []


def partages(db, copros):
    """Avec qui chaque dossier doit être partagé, comparé à ce que l'utilisateur a noté comme fait."""
    faits, res = _lire(db, "partages", {}), []
    tous = list({a.lower(): a for c in copros.values() for a in _adresses(c)}.values())
    voulus = [("commun", "Tous les copropriétaires", COMMUN, tous)] + [
        (n, c["nom_complet"], f"{PRIVE}/{c['dossier'] or '?'}", _adresses(c)) for n, c in copros.items()
    ]
    for cle, nom, dossier, mails in voulus:
        avant, bas = faits.get(cle, []), {a.lower() for a in mails}
        res.append(
            dict(
                cle=cle,
                nom=nom,
                dossier=dossier,
                mails=mails,
                ajouter=[a for a in mails if a.lower() not in {x.lower() for x in avant}],
                retirer=[a for a in avant if a.lower() not in bas],
                sans_mail=[c["nom_complet"] for c in copros.values() if not _adresses(c)] if cle == "commun" else [],
            )
        )
    for n, avant in faits.items():
        if n != "commun" and n not in copros and avant:
            nom = un(db, "SELECT nom_complet FROM coproprietaire WHERE numero=?", n) or n
            res.append(
                dict(
                    cle=n,
                    nom=f"{nom} (parti)",
                    dossier=f"{PRIVE}/{n} …",
                    mails=[],
                    ajouter=[],
                    retirer=avant,
                    sans_mail=[],
                )
            )
    return res


def noter_partage(db, cle, mails):
    """Note les adresses auxquelles un dossier est partagé."""
    f = _lire(db, "partages", {})
    f[str(cle)] = courriel.adresses("\n".join(mails))
    _ecrire(db, "partages", {k: v for k, v in f.items() if v})


def etat(db, rendre):
    """Ce que montre la page de l'extranet : dossiers, documents à créer, accès à donner ou à retirer."""
    e = comparer(db, rendre)
    if not e["racine"]:
        pistes = emplacements()
        immeuble = un(db, "SELECT valeur FROM parametre WHERE nom='immeuble'") or ""
        e["proposition"] = os.path.join(pistes[0], nom_sur(f"Extranet {immeuble}")) if pistes else ""
    return dict(
        dossier=e["racine"],
        present=bool(e["racine"]) and os.path.isdir(e["racine"]),
        renommer=[[ANCIENS_NOMS[n], n] for n in _a_renommer(e["racine"])],
        proposition=e.get("proposition", ""),
        depuis=e["depuis"],
        docs=[
            {
                k: d.get(k)
                for k in (
                    "cle",
                    "groupe",
                    "titre",
                    "choisi",
                    "note",
                    "etat",
                    "doc",
                    "q",
                    "facture",
                    "prive",
                    "remplacer",
                    "fixe",
                )
            }
            | dict(original=bool(d.get("source")))
            for d in e["docs"]
        ],
        retirer=[f["chemin"] for f in e["retirer"]],
        problemes=e["problemes"],
        partages=partages(db, e["copros"]),
        annees=[r[0] for r in db.execute("SELECT annee FROM exercice ORDER BY 1 DESC")],
    )
