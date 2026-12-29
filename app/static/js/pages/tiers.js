/* Page « Fournisseurs ». */
import {S} from "../outils/etat.js";
import {brancher, fiches} from "../communs/fiches.js";
import {h, html} from "../outils/texte.js";
import {lienCompte, tdMontantOuVide, titre} from "../outils/composants.js";
import {page} from "../outils/ecran.js";

export function pageTiers() {
  const cols = [
    ["nom", "Nom", "required"],
    ["adresse", "Adresse"],
    ["cp", "Code postal", "", "court"],
    ["ville", "Ville"],
    ["telephone", "Téléphone"],
    ["email", "Mail", 'type="email"'],
  ];
  page.innerHTML =
    titre("Fournisseurs") +
    fiches(
      "fournisseur",
      "numero",
      S.fournisseurs,
      cols,
      ["Compte", "Nom", "Ville", "Téléphone", ">Reste à payer"],
      f =>
        html`<td>${lienCompte(f.compte)}</td>
          <td><a href="#comptes/${h(f.compte)}">${h(f.nom)}</a></td>
          <td>${h(f.ville)}</td>
          <td>${h(f.telephone)}</td>
          ${tdMontantOuVide(f.solde)}`,
      "Nouveau fournisseur",
    );
  brancher("fournisseur", "numero", S.fournisseurs, cols);
}
