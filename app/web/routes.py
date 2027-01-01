"""Adresses de l'application : quel nom appelle quelle fonction.

Une lecture s'écrit « def api_nom(db, q) » dans lectures.py : elle répond à GET /api/nom.
Un enregistrement s'écrit « def post_nom(db, d) » dans l'un des modules ci-dessous : il répond à POST /api/nom,
dans une transaction annulée à la moindre erreur.
"""

import courriers
import passation
import secours
from web import assemblees, banque, budgets, coproprietes, envois, exercices, fiches, lectures, reglages, saisies


def _fonctions(prefixe, *modules):
    """{nom: fonction} de toutes les fonctions des modules qui commencent par ce préfixe.

    Deux fonctions du même nom empêchent l'application de démarrer : l'une cacherait l'autre sans bruit.
    """
    res = {}
    for x in modules:
        for k, f in vars(x).items():
            if k.startswith(prefixe) and res.setdefault(k[len(prefixe) :], f) is not f:
                raise RuntimeError(f"Deux fonctions s'appellent {k} : renommez celle de {x.__name__}.")
    return res


LECTURE = {k.replace("grand_livre", "grand-livre"): f for k, f in _fonctions("api_", lectures).items()}
ECRITURE = _fonctions("post_", assemblees, banque, budgets, envois, exercices, fiches, reglages, saisies)

# Actions longues : elles ouvrent elles-mêmes la base, et ne la bloquent pas pendant la création des fichiers.
DIRECT = dict(
    pdf=envois.produire_pdf,
    courriers_creer=envois.creer_courriers,
    courriers_ouvrir=envois.ouvrir_courriers,
    preparer_envoi=envois.preparer_envoi,
    envoyer=envois.envoyer_mail,
    essai_mail=envois.essai_mail,
    eau_pdf=envois.par_etapes(courriers.creer_eau),
    extranet_ranger=envois.ranger_extranet,
    passation_creer=envois.par_etapes(passation.creer),
    secours_copier=envois.par_etapes(secours.avancer),
)

# Actions sur la base entière, une à la fois.
BASE_ENTIERE = dict(
    apercu_sauvegarde=coproprietes.apercu_sauvegarde,
    restaurer=coproprietes.restaurer,
    quitter_essai=coproprietes.quitter_essai,
    utilitaires_modifier=coproprietes.modifier_ligne,
    utilitaires_annuler=coproprietes.annuler_modification,
)
