# 5. Traiter les relevés de banque

Le rapprochement consiste à vérifier que chaque ligne de la banque se retrouve dans vos comptes, et l'inverse. Faites-le chaque mois : c'est le meilleur moyen de repérer un oubli. Page **Rapprochement bancaire**.

## 5.1 Télécharger puis lire le relevé

1. Sur le site de votre banque, téléchargez les opérations du compte.
2. Dans l'application, choisissez le compte concerné.
3. Dans **Relevés (PDF, CSV ou OFX)**, choisissez le fichier et cliquez sur **Lire les relevés**.

> **Conseil.** Préférez le format OFX, ou à défaut CSV. La lecture des relevés PDF a été mise au point sur ceux de LCL. Une autre présentation peut être refusée ; dans ce cas, rien n'est enregistré.

> **Attention.** Téléchargez des périodes qui se suivent sans se recouvrir, par exemple du 1er au dernier jour de chaque mois. Un relevé qui empiète sur une période déjà lue est refusé.

L'application range ensuite les lignes en plusieurs groupes. Traitez-les de haut en bas.

## 5.2 Valider les rapprochements proposés

L'application a trouvé la même somme dans la banque et dans vos comptes. Contrôlez les paires, puis cliquez sur **Valider les rapprochements cochés**.

![Les rapprochements proposés](images/banque-proposes.png)

## 5.3 Enregistrer les règlements reconnus

Ce sont les virements des copropriétaires que vous n'avez pas encore saisis. Vérifiez le nom et le montant, puis cliquez sur **Enregistrer les règlements cochés**. Ils sont saisis et rapprochés d'un coup.

![Les règlements reconnus](images/banque-reglements.png)

Si le nom proposé n'est pas le bon, décochez la ligne et cliquez sur **Saisir autrement**.

## 5.4 Saisir ce qui manque dans vos comptes

Les **Opérations de la banque absentes de la comptabilité** sont celles que vous devez encore saisir.

![Les opérations de la banque à saisir](images/banque-absentes.png)

- Une facture ou des frais : cliquez sur **Saisir**. Le formulaire s'ouvre avec la date et le montant.
- Un transfert vers le livret : cliquez sur **Virement entre comptes**, choisissez l'autre compte, puis **Enregistrer le virement**.
- Une somme légèrement différente de votre saisie : **Rapprocher avec un écart** demande d'indiquer la raison.

![Un virement entre deux comptes de la copropriété](images/virement.png)

## 5.5 Enregistrer les intérêts du livret

Lisez le relevé du livret. Les intérêts apparaissent dans **Intérêts reçus**. Choisissez le fonds de travaux à créditer et la clé, puis cliquez sur **Saisir les intérêts**. Les intérêts viennent alors grossir le fonds de travaux.

![Les intérêts du livret](images/banque-interets.png)

## 5.6 Examiner les écritures absentes de la banque

À l'inverse, ces écritures sont dans vos comptes mais pas sur le relevé. Trois raisons sont possibles :

- Un chèque n'est pas encore encaissé. Laissez la ligne, elle se rapprochera quand la banque l'aura passé.
- La saisie est fausse ou en double. Corrigez-la dans **Factures et règlements**.
- L'écriture ne correspond à aucun mouvement en banque. Cliquez sur **Régularisation**, puis sur **Marquer sans opération bancaire**.

## 5.7 Comprendre les écritures en attente

Le bloc **En attente du prochain relevé** réunit les écritures plus récentes que le dernier relevé lu. Il n'y a rien à corriger : elles se rapprocheront quand vous ajouterez le relevé suivant.

![Les écritures en attente du prochain relevé](images/banque-attente.png)

Sous le tableau, le **Solde en banque après prise en compte de ces mouvements** est celui que votre compte devrait afficher une fois ces écritures passées. Il est donc différent du **Solde comptable au dernier relevé**, dans le bloc suivant, qui s'arrête à la date de ce relevé.

## 5.8 Contrôler le solde

Le bloc **Contrôle du solde** compare le solde de la banque et celui de vos comptes. Quand tout est traité, la page affiche **La comptabilité est d'accord avec la banque.**

![Le contrôle du solde](images/banque-controle.png)

En cas d'écart, vérifiez dans l'ordre : le bon compte a-t-il été choisi, manque-t-il un mois de relevé, reste-t-il une opération à saisir, y a-t-il un doublon.

## 5.9 Revenir en arrière ou pointer sans fichier

Dans **Relevés lus**, **Retirer** enlève un relevé lu par erreur et **Défaire** annule un rapprochement. Si votre banque ne fournit aucun fichier, ouvrez **Pointer à la main, sans fichier** et cochez les opérations en suivant votre relevé papier.
