# 10. Vente d'un lot et état daté

## 10.1 Le déroulement d'une vente

| Moment | Ce qu'on vous demande | Dans l'application |
|---|---|---|
| Avant le compromis | Le vendeur demande des informations | **États datés**, **Pré-état daté** |
| Avant l'acte | Le notaire demande l'état daté | **États datés**, **État daté** |
| Après l'acte | Le notaire vous envoie l'avis de mutation | Fiche de l'acheteur, puis **Enregistrer une vente** |

## 10.2 Préparer la page, une seule fois

L'état daté indique la part d'avance et de fonds de travaux attachée à chaque lot. La page **États datés** a besoin de deux réglages.

1. Pour chaque fonds de travaux, choisissez la clé selon laquelle il a été versé, puis cliquez sur **Enregistrer les clés**.
2. Pour les avances, cliquez sur le bouton qui propose de répartir le total entre les lots, ou sur **Saisir ou corriger les montants** si vous connaissez la part de chaque lot.

> **Conseil.** Faites-le dès la création de la copropriété, sans attendre une demande de notaire.

Si vous venez d'une ancienne version et que le tableau de bord annonce que les avances de chaque lot n'ont pas pu être reprises, vérifiez-les ici avant d'établir un état daté. Vos écritures ne sont pas touchées.

## 10.3 Établir le pré-état daté ou l'état daté

Avant de commencer, validez les appels déjà échus et lisez le dernier relevé de banque : la dette du vendeur doit être à jour. La page **États datés** rappelle aussi les règles, dans les encadrés **Si le vendeur a une dette** et **Qui paie quoi**.

1. Dans **Situation au**, mettez la date prévue de la vente, puis cliquez sur **Calculer**.
2. Cochez tous les lots vendus. Ils doivent appartenir au même copropriétaire.
3. Complétez les textes sur les travaux votés et les procédures en cours, ou cochez qu'il n'y en a pas. Pour l'état daté, ajoutez l'office notarial et, s'il y en a, vos frais : ils sont plafonnés à 380 €.
4. Vérifiez **Remboursement de l'avance de trésorerie**. Par défaut, l'acheteur rembourse directement le vendeur. L'autre choix passe par le syndicat, qui rembourse le vendeur et réclame l'avance à l'acheteur.
5. Relisez ce qui vient du carnet d'entretien : les assurances, les travaux votés et la fibre optique. La case **Joindre les renseignements du carnet d'entretien** ajoute une page avec les équipements, les contrats, les diagnostics et les travaux.
6. Cliquez sur **Pré-état daté**, sur **État daté** ou sur **Certificat de l'article 20**.

> **Conseil.** Tenez le carnet d'entretien à jour : c'est lui qui remplit ces réponses à chaque vente. Seuls les **Travaux prévus** qui ont une date de décision sont repris comme travaux votés. Retirez ceux qui sont déjà appelés.

L'état daté suit les rubriques du questionnaire des notaires. « Néant » signifie que la comptabilité ne contient rien de tel : vérifiez ces lignes si le syndicat a un emprunt. Le certificat dit si le vendeur est à jour. Il n'est valable qu'un mois : établissez-le juste avant la vente.

![Le choix des lots vendus](images/etat-date-lots.png)

![Les textes et les documents](images/etat-date-documents.png)

Le document s'ouvre avec un encadré **À vérifier**, qui n'est là que pour vous. Relisez les points signalés, puis cliquez sur **Imprimer ou enregistrer en PDF**.

