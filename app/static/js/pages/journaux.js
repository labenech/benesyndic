/* Page « Journaux ». */
import {brancherPeriode, formPeriode, per, periode, suivrePeriode} from "../communs/periode.js";
import {btnEcriture} from "../communs/ecriture.js";
import {choix, lienCompte, options, tableau, tdMontantOuVide, titre} from "../outils/composants.js";
import {enQuittant} from "../outils/navigation.js";
import {eur, fr, h, html} from "../outils/texte.js";
import {lire} from "../outils/serveur.js";
import {nomCle, nomCompte, S} from "../outils/etat.js";
import {page} from "../outils/ecran.js";
import {ranger} from "../outils/tri.js";

let jalChoisi = "";

enQuittant(() => {
  jalChoisi = "";
});

suivrePeriode("journaux", () => per);

export async function pageJournaux() {
  periode();
  const E = (await lire("ecritures", per)).ecritures.filter(e => !jalChoisi || e.journal === jalChoisi),
    T = k => eur(E.reduce((s, e) => s + e[k], 0));
  page.innerHTML =
    titre("Journaux", "Les écritures rangées par date.") +
    formPeriode(
      "journal",
      choix(
        "journal",
        "Journal",
        options(
          S.journaux.map(j => [j.code, j.libelle]),
          jalChoisi,
          "Tous",
        ),
      ),
      jalChoisi ? {journal: jalChoisi} : {},
    ) +
    html`<div class="bloc">
      ${tableau(
        ["Date", "Journal", "Compte", "Intitulé", "Libellé", "Clé", ">Débit", ">Crédit", ""],
        E.length
          ? [
              ...ranger(E).map(
                e =>
                  html`<tr>
                    <td>${fr(e.date)}</td>
                    <td>${h(e.journal)}</td>
                    <td>${lienCompte(e.compte)}</td>
                    <td>${h(nomCompte(e.compte))}</td>
                    <td>${h(e.libelle)}</td>
                    <td>${h(nomCle(e.cle))}</td>
                    ${tdMontantOuVide(e.debit)}${tdMontantOuVide(e.credit)}
                    <td class="n">${btnEcriture(e)}</td>
                  </tr>`,
              ),
              html`<tr class="total">
                <td colspan="6">Total</td>
                <td class="n">${T("debit")}</td>
                <td class="n">${T("credit")}</td>
                <td></td>
              </tr>`,
            ]
          : [],
        "Rien à afficher.",
        "tri dates",
      )}
    </div>`;
  brancherPeriode(v => {
    jalChoisi = v.journal;
  });
}
