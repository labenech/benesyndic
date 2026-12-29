/* Choix de la gestion de l'eau, à la création et dans « Clés de répartition ». */
import {html} from "../outils/texte.js";

// Choix demandé à la création, puis dans « Clés de répartition ». Seul le premier affiche ce qui concerne les compteurs.
const GESTIONS_EAU = {
  compteurs: ["Compteurs individuels", "Vous relevez les compteurs et répartissez la facture selon les consommations."],
  commune: ["Facture commune, sans compteur", "La facture est une charge ordinaire, répartie aux tantièmes."],
  individuel: [
    "Abonnements individuels",
    "Chacun paie son fournisseur d'eau. Une facture pour les parties communes se saisit comme une charge ordinaire.",
  ],
};

export const choixEau = v =>
  html`<fieldset class="plein choix-gestion">
    <legend>Gestion de l'eau</legend>
    ${Object.entries(GESTIONS_EAU)
      .map(
        ([k, [t, x]]) =>
          html`<label class="case"
            ><input type="radio" name="gestion_eau" value="${k}" ${k === v ? "checked" : ""} /><span
              >${t}<br /><small>${x}</small></span
            ></label
          >`,
      )
      .join("")}
  </fieldset>`;
