/* Page « Relevé d'un compte ». */
import {afficher} from "../outils/navigation.js";
import {brancherTri, choixTri, ranger, tri} from "../outils/tri.js";
import {btnEcriture} from "../communs/ecriture.js";
import {champ, choix, cotes, lien, soldes, tableau, tdMontant, tdMontantOuVide, titre} from "../outils/composants.js";
import {champs, page, sur} from "../outils/ecran.js";
import {changerPeriode, per, periode} from "../communs/periode.js";
import {fr, h, html} from "../outils/texte.js";
import {lire} from "../outils/serveur.js";
import {nomCle, nomCompte, oComptes, S} from "../outils/etat.js";
import {ouvrirEnvoi} from "../communs/envoi.js";

export async function pageComptes(arg) {
  periode();
  const c = arg || S.banques[0].numero,
    R = await lire("ecritures", {...per, compte: c});
  let s = R.avant;
  page.innerHTML =
    titre(
      "Relevé d'un compte",
      "Choisissez un compte de banque, un copropriétaire, un fournisseur ou une charge. Le solde est donné après chaque ligne, au débit ou au crédit.",
    ) +
    html`<div class="bloc">
        <form id="f">
          ${choix(
            "compte",
            "Compte",
            oComptes(() => true, c),
            "",
            "large",
          )}
          ${champ("debut", "Du", per.debut, 'type="date" required', "court")}
          ${champ("fin", "Au", per.fin, 'type="date" required', "court")} ${choixTri()}<button class="second">
            Afficher</button
          >${lien("Imprimer", "grand-livre", {...per, compte: c, tri})}${S.coproprietaires.some(x => x.compte === c) ? html`<button type="button" id="mail">Envoyer par mail</button>` : ""}
        </form>
      </div>
      <div class="bloc">
        <h2>${h(c)} ${h(nomCompte(c))}</h2>
        ${tableau(
          [
            "Date",
            "Journal",
            "Libellé",
            "Contrepartie",
            "Clé",
            ">Débit",
            ">Crédit",
            ">Solde débiteur",
            ">Solde créditeur",
            "",
          ],
          ranger([
            html`<tr class="anterieur">
              <td>${fr(per.debut)}</td>
              <td></td>
              <td>Solde antérieur</td>
              <td></td>
              <td></td>
              ${cotes(R.avant)}${cotes(R.avant)}
              <td></td>
            </tr>`,
            ...R.ecritures.map(e => {
              s += e.debit - e.credit;
              return html`<tr>
                <td>${fr(e.date)}</td>
                <td>${h(e.journal)}</td>
                <td>${h(e.libelle)}</td>
                <td>${h(nomCompte(e.contrepartie))}</td>
                <td>${h(nomCle(e.cle))}</td>
                ${tdMontantOuVide(e.debit)}${tdMontantOuVide(e.credit)}${cotes(s).replaceAll('class="n"', 'class="n cours"')}
                <td class="n">${btnEcriture(e)}</td>
              </tr>`;
            }),
          ]).concat(
            html`<tr class="total">
              <td></td>
              <td></td>
              <td>Total</td>
              <td></td>
              <td></td>
              ${tdMontant(R.ecritures.reduce((t, e) => t + e.debit, Math.max(R.avant, 0)))}${tdMontant(R.ecritures.reduce((t, e) => t + e.credit, Math.max(-R.avant, 0)))}${soldes(s)}
              <td></td>
            </tr>`,
          ),
          "",
          "tri dates",
        )}
      </div>`;
  brancherTri();
  sur("#mail", "click", () => ouvrirEnvoi({genre: "releve", ...per, compte: c}));
  sur("#f", "submit", f => {
    const v = champs(f);
    changerPeriode(v);
    if (location.hash === `#comptes/${v.compte}`) return afficher();
    location.hash = `comptes/${v.compte}`;
  });
}
