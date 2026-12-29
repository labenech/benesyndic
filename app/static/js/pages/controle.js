/* Page « Contrôle des exercices ». */
import {CLASSES, suivrePeriode} from "../communs/periode.js";
import {afficher, enregistrer, enregistrerIci, rester} from "../outils/navigation.js";
import {
  champ,
  choix,
  cotes,
  DATE,
  lien,
  message,
  options,
  tableau,
  tdMontant,
  tdMontantOuVide,
  titre,
} from "../outils/composants.js";
import {champs, page, sur} from "../outils/ecran.js";
import {envoyer, lire} from "../outils/serveur.js";
import {eur, fr, h, html, pluriel, vide} from "../outils/texte.js";
import {nomCompte, nomCopro, S} from "../outils/etat.js";

// Montre d'abord ce qu'il reste à regarder : l'approbation retire ces remarques.
async function approuverComptes(annee, assemblee, seul = false) {
  const {exercices: E} = await envoyer("approbation_apercu", {annee, seul}),
    avec = E.filter(x => x.points.length),
    quoi = E.length > 1 ? `les comptes de ${E.length} exercices, de ${E[0].annee} à ${annee},` : `les comptes ${annee}`;
  if (
    !confirm(
      `${avec.length ? `Il reste des remarques :\n${avec.map(x => `- ${x.annee} : ${x.points.join(", ")}`).join("\n")}\n\nElles ne seront plus affichées.\n\n` : ""}Noter ${quoi} comme approuvés en assemblée générale ?`,
    )
  )
    return;
  await envoyer("approuver", {annee, assemblee, seul});
  if (!seul && (await lire("controle", {annee})).transferts.a_passer.length) location.hash = `controle/${annee}`; // l'écriture à valider est sur cette page
  await rester(E.length > 1 ? `${E.length} exercices approuvés.` : `Comptes ${annee} approuvés.`);
}

// Lot vendu entre la fin de l'exercice et l'assemblée : la différence de charges revient à l'acquéreur, pas les impayés du vendeur.
function blocTransferts(T, annee) {
  const cadre = contenu =>
      html`<div class="bloc">
        <h2>Lot vendu avant l'assemblée</h2>
        ${contenu}
      </div>`,
    table = L =>
      tableau(
        ["Date", "Compte", "Libellé", ">Débit (€)", ">Crédit (€)"],
        L.map(
          e =>
            html`<tr>
              <td>${fr(e.date)}</td>
              <td>${h(e.compte)} ${h(nomCompte(e.compte))}</td>
              <td>${h(e.libelle)}</td>
              ${tdMontantOuVide(e.debit)}${tdMontantOuVide(e.credit)}
            </tr>`,
        ),
      );
  if (T.faits.length)
    return cadre(
      html`<p class="sous">
          La différence entre les charges et les provisions ${annee} a été passée du vendeur à l'acquéreur.
        </p>
        ${table(T.faits)}
        <div class="actions"><button class="danger" id="tr-ann">Annuler ces écritures</button></div>`,
    );
  if (!T.a_passer.length && !T.problemes.length) return "";
  if (T.refuse)
    return cadre(
      html`<p class="sous">Vous avez choisi de ne pas passer la différence de charges à l'acquéreur ici.</p>
        <button class="second" id="tr-oui">Proposer à nouveau l'écriture</button>`,
    );
  const L = T.a_passer.flatMap(x => {
    const lib = `Différence de charges ${annee}, lot${x.lots.length > 1 ? "s" : ""} ${x.lots.join(", ")}`,
      m = Math.abs(x.montant),
      [d, c] = x.montant > 0 ? [x.compte_acquereur, x.compte_vendeur] : [x.compte_vendeur, x.compte_acquereur];
    return [
      {date: T.date, compte: d, libelle: lib, debit: m, credit: 0},
      {date: T.date, compte: c, libelle: lib, debit: 0, credit: m},
    ];
  });
  return cadre(
    html`<p class="sous">
        La différence entre les charges et les provisions revient à celui qui est copropriétaire le jour où l'assemblée
        approuve les comptes (décret du 17 mars 1967, article 6-2). Ce que le vendeur devait déjà reste à son nom.
      </p>
      ${T.problemes.map(p => message(h(p))).join("")}
      ${L.length ? `${T.a_passer.map(x => html`<p>${h(nomCopro(x.vendeur))} vers ${h(nomCopro(x.acquereur))} : ${eur(Math.abs(x.montant))} € ${x.montant > 0 ? "de charges en plus, à payer par l'acquéreur" : "de trop-perçu, en faveur de l'acquéreur"}.</p>`).join("")}${table(L)}` : ""}
      <div class="actions">
        ${L.length ? html`<button id="tr-ok">Valider ces écritures</button>` : ""}<button class="second" id="tr-non">
          Déjà fait autrement, ne plus proposer
        </button>
      </div>`,
  );
}

