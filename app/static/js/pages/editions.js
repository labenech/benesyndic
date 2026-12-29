/* Page « Éditions ». */
import {html} from "../outils/texte.js";
import {C, doc} from "../outils/serveur.js";
import {S} from "../outils/etat.js";
import {champ, lien, titre} from "../outils/composants.js";
import {champs, page, sur} from "../outils/ecran.js";

export function pageEditions() {
  const e = S.exercice,
    d = (n, l, v) => champ(n, l, v, 'type="date" required', "court");
  page.innerHTML =
    titre(
      "Éditions",
      "La balance, le relevé des dépenses, le grand livre et les journaux sont dans la rubrique Comptabilité. Chaque document s'ouvre dans un nouvel onglet, prêt à imprimer ou à enregistrer en PDF.",
    ) +
    [["tantiemes", "Tantièmes par copropriétaire", ""]]
      .map(
        ([n, t, c]) =>
          html`<div class="bloc">
            <h2>${t}</h2>
            <form data-doc="${n}">${c}<button class="second">Ouvrir</button></form>
          </div>`,
      )
      .join("") +
    (S.gestion_eau !== "compteurs" && S.eau_annees.length
      ? html`<div class="bloc">
          <h2>Anciennes répartitions de l'eau</h2>
          <div class="ligne">${S.eau_annees.map(y => lien(`Imprimer ${y}`, "eau", {annee: y})).join("")}</div>
        </div>`
      : "") +
    html`<div class="bloc">
      <h2>Exporter les écritures (tableur)</h2>
      <form id="csv">
        ${d("debut", "Du", e.debut)}${d("fin", "Au", e.fin)}<button class="second">Télécharger</button>
      </form>
    </div>`;
  sur("[data-doc]", "submit", f => {
    window.open(doc(f.dataset.doc, champs(f)), "_blank");
  });
  sur("#csv", "submit", f => {
    location.href = `${C}/export.csv?${new URLSearchParams(champs(f))}`;
  });
}
