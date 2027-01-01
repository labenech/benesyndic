"""Courriers d'un appel de fonds, d'une répartition ou d'une relance : un PDF par copropriétaire et un PDF avec tous les courriers.

Les fichiers créés sont les originaux : ils sont envoyés et renvoyés tels quels. Seul un fichier absent est créé à nouveau.
La table « courriers » retient le dossier de chaque opération et la date où il a été complet.
"""

import csv
import datetime
import os
import re
import unicodedata

import base
import metier as m
from metier import Erreur, un

GENRES = {
    "appel": "appel",
    "repartition": "annee",
    "relance": "relance",
}  # genre de l'envoi -> colonne de la table « courriers »
TOUS = "Tous les courriers.pdf"  # nom du fichier complet avant la version 2.2.10
PAR_ETAPE = 8  # PDF créés à chaque requête : la page affiche l'avancement entre deux


def repere(d):
    """Ce qui désigne l'opération dans la table « courriers »."""
    genre = d["genre"]
    if genre not in GENRES:
        raise Erreur("Ce document n'a pas de dossier de courriers.")
    return GENRES[genre], (
        int(d["id"]) if genre == "appel" else int(d["annee"]) if genre == "repartition" else m.date_valide(d["date"])
    )


def validee_le(db, d):
    """Date de l'opération comptable, ou une chaîne vide si elle n'est pas faite."""
    colonne, v = repere(d)
    if colonne == "appel":
        return un(db, "SELECT edite_le FROM appel WHERE id=?", v) or ""
    if colonne == "annee":
        return (
            un(
                db,
                """SELECT x.cloture_le FROM exercice x WHERE x.annee=? AND x.cloture_le IS NOT NULL
                AND EXISTS(SELECT 1 FROM cloture_solde WHERE annee=x.annee)""",
                v,
            )
            or ""
        )
    return v if un(db, "SELECT 1 FROM relance WHERE date=?", v) else ""


def nom_fichier(texte):
    """Remplace ce qu'un nom de fichier ne peut pas contenir."""
    return re.sub(r"[^\w-]+", "_", texte).strip("_")


def nom_operation(titre):
    """Début du nom des PDF d'une opération : « Appel de fonds sur budget 2026-2 » donne « appeldefondssurbudget_2026-2 »."""
    t = re.sub(r"\b(\d\d)/(\d\d)/(\d{4})\b", r"\3-\2-\1", titre)
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
    reperes = re.compile(r"(?<![\w-])(?:du )?(\d{4}(?:-\d+)*)(?![\w-])")
    mots = re.sub(r"[^a-z0-9]+", "-", re.sub(r"[\s'’()]+", "", reperes.sub(" ", t))).strip("-")
    return "_".join([mots or "courrier", *reperes.findall(t)])


def fichiers_relance(date, num, niveau):
    """Nom du PDF, avec le niveau de relance de son copropriétaire, et nom qu'il avait avant la version 2.2.10."""
    titre = f"{m.NIVEAUX[niveau]} du {m.date_fr(date)}"
    return f"{nom_operation(titre)}_{num}.pdf", f"{nom_fichier(titre)}_{num}.pdf"


def garder_noms(db, d, lot):
    """Un PDF créé avant la version 2.2.10 garde son nom : c'est l'original."""
    plein = _absolu(dossier(db, d, lot)[0])
    if os.path.isdir(plein):
        present = lambda nouveau, ancien: (
            ancien if not complet(os.path.join(plein, nouveau)) and complet(os.path.join(plein, ancien)) else nouveau
        )
        lot["tous"] = present(lot["tous"], TOUS)
        for n, ((nom, *reste),) in lot["pieces"].items():
            lot["pieces"][n] = [(present(nom, lot["anciens"][n]), *reste)]
    return lot


def _fichier_eau(annee):
    return _absolu(f"{annee}/{nom_operation(f'Répartition de l’eau {annee}')}.pdf")


def pdf_eau(annee):
    """PDF de la répartition de l'eau gardé lors de sa validation, ou None."""
    return _fichier_eau(annee) if complet(_fichier_eau(annee)) else None


