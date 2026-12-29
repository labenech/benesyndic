/* Page « Appels de fonds ». */
import {$, champs, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant, enregistrer} from "../outils/navigation.js";
import {calendrierDe} from "../communs/calendrier.js";
import {centimes, eur, fr, h, html, MOIS, nb} from "../outils/texte.js";
import {champ, choix, lien, message, options, tableau, tdMontant, titre} from "../outils/composants.js";
import {cleCourante, dateSaisie, futures, nomCle, nomCompte, nomCopro, oCles, oComptes, S} from "../outils/etat.js";
import {envoyer, lire} from "../outils/serveur.js";
import {montrerEtapes} from "../communs/courriers.js";

// Les trois étapes communes aux appels, aux répartitions et aux relances.
// O : apercu (lien de l'étape 1), action et note (étape 2), faire (l'opération comptable, renvoie ce qui désigne ses courriers),
// d (ce qui désigne les courriers d'une opération déjà faite), bloque (raison), choisis (seulement ces copropriétaires).
let appelOuvert = null;

let anPlan = null;

enQuittant(() => {
  anPlan = null;
});

function tableauPlan(P) {
  const L = P.lignes,
    NOMS = {budget: "Charges courantes", fonds: "Fonds de travaux"},
    somme = (T, f) => T.reduce((s, l) => s + f(l), 0);
  const COLS = [
    ["vote", l => l.vote],
    ["deja", l => l.deja],
    ...P.calendrier.map(e => [e.fait ? "fait" : "", l => l.mois[e.mois]]),
  ];
  const rang = (nom, T, c = "") =>
    html`<tr class="${c}">
      <td>${h(nom)}</td>
      ${COLS.map(([k, f]) => html`<td class="n ${k}">${eur(somme(T, f))}</td>`).join("")}
    </tr>`;
  if (!L.length) return html`<p class="vide">Aucun budget saisi pour ${P.annee}.</p>`;
  return html`<table class="plan">
    <thead>
      <tr>
        <th>${P.annee}</th>
        <th class="n">Budget de l'année</th>
        <th class="n">Déjà appelé</th>
        ${P.calendrier.map(e => html`<th class="n">${MOIS[e.mois - 1]}<br /><b>${nb(e.pourcent)} %</b><br /><small>${e.fait ? "appelé" : "prévu"}</small></th>`).join("")}
      </tr>
    </thead>
    <tbody>
      ${Object.keys(NOMS)
        .map(t => {
          const T = L.filter(l => l.type === t);
          return T.length
            ? rang(NOMS[t], T, "titre") + T.map(l => rang(nomCle(l.cle), [l], "detail")).join("")
            : html`<tr class="titre">
                <td colspan="${COLS.length + 1}">${NOMS[t]} : rien de saisi pour ${P.annee}</td>
              </tr>`;
        })
        .join("")}${rang("Total", L, "total")}
    </tbody>
  </table>`;
}

