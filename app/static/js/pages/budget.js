/* Page « Budgets ». */
import {$, champs, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant, enregistrer} from "../outils/navigation.js";
import {brancherCalendrier, formCalendrier} from "../communs/calendrier.js";
import {brut, centimes, eur, fr, h, html, nb, nombre, vide} from "../outils/texte.js";
import {champ, choix, lien, options, tableau, tdMontant, tdMontantOuVide, titre} from "../outils/composants.js";
import {futures, nomCle, nomCompte, oAnnees, oCles, oComptes, S} from "../outils/etat.js";
import {lire} from "../outils/serveur.js";

let anBudget = null,
  budgetPasse = false;

enQuittant(() => {
  anBudget = null;
  budgetPasse = false;
});

function blocAnnee({a}) {
  return html`<div class="bloc">
    <div class="ligne">
      <button class="second" id="av">← ${a - 1}</button
      >${choix("an", "Année", oAnnees(a, S.annee_max - S.exercices[0].annee), "", "court")}<button
        class="second"
        id="ap"
        ${a >= S.annee_max ? "disabled" : ""}
      >
        ${a + 1} →</button
      >${lien("Imprimer", "budget", {annee: a})}<label class="case"
        ><input type="checkbox" id="passe" ${budgetPasse ? "checked" : ""} />Corriger les budgets passés</label
      >
    </div>
  </div>`;
}

function blocsAVerifier({doute}) {
  return doute
    .map(
      y =>
        html`<div class="info">
          <p>
            <strong>Budget ${y} à vérifier.</strong> Les montants de la reprise ne correspondent pas exactement aux
            appels de fonds de l'époque. S'ils sont bons, confirmez-les : aucun montant ne change.
          </p>
          <form class="verif" data-y="${y}">
            ${champ("commentaire", "Commentaire (facultatif)", "", 'maxlength="300"', "large")}<button class="second">
              Budget vérifié
            </button>
          </form>
        </div>`,
    )
    .join("");
}

function blocBudget({cols, K, cell, tot, bud, B, oAjout, dernier, futurs, ouvert}) {
  return html`<div class="bloc">
    <h2>Budget</h2>
    ${tableau(
      ["Clé", "Compte", ...cols.map(([t, y]) => `>${t === "b" ? "Budget" : "Réalisé"} ${y}`)],
      [
        ...K.map(k => {
          const [c, n] = k.split("|");
          return html`<tr>
            <td>${h(nomCle(Number(c)))}</td>
            <td>${h(n)} ${h(nomCompte(n))}</td>
            ${cols.map(x => cell(x, k)).join("")}
          </tr>`;
        }),
        html`<tr class="total">
          <td>Total</td>
          <td></td>
          ${cols.map(([t, y]) => tdMontant(tot(t === "b" ? bud : B.realise, y))).join("")}
        </tr>`,
      ],
    )}
    <h2 class="suite">Ajouter une ligne au budget</h2>
    <form id="aj">
      ${choix("cle", "Clé", oCles(""))}${choix(
        "compte",
        "Compte",
        oComptes(n => n[0] === "6", ""),
        "",
        "large",
      )}
      ${choix("annee", "Année", oAjout, "", "court")}
      ${champ("montant", "Montant (€)", "", 'inputmode="decimal" required', "court")}<button>Ajouter</button>
    </form>
    <h2 class="suite">Préparer un budget à partir d'un autre</h2>
    <form id="cop">
      ${choix(
        "source",
        "Copier l'année",
        options(
          S.annees_budget.map(x => [x, x]),
          dernier,
        ),
        "",
        "court",
      )}${choix(
        "cible",
        "Vers",
        options(
          futurs.filter(x => x > ouvert || !S.annees_budget.includes(ouvert)).map(x => [x, x]),
          Math.max(dernier, ouvert) + 1,
        ),
        "",
        "court",
      )}${champ("hausse", "Hausse (%)", "0", 'inputmode="decimal"', "court")}<label class="case"
        ><input type="checkbox" name="fonds" checked />Copier aussi le fonds de travaux</label
      ><button class="second">Copier</button>
    </form>
  </div>`;
}

