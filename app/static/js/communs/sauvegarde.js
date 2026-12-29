/* Choix d'une sauvegarde, et comparaison avec les données actuelles avant de la recharger. */
import {$, sur} from "../outils/ecran.js";
import {enBase64} from "../outils/fichiers.js";
import {envoyer} from "../outils/serveur.js";
import {fr, h, html, nb} from "../outils/texte.js";
import {message, tableau} from "../outils/composants.js";
import {recharger} from "../outils/navigation.js";

export async function choixSauvegarde(f) {
  const x = f.querySelector('[name="fichier"]').files[0],
    nom = f.querySelector('[name="nom"]')?.value;
  if (x && nom) throw new Error("Choisissez une sauvegarde de la liste ou un fichier, pas les deux.");
  if (!x && !nom) throw new Error("Choisissez une sauvegarde.");
  return x ? {contenu: await enBase64(x)} : {nom};
}

export function montrerSauvegarde(d, R) {
  const z = $("#rs2"),
    a = R.actuel,
    b = R.sauvegarde,
    L = [
      ["Immeuble", "immeuble", h],
      ["Exercice en cours", "exercice", h],
      ["Dernière écriture", "derniere", fr],
      ["Lignes d'écriture", "ecritures", nb],
      ["Copropriétaires, anciens compris", "coproprietaires", nb],
      ["Lots", "lots", nb],
      ["Assemblées générales", "assemblees", nb],
      ["Factures PDF reliées", "factures", nb],
    ];
  z.innerHTML = html`<br />${tableau(
      a ? ["", "Dans la sauvegarde", "Actuellement"] : ["", "Dans la sauvegarde"],
      L.map(
        ([t, k, f]) =>
          html`<tr>
            <td>${t}</td>
            <td><b>${f(b[k] ?? "")}</b></td>
            ${a ? html`<td>${f(a[k] ?? "")}</td>` : ""}
          </tr>`,
      ),
    )}<br />
    ${R.alertes.map(x => message(h(x), "err")).join("")}
    <div class="actions">
      <button id="rs-ok" class="${a ? "danger" : ""}">
        ${a ? "Remplacer les données actuelles" : "Ouvrir cette sauvegarde"}
      </button>
    </div>`;
  sur("#rs-ok", "click", async () => {
    if (
      a &&
      !confirm(
        `Remplacer les données de « ${a.immeuble} » par cette sauvegarde de « ${b.immeuble} » ? Ce qui a été saisi depuis n'y sera plus. Une copie de l'état actuel est faite avant.`,
      )
    )
      return;
    const r = await envoyer("restaurer", d);
    if (r.copropriete) {
      location.href = `/c/${r.copropriete}/`;
      return;
    }
    await recharger(`Sauvegarde rechargée. L'état précédent est gardé dans ${r.copie}.`);
  });
}
