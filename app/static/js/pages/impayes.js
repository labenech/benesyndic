/* Page « Impayés et relances ». */
import {$, $$, dire, page, sur} from "../outils/ecran.js";
import {envoyer, lire} from "../outils/serveur.js";
import {eur, fr, h, html} from "../outils/texte.js";
import {lien, options, tableau, tdMontant, titre} from "../outils/composants.js";
import {montrerEtapes, renvoyer} from "../communs/courriers.js";
import {nomCopro, S} from "../outils/etat.js";

let relanceFaite = null;

const NIVEAUX = {1: "Rappel", 2: "Deuxième relance", 3: "Mise en demeure"};

const listeRelances = (L, reste) =>
  tableau(
    ["Date", "Copropriétaire", "Niveau", ">Montant relancé", ...(reste ? [">Reste dû"] : []), ""],
    L.map(
      r =>
        html`<tr>
          <td>${fr(r.date)}</td>
          <td>${h(r.nom)}</td>
          <td>${NIVEAUX[r.niveau]}</td>
          ${tdMontant(r.montant)}${reste ? html`<td class="n doit">${eur(r.reste)}</td>` : ""}
          <td class="n">
            <button class="second petit" data-rel="${h(JSON.stringify([r.date, r.coproprietaire, r.niveau]))}">
              Renvoyer
            </button>
          </td>
        </tr>`,
    ),
    "Aucune relance en cours.",
  );

export async function pageImpayes() {
  const R = await lire("impayes"),
    d = S.situation;
  page.innerHTML =
    titre("Impayés et relances", "Chaque règlement solde d'abord la dette la plus ancienne, sans pointage manuel.") +
    html`<div class="bloc">
        ${tableau(
          ["", "Copropriétaire", "Sommes restant dues", ">Total dû", "Niveau", ""],
          R.impayes.map(
            c =>
              html`<tr>
                <td><input type="checkbox" value="${h(c.numero)}" aria-label="Relancer ${h(c.nom)}" checked /></td>
                <td>${h(c.nom)}</td>
                <td>${c.dettes.map(x => `${fr(x.date)}, ${h(x.libelle)} : ${eur(x.reste)}`).join("<br>")}</td>
                <td class="n doit">${eur(c.total)}</td>
                <td>
                  <select data-niv="${h(c.numero)}" aria-label="Niveau de relance de ${h(c.nom)}">
                    ${options(Object.entries(NIVEAUX), c.niveau)}
                  </select>
                </td>
                <td class="n"><a href="#comptes/${h(c.compte)}">Compte</a></td>
              </tr>`,
          ),
          "Aucun impayé.",
        )}
        ${
          R.impayes.length
            ? html`<p class="sous suite">
                  Le niveau proposé suit la dernière relance encore impayée de chaque copropriétaire. Vous pouvez le
                  changer avant l'envoi.
                </p>
                <div id="trois"></div>`
            : ""
        }
      </div>
      <div class="bloc">
        <h2>Relances en cours</h2>
        <p class="sous">Une ligne disparaît d'elle-même quand les sommes relancées sont réglées.</p>
        ${listeRelances(R.relances, true)}${
          R.soldees.length
            ? html`<details>
                <summary>Voir les relances soldées (${R.soldees.length})</summary>
                ${listeRelances(R.soldees)}
              </details>`
            : ""
        }
      </div>`;
  // Seuls les copropriétaires cochés, chacun avec son niveau.
  const niveaux = () => {
    const c = $$('input[type="checkbox"]:checked').map(x => [x.value, Number($(`[data-niv="${x.value}"]`).value)]);
    if (!c.length) throw new Error("Cochez au moins un copropriétaire.");
    return Object.fromEntries(c);
  };
  let tour = 0;
  const suivre = async () => {
    const z = $("#trois"),
      t = ++tour;
    if (!z) return;
    let n;
    try {
      n = niveaux();
    } catch (e) {
      z.innerHTML = html`<p class="vide">${h(e.message)}</p>`;
      return;
    }
    const c = Object.keys(n),
      e = {genre: "relance", date: d, niveaux: n},
      E = await envoyer("courriers_etat", e),
      faite = c.every(x => E.notees.includes(x));
    if (t !== tour) return;
    await montrerEtapes(z, {
      d: faite ? e : null,
      choisis: c,
      apercu: lien("1. Prévisualiser", "relance", {
        date: d,
        niveaux: Object.entries(n)
          .map(x => x.join(":"))
          .join(","),
      }),
      action: "2. Noter la relance et créer les courriers",
      note: `Pour ${c.length} copropriétaire${c.length > 1 ? "s cochés" : " coché"}. La relance est notée, puis les PDF sont créés.`,
      faire: async () => {
        await envoyer("relance", {date: d, niveaux: n});
        relanceFaite = n;
        return e;
      },
      fait: "Relance notée.",
    });
  };
  // Après l'enregistrement, la même sélection reste affichée pour l'envoi.
  if (relanceFaite) {
    $$('input[type="checkbox"]').forEach(x => {
      x.checked = x.value in relanceFaite;
      if (x.checked) $(`[data-niv="${x.value}"]`).value = relanceFaite[x.value];
    });
    relanceFaite = null;
  }
  const refaire = () => suivre().catch(e => dire(e.message, true));
  $$('input[type="checkbox"], [data-niv]').forEach(x => x.addEventListener("change", refaire));
  await suivre();
  sur("[data-rel]", "click", e => {
    const [date, c, niveau] = JSON.parse(e.dataset.rel);
    renvoyer({genre: "relance", date, niveaux: {[c]: niveau}}, `${NIVEAUX[niveau]} du ${fr(date)}`, [
      {numero: c, nom: nomCopro(c)},
    ]);
  });
}
