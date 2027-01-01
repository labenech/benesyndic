/* Page « Lots et tantièmes ». */
import {champ, choix, lien, options, tableau, titre} from "../outils/composants.js";
import {champs, dire, page, sur} from "../outils/ecran.js";
import {CLE_COMPTEURS, clesActives, nomCopro, oCopros, relireEtat, S} from "../outils/etat.js";
import {enregistrer} from "../outils/navigation.js";
import {envoyer} from "../outils/serveur.js";
import {eur, fr, h, html, nb, nombre} from "../outils/texte.js";

// Le syndicat peut acquérir un lot : sa fiche se crée alors toute seule, si elle n'existe pas encore.
const proprietaires = () =>
  oCopros("numero", "", "Choisir") +
  (S.coproprietaires.some(c => c.syndicat) ? "" : options([["syndicat", "Le syndicat des copropriétaires lui-même"]]));

function blocLots({K, COL, v}) {
  const eau = S.gestion_eau === "compteurs",
    equipe = n => S.tantiemes.some(t => t.cle === CLE_COMPTEURS && t.lot === n);
  return html`<div class="bloc">
    ${
      S.lots.length
        ? html`<div class="marge">
            <table class="lots">
              <thead>
                <tr>
                  <th colspan="${eau ? 7 : 6}"></th>
                  ${K.length ? html`<th class="groupe" colspan="${K.length}">Clés de répartition</th>` : ""}
                </tr>
                <tr>
                  <th>Lot</th>
                  ${COL.map(([, t]) => html`<th>${t}</th>`).join("")}
                  <th>Copropriétaire</th>
                  ${eau ? "<th class='eau'>Compteur d'eau</th>" : ""}
                  ${K.map(c => html`<th class="cle">${h(c.libelle.replace(/^Tantièmes (.)/, (_, x) => x.toUpperCase()))}</th>`).join("")}
                </tr>
              </thead>
              <tbody>
                ${S.lots
                  .map(
                    l =>
                      html`<tr>
                        <td>${l.numero}</td>
                        ${COL.map(([c, t]) => html`<td><input class="texte" data-l="${l.numero}" data-c="${c}" aria-label="${t} du lot ${l.numero}" value="${h(l[c])}" /></td>`).join("")}
                        <td>${h(nomCopro(l.coproprietaire))}</td>
                        ${eau ? html`<td><input type="checkbox" data-eau="${l.numero}" aria-label="Compteur d'eau individuel, lot ${l.numero}" ${equipe(l.numero) ? "checked" : ""} /></td>` : ""}
                        ${K.map(c => html`<td class="cle"><input inputmode="decimal" aria-label="${h(c.libelle)}, lot ${l.numero}" data-t="${l.numero}" data-k="${c.id}" value="${h(String(v(l.numero, c.id) || "").replace(".", ","))}" /></td>`).join("")}
                      </tr>`,
                  )
                  .join("")}
                <tr class="total">
                  <td colspan="${eau ? 7 : 6}">Total</td>
                  ${K.map(c => html`<td class="cle">${nb(S.tantiemes.filter(t => t.cle === c.id).reduce((s, t) => s + t.valeur, 0))}</td>`).join("")}
                </tr>
              </tbody>
            </table>
          </div>`
        : html`<p class="vide">Aucun lot. Ajoutez le premier ci-dessous.</p>`
    }
    <div class="actions">
      ${lien("Imprimer", "tantiemes")}<a class="bouton second" href="#cles">Choisir les clés affichées</a>
    </div>
    <details>
      <summary>Coefficients de nature et de niveau (facultatifs, pour l'annexe du carnet d'entretien)</summary>
      ${tableau(
        ["Lot", "Type", "Coefficient de nature", "Coefficient de niveau"],
        S.lots.map(
          l =>
            html`<tr>
              <td>${l.numero}</td>
              <td>${h(l.type)}</td>
              ${["coef_nature", "coef_niveau"].map(c => html`<td><input inputmode="decimal" data-l="${l.numero}" data-c="${c}" aria-label="${c === "coef_nature" ? "Coefficient de nature" : "Coefficient de niveau"} lot ${l.numero}" value="${h(l[c])}" /></td>`).join("")}
            </tr>`,
        ),
      )}
    </details>
  </div>`;
}

