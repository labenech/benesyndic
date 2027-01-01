/* Page « États datés ». */
import {$, champs, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant, enregistrer} from "../outils/navigation.js";
import {brut, centimes, eur, fr, h, html, vide} from "../outils/texte.js";
import {champ, choix, message, options, tableau, tdMontant, titre, zone} from "../outils/composants.js";
import {clesActives, nomCompte, nomCopro, S, vraiesCles} from "../outils/etat.js";
import {doc, lire} from "../outils/serveur.js";

let venteDate = null,
  venteLots = new Set();

enQuittant(() => {
  venteDate = null;
  venteLots = new Set();
});

// Aide à l'état daté d'une vente. Les textes libres ne sont pas enregistrés : ils vont seulement dans le document ouvert.
function blocParts({d, aRegler, P, lots, R, part, somme, cleDe, p}) {
  return html`<div class="bloc">
    <h2>Avance et fonds de travaux par lot</h2>
    <form id="dat">
      ${champ("date", "Situation au", d, 'type="date" required', "court")}<button class="second">Calculer</button>
    </form>
    ${aRegler.map(x => message(`${h(x.libelle)} (${h(x.compte)}) : ${h(x.probleme)}.`, "err")).join("")}
    <p class="sous">Situation à cette date. Cochez les lots vendus.</p>
    ${tableau(
      ["Vendu", "Lot", "Copropriétaire", ...P.map(x => `>${x.libelle} (${x.compte})`)],
      [
        ...lots.map(
          l =>
            html`<tr>
              <td>
                <input
                  type="checkbox"
                  data-lot="${l}"
                  aria-label="Lot ${l} vendu"
                  ${venteLots.has(l) ? "checked" : ""}
                />
              </td>
              <td>${l}</td>
              <td>${h(nomCopro(R.proprietaires[l]))}</td>
              ${P.map(x => html`<td class="n">${part(x, l)}</td>`).join("")}
            </tr>`,
        ),
        html`<tr class="total">
          <td colspan="3">Total</td>
          ${P.map(x => html`<td class="n">${somme(x, lots)}</td>`).join("")}
        </tr>`,
        html`<tr class="total">
          <td colspan="3">Lots vendus</td>
          ${P.map((x, i) => html`<td class="n" data-vendus="${i}"></td>`).join("")}
        </tr>`,
      ],
    )}
    <details ${P.some(x => x.genre === "fonds" && x.probleme) ? "open" : ""}>
      <summary>Clé de chaque fonds de travaux</summary>
      <form id="reg">
        ${R.fonds
          .map(
            c =>
              html`<p class="sous plein"><strong>${h(c)} ${h(nomCompte(c))}</strong></p>
                ${cleDe(`fonds:${c}`, p[`fonds_cle_${c}`] || (clesActives().some(k => k.id === R.suggestions[c]) ? R.suggestions[c] : ""))}`,
          )
          .join("")}<button>Enregistrer les clés</button>
      </form>
    </details>
  </div>`;
}

function blocAvances({V, d, cleDe, p, lots}) {
  return html`<div class="bloc">
    <h2>Avance de trésorerie de chaque lot</h2>
    <p class="sous">
      Un appel sur le compte ${h(V.compte)} ajoute tout seul la part de chaque lot. Après une reprise de compte,
      saisissez une fois les montants, ou répartissez le solde sur une clé. À la vente, l'avance suit le lot.
    </p>
    ${tableau(
      ["", ">Montant (€)"],
      [
        html`<tr>
          <td>Solde du compte ${h(V.compte)} au ${fr(d)}</td>
          ${tdMontant(V.solde)}
        </tr>`,
        html`<tr>
          <td>Total des lots</td>
          ${tdMontant(V.solde - V.ecart)}
        </tr>`,
        html`<tr class="total">
          <td>Écart</td>
          <td class="n ${V.ecart ? "doit" : ""}">${eur(V.ecart)}</td>
        </tr>`,
      ],
    )}
    ${V.ecart ? html`<form id="ecart-av">${cleDe("cle", p.avance_cle || "")}<button>Répartir ${eur(V.ecart)} € entre les lots</button></form>` : html`<div class="info ok suite"><p>Le total des lots est égal au solde du compte.</p></div>`}
    <details>
      <summary>Saisir ou corriger les montants</summary>
      <form id="lots-av">
        ${champ("date", "Montants à la date du", V.depuis, 'type="date" required', "court")}${lots.map(l => champ(`l${l}`, `Lot ${l}`, brut(V.lots[l] || 0) || "0", 'inputmode="decimal"', "court")).join("")}<button
          class="second"
        >
          Enregistrer les montants
        </button>
      </form>
    </details>
    ${
      V.historique.length
        ? html`<details>
            <summary>Historique</summary>
            ${tableau(
              ["Date", "Origine", ">Lots", ">Total", ""],
              V.historique.map(
                x =>
                  html`<tr>
                    <td>${fr(x.date)}</td>
                    <td>
                      ${{appel: "Appel de fonds", reprise: "Montants saisis ou repris", ecart: "Répartition d'un écart"}[x.origine]}
                    </td>
                    <td class="n">${x.lots}</td>
                    ${tdMontant(x.montant)}
                    <td class="n">
                      ${x.origine === "appel" ? "" : html`<button class="danger petit" data-ann-av="${x.date}|${x.origine}">Annuler</button>`}
                    </td>
                  </tr>`,
              ),
            )}
          </details>`
        : ""
    }
  </div>`;
}

