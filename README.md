# BénéSyndic

Application de gestion pour les syndics bénévoles de petites copropriétés. Elle fonctionne sur votre ordinateur,
dans votre navigateur, sans compte ni abonnement. Vos données ne quittent pas votre machine, sauf les mails que vous envoyez
et les documents que vous choisissez de mettre dans l'extranet.

![Tableau de bord](docs/apercu.png)

**[Essayer la démo en ligne](https://labenech.github.io/benesyndic/)** : une copropriété fictive, dans votre navigateur, sans rien installer.

**[Lire le mode d'emploi](mode-d-emploi/README.md)** : quatorze chapitres illustrés, de l'installation à l'assemblée générale.

## Ce qu'elle fait

- Listes triables par colonne, écritures modifiables tant que l'exercice est ouvert, avec un historique.
- Page « Utilitaires » pour voir toutes les données et corriger une ligne dans les cas rares : effets montrés avant d'enregistrer, contrepartie corrigée en même temps, copie faite à chaque fois, annulation possible.
- Dossier de passation pour un nouveau syndic : trésorerie, comptes, documents, bordereau et données réutilisables, en un seul fichier compressé.
- Dossier de secours facultatif dans l'extranet : de quoi continuer si le gestionnaire n'est plus là, pour une ou deux personnes de confiance.
- Une ou plusieurs copropriétés, chacune avec ses données, ses réglages et ses sauvegardes à part.
- Copropriétaires, lots, tantièmes, clés de répartition, ventes, historique des propriétaires.
- Budgets prévisionnels, fonds de travaux, appels de fonds par trimestre ou selon votre calendrier.
- Comptabilité en partie double d'après le plan comptable des copropriétés, contrôle des exercices qui s'arrête quand les comptes sont approuvés en assemblée générale. Si un lot a été vendu entre-temps, l'écriture qui passe la différence de charges à l'acquéreur est proposée.
- Lecture des factures PDF : fournisseur, date, numéro, montant et TVA préremplis, à valider. Le PDF est gardé avec l'écriture. Les factures scannées sont gardées, mais pas lues.
- Avertissement si une opération semblable est déjà saisie, et PDF à joindre après coup à une écriture existante.
- Rapprochement bancaire à partir des relevés PDF, CSV ou OFX : soldes contrôlés, rapprochements et règlements des copropriétaires proposés, intérêts d'un livret saisis d'un clic avec leur versement au fonds de travaux, virements entre comptes, opérations qui s'annulent, petits écarts acceptés avec leur raison, écarts listés, écritures en attente du prochain relevé. Les années clôturées sont masquées au départ. Tout est lu sur votre ordinateur. Le format PDF a été essayé avec LCL ; pour une autre banque, l'export OFX ou CSV est le plus sûr.
- Relevé des dépenses de chaque exercice, avec en option la TVA des factures et la part de TVA de chaque copropriétaire. Les comptes sans TVA, comme les assurances, se cochent dans le plan comptable.
- Eau au choix : compteurs relevés par le syndic, facture commune aux tantièmes ou abonnements individuels. Les écrans des compteurs n'apparaissent que dans le premier cas.
- Relevés d'eau : montant et m³ proposés d'après les factures, prix du m³, tout selon les compteurs ou une part sur la clé commune, abonnement à part si vous le souhaitez, écritures montrées avant d'être validées et annulables.
- Arrondis soldés en fin d'année : petits écarts proposés, écritures montrées avant d'être validées et annulables.
- Répartition des charges et clôture, annexes comptables 1 à 5 (la cinquième est à compléter à la main).
- Relances des impayés, avec un niveau proposé pour chaque copropriétaire et le suivi des relances en cours.
- Assemblée générale : ordre du jour avec modèles de résolutions, convocation, pouvoirs, vote par correspondance (modèle de l'arrêté du 2 juillet 2020), feuille de présence, calcul des majorités des articles 24, 25 et 26 avec second vote, procès-verbal et notification.
- Carnet d'entretien complet (décret du 30 mai 2001) : contrats, diagnostics, travaux, conseil syndical, annexe des tantièmes.
- Appels, répartitions et relances en trois étapes : prévisualiser, valider et créer les documents, envoyer par mail. Le document d'origine peut être renvoyé à un copropriétaire à tout moment.
- Courriers pliables pour enveloppe à fenêtre, un PDF par copropriétaire, un PDF avec tous les courriers et envoi par mail, avec Thunderbird ou directement. En envoi direct, une copie peut être rangée dans les messages envoyés (IMAP).
- Extranet : documents rangés dans un dossier commun et un dossier privé par copropriétaire, que Google Drive ou un service semblable met en ligne.

## Installer

1. Installez [Python](https://www.python.org/downloads/) 3.10 ou plus récent, et Microsoft Edge ou Google Chrome pour les PDF.
2. Téléchargez ce dépôt (bouton « Code », puis « Download ZIP ») et décompressez-le.
3. Sous Windows, double-cliquez sur `Lancer BeneSyndic.bat`. Sous macOS ou Linux, lancez `./lancer.sh`.

Le dossier décompressé porte le nom du dépôt. C'est celui que le mode d'emploi appelle « Syndic ».

Il n'y a aucune autre dépendance. Au premier lancement, vous pouvez créer votre copropriété, ouvrir un exemple fictif
ou recharger une sauvegarde.

## Adapter à votre copropriété

Tout se règle dans l'application, surtout dans la zone « Paramètres » du menu, sans toucher au code :

| Réglage | Où |
| --- | --- |
| Coordonnées, IBAN, textes des courriers et des mails | Coordonnées et courriers |
| Position de l'adresse et repères de pliage | Coordonnées et courriers, avec une page d'essai |
| Plan comptable | Plan comptable |
| Gestion de l'eau : compteurs, facture commune ou abonnements individuels | Clés de répartition |
| Comptes bancaires, comptes d'appel, de fonds de travaux et d'eau | Banques et comptes |
| Clés de répartition actives et leur ordre | Clés de répartition |
| Calendrier des appels de chaque année | Budgets |
| Signature, début de l'objet et nom d'expéditeur des mails | Coordonnées et courriers |
| Envoi des mails : Thunderbird ou serveur de votre fournisseur | Messagerie |
| Tantièmes | Lots et tantièmes |
| Autre copropriété | Mes copropriétés |
| Clé des votes, repères des questions, texte de la convocation | Assemblées générales |
| Soldes au démarrage | Soldes de départ |

L'exercice peut commencer un autre mois que janvier. Il dure douze mois.

## Courriers et enveloppes

L'adresse est placée pour une enveloppe DL (110 x 220 mm) avec une fenêtre de 35 x 100 mm à droite, à 20 mm des bords.
Elle reste visible quand la feuille glisse dans l'enveloppe, et aucun autre texte n'entre dans la fenêtre : l'immeuble et le numéro
sont à gauche de la fenêtre, à la hauteur de l'adresse, avec la ville, la date et le titre en dessous. Les tableaux commencent sous la fenêtre.
Le règlement et le coupon sont au bas de la dernière page. Un solde précédent encore dû est négatif, un trop perçu est positif.
Imprimez toujours à la taille réelle, sans ajustement à la page.

## États datés

Lors d'une vente, la page « États datés » donne l'avance de trésorerie de chaque lot et sa part du fonds de travaux.
L'avance est enregistrée lot par lot : un appel l'ajoute tout seul, et les montants repris d'une autre gestion se saisissent une fois. Leur total est comparé au solde du compte.
Le fonds de travaux se répartit sur une clé que vous choisissez.
La page prépare ensuite un pré-état daté ou un état daté : charges des deux derniers exercices, sommes dues, provisions à venir, impayés et dettes de la copropriété.
Ce que la comptabilité ne sait pas (travaux votés non appelés, procédures) est à compléter. Relisez ces documents avant de les remettre.

## Extranet

La page « Extranet » remplit un dossier de l'ordinateur, par exemple `G:\Mon Drive\Extranet`, synchronisé par Google Drive pour ordinateur.
BénéSyndic ne se connecte pas à Google : vous partagez vous-même chaque dossier, une fois, en lecture et avec des adresses précises.

- `1 Dossiers communs` : carnet d'entretien et, par année, factures, relevé général des dépenses et budget. Partagé avec tous.
- `2 Dossiers privés` : un sous-dossier par copropriétaire, avec ses appels, sa répartition des charges et ses relances par année. Ne le partagez pas en entier : partagez chaque sous-dossier avec lui seul.

Un document décoché est retiré à la mise à jour suivante. Les fichiers que vous déposez vous-même ne sont jamais modifiés, sauf si vous cliquez sur « Remplacer ».
Après une vente ou un changement d'adresse mail, la page indique les accès à ajouter et à retirer.
Avec un compte Google gratuit, chaque destinataire a besoin d'un compte Google, qui peut être créé avec son adresse habituelle.

### Dossier de secours

Désactivé au départ, il s'active en bas de la page « Extranet ». BénéSyndic crée alors `3 Dossier de secours (ne pas partager avec tous)`, à côté des deux autres :
un guide « À lire en premier », l'application avec ses données, prête à lancer après décompression, un dossier de passation et la base seule.
Il contient toutes les données de la copropriété : partagez-le seulement avec une ou deux personnes de confiance, et ne partagez jamais le dossier Extranet entier.

- La copie se fait à la demande, à chaque mise à jour de l'extranet et après une clôture, seulement si les données ont changé. Les trois dernières sont gardées, et chacune est relue.
- Les mots de passe et les réglages de messagerie en sont retirés. Indiquez dans la page où les trouver, sans les écrire. Un mot de passe noté dans le carnet, une fiche ou un libellé y serait copié : la page prévient si elle en reconnaît un.
- Ouvrez le compte Google avec le mail de la copropriété plutôt qu'avec un mail personnel, et prévoyez qui pourra recevoir le code de validation.

## Passation à un nouveau syndic

La page « Passation » prépare ce que l'ancien syndic remet au nouveau, d'après l'article 18-2 de la loi du 10 juillet 1965 et
l'[article 33-1 du décret du 17 mars 1967](https://www.legifrance.gouv.fr/loda/id/LEGITEXT000006061423/) (résumé sur [justice.fr](https://www.justice.fr/fiche/changement-syndic-deviennent-documents-copropriete)) :

| Étape | Délai | Contenu |
| --- | --- | --- |
| Trésorerie et banque | 15 jours après la fin du mandat | soldes, IBAN, sommes à recevoir et à payer |
| Documents et archives | 1 mois après la fin du mandat | comptes par exercice, budgets, appels, assemblées, carnet d'entretien, factures, bordereau |
| État des comptes | 2 mois après l'échéance précédente | solde et impayés de chacun, avance et fonds de travaux par lot |

Des contrôles montrent avant ce qui manque, sans rien bloquer. Le bordereau liste les pièces remises, avec des lignes à compléter pour ce que l'application n'a pas (règlement, contrats, diagnostics…).
Les fichiers que vous mettez dans `1 Dossiers communs/Documents généraux` de l'extranet sont listés sur cette page, cités dans le bordereau et joints au dossier. L'application ne les modifie pas.
Les données sont aussi fournies en tableurs CSV et dans les 18 colonnes du fichier des écritures comptables (FEC). C'est une facilité : rien ne dit qu'un logiciel donné les importe, ni que ce format soit exigé d'une copropriété.
Ce dossier contient des données personnelles, mais aucun mot de passe. Rien n'est modifié dans la base.

## Vos données

Elles sont dans le dossier `donnees`, que Git ignore. **Ne le publiez jamais** : il contient des noms, des adresses et des comptes.
Chaque copropriété a son propre dossier, `donnees/coproprietes/1`, `2`, etc., avec sa base, ses factures, ses documents et ses sauvegardes.
Une copie est faite à chaque démarrage et avant chaque clôture dans son dossier `sauvegardes`. La page « Sauvegardes » permet de recharger une de ces copies, après en avoir montré le contenu.
Elle ne contient pas les factures PDF, rangées dans le dossier `factures` : pour une sauvegarde complète, copiez tout le dossier `donnees` sur un autre support.

## Limites

- Un seul utilisateur à la fois.
- Assemblée générale : les envois recommandés et la lettre recommandée électronique ne sont pas gérés. L'indivision, l'usufruit et le mandataire commun sont à traiter à la main : chaque fiche compte pour un copropriétaire.
- Les textes et règles d'assemblée ont été vérifiés en 2026. Contrôlez la clé des votes dans votre règlement de copropriété et faites relire les décisions importantes.
- L'application n'est ni un conseil juridique ni un conseil comptable. Vérifiez vos comptes avant l'assemblée générale.

## Développer

Python et JavaScript sans bibliothèque externe, base SQLite. Le [guide du développeur](docs/guide-developpeur.md) explique
où se trouve chaque chose et comment ajouter une page ou un document. La base est décrite dans [docs/base-de-donnees.md](docs/base-de-donnees.md).

```
python -m unittest discover tests
```

Dans un ticket ou une proposition de code, n'utilisez que des données inventées, par exemple celles de l'exemple fictif.

## Licence

BénéSyndic est un logiciel libre sous licence [GNU GPL version 3](LICENSE). Vous pouvez l'utiliser, le modifier et le partager.
Une version modifiée que vous distribuez doit rester sous la même licence. Le logiciel est fourni sans aucune garantie.

La lecture des PDF utilise [pdf.js](https://github.com/mozilla/pdf.js) de Mozilla, fourni dans `app/static/pdfjs` sous licence Apache 2.0.
