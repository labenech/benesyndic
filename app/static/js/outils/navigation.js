/* Menu, page affichée, et retour à l'écran après un enregistrement. */
import {dire, menu, page} from "./ecran.js";
import {envoyer} from "./serveur.js";
import {h, html} from "./texte.js";
import {message, titre} from "./composants.js";
import {relireEtat, S} from "./etat.js";

export const recharger = async m => {
  await relireEtat();
  await afficher();
  if (m) dire(m);
};

/** Page affichée. */
export let onglet = null;

/** Liste des pages : {nom: {titre, page, rubrique}}. Elle est donnée au démarrage par application.js. */
let PAGES = {};

export const declarerPages = p => {
  PAGES = p;
};

// Les choix faits dans une page (année, filtre…) ne valent que tant qu'on y reste : chaque page dit ici comment les oublier.
const oublis = [];

export const enQuittant = oubli => oublis.push(oubli);

menu.addEventListener("click", e => {
  const l = e.target.closest("a");
  if (!l) return;
  onglet = null;
  if (l.getAttribute("href") === location.hash) afficher();
});

export async function afficher() {
  const [nom, arg] = location.hash.slice(1).split("/"),
    k = PAGES[nom] ? nom : "accueil";
  if (k !== onglet) oublis.forEach(oublier => oublier());
  onglet = k;
  const plusieurs = S.coproprietes.length > 1;
  document.body.dataset.teinte = plusieurs ? (Number(S.copropriete) - 1) % 6 : 0;
  const L = Object.entries(PAGES)
      .filter(([n]) => n !== "soldes" || !S.exercices[S.exercices.length - 1].cloture_le)
      .filter(([n]) => n !== "eau" || S.gestion_eau === "compteurs"),
    z = L.findIndex(([n]) => n === "reglages");
  const lien = ([n, {titre: t, rubrique: g}]) =>
    html`${g && g !== "Paramètres" ? html`<h3>${h(g)}</h3>` : ""}<a
        href="#${n}"
        ${n === k ? ' aria-current="page"' : ""}
        >${h(t)}</a
      >`;
  menu.innerHTML =
    html`<b>BénéSyndic</b><small class="version">Version ${h(S.version)}</small>
      <div class="ouverte">
        <strong>${h(S.parametres.immeuble)}</strong
        ><span>Exercice ${S.exercice.annee}</span
        >${plusieurs ? html`<a href="#coproprietes">Changer de copropriété</a>` : ""}
      </div>` +
    L.slice(0, z).map(lien).join("") +
    (S.parametres.essai
      ? html`<p class="essai">Données fictives<button class="petit" id="fin-essai">Quitter l'essai</button></p>`
      : "") +
    html`<details class="zone" ${L.findIndex(([n]) => n === k) >= z ? " open" : ""}>
      <summary>Paramètres</summary>
      ${L.slice(z).map(lien).join("")}
    </details>`;
  if (S.parametres.essai)
    document.getElementById("fin-essai").addEventListener("click", async () => {
      if (confirm("Effacer l'exemple et revenir au premier écran ?")) {
        try {
          await envoyer("quitter_essai", {});
          location.href = "/";
        } catch (e) {
          dire(e.message, true);
        }
      }
    });
  document.title = `${PAGES[k].titre} | ${S.parametres.immeuble} | BénéSyndic`;
  try {
    await PAGES[k].page(arg);
  } catch (e) {
    page.innerHTML = titre(PAGES[k].titre) + message(h(e.message), "err");
  }
}

/** Comme recharger, sans perdre l'endroit où l'on était dans la page. */
export const rester = async m => {
  const y = scrollY;
  await recharger(m);
  scrollTo(0, y);
};

/** Envoie une modification au serveur, puis redessine la page avec un message. */
export async function enregistrer(nom, donnees, texte) {
  await envoyer(nom, donnees);
  await recharger(texte);
}

/** Comme enregistrer, sans perdre l'endroit où l'on était dans la page. */
export async function enregistrerIci(nom, donnees, texte) {
  await envoyer(nom, donnees);
  await rester(texte);
}
