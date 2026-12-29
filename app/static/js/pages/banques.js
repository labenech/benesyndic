/* Page « Banques et comptes ». */
import {html} from "../outils/texte.js";
import {champ, choix, titre} from "../outils/composants.js";
import {champs, page, sur} from "../outils/ecran.js";
import {enregistrer} from "../outils/navigation.js";
import {oComptes, S} from "../outils/etat.js";

export function pageBanques() {
  page.innerHTML =
    titre(
      "Banques et comptes",
      "Comptes bancaires de la copropriété, et comptes du plan comptable employés automatiquement.",
    ) +
    html`<div class="bloc">
      <h2>Comptes bancaires et comptes utilisés</h2>
      <form id="bq">
        ${champ("libelle", "Nouveau compte bancaire", "", "required")}<button class="second">Ajouter</button>
      </form>
      <br />
      <form id="us">
        ${Object.entries({
          compte_appel: "Appels sur budget",
          compte_fonds: "Fonds de travaux",
          compte_avances: "Avances de trésorerie",
          compte_attente: "Attente et arrondis",
          compte_eau: "Factures d'eau",
          compte_eau_indiv: "Eau selon compteurs",
          compte_interets: "Intérêts reçus",
        })
          .filter(([k]) => S.gestion_eau === "compteurs" || !k.startsWith("compte_eau"))
          .map(([k, t]) =>
            choix(
              k,
              t,
              oComptes(
                n =>
                  (
                    ({
                      compte_appel: /^701/,
                      compte_fonds: /^105/,
                      compte_avances: /^103/,
                      compte_attente: /^47/,
                      compte_interets: /^7/,
                    })[k] ?? /^60/
                  ).test(n),
                S.usages[k],
              ),
            ),
          )
          .join("")}<button class="second">Enregistrer</button>
      </form>
    </div>`;
  sur("#us", "submit", async f => {
    await enregistrer("parametres", {valeurs: champs(f)}, "Comptes enregistrés.");
  });
  sur("#bq", "submit", async f => {
    await enregistrer("banque", champs(f), "Compte bancaire ajouté.");
  });
}
