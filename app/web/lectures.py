"""Données demandées par les pages. Chaque fonction api_x répond à l'adresse /api/x et ne modifie rien."""

import csv
import io
import os

import annexes
import assemblee
import base
import configuration
import courriel
import courriers
import documents
import documents_ag
import etat_date
import extranet
import factures
import metier as m
import modifications
import passation
import releves
import restauration
import secours
import utilitaires
from metier import Erreur, lignes, un
from web.catalogue import document
from web.commun import ANCIEN_LANCEUR
from web.evolution import ECHECS


def parametres(db):
    """Réglages visibles à l'écran : le mot de passe de messagerie n'en sort jamais."""
    p = documents.params(db)
    return {k: v for k, v in p.items() if k != "smtp_secret"} | dict(
        mail_exemple=f"{courriel.objet(p, 'Appel de fonds')}\n\n{courriel.documents_joints(p, 'Appel de fonds')}",
        smtp_pret="oui" if p.get("smtp_secret") else "",
        smtp_mode=courriel.mode(p),
        thunderbird="oui" if courriel.thunderbird() else "",
    )


def api_etat(db, q):
    """Ce dont toutes les pages ont besoin : version, réglages, exercices, fiches, comptes et lots."""
    m.ouvrir_exercice_courant(db)
    ex = db.execute("SELECT * FROM exercice WHERE cloture_le IS NULL ORDER BY annee LIMIT 1").fetchone()
    return _etat_application(db) | _etat_exercice(db, ex) | _etat_fiches(db)


def _etat_application(db):
    """Version, copropriétés de ce PC, réglages et rappels."""
    return dict(
        version=base.VERSION,
        copropriete=base.copropriete(),
        coproprietes=base.coproprietes(),
        configuration=configuration.fichier(),
        ancien_lanceur=os.path.isfile(ANCIEN_LANCEUR),
        secours=secours.rappel(db),
        secours_actif=secours.actif(db),
        aujourdhui=m.aujourdhui(),
        parametres=parametres(db),
        usages={k: m.reglage(db, k) for k in m.COMPTES},
        gestion_eau=m.gestion_eau(db),
        avis=(base.avis if base.copropriete() == "1" else []) + ECHECS.get(base.copropriete(), []),
    )


def _etat_exercice(db, ex):
    """Exercice en cours, calendriers, années disponibles et chiffres du tableau de bord."""
    annees = lambda table: [r[0] for r in db.execute(f"SELECT DISTINCT annee FROM {table} ORDER BY 1 DESC")]
    # À-nouveaux saisis à l'ouverture de la comptabilité, avec leur pièce.
    ouverture = lignes(
        db,
        """SELECT compte, sum(debit-credit) s FROM ecriture WHERE journal='AN' AND piece IS NOT NULL
        AND date=(SELECT min(debut) FROM exercice) GROUP BY 1""",
    )
    return dict(
        exercice=dict(ex),
        manque_eau=m.manque_eau(db, ex) if ex["fin"] < m.aujourdhui() else "",
        exercices=lignes(db, "SELECT * FROM exercice ORDER BY annee DESC"),
        situation=m.date_situation(db),
        calendriers=_calendriers(db),
        eau_annees=annees("releve_eau"),
        annees_budget=annees("budget"),
        annee_max=annee_max(db),
        ouverture={r["compte"]: r["s"] for r in ouverture},
        ecritures=un(db, "SELECT count(*) FROM ecriture"),
        attente=m.solde(db, m.reglage(db, "compte_attente")),
        budget_annuel=un(
            db,
            "SELECT coalesce(sum(montant),0) FROM budget WHERE annee=? AND compte NOT LIKE '105%'",
            ex["annee"],
        ),
        depenses=un(
            db,
            """SELECT coalesce(sum(debit-credit),0) FROM ecriture
            WHERE compte LIKE '6%' AND journal<>'RP' AND date BETWEEN ? AND ?""",
            ex["debut"],
            ex["fin"],
        ),
        cle_generale=un(
            db,
            "SELECT cle FROM budget WHERE compte='616000' AND annee<=? ORDER BY annee DESC LIMIT 1",
            ex["annee"],
        ),
    )


