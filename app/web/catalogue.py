"""Documents imprimables, et composition de chaque envoi : qui reçoit quels fichiers."""

import json
import re

import annexes
import assemblee
import courriel
import courriers
import documents
import documents_ag
import etat_notaire
import metier as m
import passation
import secours
from metier import Erreur, lignes, un
from web.commun import entier


def lire_niveaux(texte):
    """« 20001:1,20002:3 » : niveau de relance de chaque copropriétaire."""
    res = {k: int(v) for k, v in (x.split(":") for x in texte.split(",") if x)}
    if not res or not set(res.values()) <= set(m.NIVEAUX):
        raise Erreur("Choisissez au moins un copropriétaire à relancer.")
    return res


def _periode(q):
    return m.date_valide(q["debut"]), m.date_valide(q["fin"])


# Nom du document dans l'adresse /doc/nom : fonction qui l'écrit, avec la base et les paramètres de l'adresse.
DOCUMENTS = {
    "appel": lambda db, q: documents.appel(db, int(q["id"]), q.get("copro"), bool(q.get("copie"))),
    "repartition": lambda db, q: documents.repartition(db, int(q["annee"]), q.get("copro")),
    "relance": lambda db, q: documents.relance(
        db, m.date_valide(q["date"]), lire_niveaux(q["niveaux"]), q.get("copro")
    ),
    "balance": lambda db, q: documents.balance(db, m.date_valide(q["date"])),
    "grand-livre": lambda db, q: documents.grand_livre(db, *_periode(q), q.get("compte"), q.get("tri")),
    "journal": lambda db, q: documents.journal(db, *_periode(q), q.get("journal"), q.get("tri")),
    "annexe": lambda db, q: annexes.annexe(db, int(q["numero"]), int(q["annee"]), bool(q.get("vide"))),
    "depenses": lambda db, q: documents.depenses(db, int(q["annee"]), q.get("tri")),
    "tva": lambda db, q: documents.tva(db, int(q["annee"]), q.get("copro")),
    "budget": lambda db, q: documents.budget(db, int(q["annee"]), bool(q.get("seul"))),
    "eau": lambda db, q: documents.eau(db, int(q["annee"])),
    "tantiemes": lambda db, q: documents.tantiemes(db),
    "carnet": lambda db, q: documents.carnet(db),
    "gabarit": lambda db, q: documents.gabarit(db),
    "convocation": lambda db, q: documents_ag.convocation(db, int(q["id"]), q.get("copro")),
    "pouvoir": lambda db, q: documents_ag.pouvoir(db, int(q["id"]), q.get("copro")),
    "vote": lambda db, q: documents_ag.vote(db, int(q["id"]), q.get("copro")),
    "notification": lambda db, q: documents_ag.notification(db, int(q["id"]), q.get("copro")),
    "presence": lambda db, q: documents_ag.presence(db, int(q["id"])),
    "pv": lambda db, q: documents_ag.pv(db, int(q["id"])),
    "etat-date": etat_notaire.document,
    "secours": lambda db, q: secours.guide(db),
    **passation.DOCUMENTS,
}


def document(db, nom, q):
    """Page HTML d'un document, prête à imprimer."""
    if nom not in DOCUMENTS:
        raise Erreur("Document inconnu.")
    return DOCUMENTS[nom](db, q)


# --- Envois : à qui, et quels fichiers ------------------------------------------------------------------------------

COMPTES_ANNUELS = [
    ("Releve_des_depenses", "depenses", {}),
    *((f"Annexe_{n}", "annexe", dict(numero=n)) for n in range(1, 6)),
    ("Budget", "budget", {}),
]


# Chaque fonction _lot_x reçoit la demande de la page et renvoie :
#   titre, annee, nums : objet de l'envoi, dossier de l'année, copropriétaires concernés ;
#   q                  : paramètres du document ;
# et, si elles diffèrent de l'habitude (un fichier par copropriétaire, nommé d'après le titre) :
#   autres             : autres titres du même envoi, pour savoir ce qui est déjà parti ;
#   nom                : nom du dossier et des fichiers ;
#   tous, anciens      : nom du fichier complet, et noms des fichiers de chacun avant la version 2.2.10 ;
#   pieces             : {copropriétaire: [(fichier, document, paramètres)]} ;
#   ensemble           : paramètres du fichier qui contient tous les courriers.


