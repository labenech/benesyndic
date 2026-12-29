/* Une écriture, où qu'elle soit affichée : la modifier, joindre ou retirer son PDF. */
import {$, champs, dire, fenetre, page, sur} from "../outils/ecran.js";
import {C, envoyer, lire} from "../outils/serveur.js";
import {champ, choix, tableau, tdMontantOuVide} from "../outils/composants.js";
import {enBase64} from "../outils/fichiers.js";
import {fr, h, html} from "../outils/texte.js";
import {nomCle, nomCompte, oCles, S} from "../outils/etat.js";
import {rester} from "../outils/navigation.js";

// Un même bouton ouvre toute écriture, où qu'elle soit affichée.
export const btnEcriture = e =>
  html`<button class="second petit" data-ecriture="${e.id}" aria-label="Modifier ${h(e.libelle)}">Modifier</button>`;

page.addEventListener("click", async x => {
  const b = x.target.closest("[data-ecriture]");
  if (!b) return;
  try {
    ouvrirEcriture(await lire("piece", {ecriture: b.dataset.ecriture}));
  } catch (e) {
    dire(e.message, true);
  }
});

function ouvrirEcriture(R) {
  const e = R.ecriture,
    an = d => S.exercices.find(x => x.debut <= d && d <= x.fin)?.annee;
  const w = fenetre(
    html`<h2>${fr(e.date)}, ${h(e.libelle)}</h2>
      ${tableau(
        ["Compte", "Intitulé", "Libellé", "Clé", ">Débit", ">Crédit"],
        R.lignes.map(
          l =>
            html`<tr>
              <td>${h(l.compte)}</td>
              <td>${h(nomCompte(l.compte))}</td>
              <td>${h(l.libelle)}</td>
              <td>${h(nomCle(l.cle))}</td>
              ${tdMontantOuVide(l.debit)}${tdMontantOuVide(l.credit)}
            </tr>`,
        ),
        "",
        "fixe",
      )}
      ${
        R.refus
          ? html`<div class="info suite"><p>${h(R.refus)}</p></div>
              <div class="actions"><button type="button" class="second" data-fermer>Fermer</button></div>`
          : html`<form class="suite">
              ${champ("date", "Date", e.date, 'type="date" required', "court")}
              ${champ("libelle", "Libellé", e.libelle, 'required maxlength="200"', "large")}
              ${champ("reference", "N° de pièce ou de chèque", e.reference ?? "")}${R.cle_modifiable ? choix("cle", "Clé de répartition", oCles(e.cle)) : ""}
              <p class="sous plein">
                ${R.rapprochee ? "Le rapprochement avec la banque est gardé. " : ""}Les montants ne changent pas. Pour
                corriger un montant, supprimez l'écriture et saisissez-la de nouveau.
              </p>
              <div class="actions plein">
                <button>Enregistrer</button><button type="button" class="second" data-fermer>Fermer</button
                ><button type="button" class="danger" data-supprimer>Supprimer l'écriture</button>
              </div>
            </form>`
      }`,
  );
  const faire = async (nom, d, m) => {
    try {
      await envoyer(nom, d);
      w.close();
      await rester(m);
    } catch (er) {
      w.close();
      dire(er.message, true);
    }
  };
  $("[data-supprimer]", w)?.addEventListener("click", () => {
    if (confirm(`Supprimer « ${e.libelle} » ? Toutes les lignes de cette pièce seront retirées.`))
      faire("supprimer_piece", {piece: e.piece}, "Pièce supprimée.");
  });
  $("form", w)?.addEventListener("submit", x => {
    x.preventDefault();
    const v = champs(x.target);
    if (
      an(v.date) !== an(e.date) &&
      !confirm(`L'écriture passera de l'exercice ${an(e.date)} à l'exercice ${an(v.date) ?? "inconnu"}. Continuer ?`)
    )
      return;
    faire("modifier_piece", {...v, ecriture: e.id}, "Écriture modifiée.");
  });
}

export const lienFacture = (R, piece) =>
  R.factures[piece] ? html`<a href="${C}/facture/${R.factures[piece]}" target="_blank" rel="noopener">Facture</a>` : "";

// PDF d'une écriture déjà saisie : l'ouvrir, le joindre ou le retirer. Les écritures ne changent pas.
export const pdfPiece = (R, e) =>
  R.factures[e.piece]
    ? html`${lienFacture(R, e.piece)}
        <button
          class="second petit"
          data-pdf-retirer="${e.piece}"
          data-l="${h(e.libelle)}"
          title="Retirer le PDF de cette écriture"
          aria-label="Retirer le PDF de ${h(e.libelle)}"
        >
          ×
        </button>`
    : e.piece
      ? html`<button class="second petit" data-pdf-joindre="${e.piece}" data-l="${h(e.libelle)}">
          Joindre le PDF
        </button>`
      : "";

export function brancherPdf(suite) {
  sur("[data-pdf-joindre]", "click", e => {
    const x = document.createElement("input");
    x.type = "file";
    x.accept = ".pdf";
    x.addEventListener("change", async () => {
      const f = x.files[0];
      if (!f || !confirm(`Joindre « ${f.name} » à l'écriture « ${e.dataset.l} » ?`)) return;
      try {
        await envoyer("facture_joindre", {
          piece: Number(e.dataset.pdfJoindre),
          nom: f.name,
          contenu: await enBase64(f),
        });
        await suite();
        dire("PDF joint à l'écriture.");
      } catch (er) {
        dire(er.message, true);
      }
    });
    x.click();
  });
  sur("[data-pdf-retirer]", "click", async e => {
    if (
      confirm(
        `Retirer le PDF de « ${e.dataset.l} » ? L'écriture reste, et le fichier reste dans le dossier des factures.`,
      )
    ) {
      await envoyer("facture_retirer", {piece: Number(e.dataset.pdfRetirer)});
      await suite();
      dire("PDF retiré de l'écriture.");
    }
  });
}
