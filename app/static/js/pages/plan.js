/* Page « Plan comptable ». */
import {champ, tableau, titre} from "../outils/composants.js";
import {champs, dire, page, sur} from "../outils/ecran.js";
import {enregistrer} from "../outils/navigation.js";
import {envoyer} from "../outils/serveur.js";
import {h, html, nombre} from "../outils/texte.js";
import {relireEtat, S} from "../outils/etat.js";

const CLASSES_PLAN = {
  1: "Provisions, avances, subventions et emprunts",
  2: "Classe 2",
  3: "Classe 3",
  4: "Tiers",
  5: "Banques et caisse",
  6: "Charges",
  7: "Produits",
};

export function pagePlan() {
  const L = S.comptes.filter(c => !/^4[05]\d/.test(c.numero)),
    K = Object.keys(CLASSES_PLAN).filter(k => L.some(c => c.numero[0] === k));
  page.innerHTML =
    titre(
      "Plan comptable",
      "Comptes utilisés pour les saisies et les états. Ceux des copropriétaires et des fournisseurs suivent leurs fiches et ne sont pas listés ici. Une nouvelle dépense sur un compte « Sans TVA » reçoit 0 € de TVA, modifiable à la saisie.",
    ) +
    html`<div class="bloc">
        <h2>Ajouter un compte</h2>
        <form id="c">
          ${champ("numero", "Numéro (6 chiffres)", "", 'required pattern="[1-7][0-9]{5}"', "court")}
          ${champ("libelle", "Libellé", "", "required", "large")}<button class="second">Ajouter le compte</button>
        </form>
      </div>
      ${K.map(
        k =>
          html`<div class="bloc">
            <h2>${k}. ${h(CLASSES_PLAN[k])}</h2>
            ${tableau(
              ["Compte", "Libellé", ...(k === "6" ? [">Récupérable sur le locataire (%)", "Sans TVA"] : []), ""],
              S.comptes
                .filter(c => c.numero[0] === k && !/^4[05]\d/.test(c.numero))
                .map(
                  c =>
                    html`<tr>
                      <td>${h(c.numero)}</td>
                      <td>
                        <input
                          class="texte"
                          data-n="${h(c.numero)}"
                          aria-label="Libellé ${h(c.numero)}"
                          value="${h(c.libelle)}"
                        />
                      </td>
                      ${
                        k === "6"
                          ? html`<td class="n">
                                <input
                                  data-r="${h(c.numero)}"
                                  aria-label="Récupérable ${h(c.numero)}"
                                  inputmode="decimal"
                                  value="${h(String(c.recuperable).replace(".", ","))}"
                                />
                              </td>
                              <td>
                                <input
                                  type="checkbox"
                                  data-tva="${h(c.numero)}"
                                  aria-label="Sans TVA ${h(c.numero)}"
                                  ${c.sans_tva ? "checked" : ""}
                                />
                              </td>`
                          : ""
                      }
                      <td class="n"><button class="danger petit" data-x="${h(c.numero)}">Supprimer</button></td>
                    </tr>`,
                ),
            )}
          </div>`,
      ).join("")}`;
  sur("#c", "submit", async f => {
    await enregistrer("fiche", {table: "compte", id: null, valeurs: champs(f)}, "Compte ajouté.");
  });
  sur("[data-n]", "change", async e => {
    await envoyer("fiche", {table: "compte", id: e.dataset.n, valeurs: {libelle: e.value}});
    await relireEtat();
    dire("Compte enregistré.");
  });
  sur("[data-tva]", "change", async e => {
    await envoyer("fiche", {table: "compte", id: e.dataset.tva, valeurs: {sans_tva: e.checked}});
    await relireEtat();
    dire("Compte enregistré. Les écritures déjà saisies ne changent pas.");
  });
  sur("[data-r]", "change", async e => {
    await envoyer("fiche", {table: "compte", id: e.dataset.r, valeurs: {recuperable: nombre(e.value)}});
    await relireEtat();
    dire("Compte enregistré.");
  });
  sur("[data-x]", "click", async e => {
    if (confirm(`Supprimer le compte ${e.dataset.x} ?`)) {
      await enregistrer("supprimer", {table: "compte", id: e.dataset.x}, "Compte supprimé.");
    }
  });
}
