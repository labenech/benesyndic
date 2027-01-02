# BénéSyndic

Application de gestion pour les syndics bénévoles de petites copropriétés. Elle fonctionne sur votre ordinateur,
dans votre navigateur, sans compte ni abonnement. Vos données ne quittent pas votre machine, sauf les mails que vous envoyez
et les documents que vous choisissez de mettre dans l'extranet.

![Tableau de bord](docs/apercu.png)

**[Essayer la démo en ligne](https://labenech.github.io/benesyndic/)** : une copropriété fictive, dans votre navigateur, sans rien installer.

**[Lire le mode d'emploi](mode-d-emploi/README.md)** : quatorze chapitres illustrés, de l'installation à l'assemblée générale.

## Ce qu'elle fait

### Au quotidien

- **Vous déposez vos factures PDF, elle les lit.** Fournisseur, date, numéro, montant et TVA sont préremplis, vous vérifiez et validez. L'application n'a pas d'OCR (reconnaissance de texte) : pour être lus, les PDF scannés doivent contenir du texte, pas seulement une image. Sinon, vous remplissez la saisie vous-même. Dans les deux cas, le PDF est conservé avec l'écriture.
- **Vous déposez le relevé de banque, elle fait le rapprochement.** Elle reconnaît les virements des copropriétaires, propose de les enregistrer, contrôle le solde et montre ce qui manque.
- **Les appels de fonds se calculent tout seuls** d'après le budget voté et les tantièmes. Vous prévisualisez, vous validez, les documents sont créés. Un appel oublié est signalé.
- **Tout part par mail, chacun avec son document** : appels, relances et comptes de fin d'année, avec Thunderbird ou en envoi direct. L'historique des envois est gardé et un document perdu se renvoie à tout moment.
- **Vous voyez qui doit combien, et depuis quand.** Un niveau de relance est proposé pour chaque copropriétaire, le courrier est prêt et les relances en cours sont suivies.
- **Une erreur se corrige.** Les écritures restent modifiables tant que l'exercice est ouvert, avec un historique, et une opération déjà saisie est signalée.

### Chaque année

- **Clôture et répartition des charges** : décompte de chaque copropriétaire, relevé des dépenses, annexes comptables 1 à 5 (la cinquième se complète à la main s'il y a des travaux en cours). Les petits arrondis sont soldés pour vous, après validation.
- **Assemblée générale** : ordre du jour à partir de points classiques à cocher, clé de vote au choix pour chaque question, convocation, pouvoirs, vote par correspondance, feuille de présence, calcul des majorités, procès-verbal et notification.
- **Budget et fonds de travaux** : budget prévisionnel et calendrier des appels, par trimestre ou selon vos dates.
- **Eau** : compteurs relevés par le syndic, facture commune aux tantièmes ou abonnements individuels. Avec des compteurs, le prix du m³ et la part de chacun sont calculés. Les index se saisissent au fur et à mesure et le résultat est gardé en PDF.

### Quand le besoin se présente

- Extranet : les documents communs, et un dossier privé par copropriétaire avec ses appels, ses relances et ses répartitions de charges, mis en ligne par Google Drive ou un service semblable.
- Carnet d'entretien : contrats, diagnostics, travaux, conseil syndical.
- Vente d'un lot : changement de propriétaire, pré-état daté, état daté et certificat de l'article 20, préremplis par la comptabilité et le carnet d'entretien.
- Changement de syndic : dossier de passation complet, en un seul fichier compressé.
- Dossier de secours facultatif : de quoi continuer si le syndic n'est plus là.
- Plusieurs copropriétés, chacune avec ses données, ses réglages et ses sauvegardes.

<details>
<summary><b>Le détail, pour les curieux</b></summary>

- **Comptabilité** : en partie double, d'après le plan comptable des copropriétés. Le contrôle d'un exercice s'arrête quand les comptes sont approuvés en assemblée générale. Si un lot a été vendu entre-temps, l'écriture qui passe la différence de charges à l'acquéreur est proposée.
- **Banque** : relevés PDF, CSV ou OFX, lus sur votre ordinateur. Intérêts d'un livret saisis d'un clic avec leur versement au fonds de travaux, virements entre comptes, opérations qui s'annulent, petits écarts acceptés avec leur raison, écritures en attente du prochain relevé. Les années clôturées sont masquées au départ. Le format PDF a été essayé avec LCL ; pour une autre banque, l'export OFX ou CSV est le plus sûr.
- **Factures** : un PDF peut être joint après coup à une écriture existante.
- **TVA** : en option, la TVA des factures et la part de chaque copropriétaire dans le relevé des dépenses. Les comptes sans TVA, comme les assurances, se cochent dans le plan comptable.
- **Eau** : montant et m³ proposés d'après les factures, tout selon les compteurs ou une part sur la clé commune, abonnement à part si vous le souhaitez. Les écritures sont montrées avant d'être validées et annulables.
- **Assemblée générale** : majorités des articles 24, 25 et 26 avec second vote, formulaire de vote par correspondance d'après l'arrêté du 2 juillet 2020.
- **Carnet d'entretien** : d'après le décret du 30 mai 2001, avec les tantièmes en annexe.
- **Page « Utilitaires »** : voir toutes les données et corriger une ligne dans les cas rares. Les effets sont montrés avant d'enregistrer, la contrepartie est corrigée en même temps, une copie est faite à chaque fois et l'annulation est possible.

</details>

## Installer

1. Installez [Python](https://www.python.org/downloads/) 3.10 ou plus récent, et Microsoft Edge ou Google Chrome pour les PDF.
2. Téléchargez ce dépôt (bouton « Code », puis « Download ZIP ») et décompressez-le.
3. Sous Windows, double-cliquez sur `Lancer BeneSyndic.bat`. Sous macOS ou Linux, lancez `./lancer.sh`.

Le dossier décompressé porte le nom du dépôt. C'est celui que le mode d'emploi appelle « Syndic ».

Il n'y a aucune autre dépendance. Au premier lancement, vous pouvez créer votre copropriété, ouvrir un exemple fictif
ou recharger une sauvegarde.

## Envoyer les documents par mail

Appels de fonds, relances et comptes de fin d'année partent depuis la même fenêtre : vous relisez le message et la liste, puis vous envoyez.
Chaque copropriétaire reçoit son propre PDF. Deux façons de faire, à choisir dans la page « Messagerie » :

- **Avec Thunderbird** : rien à régler. Les messages s'ouvrent avec leur pièce jointe et vous cliquez sur Envoyer.
- **En envoi direct** : l'application envoie elle-même par le serveur de votre fournisseur. Vous pouvez d'abord vous envoyer un essai, et garder une copie dans vos messages envoyés (IMAP).

Une indivision, un couple ou une SCI tient dans une seule fiche : ajoutez-y toutes les adresses mail (« Mails de publipostage », une par ligne), chacun recevra les courriers.

Pour un copropriétaire sans adresse mail, chaque document s'imprime aussi en [courrier papier](#courrier-papier).

## Vos données

- **Elles sont enregistrées sur votre ordinateur**, dans le dossier `donnees`.
- **Une copie de la base est faite automatiquement** à chaque démarrage et avant chaque clôture. La page « Sauvegardes » permet d'y revenir.
- **Pour tout sauvegarder, factures comprises**, copiez de temps en temps le dossier `donnees` sur une clé USB ou un disque externe.
- **Ne publiez jamais ce dossier** : il contient des noms, des adresses et des comptes.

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

## Vente d'un lot

La page « États datés » prépare le pré-état daté ou l'état daté à partir de la comptabilité : charges des deux derniers exercices, sommes dues,
provisions à venir, avance et part du fonds de travaux de chaque lot.
Les travaux votés non appelés et les procédures sont à compléter. Relisez ces documents avant de les remettre.
La marche à suivre est dans le [chapitre 10 du mode d'emploi](mode-d-emploi/10-vente-et-etat-date.md).

## Courrier papier

Pour un copropriétaire sans adresse mail, ouvrez son courrier et imprimez-le. Un PDF réunit aussi tous les courriers. L'adresse est placée pour une enveloppe DL (110 x 220 mm)
avec une fenêtre de 35 x 100 mm à droite, à 20 mm des bords, et des repères indiquent où plier.
Imprimez à la taille réelle, sans ajustement à la page. Une page d'essai et les réglages sont dans « Coordonnées et courriers ».

## Limites

- Un seul utilisateur à la fois.
- Assemblée générale : les envois recommandés et la lettre recommandée électronique ne sont pas gérés.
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