def _etat_fiches(db):
    """Copropriétaires, fournisseurs, lots, plan comptable et comptes bancaires, avec leurs soldes."""
    return dict(
        coproprietaires=lignes(
            db,
            """SELECT c.*, coalesce((SELECT sum(debit-credit) FROM ecriture WHERE compte=c.compte),0) solde,
            (SELECT group_concat(numero, ', ') FROM lot WHERE coproprietaire=c.numero) lots,
            EXISTS(SELECT 1 FROM ecriture WHERE compte=c.compte AND date<=(SELECT min(fin) FROM exercice)) origine
            FROM coproprietaire c ORDER BY nom COLLATE NOCASE""",
        ),
        fournisseurs=lignes(
            db,
            """SELECT f.*, coalesce((SELECT sum(credit-debit) FROM ecriture WHERE compte=f.compte),0) solde
            FROM fournisseur f ORDER BY nom COLLATE NOCASE""",
        ),
        cles_fournisseurs=factures.cles_du_fournisseur(db),
        lots=lignes(db, "SELECT * FROM lot ORDER BY numero"),
        tantiemes=lignes(db, "SELECT * FROM tantieme"),
        cles=m.cles(db),
        ventes=lignes(
            db,
            """SELECT v.*, (SELECT sum(e.debit)/2 FROM avance_vente a JOIN ecriture e ON e.id=a.ecriture
            WHERE a.mutation=v.id) avance FROM mutation v ORDER BY date DESC""",
        ),
        carnet=lignes(db, "SELECT * FROM carnet ORDER BY id"),
        comptes=lignes(db, "SELECT * FROM compte ORDER BY numero"),
        journaux=lignes(db, "SELECT * FROM journal"),
        banques=lignes(
            db,
            """SELECT c.numero, c.libelle, coalesce(sum(e.debit-e.credit),0) solde
            FROM compte c LEFT JOIN ecriture e ON e.compte=c.numero
            WHERE c.numero LIKE '51%' AND (e.id OR c.numero IN (SELECT compte_banque FROM journal)) GROUP BY 1""",
        ),
        fonds=lignes(
            db,
            """SELECT c.numero, c.libelle, sum(e.credit-e.debit) solde FROM compte c
            JOIN ecriture e ON e.compte=c.numero WHERE c.numero LIKE '10%' GROUP BY 1 HAVING solde<>0""",
        ),
    )


def annee_max(db):
    """Dernière année proposée pour un budget : deux ans après l'exercice en cours, et toujours un an après le
    dernier budget saisi.
    """
    ouvert = un(db, "SELECT min(annee) FROM exercice WHERE cloture_le IS NULL") or un(
        db, "SELECT max(annee) FROM exercice"
    )
    return max(ouvert + 2, (un(db, "SELECT max(annee) FROM budget") or 0) + 1)


def _calendriers(db):
    """Part du budget appelée chaque mois : {année: {mois: pourcentage}}."""
    res = {}
    for e in lignes(
        db,
        """SELECT * FROM echeance WHERE annee IN (SELECT annee FROM echeance GROUP BY annee HAVING sum(pourcent)>0)
        ORDER BY annee, mois""",
    ):
        res.setdefault(e["annee"], {})[e["mois"]] = e["pourcent"]
    return res


def api_ecritures(db, q):
    """Écritures d'une période, d'un compte ou contenant un texte, et le solde du compte avant la période."""
    cond, args = ["date BETWEEN ? AND ?"], [q.get("debut", "0000"), q.get("fin", "9999")]
    if q.get("compte"):
        cond.append("compte=?")
        args.append(q["compte"])
    if q.get("texte"):
        cond.append("(libelle LIKE ? OR reference LIKE ?)")
        args += [f"%{q['texte']}%"] * 2
    es = lignes(db, f"SELECT * FROM ecriture WHERE {' AND '.join(cond)} ORDER BY date, id", *args)
    return dict(
        ecritures=es,
        factures=factures.par_piece(db),
        avant=(
            un(db, "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND date<?", q["compte"], args[0])
            if q.get("compte")
            else 0
        ),
    )


