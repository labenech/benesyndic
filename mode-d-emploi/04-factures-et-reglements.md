# 4. Saisir les factures et les règlements

Tout se passe sur la page **Factures et règlements**, qui a quatre onglets.

| Onglet | Quand l'utiliser |
|---|---|
| **Règlement reçu** | Un copropriétaire vous a payé |
| **Facture** | Un fournisseur vous a envoyé une facture |
| **Paiement fournisseur** | Vous avez payé une facture déjà saisie |
| **Autre écriture** | Les cas rares, voir le chapitre 11 |

> **Conseil.** Pour les règlements des copropriétaires, le plus rapide est de lire le relevé de banque : l'application les reconnaît et les enregistre pour vous (chapitre 5). La saisie manuelle sert surtout aux chèques et aux cas particuliers.

## 4.1 Saisir une facture à partir de son PDF

1. Vérifiez que le fournisseur existe dans la page **Fournisseurs**.
2. Onglet **Facture**, choisissez un ou plusieurs PDF dans **Préremplir à partir de factures PDF**, puis cliquez sur **Lire les factures**.
3. L'application propose le fournisseur, la date, le montant et le numéro. Cliquez sur **Voir le PDF** et comparez.
4. Choisissez la **Nature de la dépense**. La clé de répartition se remplit d'après le budget.
5. Complétez le libellé, puis enregistrez.

![Une facture lue dans son PDF, à vérifier avant d'enregistrer](images/facture-lue.png)

Avec plusieurs PDF, l'application passe à la facture suivante après chaque enregistrement. **Ne pas enregistrer celle-ci** permet d'en écarter une. Un PDF scanné, qui n'est qu'une image, ne peut pas être lu : remplissez alors les cases à la main.

> **Attention.** La lecture automatique peut se tromper ou laisser une case vide. Contrôlez toujours le montant, la date et la clé.

## 4.2 Saisir une facture à la main

Remplissez les mêmes cases sans choisir de PDF : date, fournisseur, nature, clé, montant toutes taxes comprises, libellé et numéro de pièce.

- Si la facture est déjà réglée, indiquez aussi **Payée depuis** et **Payée le**. Le paiement est enregistré en même temps.
- Sinon, laissez ces cases vides : la facture reste due jusqu'à la saisie du paiement.

**La date compte.** C'est elle qui place la dépense dans une année. Une facture de décembre payée en janvier est une dépense de décembre.

## 4.3 Le cas de la facture d'eau

Si vous répartissez l'eau avec des compteurs individuels, deux cases s'ajoutent quand la nature est **Eau** : les m³ facturés et la part d'abonnement. Remplissez-les tout de suite, elles serviront à la répartition (chapitre 7).

> **Conseil.** Si vous ne voyez pas ces cases, vérifiez que le mode **Compteurs individuels** est choisi dans **Clés de répartition**, puis que les lots équipés sont cochés dans **Lots et tantièmes** (chapitre 7.1). Sans compteurs individuels, leur absence est normale.

## 4.4 Saisir le paiement d'une facture

Onglet **Paiement fournisseur**. Choisissez le fournisseur : l'application affiche ce que vous lui devez. Indiquez la date, le montant et le compte bancaire, puis enregistrez.

## 4.5 Saisir un règlement reçu

Onglet **Règlement reçu**. Choisissez le copropriétaire : le **Reste dû** s'affiche et le montant est proposé.

![La saisie d'un règlement](images/reglement-recu.png)

Si la somme reçue est différente, corrigez-la. L'application signale un paiement partiel ou un trop perçu. Un trop perçu reste au crédit du copropriétaire et diminue ce qu'il devra au prochain appel.

## 4.6 Les frais bancaires

Saisissez-les comme une facture du fournisseur « Banque », avec la nature **Autres charges financières et agios** (compte 662000) et la date du prélèvement, payée le même jour depuis le compte concerné. Depuis le relevé de banque, le bouton **Saisir** prépare cette saisie.

## 4.7 Corriger ou supprimer une saisie

Les 25 dernières opérations figurent dans **Dernières opérations**, en bas de page.

![Les dernières opérations](images/dernieres-operations.png)

- **Joindre le PDF** ajoute la facture à une opération déjà saisie.
- **Modifier** change la date, le libellé, le numéro ou la clé.
- **Supprimer** efface l'opération. Pour corriger un montant, supprimez l'opération et ressaisissez-la.

![Modifier une écriture](images/modifier-ecriture.png)

Si l'opération a déjà été rapprochée de la banque, la suppression est refusée. Allez dans **Rapprochement bancaire**, cliquez sur **Défaire** en face de cette opération, puis recommencez.

Si l'application affiche **Opération déjà saisie ?**, elle a trouvé une opération semblable. Vérifiez avant de choisir **Enregistrer quand même**. S'il s'agit de la même, vous pouvez simplement y joindre le PDF.