![Les premières pages de l'état daté](images/doc-etat.png)

> **Exemple.** Durand vend les lots 2 et 5. L'état daté indique 855 € d'avance, 413,25 € de fonds de travaux et 730,75 € restant dus par le vendeur.

## 10.4 Enregistrer le changement de propriétaire

Attendez l'avis de mutation du notaire, puis :

1. Faites une sauvegarde (**Paramètres**, **Sauvegardes**).
2. Page **Copropriétaires**, créez la fiche de l'acheteur.
3. Page **Lots et tantièmes**, dans **Enregistrer une vente**, choisissez le lot, l'acquéreur, la date de la vente et le même remboursement de l'avance que dans l'état daté. Cliquez sur **Enregistrer la vente**.
4. Recommencez pour chaque lot vendu, cave et parking compris.

Si c'est le syndicat des copropriétaires qui achète le lot, ne créez pas de fiche : choisissez **Le syndicat des copropriétaires lui-même** comme acquéreur. Ce lot n'est alors plus appelé et ne vote plus.

![L'enregistrement d'une vente](images/vente.png)

Quand le vendeur n'a plus de lot, il passe dans les **Anciens**. Son compte et sa dette restent visibles.

### Corriger ou annuler une vente

Ouvrez **Historique des ventes**, sur la même page. Vous pouvez y corriger la date ou cliquer sur **Annuler la vente** si vous vous êtes trompé de lot ou d'acheteur. Le lot revient alors au vendeur.

![L'historique des ventes](images/vente-historique.png)

> **Attention.** L'annulation est refusée si la vente a déjà servi à un appel de fonds, à une clôture ou à une assemblée. Le message indique ce qui bloque. Contrôlez donc la vente tout de suite, avant l'appel suivant.

## 10.5 Qui paie quoi

Ces règles viennent de l'article 6-2 du décret du 17 mars 1967. L'application les applique d'après la date de la vente.

| Somme | Qui la doit, ou en profite |
|---|---|
| Appel sur budget déjà exigible le jour de la vente | Le vendeur, en entier, même pour un trimestre entamé |
| Appel sur budget exigible après la vente | L'acheteur |
| Appel pour des travaux votés | Celui qui est propriétaire à la date où l'appel est exigible |
| Trop-perçu ou complément de fin d'année | Celui qui est propriétaire le jour où l'assemblée approuve les comptes |
| Fonds de travaux | Il reste attaché au lot, la copropriété ne le rembourse pas |
| Avance | L'application la rattache au lot. Le remboursement se règle en général directement entre vendeur et acheteur, chez le notaire |

Vous n'avez donc aucun prorata à calculer. Le vendeur et l'acheteur peuvent se partager le trimestre dans l'acte, mais cet accord ne concerne qu'eux et ne change rien à vos comptes.

## 10.6 Vente entre la fin de l'année et l'assemblée

La clôture répartit les charges au nom du propriétaire du dernier jour de l'exercice. Si le lot est vendu ensuite, mais avant l'assemblée, le trop-perçu ou le complément revient à l'acheteur. L'application prépare l'écriture.

1. Enregistrez la vente dès réception de l'avis du notaire. La page **Répartition et clôture** vous prévient alors que la différence devra changer de compte.
2. Après l'assemblée, ouvrez **Contrôle des exercices**, indiquez la date de l'assemblée et cliquez sur **Comptes approuvés en AG**. Dans ce cas, la date est obligatoire.
3. Le bloc **Lot vendu avant l'assemblée** montre la somme et les deux comptes. Vérifiez, puis cliquez sur **Valider ces écritures**.

![La différence de charges passe du vendeur à l'acheteur](images/vente-difference.png)

Si vous avez déjà réglé la question autrement, choisissez **Déjà fait autrement, ne plus proposer**. **Annuler ces écritures** permet de revenir en arrière.

> **Exemple.** Durand vend les lots 2 et 5 le 10 février 2027. L'assemblée approuve les comptes 2026 le 15 avril. Les provisions de Durand dépassaient les charges de 37,63 € : cette somme passe au crédit de l'acheteuse. Les 2 473 € d'appels que Durand n'avait pas payés restent à sa charge.

## 10.7 Si le vendeur doit de l'argent

La dette ne bloque pas la vente, mais vous pouvez la faire payer sur le prix.

> **Attention.** À réception de l'avis de mutation, envoyé par le notaire en recommandé, vous avez **15 jours** pour former opposition au versement du prix. L'état daté ne remplace pas cette opposition. Passé ce délai, l'argent peut être versé au vendeur.

1. Dès réception de l'avis, contactez un commissaire de justice : une simple lettre ne suffit pas.
2. Remettez-lui le détail des sommes dues, avec le montant et la cause de chacune. Vous le trouverez dans **Impayés et relances**.
3. Séparez l'année en cours et les deux dernières années, les deux années d'avant, puis le reste.
4. Quand le notaire paie la dette, saisissez la somme comme un **Règlement reçu** au nom du vendeur.

Ces règles figurent à l'article 20 de la loi du 10 juillet 1965 et à l'article 5-1 du décret du 17 mars 1967.

## 10.8 Après la vente

- Si vous utilisez l'extranet, la page **Extranet** signale les accès à retirer et à ajouter.
- Prévenez l'acheteur de la date et du montant du prochain appel.