def api_piece(db, q):
    """Une pièce à modifier : ses lignes, et ce qui empêche de changer sa date ou sa clé."""
    return modifications.piece(db, int(q["ecriture"]))


def api_utilitaires(db, q):
    """Toutes les tables, ou les lignes de l'une d'elles."""
    if not q.get("table"):
        return dict(
            tables=utilitaires.liste(db),
            historique=modifications.historique(db),
            anomalies=list(utilitaires.anomalies(db).values()),
        )
    return utilitaires.lire(
        db, q["table"], q.get("texte", ""), q.get("tri", ""), q.get("sens", "asc"), int(q.get("page") or 1)
    )


def api_budget(db, q):
    """Deux années avant, l'année choisie et les deux suivantes : budget et réalisé, plus l'historique complet."""
    a = int(q["annee"])
    realise = []
    for ex in lignes(db, "SELECT * FROM exercice WHERE annee BETWEEN ? AND ?", a - 2, a):
        t = {}
        for e in m.depenses_par_budget(db, ex):
            if not e["compte"].startswith(documents.TRAVAUX):
                t[e["compte"], e["cle"]] = t.get((e["compte"], e["cle"]), 0) + e["debit"] - e["credit"]
        realise += [dict(annee=ex["annee"], compte=c, cle=k, montant=v) for (c, k), v in t.items() if v]
    historique = lignes(
        db,
        """SELECT x.annee, x.cloture_le, (SELECT sum(montant) FROM budget WHERE annee=x.annee
        AND compte NOT LIKE '105%') budget, (SELECT sum(montant) FROM budget WHERE annee=x.annee
        AND compte LIKE '105%') fonds, (SELECT sum(credit-debit) FROM ecriture WHERE compte LIKE '105%'
        AND journal='AP' AND date BETWEEN x.debut AND x.fin) fonds_appele, (SELECT sum(credit-debit)
        FROM ecriture WHERE compte LIKE '701%' AND journal='AP' AND date BETWEEN x.debut
        AND x.fin) appele, (SELECT sum(debit-credit) FROM ecriture WHERE compte LIKE '6%' AND journal<>'RP'
        AND date BETWEEN x.debut AND x.fin) depense, EXISTS(SELECT 1 FROM budget_doute
        WHERE annee=x.annee) doute, v.le verifie_le, v.commentaire FROM exercice x LEFT
        JOIN budget_verifie v ON v.annee=x.annee ORDER BY x.annee DESC""",
    )
    return dict(
        lignes=lignes(db, "SELECT * FROM budget WHERE annee BETWEEN ? AND ? ORDER BY cle, compte", a - 2, a + 2),
        realise=realise,
        historique=historique,
        doutes=lignes(db, "SELECT * FROM budget_doute WHERE annee BETWEEN ? AND ?", a - 2, a),
    )


def api_extranet(db, q):
    return extranet.etat(db, document) | dict(
        secours=secours.etat(db), invitation=courriel.invitation(documents.params(db))
    )


def api_passation(db, q):
    return passation.etat(db, q)


def api_plan_appels(db, q):
    return m.plan_appels(db, int(q["annee"]))


def api_fonds(db, q):
    """Ce que contiendra l'appel sur budget de cette date : fonds de travaux et appels sautés."""
    date = m.date_valide(q["date"])
    ex = m.exiger_ouvert(db, date)
    a, (sautes, manque) = ex["annee"], m.appels_sautes(db, ex, int(date[5:7]))
    return dict(
        annee=a,
        sautes=sautes if manque else [],
        manque=[dict(cle=c, montant=v) for c, v in manque.items()],
        budget=m.a_un_budget(db, a),
        calendrier=bool(m.calendrier(db, a)),
        fonds=m.fonds_votes(db, date),
    )


