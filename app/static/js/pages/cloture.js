/* Page « Répartition et clôture ». */
import {$, $$, champs, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant, enregistrer, enregistrerIci} from "../outils/navigation.js";
import {brut, centimes, eur, fr, h, html} from "../outils/texte.js";
import {champ, choix, lien, message, tableau, tdMontant, tdMontantOuVide, titre} from "../outils/composants.js";
import {envoyer, lire} from "../outils/serveur.js";
import {montrerEtapes} from "../communs/courriers.js";
import {nomCle, nomCompte, oAnnees, S} from "../outils/etat.js";
import {ouvrirEnvoi} from "../communs/envoi.js";
import {secoursApresCloture} from "../communs/secours.js";

let anRep = null;

enQuittant(() => {
  anRep = null;
});

// Arrondis : petits écarts sans explication, soldés avant la répartition pour ne plus passer d'une année à l'autre.
function blocArrondis(A) {
  if (!A || (!A.possible && !A.faites.length)) return "";
  const nom = c => `${h(c.compte)} ${h(c.libelle)}`,
    sens = v => `${eur(Math.abs(v))} ${v > 0 ? "débiteur" : "créditeur"}`,
    reste = A.desequilibre || A.comptes.some(c => c.propose);
  if (A.faites.length)
    return html`<div class="bloc">
      <h2>Arrondis soldés</h2>
      ${reste ? message(`Les comptes ont changé depuis. Annulez ces écritures, puis validez-les à nouveau.`) : ""}${tableArrondis(A.faites, A)}${A.possible ? html`<div class="actions"><button class="danger" id="arr-ann">Annuler ces écritures</button></div>` : ""}
    </div>`;
  const grand = A.trop_grand
    ? message(
        html`L'écart entre débits et crédits est de ${eur(A.trop_grand)} €. Il dépasse le seuil : ce n'est pas un
          arrondi. Regardez d'abord le <a href="#controle">contrôle des exercices</a>.`,
      )
    : "";
  const L = [
    ...(A.desequilibre
      ? [
          html`<tr>
            <td><input type="checkbox" value="" aria-label="Écart entre débits et crédits" checked /></td>
            <td>Écart entre débits et crédits, venu des années précédentes</td>
            <td class="n">${sens(A.desequilibre)}</td>
          </tr>`,
        ]
      : []),
    ...A.comptes.map(
      c =>
        html`<tr>
          <td>
            <input type="checkbox" value="${h(c.compte)}" aria-label="Solder ${nom(c)}" ${c.propose ? "checked" : ""} />
          </td>
          <td>
            ${nom(c)}${c.propose ? (A.desequilibre ? html`<br /><small>solde après la ligne du dessus</small>` : "") : html`<br /><small>peut être une vraie somme due : à vérifier avant de cocher</small>`}
          </td>
          <td class="n">${sens(c.solde)}</td>
        </tr>`,
    ),
  ];
  return html`<div class="bloc" id="arrondis">
    <h2>Arrondis à solder</h2>
    ${grand}${
      L.length
        ? html`<p class="sous">
              Petits écarts trouvés au ${fr(S.exercices.find(e => e.annee === A.annee).fin)}. Les solder maintenant
              évite de les garder d'année en année.
            </p>
            ${tableau(["", "Écart", ">Montant (€)"], L)}
            <div class="actions"><button class="second" id="arr-voir">Afficher les écritures</button></div>
            <div id="arr-ecr"></div>`
        : html`<p class="vide">Aucun arrondi à solder.</p>`
    }
    <details>
      <summary>Seuil : ${eur(A.seuil)} € par compte</summary>
      <form id="arr-seuil">
        ${champ("seuil", "Au plus, par compte (€)", brut(A.seuil), 'inputmode="decimal" required', "court")}<button
          class="second"
        >
          Enregistrer
        </button>
      </form>
    </details>
  </div>`;
}

const tableArrondis = (L, A) =>
  tableau(
    ["Date", "Compte", "Clé", "Libellé", ">Débit (€)", ">Crédit (€)"],
    L.map(
      e =>
        html`<tr>
          <td>${fr(e.date ?? S.exercices.find(x => x.annee === A.annee).fin)}</td>
          <td>${h(e.compte)} ${h(nomCompte(e.compte))}</td>
          <td>${h(e.cle ? nomCle(e.cle) : "")}</td>
          <td>${h(e.libelle)}</td>
          ${tdMontantOuVide(e.debit)}${tdMontantOuVide(e.credit)}
        </tr>`,
    ),
  );

function brancherArrondis(A) {
  const choisis = () => $$("#arrondis input[type=checkbox]:checked").map(x => x.value),
    annee = A?.annee;
  $$("#arrondis input[type=checkbox]").forEach(x =>
    x.addEventListener("change", () => {
      $("#arr-ecr").innerHTML = "";
    }),
  );
  sur("#arr-voir", "click", async () => {
    const comptes = choisis();
    if (!comptes.length) throw new Error("Cochez au moins un écart.");
    const {ecritures: L} = await envoyer("arrondis_apercu", {annee, comptes});
    $("#arr-ecr").innerHTML = html`<br />${tableArrondis(L, A)}
      <p class="sous suite">
        ${comptes.includes("") ? "La première ligne n'a pas de contrepartie : elle compense des lignes anciennes qui n'en avaient pas non plus. " : ""}Rien
        n'est encore enregistré. Ces écritures sont comprises dans la répartition, et s'annulent jusqu'à la clôture.
      </p>
      <div class="actions"><button id="arr-ok">Valider ces écritures</button></div>`;
    sur("#arr-ok", "click", async () => {
      await enregistrerIci("arrondis", {annee, comptes}, "Arrondis soldés.");
    });
  });
  sur("#arr-ann", "click", async () => {
    if (confirm("Annuler les écritures d'arrondi ?")) {
      await enregistrerIci("arrondis_annuler", {annee}, "Écritures d'arrondi annulées.");
    }
  });
  sur("#arr-seuil", "submit", async f => {
    await enregistrerIci("arrondis_seuil", {seuil: centimes(champs(f).seuil)}, "Seuil enregistré.");
  });
}

