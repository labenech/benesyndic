/* Période des états comptables, choix de l'exercice et des dates. */
import {html} from "../outils/texte.js";
import {$, champs, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant} from "../outils/navigation.js";
import {brancherTri, choixTri, tri} from "../outils/tri.js";
import {champ, choix, lien} from "../outils/composants.js";
import {oAnnees, S} from "../outils/etat.js";

/** Période des états comptables : l'exercice en cours tant qu'on n'a rien choisi. */
export let per = null;

export const changerPeriode = p => {
  per = {debut: p.debut, fin: p.fin};
};

// Le détail d'un compte ouvert depuis un état comptable garde la période de cet état. Chaque état dit laquelle.
let periodeSuivie = null;

const periodesDesPages = {};

export const suivrePeriode = (nom, f) => {
  periodesDesPages[nom] = f;
};

enQuittant(() => {
  per = periodeSuivie;
  periodeSuivie = null;
});

page.addEventListener("click", e => {
  if (!e.target.closest('a[href^="#comptes/"]')) return;
  const [nom, arg] = location.hash.slice(1).split("/"),
    p = periodesDesPages[nom]?.(arg);
  periodeSuivie = p ? {debut: p.debut, fin: p.fin} : null;
});

export const periode = () => (per ??= {debut: S.exercice.debut, fin: S.exercice.fin});

export const CLASSES = {
  1: "Provisions et avances",
  4: "Copropriétaires, fournisseurs et attente",
  5: "Banque",
  6: "Charges",
  7: "Produits",
};

export const formPeriode = (nom, plus = "", q = {}) =>
  html`<div class="bloc">
    <form id="f">
      ${choix("ex", "Exercice", oAnnees(S.exercices.find(e => e.debut === per.debut && e.fin === per.fin)?.annee, 0).replace(/^/, html`<option value="">Dates libres</option>`), "", "court")}
      ${champ("debut", "Du", per.debut, 'type="date" required', "court")}
      ${champ("fin", "Au", per.fin, 'type="date" required', "court")} ${choixTri()}${plus}<button class="second">
        Afficher</button
      >${lien("Imprimer", nom, {...per, ...q, tri})}
    </form>
  </div>`;

export function brancherPeriode(suite = () => {}) {
  brancherTri();
  $('[name="ex"]').addEventListener("change", e => {
    const x = S.exercices.find(y => y.annee === Number(e.target.value));
    if (x) {
      changerPeriode(x);
      afficher();
    }
  });
  sur("#f", "submit", f => {
    const v = champs(f);
    changerPeriode(v);
    suite(v);
    return afficher();
  });
}