def _transfert_attendu(db, annee):
    """Une vente a eu lieu avant l'approbation, et la différence de charges n'est pas encore passée à l'acquéreur."""
    t = m.transferts(db, annee)
    return not t["refuse"] and bool(t["a_passer"] or t["problemes"])


def texte_banque(banques):
    """Écritures et opérations qui n'ont rien en face, hors attente du prochain relevé."""
    n = sum(len(b["absentes"]) + len(b["operations"]) for b in banques)
    return [f"{n} opération{'s' if n > 1 else ''} non rapprochée{'s' if n > 1 else ''} avec la banque"] if n else []


def api_controles(db, q):
    """Liste des exercices : totaux, points à regarder, avancement de la vérification."""
    res = []
    banque = releves.non_rapprochees(
        db, [r[0] for r in db.execute("SELECT annee FROM exercice WHERE annee NOT IN (SELECT annee FROM approbation)")]
    )
    communes = m.donnees_communes(db)
    for ex in lignes(db, "SELECT annee FROM exercice ORDER BY annee DESC"):
        c = m.controle(db, ex["annee"], communes)
        total = lambda k: sum(x[k] for x in c["comptes"])
        res.append(
            dict(
                annee=ex["annee"],
                cloture_le=c["exercice"]["cloture_le"],
                ecritures=total("nombre"),
                debit=total("debit"),
                credit=total("credit"),
                ecart=c["ecart"],
                points=sum(not p["normal"] for p in c["points"])
                + sum(bool(b[k]) for b in banque.get(ex["annee"], []) for k in ("absentes", "operations")),
                normaux=[p["titre"] for p in c["points"] if p["normal"]],
                a_expliquer=c["a_expliquer"],
                comptes=len(c["comptes"]),
                valides=sum(x.get("controle") == "ok" for x in c["comptes"]),
                changes=sum(x.get("controle") == "change" for x in c["comptes"]),
                approuve=c["approuve"],
                transfert=_transfert_attendu(db, ex["annee"]) if c["approuve"] else False,
            )
        )
    return dict(exercices=res, propositions=m.propositions(db))


def api_controle(db, q):
    """Un exercice : ses comptes, ses points à regarder, sa banque et ses ventes."""
    a = int(q["annee"])
    c = m.controle(db, a)
    return c | dict(
        banque=[] if c["approuve"] else releves.non_rapprochees(db, [a])[a],
        transferts=m.transferts(db, a),
        assemblee=un(db, "SELECT max(date) FROM assemblee WHERE annee=? AND terminee_le<>''", a) or "",
    )


