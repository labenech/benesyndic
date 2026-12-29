/* Page de fiches : un formulaire d'ajout ou de modification, et la liste en dessous. */
import {$, $$, champs, sur} from "../outils/ecran.js";
import {champ, choix, options, tableau} from "../outils/composants.js";
import {enregistrer} from "../outils/navigation.js";
import {h, html} from "../outils/texte.js";

export function fiches(table, cle, liste, cols, entetes, ligne, ajouter) {
  return html`<div class="bloc">
      <h2>${h(ajouter)}</h2>
      <form id="fiche">
        ${cols
          .map(([n, l, x, c]) =>
            x === "zone"
              ? html`<label class="${c || ""}">${h(l)}<textarea name="${n}" rows="3"></textarea></label>`
              : Array.isArray(x)
                ? choix(
                    n,
                    l,
                    options(
                      x.map(v => (Array.isArray(v) ? v : [v, v || "Aucune"])),
                      "",
                    ),
                    "",
                    c,
                  )
                : champ(n, l, "", x || "", c || ""),
          )
          .join("")}<button>Enregistrer</button> <button type="reset" class="second" id="neuf" hidden>Annuler</button>
      </form>
    </div>
    <div class="bloc">
      ${tableau(
        [...entetes, ""],
        liste.map(
          o =>
            html`<tr>
              ${ligne(o)}
              <td class="n"><button class="second petit" data-e="${h(o[cle])}">Modifier</button></td>
            </tr>`,
        ),
        "Aucune fiche.",
      )}
    </div>`;
}

export function brancher(table, cle, liste, cols) {
  let id = null;
  const f = $("#fiche"),
    t = $("h2", f.parentNode),
    base = t.textContent;
  sur("[data-e]", "click", e => {
    const o = liste.find(x => String(x[cle]) === e.dataset.e);
    id = o[cle];
    $$("option[data-ajout]", f).forEach(k => k.remove());
    cols.forEach(([n]) => {
      const x = f.elements[n],
        v = String(o[n] ?? "");
      if (x.tagName === "SELECT" && ![...x.options].some(k => k.value === v)) {
        const k = new Option(v, v);
        k.dataset.ajout = "";
        x.add(k);
      }
      x.value = v;
    }); // une ancienne valeur, hors de la liste proposée, reste telle quelle
    t.textContent = `Modifier : ${o.nom_complet ?? o.nom ?? o.objet ?? o.libelle}`;
    $("#neuf").hidden = false;
    f.scrollIntoView({behavior: "smooth", block: "center"});
  });
  f.addEventListener("reset", () => {
    id = null;
    t.textContent = base;
    $("#neuf").hidden = true;
  });
  sur("#fiche", "submit", async () => {
    await enregistrer("fiche", {table, id, valeurs: champs(f)}, "Fiche enregistrée.");
  });
}
