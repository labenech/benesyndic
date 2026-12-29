/* Page « Clés de répartition ». */
import {$, champs, dire, page, sur} from "../outils/ecran.js";
import {champ, tableau, titre} from "../outils/composants.js";
import {choixEau} from "../communs/eau.js";
import {enregistrer} from "../outils/navigation.js";
import {envoyer} from "../outils/serveur.js";
import {h, html, nb} from "../outils/texte.js";
import {relireEtat, S, vraiesCles} from "../outils/etat.js";

function blocCles() {
  return html`<div class="bloc" id="cles">
    <h2>Vos clés</h2>
    <p class="sous">
      Les clés actives sont affichées dans « Lots et tantièmes » et proposées dans les saisies, les budgets et les
      assemblées. Une clé décochée garde ses tantièmes et ses anciennes écritures. Les flèches changent l'ordre des clés
      dans toutes les listes de choix, sans changer les
      calculs.${S.gestion_eau === "compteurs" ? " L'eau se répartit selon les compteurs, dans « Relevés d'eau »." : ""}
    </p>
    ${tableau(
      ["Active", "Ordre", "Clé", ">Total des tantièmes", ""],
      vraiesCles().map(
        (c, i, K) =>
          html`<tr>
            <td>
              <input
                type="checkbox"
                data-ka="${c.id}"
                aria-label="Clé active : ${h(c.libelle)}"
                ${c.active ? "checked" : ""}
              />
            </td>
            <td class="insecable">
              <button
                class="second petit"
                data-kh="${c.id}"
                aria-label="Monter ${h(c.libelle)}"
                title="Monter"
                ${i ? "" : "disabled"}
              >
                ↑
              </button>
              <button
                class="second petit"
                data-kb="${c.id}"
                aria-label="Descendre ${h(c.libelle)}"
                title="Descendre"
                ${i < K.length - 1 ? "" : "disabled"}
              >
                ↓
              </button>
            </td>
            <td>
              <input class="texte" data-kl="${c.id}" aria-label="Nom de la clé ${c.id}" value="${h(c.libelle)}" />
            </td>
            <td class="n">${nb(S.tantiemes.filter(t => t.cle === c.id).reduce((s, t) => s + t.valeur, 0))}</td>
            <td class="n">
              ${S.tantiemes.some(t => t.cle === c.id) ? "" : html`<button class="danger petit" data-kx="${c.id}">Supprimer</button>`}
            </td>
          </tr>`,
      ),
    )}<br />
    <form id="cle">
      ${champ("libelle", "Nouvelle clé de répartition", "", "required")}<button class="second">Ajouter la clé</button>
    </form>
  </div>`;
}

function liensReglages() {
  return html`<div class="bloc">
    <h2>Autres réglages, sur leur propre page</h2>
    <ul>
      <li><a href="#budget">Calendrier des appels, avec le budget de chaque année</a></li>
      <li><a href="#lots">Tantièmes de chaque lot</a></li>
      ${S.gestion_eau === "compteurs" ? html`<li><a href="#eau">Répartition de l'eau et de l'abonnement</a></li>` : ""}
      <li><a href="#depenses">Suivi de la TVA</a></li>
      <li><a href="#assemblee">Clé des votes, numérotation et texte de la convocation</a></li>
      <li><a href="#extranet">Dossier de l'extranet</a></li>
    </ul>
  </div>`;
}

export function pageCles() {
  page.innerHTML = [
    titre("Clés de répartition", "Comment les charges et les appels se répartissent entre les lots."),
    blocCles(),
    html`<div class="bloc">
      <h2>Eau</h2>
      <form id="gest">${choixEau(S.gestion_eau)}<button class="second">Enregistrer</button></form>
      <p class="vide suite">
        Changer de mode ne supprime rien. Les années déjà réparties selon les compteurs restent consultables.
      </p>
    </div>`,
    liensReglages(),
  ].join("");
  sur("#gest", "submit", async f => {
    await enregistrer("gestion_eau", {choix: champs(f).gestion_eau}, "Gestion de l'eau enregistrée.");
  });
  sur("#cle", "submit", async f => {
    await enregistrer("fiche", {table: "cle", id: null, valeurs: champs(f)}, "Clé ajoutée.");
  });
  sur("[data-kl]", "change", async e => {
    await envoyer("fiche", {table: "cle", id: Number(e.dataset.kl), valeurs: {libelle: e.value}});
    await relireEtat();
    dire("Clé enregistrée.");
  });
  sur("[data-ka]", "change", async e => {
    try {
      await envoyer("fiche", {table: "cle", id: Number(e.dataset.ka), valeurs: {active: e.checked}});
    } catch (x) {
      e.checked = !e.checked;
      throw x;
    }
    await relireEtat();
    dire(e.checked ? "Clé active." : "Clé masquée.");
  });
  for (const [s, sens] of [
    ["kh", -1],
    ["kb", 1],
  ])
    sur(`[data-${s}]`, "click", async b => {
      const id = b.dataset[s];
      await envoyer("cle_deplacer", {id: Number(id), sens});
      await relireEtat();
      pageCles();
      const x = $(`[data-${s}="${id}"]`);
      (x.disabled ? $(`[data-${s === "kh" ? "kb" : "kh"}="${id}"]`) : x).focus();
    });
  sur("[data-kx]", "click", async e => {
    if (confirm("Supprimer cette clé ?")) {
      await enregistrer("supprimer", {table: "cle", id: Number(e.dataset.kx)}, "Clé supprimée.");
    }
  });
}