def api_depenses(db, q):
    """Relevé général des dépenses, avec la TVA et la part de chacun si la copropriété la suit."""
    a = int(q["annee"])
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (a,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    es = [e | dict(transfert=m.est_transfert_eau(db, e)) for e in m.mouvements_exercice(db, ex, "6")]
    res = dict(
        exercice=dict(ex),
        ecritures=es,
        factures=factures.par_piece(db),
        suivi=m.suivi_tva(db, a),
        copros=[],
        probleme="",
        avertissements=[],
    )
    res["tva"] = m.depenses_tva(db, ex)
    res["manquantes"] = list(res["tva"].values()).count(None)
    if res["suivi"]:
        try:
            r, t = m.quote_parts_tva(db, a), {}
            for d in r["detail"]:
                x = t.setdefault(d["coproprietaire"], dict(numero=d["coproprietaire"], montant=0, tva=0))
                x["montant"] += d["montant"]
                x["tva"] += d["tva"]
            res |= dict(copros=list(t.values()), avertissements=r["avertissements"])
        except Erreur as e:
            res["probleme"] = str(e)
    return res


def api_balance(db, q):
    """Totaux de chaque compte à une date."""
    d = m.date_valide(q["date"])
    return dict(
        comptes=lignes(
            db,
            """SELECT compte, sum(debit) debit, sum(credit) credit FROM ecriture WHERE date<=? GROUP BY compte
            ORDER BY compte""",
            d,
        )
    )


def api_grand_livre(db, q):
    """Écritures d'une période, et solde de chaque compte avant elle."""
    debut, fin = m.date_valide(q["debut"]), m.date_valide(q["fin"])
    return dict(
        avant={
            r["compte"]: r["s"]
            for r in lignes(db, "SELECT compte, sum(debit-credit) s FROM ecriture WHERE date<? GROUP BY compte", debut)
        },
        ecritures=lignes(db, "SELECT * FROM ecriture WHERE date BETWEEN ? AND ? ORDER BY compte, date, id", debut, fin),
    )


def api_appels(db, q):
    """Appels passés dans l'application, et derniers appels de la reprise."""
    return dict(
        rattrapes=[
            f"{x['debut'][:4] if k >= int(x['debut'][5:7]) else x['fin'][:4]}-{k:02d}"
            for x in lignes(db, "SELECT * FROM exercice WHERE cloture_le IS NULL")
            for k in m.appels_rattrapes(db, x)
        ],
        appels=lignes(
            db,
            """SELECT a.*, (SELECT sum(montant) FROM appel_ligne
            WHERE appel=a.id) total, (SELECT group_concat(compte || ':' || m)
            FROM (SELECT compte, sum(montant) m FROM appel_ligne WHERE appel=a.id GROUP BY compte
            ORDER BY compte DESC)) parts FROM appel a ORDER BY date DESC, id DESC""",
        ),
        anciens=lignes(
            db,
            """SELECT a.*, (SELECT group_concat(DISTINCT compte) FROM ecriture WHERE piece=a.piece AND credit>0)
            compte_credit FROM (SELECT piece, date, libelle, sum(debit) total FROM ecriture WHERE journal='AP'
            AND (piece IS NULL OR piece NOT IN (SELECT piece FROM appel))
            GROUP BY piece ORDER BY date DESC LIMIT 12) a""",
        ),
    )


def api_impayes(db, q):
    """Dettes de chaque copropriétaire à une date, relances déjà faites et niveau proposé."""
    d = m.date_valide(q.get("date") or m.date_situation(db))
    res, rs = [], m.relances(db)
    for c in lignes(db, "SELECT numero, nom_complet nom, compte, email FROM coproprietaire ORDER BY nom"):
        ds = m.impayes(db, c["compte"], d)
        if ds:
            res.append(
                dict(c, dettes=ds, total=sum(x["reste"] for x in ds), niveau=m.niveau_propose(rs, c["numero"], d))
            )
    return dict(
        impayes=res,
        relances=[r for r in rs if r["reste"]],
        soldees=[r for r in rs if not r["reste"]],
        niveaux=m.NIVEAUX,
    )


def api_banque(db, q):
    """Écritures d'un compte bancaire à pointer à la main."""
    c = q["compte"]
    ouvert = un(db, "SELECT min(debut) FROM exercice WHERE cloture_le IS NULL")
    depart = documents.params(db).get(f"rapprochement_{c}") or ouvert
    return dict(
        depart=depart,
        avant=un(db, "SELECT coalesce(sum(debit-credit),0) FROM ecriture WHERE compte=? AND date<?", c, depart),
        lignes=lignes(db, "SELECT * FROM ecriture WHERE compte=? AND date>=? ORDER BY date, id", c, depart),
    )


def api_releves(db, q):
    return releves.etat(db, q["compte"], ouverts=q.get("tout") != "1")


def api_reste_du(db, q):
    """Ce que doit un copropriétaire, appel par appel, et le solde de son compte."""
    if not un(db, "SELECT 1 FROM coproprietaire WHERE compte=?", q["compte"]):
        raise Erreur("Copropriétaire introuvable.")
    return dict(dettes=m.impayes(db, q["compte"]), solde=m.solde(db, q["compte"]))


def api_eau(db, q):
    """Page « Relevés d'eau » : factures, index, mode de calcul, et écritures déjà passées."""
    a = int(q["annee"])
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (a,)).fetchone()
    if not ex:
        raise Erreur("Exercice inconnu.")
    saisis, factures_eau, faites = m.releves_eau(db, a), m.details_factures_eau(db, ex), m.eau_validee(db, ex)
    e, fige, choix = m.index_eau(db, a), faites or bool(ex["cloture_le"]), m.choix_eau(db, a)
    fige = fige or not m.lots_compteurs(db) and bool(saisis)
    if not choix and faites:  # exercice réparti avant que l'application ne propose plusieurs modes de calcul
        abonnement = m.abonnement_eau(db, a)
        choix = dict(mode="tout", montant=None, m3=None, commun=None, abonnement=abonnement, communs={})
    imprimables = lignes(
        db,
        """SELECT DISTINCT r.annee FROM releve_eau r JOIN exercice x ON x.annee=r.annee
        WHERE x.cloture_le IS NOT NULL OR x.annee<>? ORDER BY 1 DESC""",
        a,
    )
    return dict(
        releves=list(saisis.values()) if fige else [r | e["index"].get(r["lot"], {}) for r in _anciens_index(db, a)],
        valide=bool(saisis) if fige else e["valide"],
        pdf=bool(courriers.pdf_eau(a)),
        faites=faites,
        ouvert=not ex["cloture_le"],
        separe=m.abonnement_separe(db),
        factures=factures_eau,
        cles=_eau_par_cle(db, ex, factures_eau, choix),
        choix=choix,
        propose=dict(
            # Le mode choisi l'an dernier est proposé à nouveau.
            mode=un(db, "SELECT mode FROM eau WHERE annee<? ORDER BY annee DESC LIMIT 1", a) or "tout",
            montant=sum(f["montant"] for f in factures_eau),
            m3=m.m3_factures(db, ex) or None,
            abonnement=sum(f["abonnement"] or 0 for f in factures_eau),
        ),
        ecritures=[e for e in m.mouvements_exercice(db, ex, "6") if m.est_transfert_eau(db, e)] if faites else [],
        parts=m.repartition_eau(db, ex)["parts"] if faites and saisis else {},
        annees=[r["annee"] for r in imprimables],
    )


