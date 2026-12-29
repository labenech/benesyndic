/* Page « Factures et règlements ». */
import {$, champs, dire, page, sur} from "../outils/ecran.js";
import {CONFIRMER_TVA, lireTva} from "../communs/tva.js";
import {afficher, enregistrer, recharger} from "../outils/navigation.js";
import {brancherPdf, btnEcriture, lienFacture, pdfPiece} from "../communs/ecriture.js";
import {brut, centimes, eur, fr, h, html, nombre} from "../outils/texte.js";
import {champ, choix, options, tableau, tdMontant, titre} from "../outils/composants.js";
import {dateSaisie, nomCle, nomCompte, oBanques, oCles, oComptes, oCopros, oTiers, S} from "../outils/etat.js";
import {enBase64, textePdf} from "../outils/fichiers.js";
import {envoyer, lire} from "../outils/serveur.js";

let preSaisie = null; // opération bancaire à reprendre dans le formulaire

/** Ouvre la page avec un formulaire déjà rempli, depuis le rapprochement bancaire. */
export function preremplir(sorte, valeurs) {
  genre = sorte;
  preSaisie = valeurs;
  location.hash = "saisie";
}

let genre = "encaissement",
  aLire = [],
  lue = null,
  nbLues = 0; // factures PDF choisies, et celle qui est affichée

async function lireSuivante() {
  lue = null;
  while (aLire.length && !lue) {
    const f = aLire.shift();
    nbLues++;
    try {
      const contenu = await enBase64(f),
        r = await envoyer("facture_lire", {pages: await textePdf(f), contenu});
      lue = {fichier: f, contenu, ...r, rang: nbLues, total: nbLues + aLire.length};
    } catch (e) {
      dire(`${f.name} : ${e.message}`, true);
    }
  }
  genre = "facture";
}

function blocLecture() {
  return genre !== "facture"
    ? ""
    : html`<div class="bloc">
        <form id="lire-f">
          <label class="large"
            >Préremplir à partir de factures PDF<input
              type="file"
              name="fichiers"
              multiple
              accept=".pdf"
              required /></label
          ><button class="second">Lire les factures</button>
        </form>
        <p class="vide suite">
          La lecture se fait sur votre ordinateur. Rien n'est enregistré tant que vous n'avez pas vérifié et enregistré
          la facture. Le PDF est gardé avec l'écriture.
        </p>
      </div>`;
}

