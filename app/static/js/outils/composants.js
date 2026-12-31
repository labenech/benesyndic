/* Éléments répétés dans les pages : titre, champs, listes, tableaux, cases de montant, messages. */
import {doc} from "./serveur.js";
import {eur, h, html, vide} from "./texte.js";

export const lien = (texte, n, q, c = "second") =>
  html`<a class="bouton ${c}" target="_blank" rel="noopener" href="${h(doc(n, q))}">${h(texte)}</a>`;

export const options = (liste, choisi, premier) =>
  (premier === undefined ? "" : html`<option value="">${h(premier)}</option>`) +
  liste
    .map(
      ([v, t]) =>
        html`<option value="${h(v)}" ${String(v) === String(choisi ?? "") ? " selected" : ""}>${h(t)}</option>`,
    )
    .join("");

export const champ = (nom, lib, v = "", x = "", c = "") =>
  html`<label class="${c}">${h(lib)}<input name="${nom}" value="${h(v)}" ${x} /></label>`;

export const zone = (nom, lib, v = "", lignes = 3, x = "") =>
  html`<label class="plein">${h(lib)}<textarea name="${nom}" rows="${lignes}" ${x}>${h(v)}</textarea></label>`;

export const choix = (nom, lib, opts, x = "", c = "") =>
  html`<label class="${c}"
    >${h(lib)}<select name="${nom}" ${x}>
      ${opts}
    </select></label
  >`;

export const tableau = (tetes, lignes, siVide = "Rien à afficher.", genre = "") =>
  lignes.length
    ? html`<table class="${genre || "tri"}">
        <thead>
          <tr>
            ${tetes.map(t => (t[0] === ">" ? html`<th class="n">${h(t.slice(1))}</th>` : html`<th>${h(t)}</th>`)).join("")}
          </tr>
        </thead>
        <tbody>
          ${lignes.join("")}
        </tbody>
      </table>`
    : html`<p class="vide">${h(siVide)}</p>`;

export const titre = (t, s = "") =>
  html`<h1>${h(t)}</h1>
    <p class="sous">${h(s)}</p>`;

export const lienCompte = c => html`<a href="#comptes/${h(c)}">${h(c)}</a>`;

export const soldes = v =>
  v
    ? cotes(v)
    : html`${tdMontant(0)}
        <td></td>`; // sur un total, un compte soldé affiche 0,00

export const cotes = v => `${tdMontantOuVide(Math.max(v, 0))}${tdMontantOuVide(Math.max(-v, 0))}`; // un solde, en débit ou en crédit

// Rubriques du carnet : titre, puis champs [colonne, libellé, attributs ou "zone", classe]
export const DATE = 'type="date"';

/** Case de tableau avec un montant ; la seconde reste vide pour zéro. */
export const tdMontant = c => html`<td class="n">${eur(c)}</td>`;
export const tdMontantOuVide = c => html`<td class="n">${vide(c)}</td>`;

/** Encadré d'une phrase. genre : "" (à noter), "ok" ou "err". Le texte est du HTML. */
export const message = (texte, genre = "") => html`<div class="info ${genre}"><p>${texte}</p></div>`;
