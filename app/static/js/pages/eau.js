/* Page « Relevés d'eau », affichée seulement avec des compteurs individuels. */
import {$, $$, champs, dire, page, sur} from "../outils/ecran.js";
import {brut, centimes, eur, fr, h, html, nb, nombre} from "../outils/texte.js";
import {
  champ,
  choix,
  lien,
  message,
  options,
  tableau,
  tdMontant,
  tdMontantOuVide,
  titre,
} from "../outils/composants.js";
import {enregistrer, enregistrerIci, rester} from "../outils/navigation.js";
import {C as C_URL, envoyer, lire} from "../outils/serveur.js";
import {nomCompte, nomCopro, S} from "../outils/etat.js";

const compteurs = E =>
  html`<p class="sous">
      Lots équipés d'un compteur individuel : ${E.releves.map(r => r.lot).join(", ") || "aucun"}. Cette liste se change
      dans <a href="#lots">Lots et tantièmes</a>, colonne « Compteur d'eau ».
    </p>
    <div class="bloc">
      <h2>Répartition de l'abonnement d'eau</h2>
      <p class="sous">
        Suivez votre règlement de copropriété ou la décision de l'assemblée. Avec l'abonnement aux tantièmes, les lots
        de la clé des factures en paient une part, même sans compteur.
      </p>
      <form id="abo">
        ${choix(
          "eau_abonnement",
          "Méthode",
          options(
            [
              ["", "Tout selon la consommation"],
              ["tantiemes", "Abonnement aux tantièmes, le reste selon la consommation"],
            ],
            S.parametres.eau_abonnement,
          ),
        )}<button class="second">Enregistrer la méthode</button>
      </form>
    </div>`;

// Prix d'un m³ : quatre décimales au plus, car deux ne permettent pas de refaire le calcul.
const prixM3 = v =>
  v === null ? "" : `${v.toLocaleString("fr-FR", {minimumFractionDigits: 2, maximumFractionDigits: 4})} €`;

const virgule = v => (v === null || v === undefined ? "" : String(v).replace(".", ","));

let eauFactures = false; // une facture vient d'être complétée : son abonnement remplace celui qui était enregistré

function blocFactures({E, cle, fige, P}) {
  return html`<div class="bloc">
    <h2>1. Factures d'eau de l'année</h2>
    <p class="sous">
      Les m³ et l'abonnement sont facultatifs. Ils servent à calculer le prix du m³. Quand le libellé d'une facture
      contient les m³, ils sont repris.
    </p>
    ${tableau(
      ["Date", "Libellé", "Clé", ">Montant TTC (€)", ">m³ facturés", ">Dont abonnement TTC (€)"],
      [
        ...E.factures.map(
          f =>
            html`<tr data-fe="${f.id}">
              <td>${fr(f.date)}</td>
              <td>${h(f.libelle)}</td>
              <td>${h(cle(f.cle))}</td>
              ${tdMontant(f.montant)}
              <td class="n">
                <input
                  data-m3
                  inputmode="decimal"
                  aria-label="m³ de la facture du ${fr(f.date)}"
                  value="${h(virgule(f.m3))}"
                  ${fige ? "disabled" : ""}
                />
              </td>
              <td class="n">
                <input
                  data-abo
                  inputmode="decimal"
                  aria-label="Abonnement de la facture du ${fr(f.date)}"
                  value="${brut(f.abonnement)}"
                  ${fige ? "disabled" : ""}
                />
              </td>
            </tr>`,
        ),
        ...(E.factures.length
          ? [
              html`<tr class="total">
                <td></td>
                <td>Total</td>
                <td></td>
                ${tdMontant(P.montant)}
                <td class="n">${h(virgule(P.m3))}</td>
                ${tdMontantOuVide(P.abonnement)}
              </tr>`,
            ]
          : []),
      ],
      "Aucune facture d'eau dans cet exercice.",
    )}
  </div>`;
}

