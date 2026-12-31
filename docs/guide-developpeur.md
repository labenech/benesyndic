# Guide du développeur

L'application est un petit serveur Python, limité à l'ordinateur de l'utilisateur, et des pages en JavaScript. Il n'y a rien à
compiler et aucune bibliothèque à installer.

## Lancer

```
python app/serveur.py                    # l'application
python -m unittest discover tests        # les tests
python tests/grande_copropriete.py       # temps des pages avec 300 copropriétaires et 20 ans d'écritures
```

`SYNDIC_DONNEES` change le dossier des données et `SYNDIC_PORT` le port (8765 par défaut). Pour essayer sans risque, donnez un
dossier vide à `SYNDIC_DONNEES`, puis ouvrez l'exemple fictif.

## Démo en ligne

```
python demo/construire.py                # prépare le site dans « _site »
python -m http.server -d _site           # l'essayer sur http://localhost:8000/
```

La démo fait tourner l'application telle quelle dans le navigateur du visiteur, avec [Pyodide](https://pyodide.org/). `demo/pont.py`
donne chaque demande au serveur de l'application sans passer par le réseau, et refuse ce qui n'a pas de sens en ligne, comme les
mails. GitHub la publie à chaque changement de la branche principale. `tests/test_demo.py` échoue si une nouvelle page écrit une
adresse que la démo ne sait pas suivre.

## Où se trouve quoi

| Dossier ou fichier | Rôle |
| --- | --- |
| `app/serveur.py` | démarrage |
| `app/web/` | requêtes du navigateur : lectures, enregistrements, envois, PDF |
| `app/comptabilite/` | règles comptables, un fichier par sujet : écritures, appels, eau, répartition, contrôle… |
| `app/metier.py` | réunit ces règles sous un seul nom : `import metier as m` |
| `app/releves.py`, `app/factures.py` | lecture des relevés de banque et des factures, rapprochement |
| `app/documents.py`, `app/annexes.py` (annexes comptables), `app/documents_ag.py`, `app/etat_date.py` (calculs et pré-état daté), `app/etat_notaire.py` (état daté, certificat) | documents à imprimer |
| `app/courriers.py`, `app/courriel.py` | dossiers des PDF, envoi des mails |
| `app/assemblee.py`, `app/avances.py` | assemblées générales, avances par lot |
| `app/modifications.py`, `app/utilitaires.py` | corrections, historique, page « Utilitaires » |
| `app/extranet.py`, `app/secours.py`, `app/passation.py` | dossiers de l'extranet, de secours et de passation |
| `app/base.py`, `app/creation.py`, `app/restauration.py`, `app/configuration.py` | base, nouvelle copropriété, sauvegardes, réglages communs |
| `demo/` | démo en ligne ; l'application installée ne s'en sert pas |
| `app/static/js/pages/` | un fichier par page |
| `app/static/js/communs/` | morceaux de page employés à plusieurs endroits |
| `app/static/js/outils/` | éléments répétés : tableaux, champs, montants, requêtes |
| `app/static/css/` | style de l'écran ; `app/static/document.css` : style des documents imprimés |
| `tests/` | un fichier par sujet ; `commun.py` crée une copropriété fictive de trois lots |

## Le trajet d'une action

1. La page appelle `lire("nom", {…})` ou `enregistrer("nom", {…}, "Message affiché.")`.
2. Côté Python, `lire` arrive dans `api_nom(db, q)` (`app/web/lectures.py`) et `enregistrer` dans `post_nom(db, d)` (l'un des
   autres fichiers de `app/web/`). Le nom de la fonction suffit, il n'y a pas de liste à tenir : voir `app/web/routes.py`.
3. `post_nom` contrôle ce qu'elle reçoit, puis appelle une règle de `app/comptabilite/`. Tout se passe dans une transaction :
   si une erreur survient, rien n'est enregistré.
4. Un refus s'écrit `raise Erreur("Phrase claire pour l'utilisateur.")`. La page l'affiche telle quelle.

## Ajouter une page

1. Créez `app/static/js/pages/mapage.js`, qui exporte une fonction. Elle lit ses données, remplit `page.innerHTML`, puis branche
   les boutons avec `sur("#bouton", "click", …)`.
2. Déclarez-la dans la liste de `app/static/js/application.js`, avec son nom dans le menu.
3. Ajoutez `api_mapage` dans `app/web/lectures.py`, et un test.

Un nouveau document s'ajoute dans la liste `DOCUMENTS` de `app/web/catalogue.py`.

## Règles à respecter

- **Montants** : toujours des entiers, en centimes. `repartir` partage un montant sans perdre un centime.
- **Écritures** : passez par `m.passer` ou `m.virement`, qui refusent une pièce déséquilibrée ou un exercice clôturé.
- **HTML** : tout texte venant des données passe par `h(…)`, en JavaScript comme en Python.
- **Base** : ne changez pas une étape de `base.MISES_A_JOUR`, ajoutez-en une à la fin, et décrivez-la dans
  [base-de-donnees.md](base-de-donnees.md).
- **Date du jour** : employez `aujourdhui()`. Les tests la remplacent avec `outils.horloge`.
- **Mails** : aucun test n'envoie de message.
- **Noms de personnes** : un nom ne paraît que là où un copropriétaire est désigné, et il vient de sa fiche
  (`coproprietaire.nom_complet`, repris par le libellé de son compte). Les coordonnées du syndic viennent seulement de
  « Coordonnées et courriers », et il signe « Le syndic ». Ce qui est saisi dans le carnet d'entretien ne sort que dans
  ce carnet.
- **Données** : seulement des données inventées, dans le code, les tests, les images et les tickets.

## Style

- Les noms et les commentaires sont en français. Un commentaire dit pourquoi, le code dit comment.
- Couleurs, espacements et arrondis sont des variables au début de `app/static/css/base.css`. Une page n'écrit ni couleur ni
  `style="…"`.
- Boutons : le principal sans classe, `second` pour une action secondaire, `danger` pour ce qui supprime, `petit` dans un tableau.
- Messages : `message(texte)` pour une remarque, `"ok"` pour une réussite, `"err"` pour un problème.
- Présentation automatique : `black` et `isort` pour Python, `prettier` pour JavaScript et CSS. Les réglages sont dans le dépôt.
  Ils sont facultatifs.
