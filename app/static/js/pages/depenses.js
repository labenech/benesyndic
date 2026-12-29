/* Page « Relevé des dépenses », avec le suivi de la TVA. */
import {$, $$, champs, page, sur} from "../outils/ecran.js";
import {CONFIRMER_TVA, lireTva} from "../communs/tva.js";
import {afficher, enQuittant, enregistrer} from "../outils/navigation.js";
import {brancherPdf, pdfPiece} from "../communs/ecriture.js";
import {brancherTri, choixTri, ranger, tri} from "../outils/tri.js";
import {choix, lien, lienCompte, options, tableau, tdMontant, tdMontantOuVide, titre} from "../outils/composants.js";
import {envoyer, lire} from "../outils/serveur.js";
import {eur, fr, h, html, pluriel} from "../outils/texte.js";
import {nomCompte, nomCopro, oAnnees, S} from "../outils/etat.js";
import {ouvrirEnvoi} from "../communs/envoi.js";
import {suivrePeriode} from "../communs/periode.js";

let anDep = null,
  aCompleter = false;

enQuittant(() => {
  anDep = null;
  aCompleter = false;
});

suivrePeriode("depenses", () => S.exercices.find(x => x.annee === Number(anDep)));

function blocChoix({an, a, R}) {
  return html`<div class="bloc">
    <div class="ligne">
      ${an.includes(a - 1) ? html`<button class="second" data-an="${a - 1}">← ${a - 1}</button>` : ""}
      ${choix("an", "Exercice", oAnnees(a), "", "court")}${an.includes(a + 1) ? html`<button class="second" data-an="${a + 1}">${a + 1} →</button>` : ""}
      ${choixTri()}
      ${lien("Imprimer", "depenses", {annee: a, tri})}${R.suivi ? html`<label class="case"><input type="checkbox" id="acomp" ${aCompleter ? "checked" : ""} />Seulement la TVA à compléter</label>` : ""}
    </div>
  </div>`;
}

function blocDepenses({R, L, a}) {
  return html`<div class="bloc">
    ${R.suivi ? html`<p class="sous">Dans la colonne TVA, tapez un montant (12,50), un taux (20 %) ou 0 si la dépense est sans TVA, d'après la facture. La valeur est enregistrée quand vous quittez la case.</p>` : R.manquantes ? html`<p class="sous">Une case vide dans la colonne TVA veut dire que la TVA n'est pas renseignée. Pour la saisir, activez le suivi en bas de page.</p>` : ""}${tableau(["Date", "Libellé", "Fournisseur", ">Dépenses TTC", ">Dont récupérable", ">Dont TVA"], L, `Aucune dépense en ${a}.`, "tri dates")}
  </div>`;
}

function blocSuivi({an, a}) {
  return html`<div class="bloc">
    <h2>Suivi de la TVA</h2>
    <p class="sous">
      Utile si des copropriétaires assujettis récupèrent la TVA. La comptabilité reste en TTC : la TVA s'ajoute
      seulement à ce relevé et au relevé de charges de chacun.
    </p>
    <form id="suivi">
      ${choix(
        "tva_depuis",
        "Suivre la TVA à partir de l'exercice",
        options(
          [...new Set([S.exercices[0].annee + 1, ...an, Number(S.parametres.tva_depuis) || a])]
            .sort((x, y) => y - x)
            .map(x => [x, x]),
          S.parametres.tva_depuis,
          "Ne pas suivre la TVA",
        ),
        "",
        "court",
      )}<button class="second">Enregistrer</button>
    </form>
  </div>`;
}