export async function pageCloture() {
  const a = (anRep ??= S.exercice.annee),
    R = await lire("repartition", {annee: a}),
    fini = S.aujourdhui > (R.fin ?? "");
  let c = html`<div class="bloc">
    <h2>Comptes de l'exercice</h2>
    <div class="ligne">
      ${choix("an", "Exercice", oAnnees(a), "", "court")}
      ${lien("Relevé des dépenses", "depenses", {annee: a})}${[1, 2, 3, 4, 5].map(n => lien(`Annexe ${n}`, "annexe", {numero: n, annee: a})).join("")}<button
        class="second"
        id="tous"
      >
        Envoyer ces comptes par mail
      </button>
    </div>
    ${R.annexes.length ? message(`<b>Annexes comptables :</b> ${R.annexes.map(h).join("<br>")}`) : message("Annexes comptables : les totaux concordent.", "ok")}
  </div>`;
  if (R.ancienne)
    c += message(`L'exercice ${a} vient de la reprise. Ses courriers de répartition sont dans vos archives PDF.`, "ok");
  else {
    c += R.problemes.map(p => message(h(p), "err")).join("") + R.avertissements.map(p => message(h(p))).join("");
    c += blocArrondis(R.arrondis);
    c += html`<div class="bloc">
      <h2>
        ${R.cloture_le ? `Répartition des charges ${a}, clôturée le ${fr(R.cloture_le)}` : html`Répartition des charges ${a} <small>pas encore clôturée</small>`}
      </h2>
      ${tableau(
        ["Copropriétaire", ">Solde avant", ">Provisions annulées", ">Charges", ">Solde après"],
        [
          ...R.copros.map(
            x =>
              html`<tr>
                <td>${h(x.nom)}</td>
                ${tdMontant(x.solde_avant)}${tdMontant(-x.appele)}${tdMontant(x.charges)}
                <td class="n ${x.solde_apres > 0 ? "doit" : ""}">${eur(x.solde_apres)}</td>
              </tr>`,
          ),
          html`<tr class="total">
            <td>Total</td>
            <td></td>
            ${tdMontant(-R.appele)}${tdMontant(R.charges)}
            <td></td>
          </tr>`,
        ],
      )}
      <div id="trois"></div>
      ${R.cloture_le ? html`<div class="actions"><button class="danger" id="ann">Annuler la clôture</button></div>` : ""}${
        R.cloture_le
          ? ""
          : html`${fini ? "" : html`<p class="info">L'exercice se termine le ${fr(R.fin)}. Vous pouvez le clôturer dès maintenant si les comptes sont prêts.</p>`}
              <p class="sous">À vérifier avant de clôturer :</p>
              <ul>
                ${R.rappels.map(x => html`<li>${h(x)}</li>`).join("")}
              </ul>`
      }
    </div>`;
  }
  page.innerHTML =
    titre(
      "Répartition et clôture",
      "La répartition se recalcule à chaque écriture, jusqu'à la clôture. Un solde positif est dû par le copropriétaire, un solde négatif est en sa faveur. Une sauvegarde est faite avant la clôture.",
    ) + c;
  $('[name="an"]').addEventListener("change", e => {
    anRep = Number(e.target.value);
    afficher();
  });
  sur("#tous", "click", () => ouvrirEnvoi({genre: "comptes", annee: a}));
  if (R.ancienne) return;
  brancherArrondis(R.arrondis);
  const d = {genre: "repartition", annee: a};
  await montrerEtapes($("#trois"), {
    d: R.cloture_le ? d : null,
    apercu:
      R.problemes.length || !R.copros.length
        ? html`<button disabled>1. Prévisualiser</button>`
        : lien(R.cloture_le ? "1. Voir les courriers" : "1. Prévisualiser", "repartition", {annee: a}),
    action: "2. Clôturer et créer les documents",
    note: `Clôture l'exercice ${a}, puis crée un PDF par copropriétaire et un PDF avec tous les courriers.`,
    bloque:
      !R.cloture_le && R.problemes.length
        ? "Réglez d'abord les points signalés plus haut."
        : !R.cloture_le && !R.copros.length
          ? "Il n'y a encore rien à répartir."
          : "",
    faire: async () => {
      if (
        !confirm(
          (fini
            ? ""
            : `L'exercice ${a} n'est pas terminé (fin le ${fr(R.fin)}). Avez-vous bien tout enregistré ?\n\n${R.rappels.map(x => `- ${x}`).join("\n")}\n\nAprès la clôture, une opération datée d'ici la fin de l'exercice sera refusée, sauf si vous annulez la clôture.\n\n`) +
            `Clôturer l'exercice ${a} ? Les écritures de cet exercice ne seront plus modifiables.`,
        )
      )
        return null;
      await envoyer("cloture", {annee: a, anticipee: !fini});
      return d;
    },
    fait: `Exercice ${a} clôturé.`,
    apres: secoursApresCloture,
  });
  sur("#ann", "click", async () => {
    if (confirm(`Annuler la clôture ${a} ? Les courriers déjà créés seront mis de côté.`)) {
      await enregistrer("annuler_cloture", {annee: a}, "Clôture annulée.");
    }
  });
}