// Ce qui n'est pas rapproché dans l'exercice, compte par compte : même calcul que la page « Rapprochement bancaire ».
function blocBanque(B) {
  if (!B.length) return "";
  const groupe = (t, L, normal) =>
    L.length
      ? html`<div class="info${normal ? " ok" : ""}">
          <p><strong>${t} : ${L.length}.</strong> Total : ${eur(L.reduce((s, x) => s + x.montant, 0))} €.</p>
          <details>
            <summary>Voir le détail</summary>
            ${tableau(
              ["Date", "Libellé", ">Montant (€)"],
              L.map(
                x =>
                  html`<tr>
                    <td>${fr(x.date)}</td>
                    <td>${h(x.libelle)}</td>
                    ${tdMontant(x.montant)}
                  </tr>`,
              ),
            )}
          </details>
        </div>`
      : "";
  return html`<div class="bloc" id="banque-ex">
    <h2>Rapprochement avec la banque</h2>
    ${B.map(
      b =>
        html`<h3>${h(b.libelle)}</h3>
          <p class="sous">
            ${b.fin ? `Relevés lus du ${fr(b.debut)} au ${fr(b.fin)}.` : "Aucun relevé de cette période n'est chargé."}
            <a href="#banque/${h(b.compte)}">Ouvrir le rapprochement</a>
          </p>
          ${groupe("Écritures absentes de la banque", b.absentes)}
          ${groupe("Opérations de la banque absentes de la comptabilité", b.operations)}${b.proposees ? message(`${b.proposees} rapprochement${b.proposees > 1 ? "s proposés" : " proposé"}, à valider dans la page du rapprochement.`, "ok") : ""}
          ${groupe("En attente du prochain relevé", b.attente, true)}${b.fin && !b.absentes.length && !b.operations.length && !b.proposees && !b.attente.length ? html`<p>Tout est rapproché.</p>` : ""}`,
    ).join("")}
  </div>`;
}

suivrePeriode("controle", a => S.exercices.find(x => x.annee === Number(a)));