def _eau_par_cle(db, ex, factures_eau, choix):
    """Eau facturée sur chaque clé, avec la part d'abonnement lue sur les factures et celle qui est retenue."""
    res = []
    for cle, montant in m.factures_eau(db, ex).items():
        if cle not in (0, m.CLE_EAU) and montant > 0:
            lu = sum(f["abonnement"] or 0 for f in factures_eau if f["cle"] == cle)
            retenu = (choix or {}).get("abonnement", {}).get(cle)
            res.append(dict(cle=cle, montant=montant, propose=lu, abonnement=lu if retenu is None else retenu))
    return res


def _anciens_index(db, annee):
    """Avant la saisie : le nouvel index de l'an dernier devient l'ancien."""
    avant = {r["lot"]: r["nouveau"] for r in lignes(db, "SELECT * FROM releve_eau WHERE annee=?", annee - 1)}
    p = documents.params(db)
    return [
        dict(lot=l, ancien=avant.get(l, float(p.get(f"index_eau_{l}", 0))), nouveau=None) for l in m.lots_compteurs(db)
    ]


def _rappels_banque(db, annee):
    """Avant la clôture : ce qui n'est pas rapproché avec la banque."""
    banques = releves.non_rapprochees(db, [annee])[annee]
    n = sum(len(b["attente"]) for b in banques)
    return texte_banque(banques) + (
        [f"{n} écriture{'s' if n > 1 else ''} en attente du prochain relevé de banque"] if n else []
    )


def _annexes(db, annee):
    """Ce qui empêche encore d'envoyer les annexes comptables."""
    return [x for _, x in annexes.controles(db, annee)]