def creer_eau(db, d, document, imprimer):
    """Garde le résultat de la répartition de l'eau. Un PDF déjà créé n'est pas refait."""
    annee = int(d["annee"])
    if not pdf_eau(annee):
        document(db, "eau", dict(annee=str(annee)))  # refuse une répartition qui n'est pas validée
        os.makedirs(os.path.dirname(_fichier_eau(annee)), exist_ok=True)
        imprimer([(_fichier_eau(annee), "eau", dict(annee=str(annee)))])
    return dict(fichier=os.path.basename(_fichier_eau(annee)))


def ecarter_eau(annee):
    """Les écritures sont annulées : le PDF est mis de côté."""
    f = _fichier_eau(annee)
    if os.path.exists(f):
        try:
            os.rename(f, f"{f[:-4]}_annulé_{datetime.datetime.now():%Y%m%d-%H%M%S}.pdf")
        except OSError:
            raise Erreur(f"Le fichier {f} est ouvert dans un autre programme : fermez-le, puis recommencez.")


def original(db, d, *noms):
    """Emplacement d'un courrier de cette opération tel qu'il a été créé, sous l'un de ces noms, ou None s'il n'existe pas."""
    colonne, v = repere(d)
    relatif = un(db, f"SELECT dossier FROM courriers WHERE {colonne}=?", v)
    chemins = [os.path.join(_absolu(relatif), nom) for nom in noms] if relatif else []
    return next((c for c in chemins if complet(c)), None)


def complet(chemin):
    """Vrai si le PDF est entier : une création interrompue laisse un fichier sans fin."""
    try:
        with open(chemin, "rb") as f:
            f.seek(max(0, os.path.getsize(chemin) - 64))
            return b"%%EOF" in f.read()
    except OSError:
        return False


def _absolu(relatif):
    racine = os.path.abspath(os.path.join(base.dossier(), "documents"))
    chemin = os.path.abspath(os.path.join(racine, *relatif.split("/")))
    if not chemin.startswith(racine + os.sep):  # le nom vient de la base, qui peut être une sauvegarde truquée
        raise Erreur("Ces données désignent un dossier de courriers hors de « documents » : elles ne sont pas fiables.")
    return chemin


def absents(db):
    """Nombre d'envois dont les PDF ont été créés, et ne sont pas sur ce PC."""
    return sum(
        not os.path.isdir(_absolu(r["dossier"])) for r in m.lignes(db, "SELECT dossier FROM courriers WHERE le<>''")
    )


def _ancien_utilisable(db, d, lot, relatif):
    """Vrai si le dossier, rempli avant la version 1.33, contient bien les courriers de cette opération."""
    if (
        d["genre"] == "appel"
        and un(
            db,
            "SELECT count(*) FROM appel WHERE substr(date,1,4)=? AND libelle=(SELECT libelle FROM appel WHERE id=?)",
            lot["annee"],
            int(d["id"]),
        )
        > 1
    ):
        return False  # deux appels du même nom écrivaient dans le même dossier
    le, depuis = validee_le(db, d), un(db, "SELECT valeur FROM parametre WHERE nom='courriers_depuis'") or ""
    dates = [
        str(datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(_absolu(relatif), f))))
        for f in os.listdir(_absolu(relatif))
        if f.endswith(".pdf")
    ]
    return bool(le) and all(le <= x <= depuis for x in dates)


def dossier(db, d, lot):
    """(emplacement dans « documents », ligne de la table ou None)."""
    colonne, v = repere(d)
    r = db.execute(f"SELECT * FROM courriers WHERE {colonne}=?", (v,)).fetchone()
    if r:
        return r["dossier"], r
    nom = f"{lot['annee']}/{lot['nom']}"
    for i in range(1, 1000):
        relatif = nom if i == 1 else f"{nom}_{i}"
        if un(db, "SELECT 1 FROM courriers WHERE dossier=?", relatif):
            continue
        if not os.path.isdir(_absolu(relatif)) or i == 1 and _ancien_utilisable(db, d, lot, relatif):
            return relatif, None
    raise Erreur("Aucun nom de dossier n'est libre pour ces courriers.")


def _fichier(lot, num):
    return lot["pieces"][num][0]


