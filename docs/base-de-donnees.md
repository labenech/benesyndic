# Organisation de la base de données

Toutes les données d'une copropriété sont dans un seul fichier SQLite, `donnees/coproprietes/1/syndic.sqlite`. Il s'ouvre avec n'importe quel lecteur SQLite,
par exemple [DB Browser for SQLite](https://sqlitebrowser.org/). Ouvrez de préférence une copie : l'application contrôle ce qu'elle
enregistre, un autre outil ne le fait pas. La page « Utilitaires » montre toutes ces tables et permet de corriger une ligne, avec une copie avant chaque changement.

## Plusieurs copropriétés

Chaque copropriété a son propre dossier, avec la même organisation. Rien n'est partagé entre elles.

| Dossier | Contenu |
| --- | --- |
| `donnees/coproprietes/1/` | première copropriété |
| `donnees/coproprietes/2/`, `3/`… | copropriétés suivantes. Un numéro déjà utilisé ne resert pas |

Dans chacun de ces dossiers :

| Nom | Contenu |
| --- | --- |
| `syndic.sqlite` | la base décrite dans cette page |
| `sauvegardes/` | copies de la base : `syndic-AAAAMMJJ-HHMMSS-motif.sqlite` |
| `factures/`, `documents/` | factures PDF par année, et courriers créés en PDF |

L'adresse de chaque page et de chaque enregistrement désigne sa copropriété, par exemple `/c/2/api/etat`. Deux onglets ouverts sur deux
copropriétés ne peuvent donc pas se mélanger.

## Règles communes

- **Montants** : en centimes, dans des nombres entiers. `12345` signifie 123,45 €. Il n'y a donc jamais d'erreur d'arrondi.
- **Dates** : texte `AAAA-MM-JJ`, qui se trie dans l'ordre chronologique.
- **Oui ou non** : `1` ou `0`.
- **Sens d'un solde** : débit moins crédit. Pour un copropriétaire, un solde positif est une somme due, un solde négatif une avance.
- **TTC** : la comptabilité est toujours toutes taxes comprises. La TVA est une information en plus.
- Dans les tableaux ci-dessous, **clé** désigne ce qui identifie une ligne, et → la table désignée par la colonne.

## Vue d'ensemble

```mermaid
erDiagram
    compte ||--o| coproprietaire : "un compte 45"
    compte ||--o| fournisseur : "un compte 40"
    compte ||--o{ ecriture : ""
    journal ||--o{ ecriture : ""
    coproprietaire ||--o{ lot : possède
    lot ||--o{ tantieme : ""
    cle ||--o{ tantieme : ""
    cle ||--o{ budget : ""
    compte ||--o{ budget : ""
    lot ||--o{ mutation : "ventes"
    lot ||--o{ releve_eau : ""
    ecriture ||--o| facture_eau : ""
    appel ||--o{ appel_ligne : ""
    appel ||--o| courriers : "PDF"
    ecriture ||--o| arrondi : ""
    compte ||--o{ releve : "banque"
    releve ||--o{ releve_ligne : ""
    releve_ligne ||--o{ releve_lien : ""
    ecriture ||--o{ releve_lien : ""
    compte ||--o{ facture_siren : ""
    assemblee ||--o{ resolution : ""
    assemblee ||--o{ assemblee_presence : ""
    assemblee ||--o{ assemblee_voix : ""
    resolution ||--o{ vote : ""
```

Le cœur de la base est la table `ecriture`. Les autres tables décrivent l'immeuble, préparent les écritures (budget, appels, relevés
d'eau) ou gardent la trace de ce qui a été fait (envois, relances, clôtures, assemblées).

Une **pièce** est un groupe d'écritures équilibré : le total des débits est égal au total des crédits. Les tables `appel` et `facture`
désignent leur pièce par son numéro, sans contrainte dans la base, car une pièce n'a pas de table à elle.

## L'immeuble et les personnes

### `coproprietaire`

Copropriétaires actuels et anciens.

| Colonne | Contenu |
| --- | --- |
| `numero` | clé, par exemple `20001` |
| `civilite`, `nom` | première personne ou société |
| `civilite2`, `nom2` | seconde personne d'un couple ou d'une indivision, sinon vide |
| `nom_complet`, `intitule` | calculés à partir des quatre précédentes, sans et avec les civilités |
| `adresse1`, `adresse2`, `cp`, `ville` | adresse d'envoi |
| `email` | adresse principale |
| `emails` | adresses pour l'envoi des courriers, une par ligne |
| `email2` | ancienne seconde adresse, remplacée par `emails` |
| `telephone`, `notes` | texte libre |
| `compte` | → `compte`, un compte propre à chacun |
| `entree`, `sortie` | dates d'entrée et de sortie, vides si elles sont inconnues |
| `syndicat` | `1` pour le syndicat lui-même, quand il possède des lots : ils ne sont ni appelés ni comptés dans les votes |
| `occupation` | pour information : vide (non renseigné), `habite`, `loue` ou `mixte` |

### `lot`

Lots de l'immeuble, avec leur propriétaire actuel.

| Colonne | Contenu |
| --- | --- |
| `numero` | clé |
| `coproprietaire` | → `coproprietaire`, propriétaire actuel |
| `type`, `batiment`, `etage`, `surface` | description |
| `coef_nature`, `coef_niveau` | coefficients de l'annexe du carnet d'entretien |

### `cle`

Clés de répartition des charges : générales, bâtiment, ascenseur…

| Colonne | Contenu |
| --- | --- |
| `id` | clé. `199` est réservée à l'eau répartie selon les compteurs |
| `libelle` | nom affiché |
| `active` | `1` si la clé est affichée dans « Lots et tantièmes » et proposée dans les saisies |

### `tantieme`

Tantièmes de chaque lot pour chaque clé de répartition.

| Colonne | Contenu |
| --- | --- |
| `lot`, `cle` | clé, → `lot` et `cle` |
| `valeur` | tantièmes du lot pour cette clé. Un lot absent ne participe pas |

### `avance_lot`

Avance de trésorerie de chaque lot. L'avance d'un lot à une date est la somme de ses lignes jusqu'à cette date. Elle suit le lot à la vente.
Le total des lots doit être égal au solde du compte d'avances ; un écart est affiché dans « États datés ».

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `lot` | → `lot` |
| `date` | date d'effet |
| `montant` | en centimes, ajouté à l'avance du lot (négatif : retiré) |
| `origine` | `appel`, `reprise` (montant saisi ou repris) ou `ecart` (écart réparti sur une clé) |
| `piece` | pièce comptable de l'appel, sinon vide |

### `mutation`

Ventes de lots. Elles permettent de retrouver le propriétaire à une date passée.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `date` | date de la vente |
| `lot` | → `lot` |
| `vendeur`, `acquereur` | numéros de copropriétaires |

### `avance_vente`

Écritures d'une vente quand le syndicat rembourse l'avance de trésorerie au vendeur et la réclame à l'acquéreur. Sans
ligne ici, elle se règle entre eux.

| Colonne | Contenu |
| --- | --- |
| `ecriture` | clé, → `ecriture` |
| `mutation` | → `mutation`, la vente |

### `fournisseur`

Fiches des fournisseurs.

| Colonne | Contenu |
| --- | --- |
| `numero` | clé |
| `nom`, `adresse`, `cp`, `ville`, `telephone`, `email` | coordonnées |
| `compte` | → `compte`, un compte propre à chacun |

### `carnet`

Carnet d'entretien.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `rubrique` | `Contrat`, `Équipement`, `Diagnostic`, `Travaux`, `Travaux prévus`, `Conseil syndical` ou `Information` |
| `objet`, `prestataire`, `notes` | texte |
| `debut`, `fin` | date, ou année seule pour des travaux |
| `decision` | date de l'assemblée qui a décidé |
| `montant` | coût, en centimes |

## La comptabilité

### `exercice`

Exercices comptables, ouverts et clôturés.

| Colonne | Contenu |
| --- | --- |
| `annee` | clé |
| `debut`, `fin` | premier et dernier jour |
| `cloture_le` | date de clôture, vide si l'exercice est ouvert. Un exercice clôturé n'est plus modifiable |

### `compte`

Plan comptable, d'après le décret du 14 mars 2005 : `10` avances, provisions et fonds de travaux, `40` fournisseurs, `45` copropriétaires,
`47` attente, `51` banques, `6` charges, `7` produits.

| Colonne | Contenu |
| --- | --- |
| `numero` | clé |
| `libelle` | intitulé |
| `recuperable` | part récupérable sur le locataire, en % |
| `deductible` | part déductible des revenus fonciers, en % |
| `sans_tva` | `1` si une nouvelle dépense sur ce compte reçoit 0 de TVA, modifiable à la saisie. C'est le cas des assurances (`616`) au départ |

### `journal`

Journaux comptables.

| Colonne | Contenu |
| --- | --- |
| `code` | clé. `AC` achats, `AP` appels de fonds, `AN` à nouveau, `OD` opérations diverses, `RP` répartition des charges, et un journal par banque |
| `libelle` | intitulé |
| `compte_banque` | compte `51` du journal, s'il s'agit d'une banque |

### `ecriture`

Une ligne par compte touché. Une facture d'eau donne par exemple deux lignes : charge au débit, fournisseur au crédit.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `piece` | numéro de la pièce. Vide pour certaines écritures antérieures à BénéSyndic |
| `date`, `libelle` | date et intitulé de l'opération |
| `journal` | → `journal` |
| `compte` | → `compte` |
| `contrepartie` | autre compte principal de la pièce, pour l'affichage |
| `cle` | clé de répartition de la dépense, `0` sinon |
| `debit`, `credit` | montants |
| `reference` | numéro de facture ou de chèque |
| `releve` | date du relevé bancaire où l'opération est pointée, vide sinon |
| `tva` | TVA comprise dans la dépense. Vide : non renseignée. `0` : sans TVA |

### `budget`

Budgets votés, par poste et par clé.

| Colonne | Contenu |
| --- | --- |
| `annee`, `compte`, `cle` | clé, → `compte` et `cle` |
| `montant` | montant voté pour l'année. Les comptes `105` sont le fonds de travaux |

### `budget_doute`

Budgets antérieurs à BénéSyndic qui restent à vérifier.

| Colonne | Contenu |
| --- | --- |
| `annee`, `cle` | clé |

### `budget_verifie`

Budgets antérieurs que vous avez contrôlés, ou budgets modifiés en cours d'année. Les montants restent dans `budget`.

| Colonne | Contenu |
| --- | --- |
| `annee` | clé |
| `le` | date de la vérification |
| `commentaire` | commentaire facultatif |

### `echeance`

Calendrier des appels de fonds de chaque exercice. Sans calendrier, aucun appel sur budget n'est possible pour l'année.

| Colonne | Contenu |
| --- | --- |
| `annee` | exercice, clé avec `mois` |
| `mois` | de 1 à 12 |
| `pourcent` | part du budget annuel appelée ce mois-là |

### `controle`

Soldes de référence saisis pour contrôler un exercice, par exemple d'après des comptes approuvés.

| Colonne | Contenu |
| --- | --- |
| `annee`, `compte` | clé |
| `solde` | solde attendu |
| `le` | date de la saisie |

### `approbation`

Exercices dont les comptes ont été approuvés en assemblée générale. Leur contrôle n'est plus recalculé : le résultat gardé ici est affiché.
Une modification faite dans « Utilitaires » sur une écriture d'un de ces exercices retire son approbation.

| Colonne | Contenu |
| --- | --- |
| `annee` | clé : exercice |
| `assemblee` | date de l'assemblée, vide si elle n'est pas connue |
| `le` | date de l'enregistrement |
| `resultat` | soldes et totaux du contrôle à cette date, en JSON |
| `sans_transfert` | 1 si vous ne voulez pas que l'écriture du vendeur à l'acquéreur soit proposée |

### `transfert`

Écritures qui passent la différence entre charges et provisions du vendeur à l'acquéreur, quand un lot est vendu entre la fin de l'exercice et l'assemblée qui approuve les comptes.
Elles sont datées de l'assemblée et retirées si l'approbation est annulée.

| Colonne | Contenu |
| --- | --- |
| `ecriture` | clé : écriture |
| `annee` | exercice approuvé |

### `arrondi`

Écritures passées pour solder les arrondis d'un exercice, avant sa répartition. Elles s'annulent ensemble tant que l'exercice est ouvert.
La ligne qui compense un écart entre débits et crédits n'a ni pièce ni contrepartie : c'est elle qui rétablit l'équilibre.

| Colonne | Contenu |
| --- | --- |
| `ecriture` | clé : écriture d'arrondi |
| `annee` | exercice |

## Appels, eau et clôture

### `appel`

Appels de fonds validés.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `piece` | pièce comptable de l'appel |
| `date`, `fin` | période appelée |
| `nature` | `budget` ou `autre` |
| `libelle` | titre du courrier |
| `compte_credit` | compte crédité |
| `edite_le` | date de validation |

### `appel_ligne`

Détail d'un appel, gardé tel quel pour rééditer le même courrier plus tard.

| Colonne | Contenu |
| --- | --- |
| `appel` | → `appel` |
| `lot`, `coproprietaire`, `cle` | lot, propriétaire à la date de l'appel, clé |
| `a_repartir` | montant à répartir entre tous |
| `total`, `base` | tantièmes de la clé, tantièmes du lot |
| `montant` | part du lot |
| `compte` | compte crédité : budget ou fonds de travaux |

### `releve_eau`

Index des compteurs d'eau de chaque lot.

| Colonne | Contenu |
| --- | --- |
| `annee`, `lot` | clé, → `lot` |
| `ancien`, `nouveau` | index du compteur, en m³ |

### `index_eau`

Index tapés au fur et à mesure, tant que les consommations de l'année ne sont pas validées. Ils passent alors dans `releve_eau`.

| Colonne | Contenu |
| --- | --- |
| `annee`, `lot` | clé, → `lot` |
| `ancien`, `nouveau` | index du compteur, en m³. `nouveau` est vide s'il manque encore |

### `facture_eau`

Précisions facultatives sur les factures d'eau.

| Colonne | Contenu |
| --- | --- |
| `ecriture` | clé, → `ecriture` : la ligne de charge de la facture |
| `m3` | consommation facturée. Vide : elle est lue dans le libellé, par exemple « Eau 72 m3 » |
| `abonnement` | part de l'abonnement, TTC |

### `eau`

Mode de calcul de l'eau, une fois les consommations de l'année validées.

| Colonne | Contenu |
| --- | --- |
| `annee` | clé |
| `mode` | `tout` (tout selon les compteurs) ou `commun` (une part reste sur la clé commune) |
| `montant` | montant de l'année saisi. Vide : le total des factures |
| `m3` | consommation facturée saisie. Vide : celle des factures |
| `commun` | part commune saisie. Vide : celle que l'application calcule |
| `abonnement` | abonnement réparti aux tantièmes, en JSON : `{clé: centimes}` |
| `communs` | part commune des écritures validées, en JSON : `{clé: centimes}`. Vide tant qu'elles ne le sont pas |

### `cloture_ligne`

Répartition des charges d'un exercice clôturé, par copropriétaire et par clé.

| Colonne | Contenu |
| --- | --- |
| `annee`, `coproprietaire`, `cle` | exercice, copropriétaire, clé |
| `a_repartir` | dépenses de la clé |
| `total`, `base` | tantièmes ou m³, au total et pour ce copropriétaire |
| `montant` | sa part |
| `recuperable` | dont récupérable sur le locataire |

### `cloture_solde`

Provisions et solde de chaque copropriétaire au moment de la clôture.

| Colonne | Contenu |
| --- | --- |
| `annee`, `coproprietaire` | clé |
| `appele` | provisions appelées dans l'exercice |
| `solde_avant` | solde du compte avant la répartition |

## Banque et factures

### `releve`

Relevés bancaires lus.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `compte` | → `compte`, la banque |
| `fichier` | nom du fichier lu. Le fichier lui-même n'est pas gardé |
| `debut`, `fin` | période |
| `solde_avant`, `solde_apres` | soldes du relevé, vides si le fichier ne les donne pas |
| `iban` | IBAN lu, pour refuser le relevé d'un autre compte |
| `lu_le` | date de lecture |

### `releve_ligne`

Opérations lues sur les relevés bancaires.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `releve` | → `releve` |
| `date`, `libelle`, `detail` | opération de la banque |
| `montant` | positif pour une entrée d'argent, négatif pour une sortie |

### `regularisation`

Écritures de banque qui n'auront jamais d'opération en face, par exemple une correction décidée en assemblée. La marque ne change aucun montant.

| Colonne | Contenu |
| --- | --- |
| `ecriture` | clé, → `ecriture` |
| `motif` | raison |

### `releve_annulation`

Deux opérations du même compte qui s'annulent, par exemple un virement parti puis revenu. Elles sont rapprochées entre elles, sans écriture.

| Colonne | Contenu |
| --- | --- |
| `ligne`, `retour` | clé, → `releve_ligne` : la première opération et celle qui l'annule |

### `releve_lien`

Rapprochements validés : une opération et une ou plusieurs écritures, ou l'inverse.

| Colonne | Contenu |
| --- | --- |
| `ligne`, `ecriture` | clé, → `releve_ligne` et `ecriture` |

### `releve_ecart`

Petits écarts acceptés entre la banque et la comptabilité, avec leur raison. Aucune écriture n'est modifiée.

| Colonne | Contenu |
| --- | --- |
| `ligne` | clé, → `releve_ligne` : l'opération rapprochée malgré l'écart, la première s'il y en a plusieurs |
| `montant` | montant de la banque moins celui des écritures |
| `motif` | raison donnée |

### `facture`

Factures PDF gardées avec leur écriture.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `piece` | pièce comptable de la facture |
| `nom` | nom d'origine du fichier |
| `fichier` | emplacement dans `donnees/factures` |
| `empreinte` | SHA-256 du fichier, pour refuser un doublon |

### `facture_siren`

Fournisseurs reconnus sur les factures.

| Colonne | Contenu |
| --- | --- |
| `siren` | clé |
| `compte` | → `compte` du fournisseur |

## Assemblées générales

Les numéros de copropriétaires et de clés sont notés sans contrainte dans la base : une assemblée passée reste lisible quand les fiches changent.

### `assemblee`

Assemblées générales, préparées ou passées.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `date`, `heure`, `lieu` | rendez-vous ; l'heure s'écrit `19:00` |
| `precisions` | texte ajouté à la convocation, par exemple les accès |
| `nature` | `annuelle`, `ordinaire` ou `extraordinaire` |
| `cle` | → `cle`, tantièmes de vote |
| `annee` | exercice dont les comptes sont à approuver ; le budget à voter est celui de l'année `annee` + 2 |
| `convoquee_le` | date de la convocation |
| `consultation` | quand et comment consulter les pièces justificatives |
| `pieces` | pièces jointes éditées par l'application, séparées par des virgules : `annexe1` à `annexe5`, `depenses`, `budget`, `repartition` |
| `autres_pieces` | pièces à joindre soi-même, une par ligne |
| `president`, `scrutateurs`, `secretaire` | bureau de séance, texte libre |
| `ouverture`, `cloture` | heures réelles de la séance |
| `terminee_le` | date où l'assemblée a été figée, vide tant qu'elle est modifiable |

### `resolution`

Questions de l'ordre du jour.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `assemblee`, `rang` | → `assemblee`, ordre des questions |
| `titre`, `texte` | intitulé et projet de résolution envoyés avec la convocation |
| `majorite` | `24`, `25` ou `26` (articles de la loi du 10 juillet 1965), `unanimite` ou `sans` pour une question sans vote |
| `cle` | → `cle`, si seuls certains copropriétaires votent ; vide sinon |
| `sous` | `1` pour un vote séparé rattaché à la question précédente, par exemple un candidat |
| `retiree` | `1` si la question n'a pas été traitée en séance |
| `second` | `1` si un second vote a eu lieu (articles 25-1 et 26-1) |
| `texte_adopte` | texte amendé en séance, vide s'il n'a pas changé |
| `commentaire` | commentaires et réserves repris au procès-verbal |

### `assemblee_presence`

Une ligne absente signifie un copropriétaire absent.

| Colonne | Contenu |
| --- | --- |
| `assemblee`, `coproprietaire` | clé, → `assemblee` et `coproprietaire` |
| `mode` | `present`, `visio`, `represente`, `correspondance` ou `absent` |
| `mandataire` | → `coproprietaire` qui a reçu le pouvoir, vide si c'est une autre personne |
| `mandataire_nom` | nom du mandataire s'il n'est pas copropriétaire |
| `en_blanc` | `1` si le pouvoir ne nommait personne |
| `recu_le` | date de réception du vote par correspondance |
| `second_vote` | `1` si le formulaire maintient le vote en cas de second vote |
| `arrivee`, `depart` | heures, si elles diffèrent de celles de la séance |

### `assemblee_voix`

Voix, noms et adresses figés à la fin de l'assemblée. Avant, ils sont calculés d'après les lots possédés à sa date.

| Colonne | Contenu |
| --- | --- |
| `assemblee`, `cle`, `coproprietaire` | clé |
| `nom`, `adresse` | tels qu'ils étaient ce jour-là |
| `lots` | numéros des lots, par exemple `[4, 6]` |
| `voix` | nombre de voix |
| `reduit` | `1` si les voix ont été ramenées à la somme de celles des autres (article 22) |

### `vote`

Vote de chaque copropriétaire sur chaque question.

| Colonne | Contenu |
| --- | --- |
| `resolution`, `coproprietaire`, `tour` | clé, → `resolution` ; `tour` vaut `1`, ou `2` pour le second vote |
| `choix` | `pour`, `contre`, `abstention`, ou `absent` s'il n'a pas pris part au vote |

## Courriers et extranet

### `envoi`

Mails envoyés aux copropriétaires.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `date`, `document`, `coproprietaire`, `destinataires`, `objet` | mail envoyé |
| `erreur` | message d'erreur, vide si l'envoi a réussi |

### `courriers`

Dossier des PDF de chaque opération. Une ligne désigne un appel, une répartition ou les relances d'un jour : une seule des trois colonnes est remplie.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `appel` | appel de fonds |
| `annee` | exercice, pour une répartition |
| `relance` | date des relances |
| `dossier` | emplacement dans le dossier `documents`, par exemple `2030/Appel du 1er trimestre` |
| `le` | date où tous les PDF ont été créés, vide avant |

### `relance`

Relances d'impayés. Une relance est « en cours » tant qu'une somme due à sa date n'est pas réglée. L'application le calcule à chaque affichage et ne supprime rien.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `date`, `coproprietaire` | relance faite |
| `niveau` | `1` rappel, `2` deuxième relance, `3` mise en demeure |
| `montant` | somme due à cette date |

### `extranet`

Fichiers que l'application a rangés dans le dossier partagé. Elle ne modifie et ne supprime que ceux-là.

| Colonne | Contenu |
| --- | --- |
| `cle` | clé, identifie le document |
| `chemin` | emplacement dans le dossier de l'extranet |
| `empreinte` | état du contenu, pour ne refaire que ce qui a changé |
| `le` | date et heure du rangement |

## Réglages et historique

### `parametre`

Réglages de cette copropriété.

| Colonne | Contenu |
| --- | --- |
| `nom` | clé |
| `valeur` | texte |

| Nom | Contenu |
| --- | --- |
| `immeuble`, `immeuble_adresse`, `syndicat`, `adresse`, `cp`, `ville`, `email` | coordonnées |
| `iban`, `bic`, `ordre` | règlements des copropriétaires |
| `texte_…` | textes des courriers et des mails |
| `signature_mail`, `objet_mail`, `nom_expediteur` | mails : signature, début de l'objet, nom affiché de l'expéditeur |
| `ordre_cles` | ordre des clés de répartition dans les listes |
| `compte_…` | comptes utilisés pour les appels, le fonds de travaux, les avances, l'attente et l'eau |
| `index_eau_…` | dernier index connu du compteur de chaque lot |
| `eau_abonnement`, `abonnement_eau_…` | méthode et montants de l'abonnement d'eau |
| `tva_depuis` | premier exercice où la TVA est suivie |
| `avance_cle` | états datés : clé proposée pour répartir un écart de l'avance de trésorerie |
| `interets_fonds_…`, `interets_cle_…` | intérêts d'un compte bancaire : fonds de travaux à créditer (vide : aucun) et clé, par exemple `interets_cle_512200` |
| `avances_reprises` | 1 quand la règle de la version 1.26 (`avance_fixe`, `avance_fixe_cle`) a été convertie en montants dans `avance_lot` |
| `fonds_cle_…` | états datés : clé de chaque compte de fonds de travaux, par exemple `fonds_cle_105000` |
| `carnet_…`, `extranet_…` | réglages de ces deux pages. `extranet_secours` décrit le dossier de secours : activé ou non, personnes de confiance, copies faites |
| `ag_syndic`, `ag_numerotation`, `ag_texte_convocation` | réglages des assemblées : numéro du syndic s'il est copropriétaire, repères des questions (`lettres` ou `chiffres`), début de la convocation |
| `messagerie_propre`, `enveloppe_propre` | `oui` si cette copropriété n'emploie pas les réglages communs de `configuration.json`. Ses valeurs sont alors ici, sous les mêmes noms |
| `repris_le`, `dossier_reprise`, `reprise_derniere_ecriture`, `ag_reprises`, `budgets_modifies`, `carnet_repris` | trace d'une reprise faite avant la version 1.32. L'application ne s'en sert plus |
| `gestion_eau` | `compteurs`, `commune` ou `individuel`. S'il est absent : `compteurs` si des compteurs sont déclarés, sinon `commune` |
| `seuil_arrondis` | plus gros écart soldé comme un arrondi, par compte, en centimes (100 au départ) |
| `courriers_depuis` | date du passage à la version 1.33 : les PDF créés avant sont repris comme originaux |
| `essai` | présent si les données sont l'exemple fictif |

### `origine`

Valeurs lues lors d'une reprise faite avant la version 1.32. L'application ne s'en sert plus.

| Colonne | Contenu |
| --- | --- |
| `tbl`, `cle`, `col` | clé : table, ligne et colonne d'où vient la valeur |
| `valeur` | valeur reprise |

### `modification`

Historique des écritures modifiées et des changements faits dans « Utilitaires ». Il permet de les annuler. Cette table ne se modifie pas.

| Colonne | Contenu |
| --- | --- |
| `id` | clé |
| `groupe` | numéro commun aux lignes changées en même temps |
| `le` | date et heure |
| `tbl`, `ligne` | table, et numéro interne de la ligne (`rowid`) |
| `avant`, `apres` | la ligne entière, en JSON. `avant` est vide pour un ajout, `apres` pour une suppression |
| `origine` | `ecriture` ou `utilitaires` |
| `annulee_le` | date de l'annulation, vide sinon |

## À côté de la base

| Emplacement | Contenu |
| --- | --- |
| `donnees/coproprietes/1/factures/<année>` | factures PDF |
| `donnees/coproprietes/1/documents` | PDF des courriers, par année puis par opération : un par copropriétaire et un complet, nommés d'après l'opération (`appeldefonds_2026-2_20001.pdf` et `appeldefonds_2026-2.pdf`). Avant la version 2.2.10, le fichier complet s'appelait `Tous les courriers.pdf`. La répartition de l'eau est dans le dossier de l'année (`repartitiondeleau_2026.pdf`). Ils sont renvoyés tels quels. Le dossier d'une opération annulée est gardé, avec `_annulé_` et la date dans son nom. Les dossiers de passation sont dans `Passation` |
| `donnees/coproprietes/1/sauvegardes` | copies de la base, faites au démarrage, avant les opérations importantes et avant chaque changement dans « Utilitaires ». Les 60 dernières de chaque sorte sont gardées pour le démarrage et les utilitaires, toutes pour les autres. Elles ne contiennent pas les PDF |
| `donnees/configuration.json` | réglages du logiciel, communs à toutes les copropriétés |

Les copropriétés suivantes sont dans `donnees/coproprietes/2`, `3`, etc. Chacune a son fichier `syndic.sqlite`.

Avant la version 1.26, la première copropriété était directement dans `donnees`. Au premier démarrage, l'application copie la base dans `sauvegardes`,
puis déplace le tout dans `donnees/coproprietes/1`. Un déplacement interrompu reprend au démarrage suivant. Si un fichier est bloqué par un autre programme, tout revient à sa place.

`configuration.json` contient deux groupes :

| Groupe | Contenu |
| --- | --- |
| `messagerie` | `smtp_…` : adresse d'envoi, serveur et mot de passe. `imap_…` : copie dans les messages envoyés, serveur de réception et dossier. Sous Windows, le mot de passe `smtp_secret` est chiffré et n'est lisible que par votre compte Windows |
| `enveloppe` | `adresse_gauche`, `adresse_haut`, `plis` : position de l'adresse et repères de pliage |

## Exemples de requêtes

Solde de chaque copropriétaire, en euros :

```sql
SELECT c.numero, c.nom_complet, sum(e.debit - e.credit) / 100.0 AS solde
FROM coproprietaire c JOIN ecriture e ON e.compte = c.compte
GROUP BY c.numero ORDER BY solde DESC;
```

Dépenses d'un exercice par compte, hors écritures de clôture :

```sql
SELECT e.compte, c.libelle, sum(e.debit - e.credit) / 100.0 AS depenses
FROM ecriture e JOIN compte c ON c.numero = e.compte JOIN exercice x ON e.date BETWEEN x.debut AND x.fin
WHERE x.annee = 2025 AND e.compte LIKE '6%' AND e.journal <> 'RP'
GROUP BY e.compte;
```

Pièces déséquilibrées. Le résultat doit être vide :

```sql
SELECT piece, sum(debit) - sum(credit) AS ecart FROM ecriture
WHERE piece IS NOT NULL GROUP BY piece HAVING ecart <> 0;
```

## Faire évoluer la base

`PRAGMA user_version` contient la version de la base. Le schéma de départ est `SCHEMA`, dans `app/base.py`, et chaque élément de
`MISES_A_JOUR` la fait passer à la version suivante. Au démarrage, l'application fait une copie, puis applique les étapes manquantes.

Pour ajouter une table ou une colonne : ajoutez une étape à la fin de `MISES_A_JOUR`, sans jamais modifier les précédentes, puis décrivez-la ici.
Un test vérifie que tout est décrit dans cette page.