def api_repartition(db, q):
    """Répartition d'un exercice, avec les arrondis et ce qu'il reste à faire avant la clôture."""
    a = int(q["annee"])
    ex = db.execute("SELECT * FROM exercice WHERE annee=?", (a,)).fetchone()
    if ex and ex["cloture_le"] and not un(db, "SELECT 1 FROM cloture_solde WHERE annee=?", a):
        return dict(annee=a, ancienne=True, cloture_le=ex["cloture_le"], annexes=_annexes(db, a))
    return m.calculer_repartition(db, a) | dict(
        annexes=_annexes(db, a),
        arrondis=m.arrondis(db, a),
        rappels=[] if ex and ex["cloture_le"] else m.rappels_cloture(db, a) + _rappels_banque(db, a),
    )


def api_etat_date(db, q):
    return etat_date.etat(db, m.date_valide(q.get("date") or m.date_situation(db)))


def api_assemblees(db, q):
    """Assemblées, et copropriétaires qui peuvent les présider."""
    noms = lignes(
        db,
        """SELECT numero, nom_complet nom FROM coproprietaire WHERE NOT syndicat
        AND numero IN (SELECT coproprietaire FROM lot) ORDER BY nom COLLATE NOCASE""",
    )
    return dict(
        assemblees=lignes(db, "SELECT * FROM assemblee ORDER BY date DESC, id DESC"),
        coproprietaires=noms,
        intro=documents_ag.INTRO,
    )


def api_assemblee(db, q):
    """Une assemblée et les choix proposés dans ses listes."""
    e = assemblee.etat(db, int(q["id"]))
    return e | dict(
        modeles=assemblee.modeles(db, e["assemblee"]["annee"]),
        classiques=assemblee.points_classiques(db, e["assemblee"]["annee"], e["resolutions"]),
        pieces={k: v[0] for k, v in assemblee.PIECES.items()},
        majorites=assemblee.MAJORITES,
        modes=assemblee.MODES,
    )


def api_envois(db, q):
    return dict(
        envois=lignes(
            db,
            """SELECT e.*, c.nom_complet nom FROM envoi e JOIN coproprietaire c ON c.numero=e.coproprietaire
            ORDER BY e.id DESC LIMIT 200""",
        )
    )


def api_sauvegardes(db, q):
    return dict(dossier=base.sauvegardes(), fichiers=restauration.liste())


def export_csv(db, q):
    """Écritures d'une période, pour un tableur."""
    f = io.StringIO()
    w = csv.writer(f, delimiter=";")
    w.writerow(
        ["Date", "Journal", "Pièce", "Compte", "Intitulé", "Libellé", "Clé", "Débit", "Crédit", "Référence", "Dont TVA"]
    )
    v = lambda c: f"{c / 100:.2f}".replace(".", ",") if c else ""
    # Un texte commençant par = + - @ serait exécuté comme formule par le tableur.
    t = lambda s: "'" + s if s[:1] in "=+-@" and s else s
    for e in lignes(
        db,
        """SELECT e.*, c.libelle intitule FROM ecriture e JOIN compte c ON c.numero=e.compte WHERE date BETWEEN ?
        AND ? ORDER BY date, e.id""",
        q["debut"],
        q["fin"],
    ):
        w.writerow(
            [
                e["date"],
                e["journal"],
                e["piece"] or "",
                e["compte"],
                t(e["intitule"]),
                t(e["libelle"]),
                e["cle"] or "",
                v(e["debit"]),
                v(e["credit"]),
                t(e["reference"]),
                "" if e["tva"] is None else f"{e['tva'] / 100:.2f}".replace(".", ","),
            ]
        )
    return "\ufeff" + f.getvalue()


def verifier_lecture(db):
    """Lit ce dont les pages principales ont besoin : une erreur ici veut dire que l'application ne s'ouvrirait plus."""
    api_etat(db, {})
    api_controles(db, {})
    m.calendrier(db, un(db, "SELECT min(annee) FROM exercice WHERE cloture_le IS NULL"))