// Ce que la lecture du PDF a trouvé, et ce qui reste à vérifier.
function blocFactureLue() {
  return genre === "facture" && lue
    ? html`<div class="info ${lue.sur && lue.notes.length === 0 ? "ok" : ""}" id="lue">
        <p><strong>${lue.total > 1 ? `Facture ${lue.rang} sur ${lue.total} : ` : ""}${h(lue.fichier.name)}</strong></p>
        ${
          lue.notes.length
            ? html`<ul>
                ${lue.notes.map(n => html`<li>${h(n)}</li>`).join("")}
              </ul>`
            : html`<p>Tout a été reconnu. Vérifiez, puis enregistrez.</p>`
        }${lue.semblables.map(x => html`<p>Si cette facture est déjà saisie : <button class="second petit" data-joindre="${x.piece}">Joindre le PDF à l'écriture du ${fr(x.date)} (${eur(x.montant)} €)</button></p>`).join("")}
        <p>
          <button class="second petit" id="voir-f">Voir le PDF</button>
          <button class="second petit" id="passer-f">
            ${aLire.length ? "Passer à la suivante" : "Ne pas enregistrer celle-ci"}
          </button>
        </p>
      </div>`
    : "";
}

export async function pageSaisie() {
  const G = {
    encaissement: "Règlement reçu",
    facture: "Facture",
    paiement: "Paiement fournisseur",
    od: "Autre écriture",
  };
  const date = champ("date", "Date", dateSaisie(), 'type="date" required', "court"),
    montant = champ("montant", "Montant (€)", "", 'inputmode="decimal" required', "court"),
    lib = v => champ("libelle", "Libellé", v, 'required maxlength="120"', "large"),
    ref = champ("reference", "N° de pièce ou de chèque", "", "", "court");
  const F = {
    encaissement:
      date +
      choix("tiers", "Copropriétaire", oCopros("compte", "", "Choisir"), "required") +
      montant +
      choix("banque", "Banque", oBanques()) +
      lib("Règlement appel de fonds") +
      ref,
    facture:
      date +
      choix("tiers", "Fournisseur", oTiers("", "Choisir"), "required") +
      choix(
        "charge",
        "Nature de la dépense",
        oComptes(n => n[0] === "6", "", "Choisir"),
        "required",
      ) +
      choix("cle", "Clé de répartition", oCles("", "Choisir"), "required") +
      montant +
      (S.parametres.tva_depuis ? champ("tva", "Dont TVA (€ ou taux)", "", 'placeholder="ex. 20 %"', "court") : "") +
      html`<span data-eau hidden
          >${champ("m3", "m³ facturés (facultatif)", "", 'inputmode="decimal"', "court")}
          ${champ("abonnement", "Dont abonnement TTC (facultatif)", "", 'inputmode="decimal"', "court")}</span
        >
        <p class="sous plein" data-sans-compteur hidden>
          Pour saisir ici les m³ et l'abonnement, déclarez d'abord les compteurs dans <a href="#eau">Relevés d'eau</a>.
        </p>` +
      lib("") +
      ref +
      choix(
        "banque",
        "Payée depuis",
        options([["", "Pas encore payée"], ...S.banques.map(b => [b.numero, b.libelle])]),
      ) +
      champ("paye_le", "Payée le", S.aujourdhui, 'type="date"', "court"),
    paiement:
      date +
      choix(
        "tiers",
        "Fournisseur",
        options(
          S.fournisseurs.map(f => [f.compte, f.nom + (f.solde ? ` (dû : ${eur(f.solde)} €)` : "")]),
          "",
          "Choisir",
        ),
        "required",
      ) +
      montant +
      choix("banque", "Banque", oBanques()) +
      lib("Règlement facture") +
      ref,
    od:
      date +
      choix(
        "debit",
        "Compte à débiter",
        oComptes(() => true, "", "Choisir"),
        "required",
      ) +
      choix(
        "credit",
        "Compte à créditer",
        oComptes(() => true, "", "Choisir"),
        "required",
      ) +
      choix("cle", "Clé (charges et produits)", oCles("", "Aucune")) +
      montant +
      lib("") +
      ref,
  };
  page.innerHTML = [
    titre(
      "Factures et règlements",
      `Exercice ${S.exercice.annee}. L'application passe elle-même les écritures équilibrées.`,
    ),
    html`<div class="onglets">
      ${Object.entries(G)
        .map(([k, t]) => html`<button data-g="${k}" aria-pressed="${k === genre}">${t}</button>`)
        .join("")}
    </div>`,
    blocLecture(),
    blocFactureLue(),
    html`<div class="bloc">
      <form id="op">${F[genre]}<button>Enregistrer</button></form>
      <div id="du"></div>
      <div id="double"></div>
    </div>`,
    html`<div class="bloc">
      <h2>Dernières opérations</h2>
      <div id="dern"></div>
    </div>`,
  ].join("");
  sur("[data-g]", "click", e => {
    genre = e.dataset.g;
    return pageSaisie();
  });
  if (preSaisie) {
    Object.entries(preSaisie).forEach(([k, v]) => {
      const x = $(`#op [name="${k}"]`);
      if (x && v) x.value = v;
    });
    preSaisie = null;
  }
  if (genre === "facture" && lue)
    Object.entries(lue.valeurs).forEach(([k, v]) => {
      const x = $(`#op [name="${k}"]`);
      if (x) x.value = k === "tva" && v === 0 ? "0" : k === "montant" || k === "tva" ? brut(v) : v;
    });
  sur("#lire-f", "submit", async f => {
    aLire = [...f.elements.fichiers.files];
    nbLues = 0;
    await lireSuivante();
    await afficher();
  });
  sur("#voir-f", "click", () => {
    const u = URL.createObjectURL(lue.fichier);
    window.open(u, "_blank");
    setTimeout(() => URL.revokeObjectURL(u), 60000);
  });
  sur("#passer-f", "click", async () => {
    await lireSuivante();
    await afficher();
  });
  const ch = $('[name="charge"]'),
    plusieursCles = () => (S.cles_fournisseurs[$('#op [name="tiers"]').value] ?? []).length > 1;
  // Règlement reçu : ce que doit le copropriétaire est affiché, et le montant proposé tant qu'il n'a pas été tapé.
  let du = null,
    propose = "";
  const ecartDu = () => {
    const M = $('#op [name="montant"]').value;
    let v = 0;
    try {
      v = centimes(M);
    } catch {
      return "";
    }
    const t = du.dettes.reduce((s, x) => s + x.reste, 0);
    let somme = 0;
    if (v === t || du.dettes.some(x => (somme += x.reste) === v || x.reste === v)) return "";
    return v < t
      ? `Paiement partiel : il restera ${eur(t - v)} € à payer.`
      : t
        ? `Trop perçu de ${eur(v - t)} € par rapport à ce qui est dû.`
        : "Ce copropriétaire ne doit rien : ce règlement sera une avance sur son compte.";
  };
  const montrerEcart = () => {
    const z = $("#ecart-du");
    if (z) {
      z.textContent = ecartDu();
      z.hidden = !z.textContent;
    }
  };
  const suivreDu = async () => {
    const T = $('#op [name="tiers"]'),
      M = $('#op [name="montant"]');
    const charger = async () => {
      const c = T.value;
      du = null;
      $("#du").innerHTML = "";
      if (M.value === propose) M.value = "";
      if (!c) return;
      const r = await lire("reste_du", {compte: c});
      if (T.value !== c || genre !== "encaissement") return;
      du = r;
      const t = r.dettes.reduce((s, x) => s + x.reste, 0);
      if (!M.value && t) M.value = propose = brut(t);
      $("#du").innerHTML = html`<div class="info ${t ? "" : "ok"}">
        ${
          t
            ? html`<p><strong>Reste dû : ${eur(t)} €</strong></p>
                <ul>
                  ${r.dettes.map(x => html`<li>${fr(x.date)}, ${h(x.libelle)} : ${eur(x.reste)} €${x.reste < x.montant ? ` (sur ${eur(x.montant)} €)` : ""}</li>`).join("")}
                </ul>`
            : html`<p>
                <strong>Rien à payer.</strong>${r.solde < 0 ? ` Le compte a une avance de ${eur(-r.solde)} €.` : ""}
              </p>`
        }
        <p class="doit" id="ecart-du" hidden></p>
      </div>`;
      montrerEcart();
    };
    T.addEventListener("change", () => charger().catch(e => dire(e.message, true)));
    M.addEventListener("input", () => {
      if (du) montrerEcart();
    });
    await charger();
  };
  if (ch)
    ch.addEventListener("change", async () => {
      const T = $('#op [name="tva"]'),
        sans = S.comptes.find(k => k.numero === ch.value)?.sans_tva;
      if (T && sans && !T.value.trim()) {
        T.value = "0";
        T.dataset.auto = "1";
      } // modifiable : une facture de ce compte peut avoir de la TVA
      else if (T && !sans && T.dataset.auto && T.value === "0") T.value = "";
      const b = (await lire("budget", {annee: S.exercice.annee})).lignes.find(
        l => l.compte === ch.value && l.annee === S.exercice.annee,
      );
      if (b && !plusieursCles()) $('[name="cle"]').value = b.cle;
    });
  if (genre === "facture") {
    const montrerEau = () => {
      const deau = S.gestion_eau === "compteurs" && Boolean(ch.value) && ch.value === S.usages.compte_eau,
        compteurs = S.cles.some(c => c.id === 199);
      $("[data-eau]").hidden = !(deau && compteurs);
      $("[data-sans-compteur]").hidden = !deau || compteurs;
    };
    ch.addEventListener("change", montrerEau);
    montrerEau();
    const montrerCle = () => {
      $("#aide-cle").hidden = !plusieursCles();
    };
    $("#op").addEventListener("change", montrerCle);
    $("#op").insertAdjacentHTML(
      "beforeend",
      html`<p class="sous plein" id="aide-cle" hidden>
        Les factures de ce fournisseur sont réparties sur plusieurs clés : choisissez celle de cette facture.
      </p>`,
    );
    $('#op [name="tiers"]').addEventListener("change", () => {
      if (plusieursCles()) $('#op [name="cle"]').value = "";
    });
    montrerCle();
  }

  const joindreLue = async p => {
    await envoyer("facture_joindre", {piece: p, nom: lue.fichier.name, contenu: lue.contenu, sirens: lue.sirens});
    await lireSuivante();
    await recharger("PDF joint à l'écriture existante. Aucune écriture n'a été ajoutée.");
  };
  sur("[data-joindre]", "click", e => joindreLue(Number(e.dataset.joindre)));
  $("#op").addEventListener("input", () => {
    $("#double").innerHTML = "";
  });
  sur("#op", "submit", async f => {
    const v = champs(f),
      ttc = centimes(v.montant),
      eau = genre === "facture" && !$("[data-eau]").hidden,
      d = {
        ...v,
        genre,
        montant: ttc,
        tva: lireTva(v.tva, ttc),
        m3: eau && v.m3.trim() ? nombre(v.m3) : null,
        abonnement: eau && v.abonnement.trim() ? centimes(v.abonnement) : null,
      };
    const enregistrerOperation = async () => {
      await envoyer("operation", {
        ...d,
        facture: genre === "facture" && lue ? {nom: lue.fichier.name, contenu: lue.contenu, sirens: lue.sirens} : null,
      });
      if (genre === "facture") await lireSuivante();
      await recharger("Opération enregistrée.");
    };
    // La TVA peut dépasser 20 % du prix hors taxe quand une remise n'y est pas soumise : à confirmer, sauf si la facture lue le prouve.
    if (
      d.tva * 6 > ttc + 6 &&
      !(genre === "facture" && lue?.valeurs.tva === d.tva && lue.valeurs.montant === ttc) &&
      !confirm(CONFIRMER_TVA)
    )
      return;
    if (genre === "encaissement" && du && ecartDu() && !confirm(`${ecartDu()} Enregistrer ${eur(ttc)} € quand même ?`))
      return;
    const {semblables: L} = await envoyer("semblables", d);
    if (!L.length) return enregistrerOperation();
    // Un avertissement, pas un blocage : deux opérations identiques peuvent être normales.
    $("#double").innerHTML = html`<div class="info">
      <p>
        <strong>Opération déjà saisie ?</strong>
        ${L.length > 1 ? "Ces opérations ressemblent" : "Cette opération ressemble"} à celle que vous enregistrez :
      </p>
      <ul>
        ${L.map(x => html`<li>${fr(x.date)}, ${h(x.libelle)}${x.reference ? `, n° ${h(x.reference)}` : ""} : ${eur(x.montant)} €${genre === "facture" && lue && x.piece && !x.facture ? html` <button type="button" class="second petit" data-lier="${x.piece}">Joindre le PDF à cette écriture</button>` : ""}</li>`).join("")}
      </ul>
      <div class="actions">
        <button type="button" class="petit" id="quand-meme">Enregistrer quand même</button
        ><button type="button" class="second petit" id="renoncer">Ne pas enregistrer</button>
      </div>
    </div>`;
    sur("#quand-meme", "click", enregistrerOperation);
    sur("#renoncer", "click", () => {
      $("#double").innerHTML = "";
    });
    sur("[data-lier]", "click", e => joindreLue(Number(e.dataset.lier)));
    $("#double").scrollIntoView({block: "nearest"});
  });
  if (genre === "encaissement") await suivreDu();
  return dernieres();
}

