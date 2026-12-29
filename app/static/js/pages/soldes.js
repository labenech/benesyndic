/* Page « Soldes de départ ». */
import {$, champs, page, sur} from "../outils/ecran.js";
import {S} from "../outils/etat.js";
import {centimes, eur, fr, html} from "../outils/texte.js";
import {champ, message, titre} from "../outils/composants.js";
import {enregistrer} from "../outils/navigation.js";

export function pageSoldes() {
  const ex = S.exercices[S.exercices.length - 1];
  if (ex.cloture_le) {
    page.innerHTML =
      titre("Soldes de départ") +
      message(`L'exercice ${ex.annee} est clôturé : ses soldes de départ ne sont plus modifiables.`);
    return;
  }
  const G = [
    ["Banques et placements", c => c[0] === "5"],
    ["Avances, provisions et fonds de travaux", c => c[0] === "1"],
    ["Copropriétaires", c => S.coproprietaires.some(x => x.compte === c)],
    ["Fournisseurs", c => S.fournisseurs.some(x => x.compte === c)],
    ["Autres comptes", c => /^4[2346789]/.test(c)],
  ];
  const v = n => (S.ouverture[n] ? String(S.ouverture[n] / 100).replace(".", ",") : "");
  page.innerHTML =
    titre(
      "Soldes de départ",
      `Soldes au ${fr(ex.debut)}, d'après les derniers comptes approuvés. Montant positif : argent en banque ou somme due par un copropriétaire. Montant négatif : avances, fonds de travaux, avoir d'un copropriétaire, somme due à un fournisseur.`,
    ) +
    html`<div class="bloc">
      <form id="s">
        ${G.map(([t, f]) => {
          const L = S.comptes.filter(c => f(c.numero));
          return L.length
            ? html`<h2 class="plein">${t}</h2>` +
                L.map(c => champ(c.numero, `${c.numero} ${c.libelle}`, v(c.numero), 'inputmode="decimal"')).join("")
            : "";
        }).join("")}
        <p class="plein" id="ecart"></p>
        <button>Enregistrer les soldes</button>
      </form>
    </div>`;
  const lus = () =>
    Object.fromEntries(
      Object.entries(champs($("#s")))
        .filter(([, x]) => x.trim())
        .map(([k, x]) => [k, centimes(x)]),
    );
  const calc = () => {
    try {
      const e = Object.values(lus()).reduce((a, b) => a + b, 0);
      $("#ecart").textContent = e
        ? `Écart à corriger : ${eur(e)} €. La somme de tous les soldes doit être nulle.`
        : "Les soldes sont équilibrés.";
    } catch (e) {
      $("#ecart").textContent = e.message;
    }
  };
  calc();
  $("#s").addEventListener("input", calc);
  sur("#s", "submit", async () => {
    await enregistrer("soldes", {soldes: lus()}, "Soldes de départ enregistrés.");
  });
}