function blocCompteurs({E, lot, X, P, plusieurs, cle, abonnement, fige}) {
  return html`<div class="bloc">
    <h2>2. Compteurs et prix du m³</h2>
    ${E.faites ? message(`Les écritures sont validées. Pour changer un relevé ou le calcul, annulez-les d'abord, plus bas.`, "ok") : E.valide ? message(`Consommations validées. Vous pouvez encore les corriger, puis les valider à nouveau.`, "ok") : message(`Vérifiez les anciens index. Chaque index est enregistré dès que vous l'avez tapé : vous pouvez compléter au fur et à mesure.`)}
    <p class="sous" id="manque"></p>
    <form id="f">
      ${tableau(
        ["Lot", "Copropriétaire", ">Ancien index", ">Nouvel index", ">Consommation (m³)", ">Montant (€)"],
        [
          ...E.releves.map(
            r =>
              html`<tr data-lot="${r.lot}">
                <td>${r.lot}</td>
                <td>${h(nomCopro(lot(r.lot).coproprietaire))}</td>
                <td class="n">
                  <input
                    name="a${r.lot}"
                    aria-label="Ancien index lot ${r.lot}"
                    inputmode="decimal"
                    value="${h(virgule(r.ancien))}"
                    required
                  />
                </td>
                <td class="n">
                  <input
                    name="n${r.lot}"
                    aria-label="Nouvel index lot ${r.lot}"
                    inputmode="decimal"
                    value="${h(virgule(r.nouveau))}"
                    required
                  />
                </td>
                <td class="n" data-conso></td>
                <td class="n" data-part></td>
              </tr>`,
          ),
          html`<tr class="total">
            <td></td>
            <td>Total</td>
            <td></td>
            <td></td>
            <td class="n" id="tot-m3"></td>
            <td class="n" id="tot-eur"></td>
          </tr>`,
        ],
      )}
      <fieldset class="plein choix-eau">
        <legend>Répartition</legend>
        <label class="case"
          ><input type="radio" name="mode" value="tout" ${X.mode === "tout" ? "checked" : ""} />Tout répartir selon les
          compteurs</label
        ><label class="case"
          ><input type="radio" name="mode" value="commun" ${X.mode === "commun" ? "checked" : ""} />Laisser une part sur
          la clé commune</label
        >
      </fieldset>
      ${champ("montant", "Montant de l'année, abonnement compris (€)", brut(X.montant ?? P.montant), 'inputmode="decimal" required')}
      ${champ("m3", "Consommation facturée (m³)", virgule(X.m3 ?? P.m3), 'inputmode="decimal"')}<span
        data-commun
        ${X.mode === "commun" ? "" : "hidden"}
        >${champ("commun", "Part laissée sur la clé commune (€)", X.commun === null ? "" : brut(X.commun) || "0", 'inputmode="decimal"')}</span
      >
      ${E.separe ? E.cles.map(c => champ(`abo${c.cle}`, `Dont abonnement, réparti aux tantièmes${plusieurs ? ` (${cle(c.cle)})` : ""} (€)`, abonnement(c), 'inputmode="decimal"')).join("") : ""}
      <div class="plein" id="calcul"></div>
      ${fige ? "" : html`<div class="actions plein"><button>Valider les consommations</button></div>`}
    </form>
  </div>`;
}

