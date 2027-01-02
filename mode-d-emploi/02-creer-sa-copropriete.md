# 2. Créer sa copropriété

## 2.1 Ce qu'il faut rassembler

- Le règlement de copropriété, ou l'état descriptif de division : liste des lots et tantièmes de chaque clé.
- La liste des copropriétaires, avec leurs adresses postales et leurs mails.
- Le dernier budget voté, le montant du fonds de travaux et les dates des appels.
- Les comptes au premier jour de l'exercice en cours : soldes des banques, somme due par chaque copropriétaire ou en sa faveur, avances, fonds de travaux, factures non payées.
- L'IBAN et le BIC du compte de la copropriété.

Vous trouverez les soldes dans les derniers comptes approuvés ou dans la balance remise par l'ancien syndic.

## 2.2 Créer la copropriété

Sur la page **Bienvenue**, remplissez le bloc **Créer ma copropriété**.

![Le formulaire de création](images/creation-formulaire.png)

| Case | Ce qu'il faut y mettre |
|---|---|
| **Nom de l'immeuble** | Le nom affiché dans l'application, par exemple « Résidence de l'Exemple » |
| **Adresse de l'immeuble** | L'adresse complète de l'immeuble |
| **Nom du syndicat** | Le nom officiel qui figurera sur les courriers |
| **Adresse du syndic, pour les courriers** | Votre adresse postale, avec le code postal et la ville |
| **Mail du syndic** | L'adresse d'où partiront les messages |
| **Début de l'exercice en cours** | Le premier jour d'un mois, le plus souvent le 1er janvier |
| **Comptes bancaires** | Les noms des comptes, séparés par des virgules, par exemple « Compte courant, Livret A » |
| **Clés en plus des charges générales** | Les autres clés de votre règlement, séparées par des virgules, par exemple « Eau, Escalier ». Laissez vide s'il n'y en a pas |
| **Mois des appels de fonds** | Les mois où vous appelez les provisions |
| **Gestion de l'eau** | Le mode qui correspond à votre immeuble, voir ci-dessous |

Pour l'eau, trois modes sont proposés :

- **Compteurs individuels** : vous relevez les compteurs et partagez la facture selon les consommations (chapitre 7).
- **Facture commune, sans compteur** : la facture d'eau est une charge ordinaire, partagée aux tantièmes.
- **Abonnements individuels** : chacun paie son propre fournisseur. S'il existe une facture pour les parties communes, elle se saisit comme une charge ordinaire.

Seul le premier mode affiche la page **Relevés d'eau**. Ce choix peut être changé plus tard dans **Clés de répartition**.

Cliquez sur **Créer la copropriété**. Le tableau de bord affiche alors un bloc **Pour démarrer**, qui énumère les étapes suivantes.

![Les étapes proposées après la création](images/pour-demarrer.png)

> **Attention.** Choisissez comme début d'exercice le premier jour de l'exercice en cours, même si vous démarrez en milieu d'année. Vous saisirez ensuite toutes les opérations depuis cette date : c'est ce qui permettra une clôture juste.

## 2.3 Ajouter les copropriétaires

Page **Copropriétaires**, bloc **Nouveau copropriétaire**.

