/* Tri des tableaux. Un clic sur le titre d'une colonne trie, un second inverse. Les lignes de titre et de total (celles qui ont une classe) ne bougent pas :
   le tri se fait à l'intérieur de chaque groupe. Le choix est gardé tant que l'application reste ouverte.
   Sur « Copropriétaires » et « Fournisseurs », il est gardé d'une fois sur l'autre sur cet ordinateur, écran par écran. */
import {afficher, onglet} from "./navigation.js";
import {choix, options} from "./composants.js";
import {h, html} from "./texte.js";
import {sur} from "./ecran.js";

// Un clic sur le titre d'une colonne trie, un second inverse. Les lignes de titre et de total (celles qui ont une classe) ne bougent pas :
// le tri se fait à l'intérieur de chaque groupe. Le choix est gardé tant que l'application reste ouverte.
// Sur « Copropriétaires » et « Fournisseurs », il est gardé d'une fois sur l'autre sur cet ordinateur, écran par écran.
const TRI_GARDE = ["copros", "tiers"],
  cleTri = id => (TRI_GARDE.includes(id.split("|")[0]) ? `tri-${id.split("|")[0]}` : null);

function triGarde(id) {
  try {
    const [i, sens] = JSON.parse(localStorage.getItem(cleTri(id))) ?? [];
    return Number.isInteger(i) && Math.abs(sens) === 1 && i < id.split("|").length - 1 ? [i, sens] : null;
  } catch {
    return null;
  }
}

const tris = new Map(),
  ordre = new Intl.Collator("fr", {numeric: true, sensitivity: "base"}),
  rangs = new WeakMap();

let dernierRang = 0;

function valeurCase(td, montant) {
  if (!td) return null;
  const champ = td.querySelector("input:not([type=checkbox]),select"),
    t = (
      champ
        ? champ.tagName === "SELECT"
          ? (champ.selectedOptions[0]?.textContent ?? "")
          : champ.value
        : [...td.childNodes]
            .filter(x => x.nodeName !== "BUTTON")
            .map(x => x.textContent)
            .join(" ")
    ).trim();
  const j = /^(\d\d)\/(\d\d)\/(\d{4})/.exec(t),
    n = /^[-−]?\d[\d\s\u202f\u00a0]*(,\d+)?(?=\s*[€%]?(\D|$))/.exec(t);
  if (!t) return null;
  if (j) return `${j[3]}-${j[2]}-${j[1]}`;
  return montant && n
    ? Number(
        n[0]
          .replace("−", "-")
          .replace(/[\s\u202f\u00a0]/g, "")
          .replace(",", "."),
      )
    : t;
}

function trierTableau(t, col, sens) {
  const th = t.tHead.rows[0].cells[col],
    montant = th.classList.contains("n");
  // Une ligne de titre peut couvrir plusieurs colonnes, pas une ligne d'opération : le rang de la case suffit.
  const cle = tr => valeurCase(tr.cells[col], montant);
  let bloc = [];
  const ranger = avant => {
    const L = bloc.map(g => ({g, v: cle(g[0]), i: rangs.get(g[0])}));
    L.sort((a, b) =>
      a.v === null || b.v === null
        ? (a.v === null) - (b.v === null) || a.i - b.i
        : sens * (typeof a.v === "number" && typeof b.v === "number" ? a.v - b.v : ordre.compare(a.v, b.v)) ||
          a.i - b.i,
    );
    L.forEach(({g}) => g.forEach(tr => t.tBodies[0].insertBefore(tr, avant)));
    bloc = [];
  };
  for (const tr of [...t.tBodies[0].rows]) {
    if (!rangs.has(tr)) rangs.set(tr, ++dernierRang);
    if (tr.className === "part" && bloc.length)
      bloc.at(-1).push(tr); // suite de la ligne précédente
    else if (tr.className) ranger(tr);
    else bloc.push([tr]);
  }
  ranger(null);
  marquerTri(t, col, sens);
  t.classList.toggle("hors-date", t.classList.contains("dates"));
}

const marquerTri = (t, col, sens) =>
  [...t.tHead.rows[0].cells].forEach((th, i) =>
    i === col ? th.setAttribute("aria-sort", sens > 0 ? "ascending" : "descending") : th.removeAttribute("aria-sort"),
  );

function equiperTri(t) {
  const T = [...t.tHead.rows[0].cells],
    noms = T.map(x => x.textContent),
    id = `${onglet}|${noms.join("|")}`,
    dates = t.classList.contains("dates");
  t.dataset.equipe = "1";
  if (noms.filter(Boolean).length < 3) return; // un petit bilan se lit dans son ordre
  T.forEach((th, i) => {
    if (!noms[i]) return;
    th.innerHTML = html`<button type="button" class="titre-tri" title="Trier par ${h(noms[i])}">
      ${th.innerHTML}
    </button>`;
    th.firstChild.addEventListener("click", () => {
      const sens = th.getAttribute("aria-sort") === "ascending" ? -1 : 1;
      if (dates && i === 0) {
        tris.delete(id);
        changerOrdre(sens > 0 ? "asc" : "desc");
        return;
      } // l'ordre des dates vaut aussi pour l'impression
      tris.set(id, [i, sens]);
      if (cleTri(id))
        try {
          localStorage.setItem(cleTri(id), JSON.stringify([i, sens]));
        } catch {
          /* stockage refusé par le navigateur */
        }
      trierTableau(t, i, sens);
    });
  });
  if (cleTri(id) && !tris.has(id) && triGarde(id)) tris.set(id, triGarde(id));
  if (tris.has(id)) trierTableau(t, ...tris.get(id));
  else if (dates) marquerTri(t, 0, tri === "desc" ? -1 : 1);
}

new MutationObserver(L =>
  L.forEach(m =>
    m.addedNodes.forEach(n => {
      if (n.nodeType === 1)
        (n.matches("table.tri") ? [n] : [...n.querySelectorAll("table.tri")]).forEach(t => {
          if (!t.dataset.equipe) equiperTri(t);
        });
    }),
  ),
).observe(document.body, {childList: true, subtree: true});

// Ordre des dates dans les états comptables : un choix d'affichage, gardé d'une fois sur l'autre sur cet ordinateur.
export let tri = "asc";

try {
  tri = localStorage.getItem("tri") === "desc" ? "desc" : "asc";
} catch {
  /* stockage refusé par le navigateur */
}

export const ranger = L => (tri === "desc" ? [...L].reverse() : L);

export const choixTri = () =>
  choix(
    "tri",
    "Ordre des dates",
    options(
      [
        ["asc", "Croissant"],
        ["desc", "Décroissant"],
      ],
      tri,
    ),
    "",
    "court",
  );

const changerOrdre = v => {
  tri = v;
  try {
    localStorage.setItem("tri", tri);
  } catch {
    /* idem */
  }
  return afficher();
};

export const brancherTri = () =>
  sur('[name="tri"]', "change", e => {
    [...tris.keys()].filter(k => k.startsWith(`${onglet}|Date|`)).forEach(k => tris.delete(k));
    return changerOrdre(e.value);
  });