def _lot_appel(db, d):
    a = db.execute("SELECT * FROM appel WHERE id=?", (d["id"],)).fetchone()
    if not a:
        raise Erreur("Appel introuvable.")
    concernes = lignes(db, "SELECT DISTINCT coproprietaire FROM appel_ligne WHERE appel=? ORDER BY 1", a["id"])
    return dict(
        titre=m.titre_appel(db, a),
        annee=a["date"][:4],
        nums=[r["coproprietaire"] for r in concernes],
        q=dict(id=str(a["id"]), copie="1"),
        autres=[a["libelle"]],  # titre employé avant la version 1.27
    )


def _lot_repartition(db, d):
    annee = str(int(d["annee"]))
    nums = [c["coproprietaire"] for c in m.calculer_repartition(db, int(annee))["copros"]]
    return dict(titre=f"Répartition des charges {annee}", annee=annee, nums=nums, q=dict(annee=annee))


def _lot_tva(db, d):
    annee = str(int(d["annee"]))
    nums = sorted({x["coproprietaire"] for x in m.quote_parts_tva(db, int(annee))["detail"]})
    return dict(titre=f"Relevé de charges et TVA {annee}", annee=annee, nums=nums, q=dict(annee=annee))


def _lot_relance(db, d):
    date = m.date_valide(d["date"])
    niveaux = {str(k): entier(v, "niveau") for k, v in d["niveaux"].items()}
    ecrire = lambda x: ",".join(f"{k}:{v}" for k, v in sorted(x.items()))
    lire_niveaux(ecrire(niveaux))  # refuse un niveau inconnu
    deja_notee = "SELECT 1 FROM relance WHERE date=? AND coproprietaire=? AND niveau=?"
    nums = [
        r["numero"]
        for r in lignes(db, "SELECT numero, compte FROM coproprietaire ORDER BY numero")
        if r["numero"] in niveaux
        and (m.impayes(db, r["compte"], date) or un(db, deja_notee, date, r["numero"], niveaux[r["numero"]]))
    ]
    jour, differents = documents.fr(date), set(niveaux.values())
    q = dict(date=date, niveaux=ecrire(niveaux))
    # Le fichier global contient toutes les relances notées ce jour.
    notees = {
        r["coproprietaire"]: r["niveau"]
        for r in lignes(db, "SELECT coproprietaire, niveau FROM relance WHERE date=? ORDER BY id", date)
    }
    return dict(
        titre=f"{m.NIVEAUX[niveaux[next(iter(niveaux))]] if len(differents) == 1 else 'Relance'} du {jour}",
        annee=date[:4],
        nums=nums,
        q=q,
        autres=[f"{x} du {jour}" for x in ("Relance", *m.NIVEAUX.values(), "Relance 1", "Relance 2", "Relance 3")],
        nom=courriers.nom_fichier(f"Relances du {jour}"),  # toutes les relances d'un jour sont ensemble
        # Chaque fichier porte le niveau de son copropriétaire.
        pieces={n: [(courriers.fichiers_relance(date, n, niveaux[n])[0], "relance", q | dict(copro=n))] for n in nums},
        anciens={n: courriers.fichiers_relance(date, n, niveaux[n])[1] for n in nums},
        tous=f"{courriers.nom_operation(f'Relances du {jour}')}.pdf",
        ensemble=q | dict(niveaux=ecrire(notees or niveaux)),
    )


def _lot_releve(db, d):
    debut, fin = _periode(d)
    c = db.execute("SELECT numero, compte FROM coproprietaire WHERE compte=?", (d["compte"],)).fetchone()
    if not c:
        raise Erreur("Ce compte n'est pas celui d'un copropriétaire.")
    num, q = c["numero"], dict(debut=debut, fin=fin, compte=c["compte"])
    titre = f"Relevé de compte du {documents.fr(debut)} au {documents.fr(fin)}"
    pieces = {num: [(f"{courriers.nom_fichier(titre)}_{num}.pdf", "grand-livre", q)]}
    return dict(titre=titre, annee=fin[:4], nums=[num], q=q, pieces=pieces)


def _lot_comptes(db, d):
    annee = str(int(d["annee"]))
    concernes = lignes(
        db,
        """SELECT DISTINCT l.coproprietaire FROM lot l JOIN coproprietaire c ON c.numero=l.coproprietaire
        WHERE NOT c.syndicat ORDER BY 1""",
    )
    nums = [r["coproprietaire"] for r in concernes]
    commun = [
        (f"{n}_{annee}.pdf", doc, {k: str(v) for k, v in x.items()} | dict(annee=annee))
        for n, doc, x in COMPTES_ANNUELS
    ]
    titre = f"Comptes de la copropriété {annee}"
    return dict(titre=titre, annee=annee, nums=nums, q={}, pieces=dict.fromkeys(nums, commun))


