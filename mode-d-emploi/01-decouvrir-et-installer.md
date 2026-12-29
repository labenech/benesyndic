# 1. Découvrir et installer

## 1.1 Ce qu'il vous faut

- Un ordinateur sous Windows, macOS ou Linux.
- Python 3.10 ou plus récent, gratuit, sur [python.org](https://www.python.org/downloads/).
- Edge ou Chrome, dont l'application se sert pour fabriquer les PDF. Edge est déjà présent sous Windows.

L'application et vos données restent sur votre ordinateur.

## 1.2 Installer sous Windows

1. Installez Python. Si l'installateur propose la case **Add python.exe to PATH**, cochez-la.
2. Décompressez le fichier zip de BénéSyndic dans un dossier à vous, par exemple dans Documents. Ne lancez pas l'application depuis l'intérieur du zip.
3. Ouvrez le dossier « Syndic » et double-cliquez sur « Lancer BeneSyndic.bat ».
4. Une fenêtre noire s'ouvre, puis votre navigateur affiche l'application.

Sous macOS ou Linux, lancez `./lancer.sh` depuis un terminal ouvert dans le dossier.

> **Attention.** La fenêtre noire est l'application elle-même. Laissez-la ouverte pendant que vous travaillez. Fermez-la quand vous avez fini.

Si vous fermez le navigateur par erreur, rouvrez-le à l'adresse `http://127.0.0.1:8765/`. Cette adresse ne fonctionne que sur votre ordinateur.

## 1.3 Essayer avec l'exemple

Au premier lancement, la page **Bienvenue** propose trois choix. Pour vous entraîner, cliquez sur **Ouvrir l'exemple**, dans le bloc **Essayer d'abord**. Vous obtenez une petite copropriété fictive, avec ses copropriétaires, ses lots, ses factures et une année en cours.

Vous pouvez tout y essayer, même la clôture. Quand vous avez fini, cliquez sur **Quitter l'essai**, en haut du menu, puis créez votre copropriété.

> **Attention.** Dans l'exemple, ne lancez aucun envoi par mail et n'y saisissez pas vos vraies données.

## 1.4 Se repérer dans l'application

![Le tableau de bord de l'exemple, avec le menu à gauche](images/tableau-de-bord.png)

Le **Tableau de bord** résume la situation : argent en banque, sommes dues par les copropriétaires, dépenses de l'année face au budget, avances et fonds de travaux. Cliquez sur **Voir le compte** pour le détail d'une personne. Le menu de gauche regroupe les pages par usage.

| Groupe | On y va pour |
|---|---|
| **Au quotidien** | Saisir les factures et règlements, appeler les fonds, relancer, lire les relevés de banque |
| **Comptabilité** | Consulter et imprimer les comptes |
| **Exercice** | Saisir le budget, répartir l'eau, clôturer l'année |
| **Copropriété** | Tenir les listes (copropriétaires, lots, fournisseurs), l'assemblée générale, les ventes, l'extranet |
| **Paramètres** | Régler les coordonnées, les comptes, la messagerie, les sauvegardes |

Le groupe **Paramètres** est replié en bas du menu : cliquez dessus pour l'ouvrir.

## 1.5 Trois principes à connaître

**Prévisualiser avant de valider.** Pour les appels, les relances et la clôture, l'application montre d'abord ce qu'elle va faire. Rien n'est enregistré tant que vous n'avez pas cliqué sur le bouton numéroté 2.

**Une écriture a toujours deux côtés.** Quand vous saisissez une facture, une charge augmente et une dette envers le fournisseur apparaît. L'application remplit les deux côtés elle-même. Vous ne choisissez des comptes que dans l'onglet **Autre écriture**, qui sert rarement.

**Une clé dit qui paie quoi.** Chaque dépense est rattachée à une clé de répartition, par exemple les charges générales ou l'escalier. Les tantièmes de chaque lot dans cette clé fixent la part de chacun.