async function dernieres() {
  const R = await lire("ecritures", {debut: S.exercice.debut, fin: S.exercices[0].fin}),
    es = R.ecritures,
    P = new Map();
  es.filter(e => e.piece && e.journal !== "AP").forEach(e =>
    P.has(e.piece) ? P.get(e.piece).push(e) : P.set(e.piece, [e]),
  );
  const ps = [...P.values()].sort((a, b) => b[0].piece - a[0].piece).slice(0, 25);
  $("#dern").innerHTML = tableau(
    ["Date", "Journal", "Libellé", "Comptes", "Clé", ">Montant", ""],
    ps.map(
      p =>
        html`<tr>
          <td>${fr(p[0].date)}</td>
          <td>${h(p[0].journal)}</td>
          <td>${h(p[0].libelle)}</td>
          <td>${p.map(e => h(nomCompte(e.compte))).join(" / ")}</td>
          <td>${h([...new Set(p.map(e => nomCle(e.cle)).filter(Boolean))].join(", "))}</td>
          ${tdMontant(p.reduce((s, e) => s + e.debit, 0))}
          <td class="n">
            ${p.some(e => e.compte[0] === "6" && e.debit) ? pdfPiece(R, p[0]) : lienFacture(R, p[0].piece)}
            ${btnEcriture(p[0])}
            <button class="danger petit" data-p="${p[0].piece}" data-l="${h(p[0].libelle)}">Supprimer</button>
          </td>
        </tr>`,
    ),
  );
  sur("[data-p]", "click", async e => {
    if (confirm(`Supprimer « ${e.dataset.l} » ? Toutes les lignes de cette pièce seront retirées.`)) {
      await enregistrer("supprimer_piece", {piece: Number(e.dataset.p)}, "Pièce supprimée.");
    }
  });
  brancherPdf(dernieres);
}