def _lot_convocation(db, d):
    a = assemblee.lire(db, int(d["id"]))
    nums, q, annee = list(assemblee.electeurs(db, a)), dict(id=str(a["id"])), str(a["annee"])
    joints = [assemblee.PIECES[x] for x in a["pieces"].split(",") if x]
    pieces = {}
    for n in nums:
        pieces[n] = [
            (f"{titre}_{n}.pdf", doc, q | dict(copro=n))
            for titre, doc in (
                ("Convocation", "convocation"),
                ("Pouvoir", "pouvoir"),
                ("Vote_par_correspondance", "vote"),
            )
        ]
        for titre, doc, x in joints:
            if doc == "repartition":  # chacun reçoit seulement la sienne
                pieces[n].append((f"{courriers.nom_fichier(titre)}_{n}.pdf", doc, dict(annee=annee, copro=n)))
            else:
                pieces[n].append((f"{courriers.nom_fichier(titre)}.pdf", doc, x | dict(annee=annee)))
    titre = f"Convocation à l'assemblée générale du {documents.fr(a['date'])}"
    return dict(titre=titre, annee=a["date"][:4], nums=nums, q=q, pieces=pieces)


def _lot_pv(db, d):
    a = assemblee.lire(db, int(d["id"]))
    if not a["terminee_le"]:
        raise Erreur("Terminez d'abord l'assemblée.")
    nums, q = list(assemblee.electeurs(db, a)), dict(id=str(a["id"]))
    titre = f"Procès-verbal de l'assemblée générale du {documents.fr(a['date'])}"
    pieces = {
        n: [
            (f"Notification_{n}.pdf", "notification", q | dict(copro=n)),
            (f"{courriers.nom_fichier(titre)}.pdf", "pv", q),
        ]
        for n in nums
    }
    return dict(titre=titre, annee=a["date"][:4], nums=nums, q=q, pieces=pieces)


LOTS = dict(
    appel=_lot_appel,
    repartition=_lot_repartition,
    tva=_lot_tva,
    relance=_lot_relance,
    releve=_lot_releve,
    comptes=_lot_comptes,
    convocation=_lot_convocation,
    pv=_lot_pv,
)


def lot_de_documents(db, d):
    """Décrit un envoi : titre, année, copropriétaires concernés et pièces de chacun (fichier, document, paramètres)."""
    genre = d["genre"]
    if genre not in LOTS:
        raise Erreur("Document inconnu.")
    x = LOTS[genre](db, d)
    nom = x.get("nom") or courriers.nom_fichier(x["titre"])
    pieces = x.get("pieces")
    # Les courriers d'une opération portent son nom ; les autres documents gardent celui de leur titre.
    debut = courriers.nom_operation(x["titre"]) if genre in courriers.GENRES else nom
    if pieces is None:
        pieces = {n: [(f"{debut}_{n}.pdf", genre, x["q"] | dict(copro=n))] for n in x["nums"]}
    lot = dict(
        genre=genre,
        titre=x["titre"],
        titres=[x["titre"], *x.get("autres", [])],
        nom=nom,
        annee=x["annee"],
        nums=x["nums"],
        pieces=pieces,
        ensemble=(genre, x.get("ensemble", x["q"])),
        tous=x.get("tous", f"{debut}.pdf"),
        anciens=x.get("anciens") or {n: f"{nom}_{n}.pdf" for n in x["nums"]},
    )
    return courriers.garder_noms(db, d, lot) if genre in courriers.GENRES else lot


def deja_envoyes(db, titres):
    """Dernier envoi réussi de chaque copropriétaire, sous l'un de ces titres."""
    return {
        r["coproprietaire"]: r["d"]
        for r in lignes(
            db,
            """SELECT coproprietaire, max(date) d FROM envoi WHERE document IN (SELECT value FROM json_each(?))
            AND erreur IS NULL GROUP BY 1""",
            json.dumps(titres),
        )
    }


def ecarter_courriers(db, d, mention):
    return courriers.ecarter(db, d, lot_de_documents(db, d), mention)


def destinataires(db, num):
    """La liste de publipostage, ou à défaut le mail principal."""
    c = db.execute("SELECT email, emails FROM coproprietaire WHERE numero=?", (num,)).fetchone()
    return courriel.adresses(c["emails"]) or courriel.adresses(c["email"])
