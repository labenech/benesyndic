# 13. Sauvegarder, mettre à jour, dépanner

## 13.1 Sauvegarder

Ouvrez **Paramètres**, puis **Sauvegardes**, et cliquez sur **Sauvegarder maintenant**. Faites-le avant chaque clôture, chaque vente et chaque mise à jour.

> **Attention.** Cette sauvegarde contient toutes vos saisies, mais pas les PDF des factures ni ceux des courriers. Une fois par mois, copiez aussi le dossier « donnees » entier sur une clé USB ou un disque externe. Fermez d'abord l'application.

## 13.2 Recharger une sauvegarde

1. Dans **Sauvegardes**, choisissez le fichier et cliquez sur **Voir son contenu**.
2. Vérifiez le nom de la copropriété et la date. Un message signale les PDF de factures ou de courriers absents de ce PC.
3. Cliquez sur **Remplacer les données actuelles**.

![Le contenu d'une sauvegarde avant rechargement](images/sauvegarde-recharger.png)

Si des courriers manquent, recopiez le dossier « documents » de votre copie complète à l'endroit indiqué par le message. Sinon, l'application peut les créer à nouveau, mais avec les coordonnées d'aujourd'hui.

> **Attention.** Tout ce que vous avez saisi depuis cette sauvegarde est remplacé. Sauvegardez d'abord l'état actuel.

## 13.3 Changer d'ordinateur

1. Sur l'ancien ordinateur, fermez l'application et copiez le dossier « Syndic » entier, avec son dossier « donnees ».
2. Sur le nouveau, installez Python, collez le dossier et lancez « Lancer BeneSyndic.bat ».

Ne saisissez plus rien sur l'ancien ordinateur : les deux copies ne se rejoignent pas.

## 13.4 Installer une nouvelle version

1. Faites une sauvegarde, puis copiez le dossier « donnees » ailleurs.
2. Fermez la fenêtre noire.
3. Décompressez la nouvelle version par-dessus l'ancienne. Le dossier « donnees » doit rester à côté du dossier « app ».
4. Relancez l'application.

D'anciens fichiers peuvent rester dans le dossier « app ». Ils ne servent plus et ne gênent pas. Si vous devez revenir à la version précédente, procédez de la même façon avec son archive. C'est possible sans perdre vos données jusqu'à la version 1.35.

> **Attention.** Si la page **Bienvenue** s'affiche après une mise à jour, l'application ne trouve pas vos données. Ne créez rien. Fermez tout et vérifiez que le dossier « donnees » est bien à côté du dossier « app ».

## 13.5 Où sont mes fichiers

Tout est dans `Syndic\donnees\coproprietes\1` pour votre première copropriété.

| Élément | Contenu |
|---|---|
| `syndic.sqlite` | Toutes vos saisies |
| `sauvegardes` | Les sauvegardes |
| `factures` | Les PDF joints aux opérations |
| `documents` | Les courriers créés, rangés par année et par opération |

## 13.6 Que faire si…

| Problème | Solution |
|---|---|
| Rien ne s'ouvre après le double-clic | Vérifiez que le zip a été décompressé |
| La fenêtre noire indique que Python est introuvable | Installez Python 3.10 ou plus récent (chapitre 1.2), puis relancez |
| La page ne répond plus | La fenêtre noire a été fermée. Relancez l'application |
| Les PDF ne se créent pas | Vérifiez qu'Edge ou Chrome est installé |
| Un appel est refusé | Vérifiez que le calendrier de l'année existe et fait 100 % (chapitre 2.6) |
| L'annulation d'une vente est refusée | La vente a déjà servi, par exemple à un appel de fonds. Le message précise à quoi (chapitre 10.4) |
| Une facture PDF n'est pas lue | C'est sans doute un scan. Saisissez-la à la main et joignez le PDF |
| Un relevé PDF est refusé | Téléchargez-le au format OFX ou CSV |
| Un relevé est refusé car la période est déjà couverte | Téléchargez une période qui commence le lendemain du dernier relevé lu |
| Une suppression est refusée | L'opération est rapprochée. Cliquez d'abord sur **Défaire** dans **Rapprochement bancaire** |
| Le fournisseur n'est pas dans la liste | Créez-le dans la page **Fournisseurs** |
| La page **Relevés d'eau** a disparu du menu | Choisissez **Compteurs individuels** dans **Clés de répartition** (chapitre 7.1) |
| Les cases des m³ manquent sur une facture d'eau | Cochez **Compteur d'eau** pour les lots équipés dans **Lots et tantièmes** (chapitre 7.1) |
| Des écritures restent « en attente du prochain relevé » | C'est normal : lisez le relevé suivant (chapitre 5.7) |
| Un lot a été créé par erreur ou porte un mauvais numéro | Voyez le chapitre 2.4 |
| Un essai de mail échoue | Vérifiez l'activation du SMTP (Free) ou le mot de passe d'application (Gmail) |

## 13.7 En dernier recours : Utilitaires

**Paramètres**, **Utilitaires** permet de corriger ce que les autres pages ne permettent pas. Sauvegardez d'abord, cliquez sur **Vérifier** avant de valider, et changez une seule chose à la fois. L'historique permet d'annuler.
