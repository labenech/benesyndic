/* Page « Balance générale ». */
import {CLASSES, suivrePeriode} from "../communs/periode.js";
import {afficher, enQuittant} from "../outils/navigation.js";
import {champ, cotes, lien, lienCompte, tableau, titre} from "../outils/composants.js";
import {champs, page, sur} from "../outils/ecran.js";
import {eur, h, html, vide} from "../outils/texte.js";
import {lire} from "../outils/serveur.js";
import {nomCompte, S} from "../outils/etat.js";

let auBalance = null;

enQuittant(() => {
  auBalance = null;
});

suivrePeriode("balance", () => S.exercices.find(x => x.debut <= auBalance && auBalance <= x.fin));

export async function pageBalance() {
  const d = (auBalance ??= S.situation),
    R = (await lire("balance", {date: d})).comptes,
    L = [];
  // Sur le total d'une classe, le solde net est en débit ou en crédit ; le total général additionne les soldes des comptes.
  const ligne = (t, r, c = "total", net = false) => {
    const D = r.reduce((s, x) => s + x.debit, 0),
      C = r.reduce((s, x) => s + x.credit, 0),
      sd = r.reduce((s, x) => s + Math.max(x.debit - x.credit, 0), 0),
      sc = r.reduce((s, x) => s + Math.max(x.credit - x.debit, 0), 0);
    return html`<tr class="${c}">
      ${t}${[D, C].map(v => html`<td class="n">${c ? eur(v) : vide(v)}</td>`).join("")}${net ? cotes(D - C) : [sd, sc].map(v => html`<td class="n">${c ? eur(v) : vide(v)}</td>`).join("")}
    </tr>`;
  };
  for (const k of [...new Set(R.map(r => r.compte[0]))]) {
    const G = R.filter(r => r.compte[0] === k);
    L.push(
      html`<tr class="titre">
        <td colspan="6">Classe ${k} : ${h(CLASSES[k] ?? "")}</td>
      </tr>`,
      ...G.map(r =>
        ligne(
          html`<td>${lienCompte(r.compte)}</td>
            <td>${h(nomCompte(r.compte))}</td>`,
          [r],
          "",
        ),
      ),
      ligne(
        html`<td></td>
          <td>Total de la classe ${k}</td>`,
        G,
        "total",
        true,
      ),
    );
  }
  if (R.length) L.push(ligne(html`<td colspan="2">Total général</td>`, R, "general"));
  page.innerHTML =
    titre("Balance générale", "Cliquez sur un numéro de compte pour voir ses écritures.") +
    html`<div class="bloc">
        <form id="f">
          ${champ("date", "Situation au", d, 'type="date" required', "court")}<button class="second">Afficher</button
          >${lien("Imprimer", "balance", {date: d})}
        </form>
      </div>
      <div class="bloc">
        ${tableau(["Compte", "Intitulé", ">Débit", ">Crédit", ">Solde débiteur", ">Solde créditeur"], L)}
      </div>`;
  sur("#f", "submit", f => {
    auBalance = champs(f).date;
    return afficher();
  });
}
