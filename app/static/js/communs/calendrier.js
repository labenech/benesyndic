/* Calendrier des appels, modifiable depuis les appels, les budgets et les paramètres. Il est propre à chaque année : sans lui, aucun appel sur budget n'est possible. */
import {$, $$, champs, sur} from "../outils/ecran.js";
import {html, MOIS, nb, nombre, pluriel} from "../outils/texte.js";
import {S} from "../outils/etat.js";
import {champ, message} from "../outils/composants.js";
import {enregistrer} from "../outils/navigation.js";

// Calendrier des appels, modifiable depuis les appels, les budgets et les paramètres.
// Le calendrier est propre à chaque année : sans lui, aucun appel sur budget n'est possible.
export const calendrierDe = a =>
  Object.entries(S.calendriers[a] ?? {})
    .map(([m, p]) => ({mois: Number(m), pourcent: p}))
    .filter(e => e.pourcent);

const nombreAppels = n => `${pluriel(n, "appel prévu")} dans l'année`;

export const formCalendrier = a => {
  const C = S.calendriers[a] ?? {},
    defini = calendrierDe(a).length,
    ex = S.exercices.find(x => x.annee === a),
    autres = Object.keys(S.calendriers)
      .map(Number)
      .filter(x => x !== a),
    modele = autres.filter(x => x < a).pop() ?? autres[0];
  if (ex?.cloture_le || a < S.exercices[S.exercices.length - 1].annee)
    return html`<p class="vide">
      ${
        defini
          ? calendrierDe(a)
              .map(e => `${MOIS[e.mois - 1]} : ${nb(e.pourcent)} %`)
              .join(", ")
          : `Le calendrier ${a} n'a pas été conservé.`
      }
    </p>`;
  return html`${defini ? "" : message(html`<strong>Le calendrier des appels ${a} n'est pas défini.</strong> Aucun appel sur budget ne peut être préparé pour cette année.`, "err")}
    ${modele ? html`<p><button class="${defini ? "second petit" : ""}" data-comme="${modele}" data-cal="${a}">Reprendre le calendrier ${modele}</button></p>` : ""}
    <p class="sous" data-nombre="${a}">
      ${nombreAppels(calendrierDe(a).length)}, un par mois dont le pourcentage n'est pas nul.
    </p>
    <form class="ech" data-cal="${a}">
      ${MOIS.map((n, i) => champ(`m${i + 1}`, n, String(C[i + 1] ?? 0).replace(".", ","), 'inputmode="decimal"', "court")).join("")}<button
        ${defini ? "" : 'class="second"'}
      >
        Enregistrer le calendrier ${a}
      </button>
    </form>`;
};

export const brancherCalendrier = () => {
  $$(".ech").forEach(f =>
    f.addEventListener("input", () => {
      let total = 0,
        n = 0;
      for (const x of $$("input", f)) {
        let v = 0;
        try {
          v = nombre(x.value || "0");
        } catch {}
        total += v;
        if (v) n++;
      }
      $(`[data-nombre="${f.dataset.cal}"]`).textContent =
        `${nombreAppels(n)}. Total : ${nb(total)} %${Math.abs(total - 100) < 0.001 ? "" : ", il doit faire 100 %"}.`;
    }),
  );
  sur(".ech", "submit", async f => {
    const v = champs(f),
      a = Number(f.dataset.cal);
    await enregistrer(
      "echeances",
      {annee: a, mois: Object.fromEntries(MOIS.map((_, i) => [i + 1, nombre(v[`m${i + 1}`] || "0")]))},
      `Calendrier ${a} enregistré.`,
    );
  });
  sur("[data-comme]", "click", async b => {
    const a = Number(b.dataset.cal);
    if (calendrierDe(a).length && !confirm(`Remplacer le calendrier ${a} par celui de ${b.dataset.comme} ?`)) return;
    await enregistrer(
      "echeances",
      {annee: a, comme: Number(b.dataset.comme)},
      `Le calendrier ${b.dataset.comme} est repris pour ${a}.`,
    );
  });
};
