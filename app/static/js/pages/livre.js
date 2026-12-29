/* Page « Grand livre ». */
import {brancherPeriode, formPeriode, per, periode, suivrePeriode} from "../communs/periode.js";
import {cotes, lienCompte, soldes, tableau, tdMontant, tdMontantOuVide, titre} from "../outils/composants.js";
import {fr, h, html} from "../outils/texte.js";
import {lire} from "../outils/serveur.js";
import {nomCle, nomCompte} from "../outils/etat.js";
import {page} from "../outils/ecran.js";
import {ranger} from "../outils/tri.js";

suivrePeriode("livre", () => per);

export async function pageLivre() {
  periode();
  const R = await lire("grand-livre", per),
    P = {},
    L = [];
  R.ecritures.forEach(e => (P[e.compte] ??= []).push(e));
  for (const c of [...new Set([...Object.keys(P), ...Object.keys(R.avant).filter(k => R.avant[k])])].sort()) {
    const avant = R.avant[c] || 0,
      es = P[c] || [];
    let s = avant;
    L.push(
      html`<tr class="titre">
        <td>${lienCompte(c)}</td>
        <td colspan="7">${h(nomCompte(c))}</td>
      </tr>`,
      ...ranger([
        ...(avant
          ? [
              html`<tr class="anterieur">
                <td>${fr(per.debut)}</td>
                <td></td>
                <td>Solde antérieur</td>
                <td></td>
                ${cotes(avant)}
                <td></td>
                <td></td>
              </tr>`,
            ]
          : []),
        ...es.map(e => {
          s += e.debit - e.credit;
          return html`<tr>
            <td>${fr(e.date)}</td>
            <td>${h(e.journal)}</td>
            <td>${h(e.libelle)}</td>
            <td>${h(nomCle(e.cle))}</td>
            ${tdMontantOuVide(e.debit)}${tdMontantOuVide(e.credit)}
            <td></td>
            <td></td>
          </tr>`;
        }),
      ]),
      html`<tr class="total">
        <td></td>
        <td></td>
        <td>Total</td>
        <td></td>
        ${tdMontant(es.reduce((t, e) => t + e.debit, Math.max(avant, 0)))}${tdMontant(es.reduce((t, e) => t + e.credit, Math.max(-avant, 0)))}${soldes(s)}
      </tr>`,
    );
  }
  page.innerHTML =
    titre(
      "Grand livre",
      "Toutes les écritures de la période, compte par compte. Le solde de chaque compte est sur sa ligne de total, au débit ou au crédit.",
    ) +
    formPeriode("grand-livre") +
    html`<div class="bloc">
      ${tableau(["Date", "Journal", "Libellé", "Clé", ">Débit", ">Crédit", ">Solde débiteur", ">Solde créditeur"], L, "Rien à afficher.", "tri dates")}
    </div>`;
  brancherPeriode();
}
