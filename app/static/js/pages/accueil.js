/* Page « Tableau de bord ». */
import {S} from "../outils/etat.js";
import {enregistrer} from "../outils/navigation.js";
import {eur, fr, h, html, pluriel} from "../outils/texte.js";
import {message, tableau, titre} from "../outils/composants.js";
import {page, sur} from "../outils/ecran.js";

// Étapes qui manquent encore à une copropriété neuve.
function etapes() {
  const E = [
    ["copros", "Ajoutez les copropriétaires", S.coproprietaires.length],
    ["lots", "Ajoutez les lots et leurs tantièmes", S.tantiemes.length],
    ["budget", "Saisissez le budget voté", S.budget_annuel],
    ["soldes", "Indiquez les soldes de départ (banque, avances, copropriétaires)", S.ecritures],
  ];
  return E.every(e => e[2])
    ? ""
    : html`<div class="bloc">
        <h2>Pour démarrer</h2>
        <ol>
          ${E.map(([p, t, fait]) => html`<li>${fait ? `${t} : fait` : html`<a href="#${p}">${t}</a>`}</li>`).join("")}
        </ol>
        <p class="vide">
          Vérifiez aussi <a href="#reglages">vos coordonnées, l'IBAN et l'enveloppe</a> avant le premier courrier.
        </p>
      </div>`;
}

function chiffresCles({du, doit}) {
  return html`<div class="grille">
    ${S.banques.map(b => html`<div class="chiffre"><span>${h(b.libelle)}</span><strong>${eur(b.solde)} €</strong></div>`).join("")}
    <div class="chiffre">
      <span>Dû par les copropriétaires</span><strong>${eur(du)} €</strong
      ><small>${pluriel(doit.length, "compte débiteur")}</small>
    </div>
    <div class="chiffre">
      <span>Dépenses ${S.exercice.annee}</span><strong>${eur(S.depenses)} €</strong
      ><small>Budget : ${eur(S.budget_annuel)} €</small>
    </div>
    ${S.fonds.map(f => html`<div class="chiffre"><span>${h(f.libelle)}</span><strong>${eur(f.solde)} €</strong></div>`).join("")}
  </div>`;
}

function blocComptes() {
  return html`<div class="bloc">
    <h2>Comptes des copropriétaires</h2>
    ${tableau(
      ["Copropriétaire", "Lots", ">Solde", ""],
      S.coproprietaires
        .filter(c => c.lots || c.solde)
        .map(
          c =>
            html`<tr>
              <td>${h(c.nom_complet)}</td>
              <td>${h(c.lots || "aucun")}</td>
              <td class="n ${c.solde > 0 ? "doit" : ""}">
                ${eur(c.solde)} ${c.solde > 0 ? "à payer" : c.solde < 0 ? "en sa faveur" : ""}
              </td>
              <td class="n"><a href="#comptes/${h(c.compte)}">Voir le compte</a></td>
            </tr>`,
        ),
    )}
  </div>`;
}

export function pageAccueil() {
  const doit = S.coproprietaires.filter(c => c.solde > 0),
    du = doit.reduce((s, c) => s + c.solde, 0),
    fini = S.aujourdhui > S.exercice.fin;
  const vue = {du, doit};
  page.innerHTML = [
    titre("Tableau de bord", `Situation au ${fr(S.situation)}`),
    S.avis.map(x => message(h(x))).join(""),
    S.secours
      ? html`<div class="info ligne">
          <p>${h(S.secours)}</p>
          <a class="bouton second petit" href="#extranet">Extranet</a>
        </div>`
      : "",
    S.situation > S.aujourdhui
      ? message(
          html`Le dernier exercice a été clôturé avant sa fin. Les soldes comprennent déjà la répartition, datée du
            ${fr(S.situation)}. Datez les nouvelles opérations du ${fr(S.exercice.debut)} ou après. S'il manque une
            opération, <a href="#cloture">annulez la clôture</a>, saisissez-la, puis clôturez de nouveau.`,
        )
      : "",
    fini
      ? message(
          html`L'exercice ${S.exercice.annee} est terminé. Saisissez les dernières factures, puis faites la
            <a href="#cloture">répartition</a
            >.${S.manque_eau ? html`<br /><b>Il manque la répartition de l'eau</b> : ${h(S.manque_eau)}. Faites-la avant la répartition des charges, dans <a href="#eau">Relevés d'eau</a>.` : ""}`,
        )
      : "",
    S.ancien_lanceur
      ? html`<div class="info ligne">
          <p>
            L'ancien fichier « Lancer Syndic.bat » est encore dans le dossier de l'application. Il est remplacé par «
            Lancer BeneSyndic.bat ». Si vous avez un raccourci sur le Bureau, refaites-le d'abord vers le nouveau
            fichier.
          </p>
          <button class="second petit" id="lanceur">Retirer l'ancien fichier</button>
        </div>`
      : "",
    etapes(),
    chiffresCles(vue),
    S.depenses === 0
      ? message(
          html`Aucune dépense n'est enregistrée pour ${S.exercice.annee}. Pensez à
            <a href="#saisie">saisir les factures</a>.`,
        )
      : "",
    blocComptes(),
  ].join("");
  sur("#lanceur", "click", async () => {
    if (confirm("Retirer « Lancer Syndic.bat » ? Un raccourci vers ce fichier ne fonctionnera plus.")) {
      await enregistrer("retirer_ancien_lanceur", {}, "Ancien fichier retiré. Utilisez « Lancer BeneSyndic.bat ».");
    }
  });
}