function blocEcritures({E, tableEcritures, a}) {
  return html`<div class="bloc" id="passer">
    <h2>3. Écritures comptables</h2>
    <p class="sous">Elles font passer l'eau des compteurs de la clé des factures à la clé des consommations réelles.</p>
    ${
      E.faites
        ? html`${tableEcritures(E.ecritures)}
            <div class="actions">
              ${
                E.pdf
                  ? html`<a class="bouton" target="_blank" rel="noopener" href="${C_URL}/eau.pdf?annee=${a}"
                      >Ouvrir le PDF de la répartition</a
                    >`
                  : html`${lien("Imprimer la répartition", "eau", {annee: a})}<button class="second" id="pdf-eau">
                        Créer le PDF
                      </button>`
              }${E.ouvert ? html`<button class="danger" id="annuler-eau">Annuler les écritures</button>` : ""}
            </div>`
        : E.valide
          ? html`<div class="actions"><button class="second" id="voir-eau">Afficher les écritures</button></div>
              <div id="ecr-eau"></div>`
          : html`<p class="vide">Validez d'abord les consommations.</p>`
    }
  </div>`;
}

export async function pageEau() {
  if (S.gestion_eau !== "compteurs") {
    page.innerHTML =
      titre("Relevés d'eau") +
      message(
        html`Cette copropriété ne répartit pas l'eau selon des compteurs. Ce choix se change dans
          <a href="#cles">Clés de répartition</a
          >.${S.eau_annees.length ? html` Les répartitions déjà faites sont dans <a href="#editions">Éditions</a>.` : ""}`,
      );
    return;
  }
  const a = S.exercice.annee,
    E = await lire("eau", {annee: a}),
    lot = n => S.lots.find(l => l.numero === n),
    P = E.propose,
    X = E.choix ?? {mode: P.mode, montant: null, m3: null, commun: null},
    fige = E.faites || !E.ouvert;
  const cle = k => S.cles.find(c => c.id === k)?.libelle ?? `clé ${k}`,
    plusieurs = E.cles.length > 1,
    abonnement = c => brut(eauFactures && !E.faites ? c.propose : c.abonnement);
  eauFactures = false;
  const archives = E.annees.length
    ? html`<div class="bloc">
        <h2>Répartitions précédentes</h2>
        <div class="ligne">${E.annees.map(y => lien(`Imprimer ${y}`, "eau", {annee: y})).join("")}</div>
      </div>`
    : "";
  const intro = titre(
    "Relevés d'eau",
    `Exercice ${a}. Complétez les factures, relevez les compteurs, puis validez les écritures.`,
  );
  if (!E.releves.length) {
    page.innerHTML =
      intro +
      message(
        html`Indiquez d'abord les lots équipés d'un compteur individuel, dans <a href="#lots">Lots et tantièmes</a>,
          colonne « Compteur d'eau ».`,
      ) +
      archives +
      compteurs(E);
    return brancherCompteurs(E);
  }
  const tableEcritures = (L, date) =>
    tableau(
      ["Date", "Compte", "Clé", "Libellé", ">Débit (€)", ">Crédit (€)"],
      L.map(
        e =>
          html`<tr>
            <td>${fr(e.date ?? date)}</td>
            <td>${h(e.compte)} ${h(nomCompte(e.compte))}</td>
            <td>${h(cle(e.cle))}</td>
            <td>${h(e.libelle)}</td>
            ${tdMontantOuVide(e.debit)}${tdMontantOuVide(e.credit)}
          </tr>`,
      ),
    );
  const vue = {E, cle, fige, P, lot, X, plusieurs, abonnement, tableEcritures, a};
  page.innerHTML = [intro, blocFactures(vue), blocCompteurs(vue), blocEcritures(vue), archives, compteurs(E)].join("");
  brancherCompteurs(E);
  const f = $("#f"),
    C = f.elements.commun,
    lues = () => {
      const v = champs(f),
        libre = (t, g) => (v[t]?.trim() ? g(v[t]) : null);
      return {
        annee: a,
        mode: v.mode,
        montant: libre("montant", centimes),
        m3: libre("m3", nombre),
        commun: v.mode === "commun" && C.dataset.tape ? libre("commun", centimes) : null,
        releves: E.releves.map(x => ({lot: x.lot, ancien: nombre(v[`a${x.lot}`]), nouveau: nombre(v[`n${x.lot}`])})),
        abonnement: E.separe
          ? Object.fromEntries(E.cles.map(c => [c.cle, v[`abo${c.cle}`].trim() ? centimes(v[`abo${c.cle}`]) : 0]))
          : {},
      };
    };
  if (X.commun !== null) C.dataset.tape = "1";
  let tour = 0;
  const calculer = async () => {
    const n = ++tour,
      z = $("#calcul");
    $("[data-commun]").hidden = f.elements.mode.value !== "commun";
    let t = 0;
    for (const l of $$("[data-lot]")) {
      let v = "";
      try {
        v = nombre($(`[name="n${l.dataset.lot}"]`).value) - nombre($(`[name="a${l.dataset.lot}"]`).value);
        t += v;
      } catch {
        /* pas encore saisi */
      }
      $("[data-conso]", l).textContent = v === "" ? "" : nb(v);
      $("[data-part]", l).textContent = "";
    }
    const manque = E.releves.map(r => r.lot).filter(l => !$(`[name="n${l}"]`).value.trim());
    $("#manque").textContent = manque.length
      ? `Il manque encore le relevé ${manque.length > 1 ? "des lots" : "du lot"} ${manque.join(", ")}.`
      : "";
    $("#tot-m3").textContent = nb(Math.round(t * 1000) / 1000);
    $("#tot-eur").textContent = "";
    let d;
    try {
      d = lues();
    } catch {
      z.innerHTML = html`<p class="vide">Le prix du m³ s'affiche quand tous les index sont saisis.</p>`;
      return;
    }
    try {
      const r = await envoyer("eau_calcul", d);
      if (n !== tour || !z.isConnected) return;
      for (const l of $$("[data-lot]")) $("[data-part]", l).textContent = eur(r.parts[l.dataset.lot] ?? 0);
      $("#tot-eur").textContent = eur(r.individuel);
      if (!C.dataset.tape && document.activeElement !== C) C.value = brut(r.commun) || "0";
      const fixe = Object.values(r.abonnement).reduce((s, v) => s + v, 0),
        libre = !fixe && P.abonnement && r.m3 ? (r.montant - P.abonnement) / 100 / r.m3 : null;
      const L = [
        ["Factures enregistrées", `${eur(r.factures)} €`],
        ...(fixe ? [["Abonnement, réparti aux tantièmes", `${eur(fixe)} €`]] : []),
        ...(r.commun ? [["Part laissée sur la clé commune", `${eur(r.commun)} €`]] : []),
        ["Part répartie selon les compteurs", `${eur(r.individuel)} €`],
        ...(r.m3
          ? [
              [
                `Prix du m³ d'après les factures${fixe ? ", sans l'abonnement" : P.abonnement ? ", abonnement compris" : ""}`,
                prixM3(r.prix_facture),
              ],
              ...(fixe
                ? [["Prix du m³ d'après les factures, abonnement compris", prixM3(r.prix_complet)]]
                : libre !== null
                  ? [["Prix du m³ d'après les factures, sans l'abonnement", prixM3(libre)]]
                  : []),
            ]
          : []),
        ["Prix du m³ appliqué aux compteurs", html`<b>${prixM3(r.prix)}</b>`],
      ];
      z.innerHTML = tableau(
        ["Calcul", ">Résultat"],
        L.map(
          ([nom, v]) =>
            html`<tr>
              <td>${nom}</td>
              <td class="n">${v}</td>
            </tr>`,
        ),
      );
    } catch (e) {
      if (n === tour && z.isConnected) z.innerHTML = message(h(e.message), "err");
    }
  };
  let attente = null;
  f.addEventListener("input", x => {
    if (x.target === C) {
      if (C.value.trim()) C.dataset.tape = "1";
      else delete C.dataset.tape;
    }
    // Les écritures suivent les consommations validées : après un changement, il faut valider à nouveau.
    const b = $("#voir-eau");
    if (b) {
      b.disabled = true;
      $("#ecr-eau").innerHTML = html`<p class="vide">Validez à nouveau les consommations pour voir les écritures.</p>`;
    }
    clearTimeout(attente);
    attente = setTimeout(calculer, 250);
  });
  // Chaque index est gardé dès qu'il est tapé. Les consommations se valident quand tous sont là.
  if (!fige)
    f.addEventListener("change", async x => {
      const lot = x.target.name?.match(/^[an](\d+)$/)?.[1];
      if (!lot) return;
      try {
        const v = k => f.elements[k + lot].value.trim();
        if (!v("a")) return;
        await envoyer("index_eau", {
          annee: a,
          lot: Number(lot),
          ancien: nombre(v("a")),
          nouveau: v("n") ? nombre(v("n")) : null,
        });
        dire(`Index du lot ${lot} enregistré.`);
      } catch (e) {
        dire(e.message, true);
      }
    });
  if (fige)
    [...f.elements].forEach(x => {
      x.disabled = true;
    });
  if (E.faites) {
    // ce qui est validé se lit tel quel, sans refaire de calcul
    const conso = r => Math.round((r.nouveau - r.ancien) * 1000) / 1000,
      t = E.releves.reduce((s, r) => s + conso(r), 0),
      m = E.ecritures.reduce((s, e) => s + (e.cle === 199 ? e.debit - e.credit : 0), 0);
    for (const l of $$("[data-lot]")) {
      $("[data-conso]", l).textContent = nb(conso(E.releves.find(r => String(r.lot) === l.dataset.lot)));
      $("[data-part]", l).textContent = eur(E.parts[l.dataset.lot] ?? 0);
    }
    $("#tot-m3").textContent = nb(t);
    $("#tot-eur").textContent = eur(m);
    const commun = Object.values(X.communs ?? {}).reduce((s, v) => s + v, 0);
    C.value = brut(commun) || "0";
    const reparti = m + commun + Object.values(X.abonnement ?? {}).reduce((s, v) => s + v, 0);
    $("#calcul").innerHTML =
      (reparti === P.montant
        ? ""
        : message(
            `Les factures d'eau ont changé depuis cette répartition${E.ouvert ? " : annulez les écritures, puis validez à nouveau les consommations" : ""}.`,
            "err",
          )) + html`<p>Prix du m³ appliqué aux compteurs : <b>${prixM3(m / 100 / t)}</b>.</p>`;
  } else calculer();
  sur("[data-fe] input", "change", async e => {
    const l = e.closest("[data-fe]"),
      m3 = $("[data-m3]", l).value.trim(),
      abo = $("[data-abo]", l).value.trim();
    await envoyer("facture_eau", {
      id: Number(l.dataset.fe),
      m3: m3 ? nombre(m3) : null,
      abonnement: abo ? centimes(abo) : null,
    });
    const garde = [...f.elements].filter(x => /^[an]\d+$/.test(x.name)).map(x => [x.name, x.value]); // les index déjà tapés restent
    eauFactures = true;
    await rester("Facture complétée.");
    for (const [k, v] of garde) {
      const x = $(`#f [name="${k}"]`);
      if (x && x.value !== v) {
        x.value = v;
        x.dispatchEvent(new Event("input", {bubbles: true}));
      }
    }
  });
  sur("#f", "submit", async () => {
    await enregistrerIci("eau", lues(), "Consommations validées. Vous pouvez afficher les écritures.");
    $("#passer").scrollIntoView({block: "nearest"});
  });
  sur("#voir-eau", "click", async () => {
    const r = await envoyer("eau_apercu", {annee: a});
    $("#ecr-eau").innerHTML = html`<br />${tableEcritures(r.ecritures, r.date)}
      <p class="sous suite">
        Rien n'est encore enregistré. Vous pourrez annuler ces écritures jusqu'à la clôture de l'exercice.
      </p>
      <div class="actions"><button id="passer-eau">Valider les écritures</button></div>`;
    sur("#passer-eau", "click", async () => {
      const x = await envoyer("eau_ecritures", {annee: a});
      const texte = `Écritures validées : ${eur(x.total)} € d'eau répartis selon les compteurs.`;
      try {
        const r = await envoyer("eau_pdf", {annee: a});
        await rester(`${texte} PDF créé : ${r.fichier}.`);
      } catch (e) {
        await rester(texte);
        dire(`Le PDF n'a pas pu être créé : ${e.message}`, true);
      }
    });
  });
  sur("#pdf-eau", "click", () => enregistrerIci("eau_pdf", {annee: a}, "PDF créé."));
  sur("#annuler-eau", "click", async () => {
    if (confirm("Annuler les écritures de l'eau ? Les index et le calcul sont gardés.")) {
      await enregistrerIci("eau_annuler", {annee: a}, "Écritures annulées. Les consommations sont gardées.");
    }
  });
}

function brancherCompteurs(E) {
  sur("#abo", "submit", async f => {
    await enregistrer(
      "parametres",
      {valeurs: champs(f)},
      E.faites
        ? "Méthode enregistrée. Pour l'appliquer à cet exercice, annulez les écritures, puis validez à nouveau les consommations."
        : "Méthode enregistrée.",
    );
  });
}
