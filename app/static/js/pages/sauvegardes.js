/* Page « Sauvegardes ». */
import {S} from "../outils/etat.js";
import {choix, options, titre} from "../outils/composants.js";
import {choixSauvegarde, montrerSauvegarde} from "../communs/sauvegarde.js";
import {enregistrer} from "../outils/navigation.js";
import {envoyer, lire} from "../outils/serveur.js";
import {h, html} from "../outils/texte.js";
import {page, sur} from "../outils/ecran.js";

export async function pageSauvegardes() {
  const p = S.parametres,
    B = await lire("sauvegardes");
  page.innerHTML =
    titre("Sauvegardes", `BénéSyndic version ${S.version}`) +
    html`<div class="bloc">
      <h2>Sauvegardes</h2>
      <p>
        Une copie est faite à chaque démarrage et avant chaque clôture, dans <b>${h(B.dossier)}</b>. Elle ne contient
        pas les PDF des factures : copiez de temps en temps tout le dossier « donnees » sur un autre support.
      </p>
      <button id="s">Sauvegarder maintenant</button>
      <h2 class="suite">Recharger une sauvegarde</h2>
      <p>
        Les données de <b>${h(p.immeuble)}</b> reviennent à l'état de la sauvegarde choisie. Son contenu vous est montré
        avant de confirmer, et l'état actuel est copié avant d'être remplacé.
      </p>
      <form id="rs">
        ${choix(
          "nom",
          "Sauvegarde",
          options(
            B.fichiers.map(f => [f.nom, `${f.date}, ${f.motif}`]),
            "",
            "Choisir",
          ),
          "",
          "large",
        )}<label class="large"
          >ou un fichier .sqlite, par exemple sur une clé USB<input
            type="file"
            name="fichier"
            accept=".sqlite" /></label
        ><button class="second">Voir son contenu</button>
      </form>
      <div id="rs2"></div>
    </div>`;
  sur("#s", "click", async () => {
    await enregistrer("sauvegarder", {}, "Sauvegarde faite.");
  });
  sur("#rs", "submit", async f => {
    const d = await choixSauvegarde(f);
    montrerSauvegarde(d, await envoyer("apercu_sauvegarde", d));
  });
}
