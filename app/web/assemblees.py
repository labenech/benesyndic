"""Enregistrement des assemblées générales."""

import assemblee
import base
from web.commun import entier


def post_assemblee_creer(db, d):
    return dict(id=assemblee.creer(db, d))


def post_assemblee_modifier(db, d):
    assemblee.modifier(db, d["id"], d["valeurs"])


def post_assemblee_supprimer(db, d):
    base.sauvegarder("avant-suppression-assemblee")
    assemblee.supprimer(db, d["id"])


def post_assemblee_terminer(db, d):
    assemblee.terminer(db, d["id"])


def post_assemblee_rouvrir(db, d):
    assemblee.rouvrir(db, d["id"])


def post_assemblee_presence(db, d):
    assemblee.noter_presence(db, d["id"], d["coproprietaire"], d["valeurs"])


def post_resolution(db, d):
    return dict(id=assemblee.enregistrer_resolution(db, d.get("id"), d.get("assemblee"), d["valeurs"]))


def post_points_classiques(db, d):
    return dict(nombre=assemblee.ajouter_points(db, d["assemblee"], d["codes"]))


def post_resolution_deplacer(db, d):
    assemblee.deplacer_resolution(db, d["id"], entier(d["sens"], "sens"))


def post_resolution_supprimer(db, d):
    assemblee.supprimer_resolution(db, d["id"])


def post_vote(db, d):
    assemblee.voter(db, d["id"], entier(d["tour"], "tour"), d["votes"])
