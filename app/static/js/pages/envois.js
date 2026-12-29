/* Page « Mails envoyés ». */
import {fr, h, html} from "../outils/texte.js";
import {lire} from "../outils/serveur.js";
import {page} from "../outils/ecran.js";
import {tableau, titre} from "../outils/composants.js";

export async function pageEnvois() {
  const E = (await lire("envois")).envois;
  page.innerHTML =
    titre("Mails envoyés", "Les 200 derniers envois de documents.") +
    html`<div class="bloc">
      ${tableau(
        ["Date", "Document", "Copropriétaire", "Destinataires", "Résultat"],
        E.map(
          e =>
            html`<tr>
              <td>${fr(e.date.slice(0, 10))} ${h(e.date.slice(11))}</td>
              <td>${h(e.document)}</td>
              <td>${h(e.nom)}</td>
              <td>${h(e.destinataires)}</td>
              <td class="${e.erreur ? "doit" : ""}">${h(e.erreur || "Envoyé")}</td>
            </tr>`,
        ),
        "Aucun mail envoyé pour l'instant.",
      )}
    </div>`;
}