![La fiche d'un copropriétaire](images/coproprietaire-fiche.png)

1. Remplissez la civilité, le nom et l'adresse. Pour un couple, utilisez aussi les cases de la deuxième personne.
2. Corrigez la **Date d'entrée** : l'application propose la date du jour. Mettez la date d'achat ou, à défaut, le premier jour de l'exercice.
3. Si vous le souhaitez, indiquez dans **Occupation** si la personne habite sur place ou loue ses lots. C'est une simple information.
4. Indiquez le mail principal, puis, si besoin, les autres adresses dans **Mails de publipostage**, une par ligne.
5. Cliquez sur **Enregistrer**, puis passez au suivant.

L'application attribue seule le numéro et le compte comptable de chacun.

> **Attention.** Aucun bouton ne supprime un copropriétaire. En cas d'erreur, cliquez sur **Modifier** et corrigez la fiche.

Les onglets **Actuels**, **Anciens** et **Tous** filtrent la liste. Un copropriétaire devient ancien quand il vend son dernier lot.

![La liste des copropriétaires](images/coproprietaires-liste.png)

## 2.4 Ajouter les lots et leurs tantièmes

Page **Lots et tantièmes**.

1. Dans **Ajouter un lot**, indiquez le numéro du lot et son copropriétaire, puis cliquez sur **Ajouter le lot**.
2. Recommencez pour chaque lot, y compris les caves et les parkings.
3. Complétez ensuite le tableau : type, bâtiment, étage, surface et tantièmes dans chaque clé. Chaque case s'enregistre dès que vous en sortez.
4. Comparez la ligne de total à votre règlement de copropriété, clé par clé.

![Le tableau des lots et de leurs tantièmes](images/lots-tantiemes.png)

Si l'immeuble a des compteurs individuels, cochez aussi **Compteur d'eau** pour chaque lot équipé (chapitre 7.1).

Un lot qui ne participe pas à une clé reste vide dans la colonne. Si toutes les clés ne tiennent pas à l'écran, cliquez sur **Choisir les clés affichées**.

> **Attention.** Un total faux fausse tous les appels de l'année. Vérifiez-le avant le premier appel.

Pour renommer une clé, en ajouter une ou changer leur ordre, ouvrez **Paramètres**, puis **Clés de répartition**. Une clé qui a déjà des tantièmes ne peut plus être supprimée, mais vous pouvez la désactiver.

### Modifier un lot

Modifiez directement les cases du tableau : chacune s'enregistre dès que vous en sortez. Un changement de tantièmes s'applique aux prochains appels et à la prochaine répartition des charges. Pour changer de propriétaire, utilisez **Enregistrer une vente** (chapitre 10.4).

### Supprimer un lot créé par erreur

C'est possible seulement si le lot n'a jamais servi : ni appel de fonds, ni répartition, ni relevé d'eau, ni vente.

1. Page **Lots et tantièmes**, videz tous ses tantièmes, y compris dans les clés masquées, et décochez son **Compteur d'eau**.
2. Ouvrez **Paramètres**, puis **Utilitaires**, et choisissez la table « lot ».
3. Cliquez sur **Modifier** devant le lot, puis sur **Supprimer la ligne**.
4. Lisez le contrôle affiché. Si aucune incohérence n'est signalée, confirmez avec **Supprimer cette ligne**. Sinon, cliquez sur **Ne rien changer** et reprenez à l'étape 1.

Une copie des données est faite avant la suppression.

### Corriger le numéro d'un lot

Le numéro ne se modifie pas. Si le lot n'a jamais servi, ajoutez-le avec le bon numéro, remplissez ses cases, puis supprimez l'ancien comme ci-dessus.

> **Attention.** Ne supprimez pas un lot qui a déjà servi et ne changez pas son numéro : ses anciens relevés d'eau et ses ventes ne le retrouveraient plus. Le contrôle affiché ne signale pas tous ces liens.

## 2.5 Saisir le budget voté

Page **Budgets**. Le budget se saisit ligne par ligne, tel que l'assemblée l'a voté.

![Les lignes du budget](images/budget-lignes.png)

1. Dans **Ajouter une ligne au budget**, choisissez la clé, puis le compte, c'est-à-dire la nature de la dépense : eau, électricité, assurance, nettoyage…
2. Vérifiez l'année, tapez le montant et cliquez sur **Ajouter**.
3. Recommencez pour chaque ligne et comparez le total au procès-verbal.

Enregistrez ensuite le fonds de travaux dans **Enregistrer un fonds de travaux**. Il est distinct du budget courant, parce que cet argent est mis de côté et non dépensé.

![Le fonds de travaux](images/budget-fonds.png)

> **Conseil.** La clé choisie ici sera proposée d'office quand vous saisirez une facture de la même nature.

## 2.6 Régler le calendrier des appels

Toujours dans **Budgets**, le calendrier indique quelle part du budget est appelée à chaque échéance. Pour quatre appels égaux, mettez 25 % à chacun. Le total de l'année doit faire 100 %.

![Le calendrier des appels](images/calendrier.png)

> **Attention.** Le calendrier est propre à chaque année. Sans calendrier pour la nouvelle année, les appels sont refusés. Le bouton de reprise du calendrier précédent le recopie en un clic.

![Reprendre le calendrier de l'année précédente](images/calendrier-reprendre.png)

## 2.7 Indiquer les soldes de départ

Page **Soldes de départ**, dans le groupe **Comptabilité**. Vous y décrivez la situation au premier jour de l'exercice. L'application a besoin d'un signe pour chaque montant :

| Ce que vous saisissez | Signe |
|---|---|
| Argent en banque | Positif |
| Somme due par un copropriétaire | Positif |
| Avoir d'un copropriétaire (il a trop payé) | Négatif |
| Avances versées par les copropriétaires | Négatif |
| Fonds de travaux déjà constitué | Négatif |
| Facture restant à payer à un fournisseur | Négatif |

La règle est simple : l'argent en banque et ce qu'on vous doit d'un côté, ce à quoi cet argent est destiné de l'autre. La somme de tout doit donc faire zéro.

![Les soldes de départ, avec un total à zéro](images/soldes-depart.png)

> **Exemple.** Le compte courant contient 4 200 €. Durand doit 150 €. En face, on trouve 3 000 € d'avances, 1 200 € de fonds de travaux et 150 € versés en trop par Bernard. On saisit 4 200 et 150, puis −3 000, −1 200 et −150. Le total fait bien zéro.

Tant que le total n'est pas nul, la page affiche un **Écart à corriger**. Une fois à zéro, cliquez sur **Enregistrer les soldes**. Vous pouvez revenir les corriger : le nouvel enregistrement remplace l'ancien. La page disparaît du menu après la première clôture.

> **Attention.** Si l'écart persiste, ne l'effacez pas en modifiant un montant au hasard. Cherchez le solde oublié : une facture non payée, un livret, un copropriétaire en avance.

**Vous démarrez en cours d'année ?** Saisissez les soldes au premier jour de l'exercice, puis toutes les opérations depuis cette date, dans l'ordre : appels déjà envoyés, factures, règlements. Prévisualisez les appels passés avec leur vraie date et validez-les sans les renvoyer par mail.

## 2.8 Régler les coordonnées et les courriers

Ouvrez **Paramètres**, puis **Coordonnées et courriers**.

![Les coordonnées de la copropriété](images/coordonnees.png)

1. Vérifiez les noms et les adresses.
2. Saisissez l'IBAN et le BIC : ils figurent sur les appels de fonds.
3. Relisez les textes des courriers et des mails : début de l'objet, message, signature.
4. Si vous envoyez du courrier papier, réglez **Courriers et enveloppes à fenêtre**. Imprimez une **Page d'essai** à 100 %, pliez-la en trois et vérifiez que l'adresse tombe dans la fenêtre.

![Le réglage des enveloppes à fenêtre](images/enveloppes.png)

## 2.9 Régler la messagerie

Ouvrez **Paramètres**, puis **Messagerie**. Deux façons d'envoyer sont possibles.

- **Avec Thunderbird** : l'application prépare les messages, Thunderbird les ouvre et vous les envoyez vous-même. Aucun mot de passe à saisir.
- **Envoi direct** : l'application envoie elle-même, avec les réglages de votre fournisseur de messagerie. Chez Free, il faut d'abord activer l'envoi SMTP authentifié dans votre espace client. Chez Gmail, il faut créer un mot de passe d'application.

![Le réglage de la messagerie](images/messagerie.png)

En envoi direct, cliquez sur **M'envoyer un essai** avant votre premier envoi aux copropriétaires.

## 2.10 Ajouter les fournisseurs

Page **Fournisseurs**. Créez une fiche par fournisseur : eau, électricité, assurance, nettoyage, artisans. Un fournisseur doit exister avant la saisie de sa première facture.

> **Conseil.** Créez aussi un fournisseur « Banque ». Il servira pour les frais bancaires.

## 2.11 Vérifier avant de commencer

- Le total des tantièmes de chaque clé est celui du règlement.
- Le total du budget est celui du procès-verbal.
- Le calendrier fait 100 %.
- Les soldes de départ font zéro.
- L'IBAN est juste.

Faites alors une première sauvegarde : **Paramètres**, **Sauvegardes**, **Sauvegarder maintenant**.