function aideDette() {
  return html`<div class="bloc">
    <h2>Si le vendeur a une dette</h2>
    <p>La dette ne bloque pas la vente, mais le syndic peut la faire payer sur le prix.</p>
    <ul>
      <li>
        Après la vente, le notaire vous envoie un avis de mutation par lettre recommandée. Vous avez
        <strong>15 jours</strong> après sa réception pour faire opposition au versement du prix.
      </li>
      <li>
        L'opposition se fait par acte de commissaire de justice, au domicile indiqué par le notaire : une simple lettre
        ne suffit pas. Contactez-le dès la réception de l'avis.
      </li>
      <li>
        Elle indique le montant et la cause de chaque somme due, sous peine de nullité, et contient une élection de
        domicile dans le ressort du tribunal judiciaire de l'immeuble. Séparez l'année en cours et les deux dernières
        années, les deux années d'avant, puis le reste.
      </li>
      <li>L'état daté ne remplace pas l'opposition.</li>
    </ul>
    <p class="sous">
      Article 20 de la loi du 10 juillet 1965 et article 5-1 du décret du 17 mars 1967. Pour le détail des sommes :
      <a href="#impayes">Impayés et relances</a>.
    </p>
  </div>`;
}

function aideQuiPaie() {
  return html`<div class="bloc">
    <h2>Qui paie quoi</h2>
    <ul>
      <li>
        Appel sur budget déjà exigible le jour de la vente : le vendeur, en entier. Un partage du trimestre ne concerne
        que le vendeur et l'acquéreur.
      </li>
      <li>
        Avance de trésorerie : l'acheteur la rembourse au vendeur, directement ou par le syndicat, selon votre choix
        dans l'état daté.
      </li>
      <li>Appel hors budget, comme des travaux votés : celui qui est copropriétaire à la date d'exigibilité.</li>
      <li>
        Différence de fin d'année entre charges et provisions : celui qui est copropriétaire le jour où l'assemblée
        approuve les comptes.
      </li>
    </ul>
    <p class="sous">Article 6-2 du décret du 17 mars 1967.</p>
  </div>`;
}

const LONG = 'maxlength="1000"',
  OUI_NON = [
    ["oui", "Oui"],
    ["non", "Non"],
  ];