function blocVente() {
  return html`<div class="bloc">
    <h2>Enregistrer une vente</h2>
    <p class="sous">
      Créez d'abord l'acquéreur dans Copropriétaires. L'ancien propriétaire garde son compte. Pour le notaire, voyez
      <a href="#etatdate">États datés</a>.
    </p>
    <form id="ven">
      ${choix("lot", "Lot", options(S.lots.map(l => [l.numero, `Lot ${l.numero}, ${nomCopro(l.coproprietaire)}`])))}
      ${choix("acquereur", "Acquéreur", proprietaires(), "required")}
      ${champ("date", "Date de la vente", S.aujourdhui, 'type="date" required', "court")}
      ${choix(
        "avance",
        "Avance de trésorerie",
        options([
          ["direct", "Entre acheteur et vendeur"],
          ["syndicat", "Par le syndicat"],
        ]),
      )}<button>Enregistrer la vente</button>
    </form>
    <p class="sous suite">
      Entre acheteur et vendeur, l'avance suit le lot sans aucune écriture. Par le syndicat, l'application la crédite au
      vendeur et la débite à l'acquéreur. Faites le même choix que dans l'état daté.
    </p>
  </div>`;
}

function blocVentes() {
  return S.ventes.length
    ? html`<div class="bloc">
        <details>
          <summary>Historique des ventes (${S.ventes.length})</summary>
          <p class="sous">
            Une date peut être corrigée ici. Une vente saisie par erreur s'annule tant qu'elle n'a pas servi à un appel,
            une clôture ou une assemblée.
          </p>
          ${tableau(
            ["Date", "Lot", "Vendeur", "Acquéreur", "Avance", ""],
            S.ventes.map(
              x =>
                html`<tr>
                  <td>
                    <input
                      type="date"
                      data-v="${x.id}"
                      aria-label="Date de la vente du lot ${x.lot}"
                      value="${h(x.date)}"
                    />
                  </td>
                  <td>${x.lot}</td>
                  <td>${h(nomCopro(x.vendeur))}</td>
                  <td>${h(nomCopro(x.acquereur))}</td>
                  <td>${x.avance ? `par le syndicat, ${eur(x.avance)} €` : "entre les parties"}</td>
                  <td class="n"><button class="danger petit" data-ann-v="${x.id}">Annuler la vente</button></td>
                </tr>`,
            ),
          )}
        </details>
      </div>`
    : "";
}

function blocNouveauLot() {
  return html`<div class="bloc">
    <h2>Ajouter un lot</h2>
    <form id="lot">
      ${champ("numero", "N° du nouveau lot", "", 'type="number" min="1" required', "court")}
      ${choix("coproprietaire", "Copropriétaire", proprietaires(), "required")}<button class="second">
        Ajouter le lot
      </button>
    </form>
  </div>`;
}

export function pageLots() {
  const K = clesActives(),
    v = (l, k) => S.tantiemes.find(t => t.lot === l && t.cle === k)?.valeur ?? 0;
  const COL = [
    ["type", "Type"],
    ["batiment", "Bât."],
    ["etage", "Étage"],
    ["surface", "Surface"],
  ];
  const vue = {K, COL, v};
  page.innerHTML = [
    titre(
      "Lots et tantièmes",
      "Les totaux se calculent tout seuls. Une modification s'applique aux prochains appels et à la prochaine répartition.",
    ),
    blocLots(vue),
    blocVente(),
    blocVentes(),
    blocNouveauLot(),
  ].join("");
  sur("[data-c]", "change", async e => {
    await envoyer("fiche", {table: "lot", id: Number(e.dataset.l), valeurs: {[e.dataset.c]: e.value}});
    await relireEtat();
    dire("Lot enregistré.");
  });
  sur("[data-t]", "change", async e => {
    await enregistrer(
      "tantieme",
      {lot: Number(e.dataset.t), cle: Number(e.dataset.k), valeur: e.value.trim() ? nombre(e.value) : 0},
      "Tantièmes enregistrés.",
    );
  });
  sur("[data-eau]", "change", async e => {
    const lot = Number(e.dataset.eau);
    await envoyer("compteur_eau", {lot, present: e.checked});
    await relireEtat();
    dire(e.checked ? `Lot ${lot} : compteur d'eau individuel.` : `Lot ${lot} : pas de compteur d'eau individuel.`);
  });
  sur("#ven", "submit", async f => {
    const x = champs(f);
    await enregistrer("vente", {...x, lot: Number(x.lot)}, "Vente enregistrée.");
  });
  sur("[data-ann-v]", "click", async e => {
    const x = S.ventes.find(o => o.id === Number(e.dataset.annV));
    if (confirm(`Annuler la vente du lot ${x.lot} du ${fr(x.date)} ? Le lot revient à ${nomCopro(x.vendeur)}.`)) {
      await enregistrer("annuler_vente", {id: x.id}, "Vente annulée.");
    }
  });
  sur("[data-v]", "change", async e => {
    if (e.value) {
      await enregistrer("date_vente", {id: Number(e.dataset.v), date: e.value}, "Date de la vente corrigée.");
    }
  });
  sur("#lot", "submit", async f => {
    const x = champs(f);
    await enregistrer("lot", {...x, numero: Number(x.numero)}, "Lot ajouté.");
  });
}
