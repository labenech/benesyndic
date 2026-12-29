# 11. Les autres opérations rares

Plusieurs de ces opérations passent par l'onglet **Autre écriture** de la page **Factures et règlements**. On y choisit un compte au débit, un compte au crédit et un montant. Suivez les tableaux ci-dessous à la lettre et faites d'abord l'essai dans l'exemple.

## 11.1 Appeler des fonds pour des travaux votés

Page **Appels de fonds**, bloc **Appel hors budget (travaux, avances)**.

![Un appel hors budget](images/appel-hors-budget.png)

1. Indiquez la date votée et un libellé clair, par exemple « Travaux de toiture, 1er appel ».
2. Choisissez le **Compte de centralisation** : le compte 702000 pour des travaux, le compte 103100 pour une avance.
3. Choisissez la clé votée et tapez le montant total de l'appel.
4. Prévisualisez, validez et envoyez, comme pour un appel ordinaire.

Pour les factures de travaux, choisissez à la saisie la nature **Travaux décidés par l'assemblée générale** (compte 671000), avec la même clé que l'appel.

Si vous appelez une avance, la part de chaque lot est ajoutée toute seule dans la page **États datés**.

## 11.2 Refacturer une dépense à un seul copropriétaire

Exemple : vous achetez un badge de porte pour un copropriétaire, à ses frais.

1. Saisissez la facture du fournisseur normalement.
2. Dans **Autre écriture**, passez l'écriture suivante.

| Débit | Crédit | Clé |
|---|---|---|
| Le compte du copropriétaire (45…) | Le compte de charge utilisé pour la facture | La même que la facture |

La charge revient à zéro pour les autres, et le copropriétaire doit la somme.

## 11.3 Enregistrer un avoir d'un fournisseur

| Débit | Crédit | Clé |
|---|---|---|
| Le compte du fournisseur (40…) | Le compte de charge de la facture d'origine | La même que la facture |

L'avoir diminue ce que vous devez à ce fournisseur. S'il vous rembourse par virement, saisissez une autre écriture : débit du compte bancaire, crédit du compte du fournisseur.

## 11.4 Rembourser un copropriétaire

| Débit | Crédit |
|---|---|
| Le compte du copropriétaire (45…) | Le compte bancaire (512…) |

Vérifiez d'abord sur la page **Relevé d'un compte** que la copropriété lui doit bien cette somme.

## 11.5 Virer de l'argent vers le livret

Le plus simple est de passer par le relevé de banque : bouton **Virement entre comptes** (chapitre 5.4).

## 11.6 Ajouter un compte bancaire ou changer de banque

Ouvrez **Paramètres**, puis **Banques et comptes**.

![Les comptes bancaires](images/banques-comptes.png)

1. Ajoutez le nouveau compte.
2. Changez l'IBAN et le BIC dans **Coordonnées et courriers**.
3. Virez le solde de l'ancien compte vers le nouveau.
4. Prévenez les copropriétaires : beaucoup ont un virement permanent.

## 11.7 Suivre la TVA

Si des copropriétaires bailleurs ont besoin de la TVA payée dans leurs charges, ouvrez **Relevé des dépenses**, puis **Suivi de la TVA**, et indiquez à partir de quel exercice la suivre. La saisie des factures demande alors le montant de TVA, et vous pouvez éditer la part de chaque copropriétaire.

![Le relevé des dépenses avec la TVA](images/depenses-tva.png)

## 11.8 Transmettre la gestion à un nouveau syndic

Ouvrez **Paramètres**, puis **Passation**.

![Les étapes de la passation](images/passation-etapes.png)

La loi prévoit trois remises : la trésorerie sous 15 jours, les documents et archives sous un mois, puis l'état des comptes dans les deux mois suivants. L'application calcule les dates à partir de la fin du mandat.

1. Cochez les étapes à remettre.
2. Cliquez sur **Créer le dossier de passation**.
3. Contrôlez le contenu, ajoutez les archives papier et faites signer le bordereau.

Si votre successeur utilise aussi BénéSyndic, remettez-lui plutôt une copie complète de vos données (chapitre 13.3).

## 11.9 Tenir le carnet d'entretien

Page **Carnet d'entretien**, groupe **Copropriété**. Complétez les renseignements sur l'immeuble et le syndic, puis notez les contrats, les travaux réalisés et les travaux prévus. **Imprimer le carnet** produit le document que les notaires et les acheteurs demandent souvent.

![Le carnet d'entretien](images/carnet.png)

## 11.10 Sortir des listes ou des écritures

La page **Éditions** permet d'imprimer les tantièmes et d'exporter les données en CSV, un format que lisent Excel et LibreOffice.

## 11.11 Gérer une deuxième copropriété

Ouvrez **Paramètres**, puis **Mes copropriétés**, et cliquez sur **Ajouter une copropriété**. Chacune a ses propres données. Vérifiez le nom affiché en haut du menu avant toute saisie.
