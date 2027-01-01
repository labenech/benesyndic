/* État général de la copropriété, et listes de choix qui en découlent. */
import {lire} from "./serveur.js";
import {options} from "./composants.js";

/** État général de la copropriété, renvoyé par le serveur : exercices, comptes, clés, copropriétaires, réglages… */
export let S = null;

const changerEtat = v => {
  S = v;
};

// Un copropriétaire actuel possède un lot, ou vient d'être créé et n'est pas encore sorti.
export const estActuel = c => Boolean(c.lots || (c.entree && !c.sortie));

export const premierExercice = () => Math.min(...S.exercices.map(e => e.annee));

export const nomCopro = n => S.coproprietaires.find(c => c.numero === n)?.nom_complet ?? n;

export const nomCle = n => S.cles.find(c => c.id === n)?.libelle ?? (n ? `Clé ${n}` : "");

export const nomCompte = n => S.comptes.find(c => c.numero === n)?.libelle ?? "";

export const CLE_COMPTEURS = 199; // ses lots sont ceux qui ont un compteur d'eau individuel
const CLES_EAU = [198, CLE_COMPTEURS]; // index et consommations d'eau en m³, voir la page Relevés d'eau : ce ne sont pas des tantièmes

export const vraiesCles = () => S.cles.filter(c => !CLES_EAU.includes(c.id));

export const clesActives = () => vraiesCles().filter(c => c.active);

export const oCles = (v, p) =>
  options(
    S.cles
      .filter(c => (c.active && !CLES_EAU.includes(c.id)) || String(c.id) === String(v ?? ""))
      .map(c => [c.id, c.libelle]),
    v,
    p,
  );

export const oComptes = (f, v, p) =>
  options(
    S.comptes.filter(c => f(c.numero)).map(c => [c.numero, `${c.numero} ${c.libelle}`]),
    v,
    p,
  );

// La clé générale en usage est celle qui répartit l'assurance au budget ; à défaut, la première clé.
export const cleCourante = () => S.cle_generale ?? clesActives()[0]?.id;

export const oBanques = v =>
  options(
    S.banques.map(b => [b.numero, b.libelle]),
    v ?? S.banques[0]?.numero,
  );

export const oTiers = (v, p) =>
  options(
    S.fournisseurs.map(f => [f.compte, f.nom]),
    v,
    p,
  );

export const oCopros = (cle, v, p) =>
  options(
    S.coproprietaires.map(c => [c[cle], c.nom_complet + (estActuel(c) ? "" : " (ancien)")]),
    v,
    p,
  );

// Années à venir pour les budgets et les calendriers : jusqu'à l'année qui suit le dernier budget saisi.
export const futures = () => Array.from({length: S.annee_max - S.exercice.annee + 1}, (_, i) => S.exercice.annee + i);

export const oAnnees = (v, plus = 0) => {
  const a = S.exercices.map(e => e.annee);
  for (let i = 1; i <= plus; i++) a.unshift(a[0] + 1);
  return options(
    a.map(x => [x, x]),
    v,
  );
};

// Après une clôture anticipée, une nouvelle opération va dans l'exercice suivant.
export const dateSaisie = () => (S.situation > S.aujourdhui ? S.exercice.debut : S.aujourdhui);

// Après un enregistrement, l'état est relu et la page redessinée.
export const relireEtat = async () => changerEtat(await lire("etat"));
