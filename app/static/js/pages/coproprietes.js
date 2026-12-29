/* Choix de la copropriété, et page « Mes copropriétés ». */
import {S} from "../outils/etat.js";
import {h, html} from "../outils/texte.js";
import {menu, page} from "../outils/ecran.js";
import {tableau, titre} from "../outils/composants.js";

// Une page par copropriété ouverte dans le navigateur : on en change en suivant un lien.
const listeCoproprietes = (L, ici) =>
  tableau(
    ["Copropriété", "Adresse", ""],
    L.map(
      c =>
        html`<tr>
          <td><b>${h(c.nom)}</b></td>
          <td>${h(c.adresse)}</td>
          <td class="n">
            ${c.id === ici ? "ouverte" : html`<a class="bouton second petit" href="/c/${c.id}/">Ouvrir</a>`}
          </td>
        </tr>`,
    ),
  );

export function pageCoproprietes() {
  page.innerHTML =
    titre(
      "Mes copropriétés",
      "Chaque copropriété a sa propre base de données, avec ses sauvegardes, ses factures et ses réglages.",
    ) +
    html`<div class="bloc">
        ${listeCoproprietes(S.coproprietes, S.copropriete)}
        <div class="actions"><a class="bouton" href="/c/nouvelle/">Ajouter une copropriété</a></div>
      </div>
      <div class="bloc">
        <h2>Où sont les données</h2>
        ${tableau(
          ["Contenu", "Fichier"],
          [
            ...S.coproprietes.map(
              c =>
                html`<tr>
                  <td>${h(c.nom)}</td>
                  <td>${h(c.fichier)}</td>
                </tr>`,
            ),
            html`<tr>
              <td>Réglages du logiciel : messagerie et enveloppes</td>
              <td>${h(S.configuration)}</td>
            </tr>`,
          ],
        )}
      </div>`;
}

export function pageChoix(p) {
  menu.innerHTML = html`<b>BénéSyndic</b><small>Version ${h(p.version)}</small>`;
  page.innerHTML =
    titre("Quelle copropriété ouvrir ?") +
    html`<div class="bloc">
      ${listeCoproprietes(p.coproprietes)}
      <div class="actions"><a class="bouton second" href="/c/nouvelle/">Ajouter une copropriété</a></div>
    </div>`;
}