function blocDocuments({carnet: C}) {
  return html`<div class="bloc">
    <h2>Documents pour la vente</h2>
    <p class="sous">
      Les assurances, les travaux votés et la fibre optique sont repris du
      <a href="#carnet">carnet d'entretien</a> : corrigez-les là-bas pour les ventes suivantes.
    </p>
    ${C.depassees.length ? message(`Échéance dépassée dans le carnet d'entretien : ${h(C.depassees.join(", "))}. Elle n'est pas écrite dans l'état daté. Mettez-la à jour si le contrat a été renouvelé.`) : ""}
    <form id="doc">
      ${zone("travaux", "Travaux votés et non encore appelés", C.travaux, 3, LONG)}
      ${zone("procedures", "Procédures en cours, leur objet et leur état", "", 3, LONG)}
      <label class="case"><input type="checkbox" name="sans_travaux" value="1" />Aucuns travaux votés à appeler</label
      ><label class="case"><input type="checkbox" name="sans_procedure" value="1" />Aucune procédure en cours</label>
      ${choix(
        "avance",
        "Remboursement de l'avance de trésorerie",
        options([
          ["direct", "Entre acheteur et vendeur"],
          ["syndicat", "Par le syndicat, qui la réclame à l'acheteur"],
        ]),
      )}
      <p class="sous plein" style="flex-basis: 100%">Pour l'état daté et le certificat (facultatif) :</p>
      ${zone("notaire", "Office notarial et référence du dossier", "", 3, LONG)}
      ${zone("assurance", "Assurance de l'immeuble (compagnie, n° de police)", C.assurance, 3, LONG)}
      ${choix(
        "mutation",
        "Nature de la vente",
        options([
          ["onereux", "À titre onéreux"],
          ["gratuit", "À titre gratuit"],
        ]),
        "",
        "court",
      )}
      ${champ("frais", "Frais de l'état daté (€)", "", 'inputmode="decimal"', "court")}
      ${choix("assemblee", "Assemblée depuis le compromis", options(OUI_NON, "", "À compléter"), "", "court")}
      ${choix("fibre", "Fibre optique dans l'immeuble", options(OUI_NON, C.fibre, "À compléter"), "", "court")}
      <label class="case plein"
        ><input type="checkbox" name="carnet" value="1" ${C.lignes ? "checked" : ""} />Joindre les renseignements du
        carnet d'entretien (équipements, contrats, diagnostics, travaux)</label
      >
      <div class="actions plein">
        <button value="pre">Pré-état daté</button><button value="etat">État daté</button
        ><button value="certificat">Certificat de l'article 20</button>
      </div>
    </form>
    <p class="sous">
      Le pré-état daté sert avant la promesse de vente et peut être établi par le vendeur. L'état daté est demandé par
      le notaire avant l'acte. Le certificat dit si le vendeur est à jour : il n'est valable qu'un mois. Relisez-les :
      ces textes et les lignes « À compléter » ne viennent pas de la comptabilité, et rien de ce que vous écrivez ici
      n'est enregistré.
    </p>
    <details>
      <summary>Pièces à joindre à une promesse de vente</summary>
      <ul>
        <li>fiche synthétique de la copropriété</li>
        <li>règlement de copropriété, état descriptif de division et leurs modificatifs publiés</li>
        <li>procès-verbaux des assemblées générales des trois dernières années</li>
        <li>carnet d'entretien (<a href="#carnet">ouvrir</a>)</li>
        <li>diagnostic technique global et plan pluriannuel de travaux, s'ils existent</li>
        <li>notice d'information sur les droits et obligations des copropriétaires</li>
      </ul>
    </details>
  </div>`;
}

export async function pageEtatDate() {
  const d = (venteDate ??= S.situation),
    R = await lire("etat_date", {date: d}),
    V = R.avance,
    p = S.parametres,
    P = R.parts,
    lots = Object.keys(R.proprietaires)
      .map(Number)
      .sort((x, y) => x - y);
  const part = (x, l) => (x.probleme ? "à régler" : vide(x.lots[l] || 0)),
    somme = (x, L) => (x.probleme ? "" : eur(L.reduce((s, l) => s + (x.lots[l] || 0), 0)));
  const cleDe = (nom, v) =>
      choix(
        nom,
        "Clé",
        options(
          vraiesCles()
            .filter(c => String(c.id) === String(v) || (c.active && S.tantiemes.some(t => t.cle === c.id && t.valeur)))
            .map(c => [c.id, c.libelle]),
          v,
          "Choisir",
        ),
      ),
    aRegler = P.filter(x => x.probleme);
  const vue = {d, aRegler, P, lots, R, part, somme, cleDe, p, V};
  page.innerHTML = [
    titre(
      "États datés",
      "Lors d'une vente, ce document réunit les sommes que le vendeur, l'acquéreur et le syndicat se doivent.",
    ),
    blocParts(vue),
    blocAvances(vue),
    aideDette(),
    aideQuiPaie(),
    blocDocuments(R),
  ].join("");
  const vendus = () => {
    P.forEach((x, i) => {
      $(`[data-vendus="${i}"]`).textContent = venteLots.size ? somme(x, [...venteLots]) : "";
    });
  };
  vendus();
  sur("[data-lot]", "change", e => {
    venteLots[e.checked ? "add" : "delete"](Number(e.dataset.lot));
    vendus();
  });
  sur("#dat", "submit", f => {
    venteDate = champs(f).date;
    return afficher();
  });
  sur("#reg", "submit", async f => {
    const v = champs(f);
    await enregistrer(
      "etat_date_reglages",
      {fonds: Object.fromEntries(R.fonds.map(c => [c, v[`fonds:${c}`]]))},
      "Clés enregistrées.",
    );
  });
  sur("#ecart-av", "submit", async f => {
    const v = champs(f);
    if (!v.cle) throw new Error("Choisissez une clé.");
    await enregistrer("avances", {date: d, cle: Number(v.cle)}, "Écart réparti entre les lots.");
  });
  sur("#lots-av", "submit", async f => {
    const v = champs(f);
    await enregistrer(
      "avances",
      {date: v.date, lots: Object.fromEntries(lots.map(l => [l, centimes(v[`l${l}`] || "0")]))},
      "Avances enregistrées.",
    );
  });
  sur("[data-ann-av]", "click", async b => {
    const [date, origine] = b.dataset.annAv.split("|");
    if (confirm("Annuler cette ligne ? Les montants des lots reviendront à ceux d'avant.")) {
      await enregistrer("avances", {annuler: origine, date}, "Ligne annulée.");
    }
  });
  sur("#doc", "submit", (f, x) => {
    if (!venteLots.size) throw new Error("Cochez les lots vendus dans le tableau.");
    if (new Set([...venteLots].map(l => R.proprietaires[l])).size > 1)
      throw new Error("Les lots cochés n'ont pas le même propriétaire à cette date.");
    window.open(
      doc("etat-date", {...champs(f), nature: x.submitter.value, lots: [...venteLots].join(","), date: d}),
      "_blank",
    );
  });
}