export async function pageControle(arg) {
  if (!arg) {
    const R = await lire("controles"),
      E = R.exercices,
      clos = E.filter(x => x.cloture_le && !x.approuve);
    page.innerHTML =
      titre(
        "Contrôle des exercices",
        "Ouvrez un exercice pour vérifier ses comptes. Une fois les comptes approuvés en assemblée générale, le contrôle est terminé et n'est plus recalculé.",
      ) +
      html`<div class="bloc">
        ${tableau(
          ["Exercice", "État", ">Écritures", ">Débits", ">Crédits", ">Écart", "À regarder", "Comptes vérifiés", ""],
          E.map(
            x =>
              html`<tr>
                <td><strong>${x.annee}</strong></td>
                <td>
                  ${x.approuve ? `Approuvé${x.approuve.assemblee ? ` le ${fr(x.approuve.assemblee)}` : ""}` : x.cloture_le ? "Clôturé" : "En cours"}
                </td>
                <td class="n">${x.ecritures}</td>
                ${tdMontant(x.debit)}${tdMontant(x.credit)}
                <td class="n ${!x.approuve && Math.abs(x.a_expliquer) > 100 ? "doit" : ""}">${x.approuve ? "" : vide(x.ecart)}</td>
                <td>
                  ${x.approuve ? (x.transfert ? html`<span class="doit">différence de charges à passer à un acquéreur</span>` : "") : x.points ? pluriel(x.points, "point") : "rien à signaler"}${x.normaux.length ? html`<br /><small>${x.normaux.map(h).join(", ")}</small>` : ""}
                </td>
                <td>
                  ${x.approuve ? "" : `${x.valides} sur ${x.comptes}${x.changes ? html`, <span class="doit">${pluriel(x.changes, "modifié")} depuis</span>` : ""}`}
                </td>
                <td class="n">
                  <a class="bouton petit ${x.approuve ? "second" : ""}" href="#controle/${x.annee}"
                    >${x.approuve ? "Consulter" : "Contrôler"}</a
                  >
                </td>
              </tr>`,
          ),
        )}
      </div>` +
      (clos.length
        ? html`<div class="bloc">
            <h2>Comptes approuvés en assemblée générale</h2>
            <p class="sous">
              Approuve d'un coup tous les exercices clôturés jusqu'à l'année choisie. Le résultat du contrôle est gardé,
              et ses remarques disparaissent. Les écritures et les documents restent consultables.
            </p>
            <form id="appr">
              ${choix(
                "annee",
                "Jusqu'à l'exercice",
                options(
                  clos.map(x => [x.annee, x.annee]),
                  clos[0].annee,
                ),
                "",
                "court",
              )}${champ("assemblee", "Date de l'assemblée pour cette année (facultatif)", "", DATE)}<button>
                Approuver ces comptes
              </button>
            </form>
          </div>`
        : "") +
      (R.propositions.length
        ? html`<div class="bloc">
            <h2>Corrections proposées</h2>
            <p class="sous">
              Rien n'est modifié tant que vous ne cliquez pas. Une copie de vos données est faite avant chaque
              correction.
            </p>
            ${R.propositions
              .map(
                p =>
                  html`<div class="info">
                    <p><strong>${h(p.titre)}.</strong> ${h(p.texte)}</p>
                    <button class="second petit" data-q="${h(p.code)}" data-t="${h(p.titre)}">${h(p.bouton)}</button>
                  </div>`,
              )
              .join("")}
          </div>`
        : "");
    sur("[data-q]", "click", async e => {
      if (confirm(`${e.dataset.t} ?`)) {
        await enregistrer("proposition", {code: e.dataset.q}, "Correction appliquée.");
      }
    });
    sur("#appr", "submit", f => approuverComptes(Number(champs(f).annee), champs(f).assemblee));
    return;
  }
  const a = Number(arg),
    R = await lire("controle", {annee: a}),
    x = R.exercice,
    q = {debut: x.debut, fin: x.fin},
    C = R.comptes,
    T = k => C.reduce((s, c) => s + c[k], 0),
    an = S.exercices.map(e => e.annee);
  const L = [],
    sommes = k => [1, -1].map(sens => tdMontant(C.reduce((s, c) => s + Math.max(sens * c[k], 0), 0))).join("");
  for (const k of [...new Set(C.map(c => c.compte[0]))])
    L.push(
      html`<tr class="titre">
        <td colspan="${R.approuve ? 8 : 9}">Classe ${k} : ${h(CLASSES[k] ?? "")}</td>
      </tr>`,
      ...C.filter(c => c.compte[0] === k).map(
        c =>
          html`<tr>
            <td><a href="#comptes/${h(c.compte)}">${h(c.compte)}</a></td>
            <td>${h(nomCompte(c.compte))}</td>
            ${cotes(c.avant)}${tdMontantOuVide(c.debit)}${tdMontantOuVide(c.credit)}${cotes(c.solde)}${
              R.approuve
                ? ""
                : html`<td>
                    <label class="case"
                      ><input
                        type="checkbox"
                        data-c="${h(c.compte)}"
                        ${c.controle === "ok" ? "checked" : ""}
                      />${c.controle === "change" ? html`<span class="doit">solde modifié depuis</span>` : "Vérifié"}</label
                    >
                  </td>`
            }
          </tr>`,
      ),
    );
  const remarque = p => {
      const ailleurs = p.ecritures.some(e => e.ailleurs);
      return html`<div class="info${p.normal ? " ok" : ""}">
        <p><strong>${h(p.titre)}.</strong> ${h(p.texte)}</p>
        ${
          p.ecritures.length
            ? html`<details>
                <summary>Voir ${p.ecritures.length > 1 ? `les ${p.ecritures.length} écritures` : "l'écriture"}</summary>
                ${tableau(
                  ["Date", ...(ailleurs ? ["Date de l'autre côté"] : []), "Compte", "Libellé", ">Débit", ">Crédit"],
                  p.ecritures.map(
                    e =>
                      html`<tr>
                        <td>${fr(e.date)}</td>
                        ${ailleurs ? html`<td>${fr(e.ailleurs)}</td>` : ""}
                        <td>${h(e.compte)} ${h(nomCompte(e.compte))}</td>
                        <td>${h(e.libelle)}</td>
                        ${cotes(e.montant)}
                      </tr>`,
                  ),
                )}
              </details>`
            : ""
        }
      </div>`;
    },
    P = R.approuve;
  page.innerHTML =
    titre(`Contrôle de l'exercice ${a}`, "Cliquez sur un compte pour voir ses écritures de l'année.") +
    html`<div class="bloc">
        <div class="ligne">
          <a class="bouton second" href="#controle">Tous les exercices</a
          >${an.includes(a - 1) ? html`<a class="bouton second" href="#controle/${a - 1}">← ${a - 1}</a>` : ""}
          ${an.includes(a + 1) ? html`<a class="bouton second" href="#controle/${a + 1}">${a + 1} →</a>` : ""}
          ${lien("Grand livre", "grand-livre", q)} ${lien("Balance", "balance", {date: x.fin})}
          ${lien("Journal", "journal", q)} ${lien("Relevé des dépenses", "depenses", {annee: a})}
        </div>
      </div>
      ${P ? message(html`<strong>Comptes approuvés en assemblée générale${P.assemblee ? ` le ${fr(P.assemblee)}` : ""}.</strong> Les montants ci-dessous ont été gardés le ${fr(P.le)}. Ils ne sont plus recalculés.`, "ok") : R.points.map(remarque).join("") || (R.banque.some(b => b.absentes.length || b.operations.length) ? "" : message(`Rien à signaler dans cet exercice.`, "ok"))}
      ${blocBanque(R.banque)} ${blocTransferts(R.transferts, a)}
      ${x.cloture_le ? html`<div class="bloc">${P ? html`<button class="second" id="desap">Annuler l'approbation</button>` : html`<form id="appr">${champ("assemblee", "Date de l'assemblée qui a approuvé ces comptes (facultatif)", R.assemblee, DATE)}<button>Comptes approuvés en AG</button></form>`}</div>` : ""}
      <div class="bloc">
        ${tableau(
          [
            "Compte",
            "Intitulé",
            `>Débiteur au ${fr(x.debut)}`,
            `>Créditeur au ${fr(x.debut)}`,
            ">Débits de l'année",
            ">Crédits de l'année",
            `>Débiteur au ${fr(x.fin)}`,
            `>Créditeur au ${fr(x.fin)}`,
            ...(P ? [] : ["Contrôle"]),
          ],
          [
            ...L,
            html`<tr class="total">
              <td></td>
              <td>Total</td>
              ${sommes("avant")}${tdMontant(T("debit"))}${tdMontant(T("credit"))}${sommes("solde")}${P ? "" : "<td></td>"}
            </tr>`,
          ],
        )}${P ? "" : html`<div class="actions"><button id="tout">Tout marquer comme vérifié</button></div>`}
      </div>`;
  sur("#appr", "submit", f => approuverComptes(a, champs(f).assemblee, true));
  sur("#desap", "click", async () => {
    if (
      confirm(
        `Annuler l'approbation des comptes ${a} ? Le contrôle de cet exercice reprendra.${R.transferts.faits.length ? " Les écritures passées du vendeur à l'acquéreur seront retirées." : ""}`,
      )
    ) {
      await enregistrerIci("annuler_approbation", {annee: a}, "Approbation annulée. Le contrôle reprend.");
    }
  });
  sur("#tr-ok", "click", async () => {
    await enregistrerIci("transferts", {annee: a}, "Différence passée à l'acquéreur.");
  });
  sur("#tr-non, #tr-oui", "click", async e => {
    await enregistrerIci("transferts_refuser", {annee: a, refuse: e.id === "tr-non"}, "Choix enregistré.");
  });
  sur("#tr-ann", "click", async () => {
    if (confirm("Annuler ces écritures ?")) {
      await enregistrerIci("transferts_annuler", {annee: a}, "Écritures annulées.");
    }
  });
  sur("[data-c]", "change", async e => {
    await envoyer("controle", {annee: a, comptes: [e.dataset.c], valide: e.checked});
  });
  sur("#tout", "click", async () => {
    if (confirm(`Marquer les ${C.length} comptes de ${a} comme vérifiés ?`)) {
      await envoyer("controle", {annee: a, comptes: C.map(c => c.compte), valide: true});
      await afficher();
    }
  });
}