function blocFonds({KF, colsF, cell, tot, fonds, bud, oAjout}) {
  return html`<div class="bloc">
    <h2>Fonds de travaux</h2>
    <p class="sous">
      Il est appelé avec chaque appel sur budget, selon le même calendrier, et crédité sur un compte de fonds de
      travaux.
    </p>
    ${
      KF.length
        ? tableau(
            ["Clé", "Compte", ...colsF.map(y => `>${y}`)],
            [
              ...KF.map(k => {
                const [c, n] = k.split("|");
                return html`<tr>
                  <td>${h(nomCle(Number(c)))}</td>
                  <td>${h(n)} ${h(nomCompte(n))}</td>
                  ${colsF.map(y => cell(["b", y], k)).join("")}
                </tr>`;
              }),
              html`<tr class="total">
                <td>Total</td>
                <td></td>
                ${colsF.map(y => tdMontant(tot(fonds, y))).join("")}
              </tr>`,
              html`<tr class="part">
                <td>En % du budget</td>
                <td></td>
                ${colsF.map(y => html`<td class="n">${tot(bud, y) && tot(fonds, y) ? `${nb(Math.round((tot(fonds, y) / tot(bud, y)) * 1000) / 10)} %` : ""}</td>`).join("")}
              </tr>`,
            ],
          )
        : ""
    }
    <h2 class="suite">Enregistrer un fonds de travaux</h2>
    <form id="ajf">
      ${choix("annee", "Année", oAjout, "", "court")}
      ${champ("montant", "Montant pour l'année (€)", "", 'inputmode="decimal" required', "court")}
      ${choix("cle", "Clé", oCles(""))}
      ${choix(
        "compte",
        "Compte de fonds de travaux",
        oComptes(n => n.startsWith("105"), S.usages.compte_fonds),
        "",
        "large",
      )}<button>Enregistrer</button>
    </form>
  </div>`;
}

function blocHistorique({B}) {
  return html`<div class="bloc">
    <h2>Historique</h2>
    ${tableau(
      [
        "Exercice",
        ">Budget",
        ">Fonds de travaux",
        ">Appelé sur budget",
        ">Fonds de travaux appelé",
        ">Dépenses totales",
        "",
      ],
      B.historique.map(
        x =>
          html`<tr>
            <td>${x.annee}${x.commentaire && !x.doute ? html`<br /><small>${h(x.commentaire)}</small>` : ""}</td>
            <td class="n">
              ${x.budget ? eur(x.budget) + (x.doute ? " (à vérifier)" : "") : "non conservé"}${x.verifie_le && !x.doute ? html`<br /><small>vérifié le ${fr(x.verifie_le)}</small>` : ""}
            </td>
            ${tdMontantOuVide(x.fonds)}${tdMontantOuVide(x.appele)}${tdMontantOuVide(x.fonds_appele)}${tdMontantOuVide(x.depense)}
            <td class="n"><button class="second petit" data-an="${x.annee}">Consulter</button></td>
          </tr>`,
      ),
    )}<br />
  </div>`;
}

