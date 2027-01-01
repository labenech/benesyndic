# 3. Appeler les fonds

Un appel de fonds demande à chaque copropriétaire sa part du budget voté et du fonds de travaux. Page **Appels de fonds**.

## 3.1 Voir où l'on en est

Le tableau du haut montre les appels prévus dans l'année et ceux déjà faits.

![Le plan des appels de l'année](images/plan-appels.png)

> **Conseil.** Passez les appels dans l'ordre, sans en sauter. Si vous en oubliez un, l'application vous le signalera au suivant (chapitre 3.6).

Chaque part est arrondie au centime. D'un trimestre à l'autre, un appel peut donc varier d'un centime, mais le total de l'année est exactement le budget voté.

## 3.2 Préparer l'appel

1. L'application propose le prochain appel, par exemple **Appel sur budget 2026, n° 2 sur 4**. Vérifiez la date et le libellé.
2. Regardez le tableau du fonds de travaux appelé en même temps. Si le fonds ne doit pas être appelé cette fois, choisissez **Ne pas appeler**.
3. Cliquez sur **1. Prévisualiser**. Rien n'est encore enregistré.

![L'aperçu d'un appel, copropriétaire par copropriétaire](images/appel-apercu.png)

> **Exemple.** Dans la copropriété fictive, l'appel du trimestre fait 2 025 € : 1 775 € de budget et 250 € de fonds de travaux. Martin doit 463,38 €, Durand 580,75 €, la SCI 483,96 € et Bernard 496,91 €.

## 3.3 Valider et envoyer

1. Cliquez sur **1. Voir les courriers** pour les relire.
2. Cliquez sur **2. Valider et créer les documents**. L'appel entre dans la comptabilité, chaque copropriétaire doit maintenant sa part, et les PDF sont rangés dans vos dossiers.
3. Cliquez sur **3. Envoyer par mail**, ou sur **Imprimer tous les courriers** pour un envoi postal.

![L'appel est validé](images/appel-fait.png)

![Le courrier reçu par un copropriétaire](images/courrier-appel-1.png)

Les PDF portent le nom de l'opération. Pour le deuxième appel sur budget de 2026 :

| Fichier | Contenu |
|---|---|
| `appeldefondssurbudget_2026-2.pdf` | Les courriers de tous les copropriétaires |
| `appeldefondssurbudget_2026-2_20001.pdf` | Le courrier du copropriétaire n° 20001, celui qui part par mail et va dans son dossier privé |

Les relances et les répartitions de charges suivent la même règle. Les PDF créés avant la version 2.2.10 gardent leur ancien nom.

## 3.4 La fenêtre d'envoi par mail

La même fenêtre sert pour les appels, les relances et les comptes de fin d'année.

![La fenêtre d'envoi](images/envoi-mail.png)

1. Relisez l'objet et le message.
2. Vérifiez la liste. Un copropriétaire sans adresse mail doit recevoir un courrier papier.
3. En envoi direct, faites d'abord un essai vers votre propre adresse, puis cliquez sur **Envoyer**.
4. Avec Thunderbird, cliquez sur **Ouvrir dans Thunderbird**. Les messages s'ouvrent par dix. Envoyez-les, puis revenez dans BénéSyndic et cliquez sur le bouton qui note ces messages comme envoyés. Sans ce clic, l'application ne sait pas qu'ils sont partis.

En envoi direct, deux cases permettent de demander un **accusé de lecture** et un **accusé de distribution**. Les réponses arrivent dans votre boîte mail. L'absence de réponse ne prouve rien : le destinataire peut refuser l'accusé de lecture, et certains serveurs n'envoient pas l'accusé de distribution. Avec Thunderbird, demandez-les dans le menu **Options** de chaque message ouvert.

La page **Mails envoyés**, dans le groupe **Copropriété**, garde la trace des envois.

## 3.5 Retrouver, renvoyer ou annuler un appel

La liste **Appels validés** donne accès aux **Documents** de chaque appel. Le bouton **Renvoyer un document** sert quand un copropriétaire a perdu le sien.

**Annuler** retire l'appel de la comptabilité. Faites-le seulement en cas d'erreur, et si possible avant l'envoi. Si l'appel est déjà parti, prévenez les copropriétaires.

L'appel exceptionnel pour des travaux est expliqué au chapitre 11.1.

## 3.6 Rattraper un appel oublié

Si vous préparez l'appel de juillet alors que celui d'avril n'a pas été fait, un encadré **Appel sauté** indique la part du budget qui manque. La case **Ajouter cette part à cet appel** est déjà cochée.

![Un appel sauté, signalé au suivant](images/appel-saute.png)

- **Laissez la case cochée** pour tout demander en une fois. L'appel d'avril est alors considéré comme fait et ne sera plus proposé.
- **Décochez-la** pour ne demander que la part de juillet.

Dans les deux cas, la part du fonds de travaux qui n'a pas été appelée est rattrapée d'office. Contrôlez le total avec **1. Prévisualiser** avant de valider, et prévenez les copropriétaires si le montant est inhabituel.

> **Exemple.** L'appel d'avril a été oublié. En juillet, l'application propose 4 050 € : 3 550 € de budget pour les deux trimestres et 500 € de fonds de travaux. Sans rattrapage du budget, l'appel serait de 2 275 €.