export async function pageDepenses(arg) {
  const a = (anDep ??= Number(arg) || S.exercice.annee),
    R = await lire("depenses", {annee: a}),
    E = R.ecritures,
    an = S.exercices.map(e => e.annee),
    L = [];
  const nomCle = k => S.cles.find(c => c.id === k)?.libelle ?? "Sans clé",
    T = es => es.reduce((s, e) => s + e.debit - e.credit, 0),
    recup = es => es.reduce((s, e) => s + Math.round(((e.debit - e.credit) * e.recuperable) / 100), 0);
  // Sans suivi de la TVA, la colonne ne montre que ce qui est connu : une case vide veut dire « non renseignée ».
  const connue = es => !es.some(e => R.tva[e.id] === null || (R.manquantes && e.transfert)),
    tvaDe = es => (connue(es) ? eur(es.reduce((s, e) => s + R.tva[e.id], 0)) : "");
  const total = (t, es, plus = "", classe = "total") =>
    html`<tr class="${classe}">
      ${t}${tdMontant(T(es))}${tdMontantOuVide(recup(es))}
      <td class="n">${R.suivi ? html`${plus}<span data-tot="${es.map(e => e.id).join(",")}"></span>` : tvaDe(es)}</td>
    </tr>`;
  for (const k of [...new Set(E.map(e => e.cle))]) {
    const K = E.filter(e => e.cle === k);
    L.push(
      html`<tr class="titre">
        <td colspan="6">${h(nomCle(k))}</td>
      </tr>`,
    );
    for (const c of [...new Set(K.map(e => e.compte))]) {
      const C = K.filter(e => e.compte === c),
        saisie = C.filter(e => !e.transfert);
      L.push(
        html`<tr class="compte">
          <td colspan="6">${lienCompte(c)} ${h(nomCompte(c))}</td>
        </tr>`,
        ...ranger(C).map(
          e =>
            html`<tr data-ligne="${e.transfert ? "" : e.id}">
              <td>${fr(e.date)}</td>
              <td>${h(e.libelle)}</td>
              <td>
                ${h(e.contrepartie.startsWith("40") ? nomCompte(e.contrepartie) : "")}
                ${e.transfert ? "" : pdfPiece(R, e)}
              </td>
              ${tdMontant(e.debit - e.credit)}${tdMontantOuVide(Math.round(((e.debit - e.credit) * e.recuperable) / 100))}
              <td class="n">
                ${!R.suivi ? tvaDe([e]) : e.transfert ? html`<span data-tot="${e.id}"></span>` : html`<input data-tva="${e.id}" aria-label="TVA de ${h(e.libelle)}" placeholder="à compléter" value="${e.tva === null ? "" : h(eur(e.tva))}" />`}
              </td>
            </tr>`,
        ),
        total(
          html`<td></td>
            <td colspan="2">Total du compte ${h(c)}</td>`,
          C,
          saisie.length
            ? html`<button class="second petit" data-zero="${saisie.map(e => e.id).join(",")}">
                Lignes vides : sans TVA
              </button> `
            : "",
        ),
      );
    }
    L.push(total(html`<td colspan="3">Total de la clé</td>`, K));
  }
  if (E.length) L.push(total(html`<td colspan="3">Total de l'immeuble</td>`, E, "", "general"));
  const vue = {an, a, R, L};
  page.innerHTML = [
    titre("Relevé des dépenses", "Toutes les dépenses de l'exercice, par clé de répartition et par compte."),
    blocChoix(vue),
    R.suivi ? html`<div class="info" id="reste"></div>` : "",
    blocDepenses(vue),
    R.suivi
      ? html`<div class="bloc">
          <h2>Part de TVA de chaque copropriétaire</h2>
          <div id="parts"></div>
        </div>`
      : "",
    blocSuivi(vue),
  ].join("");
  const bilan = r => {
    $$("[data-tot]").forEach(x => {
      x.textContent = eur(x.dataset.tot.split(",").reduce((s, i) => s + (r.tva[i] ?? 0), 0));
    });
    $$("[data-zero]").forEach(b => {
      b.hidden = b.dataset.zero.split(",").every(i => r.tva[i] !== null);
    });
    $("#reste").className = r.manquantes ? "info" : "info ok";
    $("#reste").innerHTML = html`<p>
      ${r.manquantes ? `TVA à compléter pour ${pluriel(r.manquantes, "dépense")}. Les totaux de TVA sont provisoires.` : "La TVA est renseignée pour toutes les dépenses."}
    </p>`;
    $("#parts").innerHTML = r.probleme
      ? html`<p class="vide">${h(r.probleme)}</p>`
      : `${r.exercice.cloture_le ? "" : html`<p class="sous">Calcul provisoire jusqu'à la clôture de ${a}. ${r.avertissements.map(h).join(" ")}</p>`}${tableau(
          ["Copropriétaire", ">Charges TTC", ">Dont TVA", ""],
          r.copros.map(
            c =>
              html`<tr>
                <td>${h(nomCopro(c.numero))}</td>
                ${tdMontant(c.montant)}${tdMontant(c.tva)}
                <td class="n">
                  ${lien("Voir le relevé", "tva", {annee: a, copro: c.numero}, "second petit")}
                  <button class="second petit" data-envoi="${h(c.numero)}">Envoyer par mail</button>
                </td>
              </tr>`,
          ),
        )}`;
    sur("[data-envoi]", "click", e => ouvrirEnvoi({genre: "tva", annee: a}, [e.dataset.envoi]));
  };
  const enregistrerTva = async lignes => {
    await envoyer("tva", {lignes});
    lignes.forEach(l => {
      E.find(e => e.id === l.id).tva = l.tva;
      $(`[data-tva="${l.id}"]`).value = l.tva === null ? "" : eur(l.tva);
    });
    bilan(await lire("depenses", {annee: a}));
  };
  const filtrer = () => {
    $$("[data-ligne]").forEach(x => {
      x.hidden = aCompleter && E.find(e => String(e.id) === x.dataset.ligne)?.tva !== null;
    });
  };
  brancherTri();
  brancherPdf(async () => {
    const y = scrollY;
    await afficher();
    scrollTo(0, y);
  });
  if (R.suivi) {
    bilan(R);
    filtrer();
  }
  sur('[name="an"]', "change", e => {
    anDep = Number(e.value);
    return afficher();
  });
  sur("[data-an]", "click", e => {
    anDep = Number(e.dataset.an);
    return afficher();
  });
  sur("#acomp", "change", e => {
    aCompleter = e.checked;
    filtrer();
  });
  sur("[data-tva]", "change", async e => {
    const l = E.find(x => x.id === Number(e.dataset.tva));
    try {
      const tva = lireTva(e.value, l.debit - l.credit);
      if (tva * 6 > Math.abs(l.debit - l.credit) + 6 && !confirm(CONFIRMER_TVA)) {
        e.value = l.tva === null ? "" : eur(l.tva);
        return;
      }
      await enregistrerTva([{id: l.id, tva}]);
    } catch (er) {
      e.value = l.tva === null ? "" : eur(l.tva);
      throw er;
    }
  });
  sur("[data-zero]", "click", async e => {
    const V = e.dataset.zero
      .split(",")
      .map(Number)
      .filter(i => E.find(x => x.id === i).tva === null);
    if (!V.length) throw new Error("Aucune ligne vide.");
    if (confirm(`Marquer ${pluriel(V.length, "dépense")} comme étant sans TVA ?`))
      await enregistrerTva(V.map(id => ({id, tva: 0})));
  });
  sur("#suivi", "submit", async f => {
    await enregistrer("parametres", {valeurs: champs(f)}, "Suivi de la TVA enregistré.");
  });
}