def _tous_a_jour(plein, lot):
    """Le fichier global existe et n'est pas plus ancien que les courriers : une relance peut s'ajouter à celles du
    jour.
    """
    chemin = os.path.join(plein, lot["tous"])
    if not complet(chemin):
        return False
    fait = os.path.getmtime(chemin)
    return not lot["genre"] == "relance" or all(
        os.path.getmtime(x) <= fait
        for x in (os.path.join(plein, _fichier(lot, n)[0]) for n in lot["nums"])
        if os.path.exists(x)
    )


def etat(db, d, lot):
    """Où en sont les courriers de cette opération."""
    relatif, ligne = dossier(db, d, lot)
    plein, fait = _absolu(relatif), validee_le(db, d)
    manquants = [n for n in lot["nums"] if not complet(os.path.join(plein, _fichier(lot, n)[0]))]
    tous = _tous_a_jour(plein, lot)
    return dict(
        valide_le=fait,
        le=ligne["le"] if ligne else "",
        dossier=plein,
        existe=os.path.isdir(plein),
        manquants=manquants,
        tous=tous,
        complet=bool(fait) and tous and not manquants,
        nombre=len(lot["nums"]),
    )


def creer(db, d, lot, document, imprimer, nums=None):
    """Crée les fichiers absents, quelques-uns à la fois. nums : seulement ces copropriétaires, sans le fichier
    global.
    """
    if not validee_le(db, d):
        raise Erreur("Validez d'abord l'opération : les courriers sont créés ensuite.")
    relatif, ligne = dossier(db, d, lot)
    plein = _absolu(relatif)
    try:
        os.makedirs(plein, exist_ok=True)
    except OSError as e:
        raise Erreur(f"Le dossier {plein} ne peut pas être créé : {e}.")
    if not ligne:
        colonne, v = repere(d)
        db.execute(f"INSERT INTO courriers({colonne},dossier,le) VALUES(?,?,'')", (v, relatif))
    a_faire = [
        _fichier(lot, n)
        for n in (lot["nums"] if nums is None else nums)
        if not complet(os.path.join(plein, _fichier(lot, n)[0]))
    ]
    if nums is None and not _tous_a_jour(plein, lot) or nums is None and lot["genre"] == "relance" and a_faire:
        a_faire.append((lot["tous"], *lot["ensemble"]))
    for _, doc, q in a_faire[-1:]:
        document(db, doc, q)  # signale une erreur avant de lancer le navigateur
    imprimer([(os.path.join(plein, nom), doc, q) for nom, doc, q in a_faire[:PAR_ETAPE]])
    reste = len(a_faire[PAR_ETAPE:])
    if nums is None and not reste:
        db.execute("UPDATE courriers SET le=? WHERE dossier=? AND le=''", (m.aujourdhui(), relatif))
    return dict(dossier=plein, reste=reste, nombre=len(lot["nums"]))


def liste_envoi(plein, lot, mails):
    """Liste d'envoi au format du publipostage, à côté des PDF."""
    colonnes = max([4, *map(len, mails.values())])
    with open(os.path.join(plein, "mailing_liste.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["n_copro", *(f"mail_copro{i + 1}" for i in range(colonnes)), "pj1"])
        for n, a in mails.items():
            w.writerow([n, *a, *[""] * (colonnes - len(a)), _fichier(lot, n)[0]])


def ecarter(db, d, lot, mention):
    """L'opération est annulée : ses fichiers sont mis de côté pour ne pas être envoyés par erreur, et ses envois gardent leur trace avec une mention.

    À appeler avant de retirer l'opération. Renvoie ce qu'il reste à faire une fois qu'elle est retirée.
    """
    relatif, ligne = dossier(db, d, lot)
    plein = _absolu(relatif)

    def finir():
        if ligne:
            db.execute("DELETE FROM courriers WHERE id=?", (ligne["id"],))
        db.executemany(
            "UPDATE envoi SET document=document || ? WHERE document=?", [(f" ({mention})", t) for t in lot["titres"]]
        )
        if os.path.isdir(plein):
            try:
                os.rename(plein, f"{plein}_annulé_{datetime.datetime.now():%Y%m%d-%H%M%S}")
            except OSError:
                raise Erreur(
                    f"Un fichier du dossier {plein} est ouvert dans un autre programme : fermez-le, puis recommencez. Rien n'a été annulé."
                )

    return finir
