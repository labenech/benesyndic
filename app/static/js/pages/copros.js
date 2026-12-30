/* Page « Copropriétaires ». */
import {$, page, sur} from "../outils/ecran.js";
import {brancher, fiches} from "../communs/fiches.js";
import {enQuittant} from "../outils/navigation.js";
import {estActuel, premierExercice, S} from "../outils/etat.js";
import {fr, h, html} from "../outils/texte.js";
import {lienCompte, titre} from "../outils/composants.js";

const OCCUPATIONS = {
  "": "Non renseigné",
  habite: "Habite sur place",
  loue: "Loue ses lots",
  mixte: "Habite et loue",
};

let vueCopros = "actuels";

enQuittant(() => {
  vueCopros = "actuels";
});

export function pageCopros() {
  const T = S.coproprietaires,
    vues = {
      actuels: ["Actuels", T.filter(estActuel)],
      anciens: ["Anciens", T.filter(c => !estActuel(c)).sort((a, b) => b.sortie.localeCompare(a.sortie))],
      tous: ["Tous", T],
    },
    liste = vues[vueCopros][1];
  const civ = ["", "M.", "Mme", "M. et Mme"],
    cols = [
      ["civilite", "Civilité", civ, "court"],
      ["nom", "Nom et prénom", "required"],
      ["civilite2", "Civilité (2e personne)", ["", "M.", "Mme"], "court"],
      ["nom2", "Nom et prénom (2e personne)"],
      ["entree", "Date d'entrée", 'type="date"', "court"],
      ["sortie", "Date de sortie", 'type="date"', "court"],
      ["occupation", "Occupation", Object.entries(OCCUPATIONS)],
      ["adresse1", "Adresse"],
      ["adresse2", "Complément"],
      ["cp", "Code postal", "", "court"],
      ["ville", "Ville"],
      ["email", "Mail principal", 'type="email"'],
      ["telephone", "Téléphone"],
      ["emails", "Mails de publipostage, un par ligne (à défaut : le mail principal)", "zone", "large"],
      ["notes", "Notes", "zone"],
    ];
  page.innerHTML =
    titre("Copropriétaires", "Pour deux personnes, remplissez les deux noms : le courrier portera « M. X et Mme Y ».") +
    html`<div class="ligne vues" role="group" aria-label="Copropriétaires affichés">
      ${Object.entries(vues)
        .map(
          ([k, [t, l]]) =>
            html`<button data-v="${k}" class="${k === vueCopros ? "" : "second"}" aria-pressed="${k === vueCopros}">
              ${t} (${l.length})
            </button>`,
        )
        .join("")}
    </div>` +
    fiches(
      "coproprietaire",
      "numero",
      liste,
      cols,
      ["N°", "Compte", "Nom", "Entrée", "Sortie", "Lots", "Mail principal", "Mails de publipostage", "Téléphone"],
      c =>
        html`<td>${h(c.numero)}</td>
          <td>${lienCompte(c.compte)}</td>
          <td>
            <a href="#comptes/${h(c.compte)}">${h(c.intitule)}</a
            >${c.occupation ? html`<br /><small>${h(OCCUPATIONS[c.occupation])}</small>` : ""}
          </td>
          <td>${c.entree ? fr(c.entree) : c.origine ? `présent en ${premierExercice()}` : ""}</td>
          <td>${fr(c.sortie)}</td>
          <td>${h(c.lots || "aucun")}${c.syndicat ? html`<br /><small>hors appels et votes</small>` : ""}</td>
          <td>${h(c.email)}</td>
          <td>
            ${c.syndicat ? "" : c.emails ? h(c.emails).replace(/\n/g, "<br>") : c.email ? "mail principal" : estActuel(c) ? html`<span class="doit">aucun</span>` : ""}
          </td>
          <td>${h(c.telephone)}</td>`,
      "Nouveau copropriétaire",
    );
  sur("[data-v]", "click", b => {
    vueCopros = b.dataset.v;
    pageCopros();
  });
  brancher("coproprietaire", "numero", liste, cols);
  // Le syndicat des copropriétaires, qui peut posséder un lot, n'habite ni ne loue.
  const occupation = $('[name="occupation"]').closest("label");
  sur("[data-e]", "click", b => {
    occupation.hidden = Boolean(liste.find(c => c.numero === b.dataset.e).syndicat);
  });
  // Un nouveau copropriétaire est supposé entrer aujourd'hui ; la date reste modifiable.
  const e = $('[name="entree"]'),
    neuf = () => {
      occupation.hidden = false;
      e.value = S.aujourdhui;
    };
  neuf();
  $("#fiche").addEventListener("reset", () => setTimeout(neuf));
}