export async function pageBudget(arg) {
  const a = (anBudget ??= Number(arg) || S.exercice.annee),
    B = await lire("budget", {annee: a}),
    ouvert = S.exercice.annee,
    cle = l => `${l.cle}|${l.compte}`;
  const deFonds = l => l.compte.startsWith("105"),
    bud = B.lignes.filter(l => !deFonds(l)),
    fonds = B.lignes.filter(deFonds);
  const trier = L =>
      [...new Set(L.map(cle))].sort((x, y) => {
        const [k, c] = x.split("|"),
          [l, d] = y.split("|");
        return k - l || c.localeCompare(d);
      }),
    K = trier([...bud, ...B.realise]),
    KF = trier(fonds);
  const val = (T, y, k) => T.find(l => l.annee === y && cle(l) === k)?.montant ?? 0,
    tot = (T, y) => T.filter(l => l.annee === y).reduce((s, l) => s + l.montant, 0);
  const cols = [a - 2, a - 1, a, a + 1, a + 2]
    .filter(y => y <= S.annee_max)
    .flatMap(y =>
      y <= a && S.exercices.some(e => e.annee === y)
        ? [
            ["b", y],
            ["r", y],
          ]
        : y >= a || tot(B.lignes, y)
          ? [["b", y]]
          : [],
    );
  const modif = y => y >= ouvert || budgetPasse,
    doute = [...new Set(B.doutes.map(d => d.annee))];
  const cell = ([t, y], k) =>
    t === "r"
      ? html`<td class="n real">${vide(val(B.realise, y, k))}</td>`
      : modif(y)
        ? html`<td class="n">
            <input
              inputmode="decimal"
              aria-label="${h(nomCompte(k.split("|")[1]))} ${y}"
              data-a="${y}"
              data-k="${h(k)}"
              value="${brut(val(B.lignes, y, k))}"
            />
          </td>`
        : tdMontantOuVide(val(B.lignes, y, k));
  const futurs = futures(),
    colsF = [a - 2, a - 1, a, a + 1, a + 2].filter(y => y <= S.annee_max),
    dernier = S.annees_budget[0] ?? ouvert,
    oAjout = options(
      (budgetPasse ? [...new Set([...colsF, ...futurs])].sort() : futurs).map(x => [x, x]),
      Math.max(a, ouvert),
    );
  const vue = {a, doute, cols, K, cell, tot, bud, B, oAjout, dernier, futurs, ouvert, KF, colsF, fonds};
  page.innerHTML = [
    titre(
      "Budgets",
      "Deux années passées, l'année choisie et les deux années à venir. Le budget est en premier, le fonds de travaux en dessous. Un montant est enregistré dès que vous quittez la case.",
    ),
    blocAnnee(vue),
    blocsAVerifier(vue),
    blocBudget(vue),
    blocFonds(vue),
    blocHistorique(vue),
    html`<div class="bloc">
      <h2>Calendrier des appels ${a} (% du budget et du fonds de travaux)</h2>
      ${formCalendrier(a)}
    </div>`,
  ].join("");
  const aller = y => {
    anBudget = y;
    return afficher();
  };
  $('[name="an"]').addEventListener("change", e => aller(Number(e.target.value)));
  sur("#av", "click", () => aller(a - 1));
  sur("#ap", "click", () => aller(a + 1));
  sur("[data-an]", "click", async e => {
    await aller(Number(e.dataset.an));
    scrollTo(0, 0);
  });
  $("#passe").addEventListener("change", e => {
    budgetPasse = e.target.checked;
    afficher();
  });
  sur("[data-a]", "change", async e => {
    const [k, c] = e.dataset.k.split("|");
    await enregistrer(
      "budget",
      {
        annee: Number(e.dataset.a),
        cle: Number(k),
        compte: c,
        montant: e.value.trim() ? centimes(e.value) : 0,
        passe: budgetPasse,
      },
      "Budget enregistré.",
    );
  });
  sur("#aj", "submit", async f => {
    const v = champs(f);
    await enregistrer(
      "budget",
      {annee: Number(v.annee), cle: Number(v.cle), compte: v.compte, montant: centimes(v.montant), passe: budgetPasse},
      "Ligne ajoutée.",
    );
  });
  sur(".verif", "submit", async f => {
    await enregistrer("budget_verifie", {annee: Number(f.dataset.y), ...champs(f)}, `Budget ${f.dataset.y} vérifié.`);
  });
  sur("#ajf", "submit", async f => {
    const v = champs(f);
    await enregistrer(
      "budget",
      {annee: Number(v.annee), cle: Number(v.cle), compte: v.compte, montant: centimes(v.montant), passe: budgetPasse},
      "Fonds de travaux enregistré.",
    );
  });
  sur("#cop", "submit", async f => {
    const v = champs(f);
    if (v.source === v.cible) throw new Error("Choisissez deux années différentes.");
    if (
      S.annees_budget.includes(Number(v.cible)) &&
      !confirm(
        `Remplacer le budget ${v.cible}${v.fonds ? " et son fonds de travaux" : ""} par une copie de ${v.source} ?`,
      )
    )
      return;
    await enregistrer(
      "copier_budget",
      {source: Number(v.source), cible: Number(v.cible), hausse: nombre(v.hausse || "0"), fonds: !!v.fonds},
      `Budget ${v.cible} préparé.`,
    );
  });
  brancherCalendrier();
}