function blocCalendrier({aPlan, P}) {
  return html`<div class="bloc">
    <div class="entete">
      <h2>Budget et calendrier des appels</h2>
      ${choix(
        "an-plan",
        "Année",
        options(
          futures().map(x => [x, x]),
          aPlan,
        ),
        "",
        "court",
      )}
    </div>
    ${tableauPlan(P)}
    <div class="actions">
      <a class="bouton second" href="#budget/${aPlan}">Modifier le budget ou le calendrier ${aPlan}</a>
    </div>
    <p class="sous suite">
      ${
        calendrierDe(aPlan).length
          ? `Calendrier ${aPlan} : ${calendrierDe(aPlan)
              .map(e => `${MOIS[e.mois - 1]} ${nb(e.pourcent)} %`)
              .join(", ")}.`
          : `Le calendrier ${aPlan} n'est pas défini.`
      }
    </p>
  </div>`;
}

function blocAppelBudget({an, proch, mois, cleMois}) {
  return html`<div class="bloc">
    <h2>Appel sur budget ${an}${proch < 0 ? "" : `, n° ${proch + 1} sur ${mois.length}`}</h2>
    ${
      !mois.length
        ? message(
            html`<strong>Appel impossible.</strong> Le calendrier des appels ${an} n'est pas défini.
              <a href="#budget/${an}">Définir le calendrier ${an}</a>`,
            "err",
          )
        : proch < 0
          ? html`<p class="vide">Tous les appels sur budget ${an} sont comptabilisés.</p>`
          : html`<form id="bud">
              ${champ("date", "Date", `${cleMois(mois[proch])}-01`, 'type="date" required', "court")}
              ${champ("libelle", "Libellé", `Appel de fonds sur budget ${an}-${proch + 1}`, "required", "large")}
              ${choix(
                "compte_credit",
                "Compte de centralisation",
                oComptes(n => n.startsWith("701"), S.usages.compte_appel),
              )}
              <div id="fonds" class="plein"></div>
              <div id="manque" class="plein"></div>
              <button>1. Prévisualiser</button>
            </form>`
    }
  </div>`;
}

function blocAppelHorsBudget() {
  return html`<div class="bloc">
    <h2>Appel hors budget (travaux, avances)</h2>
    <form id="aut">
      ${champ("date", "Date", dateSaisie(), 'type="date" required', "court")}
      ${champ("libelle", "Libellé", "", 'required placeholder="Appel fonds de travaux"', "large")}
      ${choix(
        "compte_credit",
        "Compte de centralisation",
        oComptes(n => /^(10|70)/.test(n), "", "Choisir"),
        "required",
      )}
      ${choix("cle", "Clé", oCles(cleCourante()))}
      ${champ("montant", "Montant total (€)", "", 'inputmode="decimal" required', "court")}<button>
        1. Prévisualiser
      </button>
    </form>
  </div>`;
}

function blocAppelsValides({A, partsAppel}) {
  return html`<div class="bloc">
    <h2>Appels validés</h2>
    <p class="sous">
      « Documents » ouvre les courriers d'un appel : les voir, créer ceux qui manquent, les envoyer ou en renvoyer un.
    </p>
    ${tableau(
      ["Date", "Libellé", "Compte de centralisation", ">Total", ""],
      [
        ...A.appels.map(
          a =>
            html`<tr>
              <td>${fr(a.date)}</td>
              <td>${h(a.libelle)}</td>
              <td>${partsAppel(a.parts)}</td>
              ${tdMontant(a.total)}
              <td class="n">
                <button class="petit" data-docs="${a.id}">Documents</button>
                <button class="danger petit" data-p="${a.piece}">Annuler</button>
              </td>
            </tr>`,
        ),
        ...A.anciens.map(
          a =>
            html`<tr>
              <td>${fr(a.date)}</td>
              <td>${h(a.libelle)}</td>
              <td>${h(a.compte_credit)}</td>
              ${tdMontant(a.total)}
              <td class="n">Reprise</td>
            </tr>`,
        ),
      ],
    )}
  </div>`;
}

export async function pageAppels() {
  const estFonds = n => n.startsWith("105"),
    partsAppel = p =>
      p
        .split(",")
        .map(x => {
          const [c, v] = x.split(":");
          return `${h(c)} ${h(nomCompte(c))}${p.includes(",") ? ` : ${eur(Number(v))}` : ""}`;
        })
        .join("<br>");
  const A = await lire("appels"),
    ouverts = S.exercices.filter(x => !x.cloture_le).sort((x, y) => x.annee - y.annee),
    m1 = Number(S.exercice.debut.slice(5, 7)),
    rang = e => (e.mois - m1 + 12) % 12,
    moisAn = a => calendrierDe(a).sort((x, y) => rang(x) - rang(y)),
    moisDe = (a, e) => `${a + (e.mois < m1 ? 1 : 0)}-${String(e.mois).padStart(2, "0")}`,
    faits = new Set(
      [
        ...A.appels.filter(a => a.nature === "budget"),
        ...A.anciens.filter(a => (a.compte_credit || "").startsWith("701")),
      ]
        .map(a => a.date.slice(0, 7))
        .concat(A.rattrapes),
    );
  // L'année nouvelle peut être appelée avant la clôture de la précédente.
  const an = (
      ouverts.find(x => !moisAn(x.annee).length || moisAn(x.annee).some(e => !faits.has(moisDe(x.annee, e)))) ??
      ouverts[0]
    ).annee,
    mois = moisAn(an),
    cleMois = e => moisDe(an, e);
  const proch = mois.findIndex(e => !faits.has(cleMois(e)));
  const aPlan = anPlan ?? an,
    P = await lire("plan_appels", {annee: aPlan});
  const vue = {aPlan, P, an, proch, mois, cleMois, A, partsAppel};
  page.innerHTML = [
    titre(
      "Appels de fonds",
      "Trois étapes : prévisualiser, valider et créer les documents, envoyer. Rien n'est comptabilisé avant la validation.",
    ),
    blocCalendrier(vue),
    blocAppelBudget(vue),
    blocAppelHorsBudget(),
    html`<div id="apercu"></div>`,
    blocAppelsValides(vue),
  ].join("");
  $('[name="an-plan"]').addEventListener("change", e => {
    anPlan = Number(e.target.value);
    afficher();
  });
  const date = $('#bud [name="date"]');
  const montrerFonds = async () => {
    const R = date.value ? await lire("fonds", {date: date.value}) : {fonds: []},
      F = R.fonds;
    $("#fonds").innerHTML = F.length
      ? html`<p><strong>Fonds de travaux appelé en même temps</strong></p>
          ${tableau(
            ["Clé", ">Voté", ">Déjà appelé", ">Part de cet appel", "Compte de centralisation"],
            F.map(
              x =>
                html`<tr>
                  <td>${h(nomCle(x.cle))}</td>
                  ${tdMontant(x.vote)}${tdMontant(x.deja)}${tdMontant(x.montant)}
                  <td>
                    <select name="fonds:${x.cle}|${h(x.compte_vote)}" aria-label="Compte du fonds de travaux">
                      ${oComptes(n => n.startsWith("10"), x.compte, "Ne pas appeler")}
                    </select>
                  </td>
                </tr>`,
            ),
          )}`
      : ``;
    // Un appel sauté : le fonds de travaux se rattrape tout seul, la part du budget est au choix.
    const saute = R.sautes ?? [],
      total = (R.manque ?? []).reduce((s, x) => s + x.montant, 0);
    if (saute.length)
      $("#fonds").innerHTML += html`<div class="info suite">
        <p>
          <strong
            >${saute.length > 1 ? "Appels sautés" : "Appel sauté"} : ${saute.map(x => MOIS[x - 1]).join(", ")}.</strong
          >
          Il manque ${eur(total)} € de budget
          (${R.manque.map(x => `${h(nomCle(x.cle))} : ${eur(x.montant)}`).join(", ")}).
        </p>
        <label class="case"><input type="checkbox" name="rattraper" checked /> Ajouter cette part à cet appel</label>
      </div>`;
    const manque = !R.annee
      ? ""
      : !R.budget
        ? `Aucun budget n'est saisi pour ${R.annee}. L'appel ne peut pas être préparé.`
        : !R.calendrier
          ? `Le calendrier des appels ${R.annee} n'est pas défini. L'appel ne peut pas être préparé.`
          : !F.length
            ? `Aucun fonds de travaux n'est saisi pour ${R.annee}. L'appel ne contiendra que le budget.`
            : "";
    $("#manque").innerHTML = manque
      ? html`<div class="info${R.budget && R.calendrier ? "" : " err"}">
          <p>
            <strong>Attention.</strong> ${manque}
            <a href="#budget/${R.annee}">Ouvrir le budget et le calendrier ${R.annee}</a>
          </p>
        </div>`
      : "";
  };
  // Le numéro du libellé est le rang de l'appel dans le calendrier : il suit la date tant que le libellé n'a pas été réécrit.
  if (date)
    date.addEventListener("change", () => {
      const l = $('#bud [name="libelle"]'),
        x = S.exercices.find(e => e.debut <= date.value && date.value <= e.fin),
        n = x ? moisAn(x.annee).findIndex(e => e.mois === Number(date.value.slice(5, 7))) + 1 : 0;
      if (n && /^Appel de fonds sur budget \d{4}-\d+$/.test(l.value.trim()))
        l.value = `Appel de fonds sur budget ${x.annee}-${n}`;
    });
  if (date) {
    await montrerFonds();
    date.addEventListener("change", () =>
      montrerFonds().catch(e => {
        $("#fonds").innerHTML = html`<p class="doit">${h(e.message)}</p>`;
        $("#manque").innerHTML = "";
      }),
    );
  }
  const voir = async (f, nature) => {
    const v = champs(f),
      fonds = {};
    for (const k of Object.keys(v))
      if (k.startsWith("fonds:")) {
        fonds[k.slice(6)] = v[k];
        delete v[k];
      }
    const d = {
      ...v,
      fonds,
      nature,
      rattraper: Boolean($('[name="rattraper"]', f)?.checked),
      postes: nature === "autre" ? [{cle: Number(v.cle), montant: centimes(v.montant)}] : [],
    };
    appelOuvert = null;
    const {lignes, alertes, jeton} = await envoyer("appel_apercu", d),
      T = new Map();
    lignes.forEach(l => T.set(l.coproprietaire, (T.get(l.coproprietaire) || 0) + l.montant));
    const total = lignes.reduce((s, l) => s + l.montant, 0);
    $("#apercu").innerHTML = html`<div class="bloc">
      <h2>Aperçu : ${h(v.libelle)}, au ${fr(v.date)}</h2>
      <p class="sous">
        Débit des comptes copropriétaires pour ${eur(total)} €. Crédit :
        ${[...new Set(lignes.map(l => l.compte))].map(c => `${h(c)} ${h(nomCompte(c))} pour ${eur(lignes.filter(l => l.compte === c).reduce((s, l) => s + l.montant, 0))} €`).join(", ")}.
      </p>
      ${alertes.map(x => message(html`<strong>Attention.</strong> ${h(x)}`)).join("")}${tableau(
        ["Copropriétaire", "Détail", ">Montant"],
        [
          ...[...T].map(
            ([c, m]) =>
              html`<tr>
                <td>${h(nomCopro(c))}</td>
                <td>
                  ${lignes
                    .filter(l => l.coproprietaire === c)
                    .map(
                      l =>
                        `${estFonds(l.compte) ? "Fonds de travaux, " : ""}lot ${l.lot}, ${h(nomCle(l.cle))} : ${eur(l.montant)}`,
                    )
                    .join("<br>")}
                </td>
                ${tdMontant(m)}
              </tr>`,
          ),
          html`<tr class="total">
            <td>Total</td>
            <td></td>
            ${tdMontant(total)}
          </tr>`,
        ],
      )}
      <div id="trois"></div>
    </div>`;
    await montrerEtapes($("#trois"), {
      apercu: lien("1. Voir les courriers", "apercu", {jeton}),
      action: "2. Valider et créer les documents",
      note: "Comptabilise l'appel, puis crée un PDF par copropriétaire et un PDF avec tous les courriers.",
      faire: async () => {
        if (alertes.length && !confirm(`${alertes.join(" ")} Comptabiliser quand même ?`)) return null;
        appelOuvert = (await envoyer("appel", d)).id;
        return {genre: "appel", id: appelOuvert};
      },
      fait: "Appel comptabilisé.",
    });
    $("#apercu").scrollIntoView({behavior: "smooth"});
  };
  sur("#bud", "submit", f => voir(f, "budget"));
  sur("#aut", "submit", f => voir(f, "autre"));
  const montrerAppel = async (id, descendre) => {
    const a = A.appels.find(x => x.id === id);
    if (!a) {
      appelOuvert = null;
      return;
    }
    appelOuvert = id;
    $("#apercu").innerHTML = html`<div class="bloc">
      <h2>${h(a.libelle)}, au ${fr(a.date)}</h2>
      <p class="sous">${eur(a.total)} € appelés.</p>
      <div id="trois"></div>
    </div>`;
    if (descendre) $("#apercu").scrollIntoView({behavior: "smooth", block: "nearest"});
    await montrerEtapes($("#trois"), {
      d: {genre: "appel", id},
      apercu: lien("1. Voir les courriers", "appel", {id, copie: 1}),
      action: "2. Valider et créer les documents",
    });
  };
  sur("[data-docs]", "click", e => montrerAppel(Number(e.dataset.docs), true));
  if (appelOuvert) await montrerAppel(appelOuvert);
  sur("[data-p]", "click", async e => {
    if (confirm("Annuler cet appel ? Ses écritures seront retirées des comptes et ses PDF mis de côté.")) {
      await enregistrer("supprimer_piece", {piece: Number(e.dataset.p)}, "Appel annulé.");
    }
  });
}
