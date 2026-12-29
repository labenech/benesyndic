"""Enregistrement des opérations : factures, règlements, avances, TVA, correction d'une pièce."""

import avances
import factures
import metier as m
import modifications
from metier import Erreur, un
from web.catalogue import ecarter_courriers
from web.commun import entier, nombre


def post_soldes(db, d):
    m.ouvrir_soldes(db, {str(c): entier(v) for c, v in d["soldes"].items()})


def post_operation(db, d):
    """Saisie guidée : facture, paiement, encaissement ou virement entre comptes."""
    montant, date, lib, ref = entier(d["montant"]), d["date"], d.get("libelle", ""), str(d.get("reference", ""))
    genre, cle = d["genre"], int(d.get("cle") or 0)
    jb = lambda banque: m.journal_banque(db, banque)
    if genre == "facture":
        m.verifier_tva(d.get("tva"), montant)
        p = m.virement(db, date, "AC", lib, d["charge"], d["tiers"], montant, cle, ref)
        if d.get("tva") is not None:  # sinon, la valeur habituelle du compte reste
            db.execute("UPDATE ecriture SET tva=? WHERE piece=? AND compte=?", (d["tva"], p, d["charge"]))
        if d["charge"] == m.reglage(db, "compte_eau") and (d.get("m3") is not None or d.get("abonnement") is not None):
            m.noter_facture_eau(
                db,
                un(db, "SELECT id FROM ecriture WHERE piece=? AND compte=?", p, d["charge"]),
                None if d.get("m3") is None else nombre(d["m3"], "m³"),
                d.get("abonnement"),
            )
        f = d.get("facture")
        octets = factures.decoder(f["contenu"]) if f else None
        if d.get("banque"):
            m.virement(db, d.get("paye_le") or date, jb(d["banque"]), lib, d["tiers"], d["banque"], montant, cle, ref)
        if f:
            factures.garder(db, p, d["tiers"], date, f["nom"], octets, f["sirens"])
    elif genre == "paiement":
        p = m.virement(db, date, jb(d["banque"]), lib, d["tiers"], d["banque"], montant, cle, ref)
    elif genre == "encaissement":
        p = m.virement(db, date, jb(d["banque"]), lib, d["banque"], d["tiers"], montant, 0, ref)
    elif genre == "od":
        p = m.virement(db, date, "OD", lib, d["debit"], d["credit"], montant, cle, ref)
    else:
        raise Erreur("Opération inconnue.")
    return dict(piece=p)


def post_semblables(db, d):
    """Avant d'enregistrer une saisie : opérations qui lui ressemblent. Rien n'est modifié."""
    montant, date, ref = entier(d["montant"]), m.date_valide(d["date"]), str(d.get("reference", ""))
    if d["genre"] == "od":
        return dict(semblables=m.semblables(db, "od", d["debit"], montant, date, ref, d["credit"]))
    ls = m.semblables(db, d["genre"], d["tiers"], montant, date, ref)
    if d["genre"] == "facture" and d.get("banque"):
        ls += [
            l
            for l in m.semblables(db, "paiement", d["tiers"], montant, m.date_valide(d.get("paye_le") or date), ref)
            if l["piece"] not in {x["piece"] for x in ls}
        ]
    return dict(semblables=ls)


def post_facture_lire(db, d):
    return factures.preparer(db, d["pages"], factures.decoder(d["contenu"]))


def post_facture_joindre(db, d):
    factures.joindre(db, entier(d["piece"], "pièce"), d["nom"], factures.decoder(d["contenu"]), d.get("sirens") or [])


def post_facture_retirer(db, d):
    factures.retirer(db, entier(d["piece"], "pièce"))


def post_avances(db, d):
    """Montants d'avance saisis lot par lot, écart à répartir sur une clé, ou saisie à annuler."""
    if d.get("annuler"):
        avances.annuler(db, d["date"], d["annuler"])
    elif d.get("cle"):
        avances.repartir_ecart(db, d["date"], entier(d["cle"], "clé"))
        db.execute("INSERT OR REPLACE INTO parametre VALUES('avance_cle',?)", (str(d["cle"]),))
    else:
        avances.enregistrer(db, d["date"], {int(k): v for k, v in d["lots"].items()})


def post_tva(db, d):
    for x in d["lignes"]:
        m.saisir_tva(db, entier(x["id"], "ligne"), x["tva"])


def post_supprimer_piece(db, d):
    """Supprime une pièce. Les courriers d'un appel supprimé sont mis à part."""
    piece = entier(d["piece"], "pièce")
    a = un(db, "SELECT id FROM appel WHERE piece=?", piece)
    finir = ecarter_courriers(db, dict(genre="appel", id=a), "appel annulé") if a else None
    m.supprimer_piece(db, piece)
    if finir:
        finir()


def post_modifier_piece(db, d):
    modifications.modifier_piece(
        db,
        entier(d["ecriture"], "écriture"),
        d["date"],
        d["libelle"],
        d.get("reference", ""),
        None if d.get("cle") in (None, "") else int(d["cle"]),
    )
