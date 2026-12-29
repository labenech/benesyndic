/* Page « Rapprochement bancaire » : ce que l'on fait de chaque opération. */
import {$, $$, champs, dire, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant, enregistrer, enregistrerIci} from "../outils/navigation.js";
import {
  blocAjout,
  blocAttente,
  blocCompensations,
  blocEcrituresAbsentes,
  blocManquants,
  blocOperationsAbsentes,
  blocPointage,
  blocProposes,
  blocReconnus,
  blocRegularisations,
  blocReleves,
  blocsInterets,
  blocSolde,
  chiffres,
  ligneAnnees,
} from "./banque-blocs.js";
import {brut, centimes, eur, fr, h, html, pluriel} from "../outils/texte.js";
import {enBase64, textePdf} from "../outils/fichiers.js";
import {envoyer, lire} from "../outils/serveur.js";
import {nomCompte, S} from "../outils/etat.js";
import {preremplir} from "./saisie.js";
import {relier, virementInterne} from "./banque-fenetres.js";
import {tableau, tdMontant, titre} from "../outils/composants.js";

export let banqueTout = false; // montrer aussi les années clôturées

enQuittant(() => {
  banqueTout = false;
});

export async function pageBanque(arg) {
  const c = arg || S.banques[0].numero,
    B = await lire("banque", {compte: c}),
    R = await lire("releves", {compte: c, tout: banqueTout ? 1 : 0}),
    O = R.operations;
  const liees = O.filter(o => o.liees.length),
    annulees = O.filter(o => o.annulee),
    prop = O.filter(o => o.proposee),
    reconnus = O.filter(o => o.reglement),
    interets = O.filter(o => o.interets),
    seules = O.filter(o => !o.liees.length && !o.annulee && !o.proposee),
    autres = seules.filter(o => !o.reglement && !o.interets),
    sens = m => tdMontant(m);
  const banque = o => `${h(o.libelle)}${o.detail ? html`<br /><small>${h(o.detail)}</small>` : ""}`,
    ecr = e => `${fr(e.date)}, ${h(e.libelle)}`;
  const b = R.bilan,
    ligneB = (t, v, x = "") =>
      html`<tr class="${x}">
        <td>${t}</td>
        ${tdMontant(v || 0)}
      </tr>`;
  const vue = {c, R, O, liees, annulees, prop, seules, banque, ecr, sens, reconnus, interets, autres, b, ligneB, B};
  page.innerHTML = [
    titre(
      "Rapprochement bancaire",
      "Ajoutez vos relevés : l'application les compare avec la comptabilité et propose les rapprochements. Vous validez.",
    ),
    blocAjout(vue),
    ligneAnnees(vue),
    blocManquants(vue),
    chiffres(vue),
    blocProposes(vue),
    blocReconnus(vue),
    blocsInterets(vue),
    blocCompensations(vue),
    blocOperationsAbsentes(vue),
    blocEcrituresAbsentes(vue),
    blocRegularisations(vue),
    blocSolde(vue),
    blocAttente(vue),
    blocReleves(vue),
    blocPointage(vue),
  ].join("");
  $('#imp [name="compte"]').addEventListener("change", e => {
    location.hash = `banque/${e.target.value}`;
  });
  sur("#imp", "submit", async f => {
    const bilans = [];
    for (const x of f.elements.fichiers.files) {
      $("#lus").innerHTML = html`<p>Lecture de ${h(x.name)}…</p>`;
      try {
        const r = await envoyer("releve_lire", {
          compte: c,
          fichier: x.name,
          ...(/\.pdf$/i.test(x.name) ? {pages: await textePdf(x)} : {contenu: await enBase64(x)}),
        });
        bilans.push([
          "ok",
          `${x.name} : ${pluriel(r.operations, "opération")}, du ${fr(r.debut)} au ${fr(r.fin)}. ${r.controle ? "Les soldes tombent juste." : "Ce fichier ne donne pas les soldes : ils ne sont pas contrôlés."}`,
        ]);
      } catch (e) {
        bilans.push(["err", e.message]);
      }
    }
    await afficher();
    $("#lus").innerHTML = bilans.map(([k, t]) => html`<div class="info suite ${k}"><p>${h(t)}</p></div>`).join("");
  });
  sur("#val", "click", async () => {
    const L = $$("[data-p]:checked").map(x => O.find(o => o.id === Number(x.dataset.p)));
    if (!L.length) throw new Error("Cochez au moins un rapprochement.");
    await enregistrer(
      "releve_valider",
      {liens: L.map(o => ({lignes: [o.id], ecritures: [o.proposee.id]}))},
      `${pluriel(L.length, "rapprochement validé")}.`,
    );
  });
  sur("[data-datebq]", "click", async e => {
    const o = O.find(x => x.id === Number(e.dataset.datebq));
    if (
      confirm(
        `Donner à l'écriture « ${o.proposee.libelle} » la date de la banque, le ${fr(o.date)} ? Elle est datée du ${fr(o.proposee.date)}.`,
      )
    ) {
      await enregistrerIci(
        "date_banque",
        {ligne: o.id, ecriture: o.proposee.id},
        "Date corrigée. Vous pouvez valider le rapprochement.",
      );
    }
  });
  sur("[data-comp]", "click", async e => {
    const [ligne, retour] = e.dataset.comp.split("|").map(Number);
    await enregistrerIci("releve_compenser", {ligne, retour}, "Opérations rapprochées l'une avec l'autre.");
  });
  sur("[data-separer]", "click", async e => {
    await enregistrerIci("releve_separer", {ligne: Number(e.dataset.separer)}, "Rapprochement défait.");
  });
  sur("[data-virer]", "click", e =>
    virementInterne(
      O.find(x => x.id === Number(e.dataset.virer)),
      c,
    ),
  );
  sur("[data-qui]", "change", e => {
    $(`[data-r="${e.dataset.qui}"]`).checked = !!e.value;
  });
  sur("#regler", "click", async () => {
    const L = $$("[data-r]:checked")
      .map(x => O.find(o => o.id === Number(x.dataset.r)))
      .map(o => {
        const t =
          o.reglement.choix.length === 1
            ? o.reglement.choix[0]
            : o.reglement.choix.find(x => x.compte === $(`[data-qui="${o.id}"]`).value);
        if (!t) throw new Error(`Choisissez le copropriétaire du versement de ${eur(o.montant)} €.`);
        return {ligne: o.id, tiers: t.compte, libelle: t.libelle};
      });
    if (!L.length) throw new Error("Cochez au moins un règlement.");
    await enregistrer(
      "releve_reglements",
      {reglements: L},
      `${pluriel(L.length, "règlement enregistré")} et rapproché${L.length > 1 ? "s" : ""}.`,
    );
  });
  $$("[data-int]").forEach(f => {
    const o = O.find(x => x.id === Number(f.dataset.int)),
      x = o.interets,
      montrer = () => {
        const v = champs(f),
          L = [[c, x.produit], ...(v.fonds && v.fonds !== "aucun" ? [[x.produit, v.fonds]] : [])],
          nom = n => `${h(n)} ${h(nomCompte(n))}`;
        $("[data-ecr]", f).innerHTML = tableau(
          ["Date", "Compte débité", "Compte crédité", ">Montant (€)"],
          L.map(
            ([d, k]) =>
              html`<tr>
                <td>${fr(o.date)}</td>
                <td>${nom(d)}</td>
                <td>${nom(k)}</td>
                ${sens(o.montant)}
              </tr>`,
          ),
        );
      };
    montrer();
    f.addEventListener("change", montrer);
  });
  sur("[data-int]", "submit", async f => {
    const v = champs(f),
      o = O.find(x => x.id === Number(f.dataset.int));
    if (o.interets.deja && !confirm("Des intérêts semblent déjà saisis pour cette période. Enregistrer quand même ?"))
      return;
    await enregistrer(
      "releve_interets",
      {ligne: o.id, fonds: v.fonds === "aucun" ? "" : v.fonds, cle: Number(v.cle), libelle: v.libelle},
      "Intérêts enregistrés et rapprochés.",
    );
  });
  sur("[data-reg]", "submit", async f => {
    await enregistrer(
      "regularisation",
      {ecriture: Number(f.dataset.reg), motif: champs(f).motif},
      "Écriture marquée comme régularisation.",
    );
  });
  sur("[data-dereg]", "click", async e => {
    await enregistrer("regularisation", {ecriture: Number(e.dataset.dereg), motif: null}, "Marque retirée.");
  });
  sur("[data-def]", "click", async e => {
    await enregistrer("releve_defaire", {ligne: Number(e.dataset.def)}, "Rapprochement défait.");
  });
  sur("[data-sup]", "click", async e => {
    if (confirm("Retirer ce relevé ? Ses rapprochements seront défaits. Les écritures ne changent pas.")) {
      await enregistrer("releve_supprimer", {id: Number(e.dataset.sup)}, "Relevé retiré.");
    }
  });
  sur("[data-saisir]", "click", e => {
    const o = O.find(x => x.id === Number(e.dataset.saisir));
    preremplir(o.montant > 0 ? "encaissement" : "facture", {
      date: o.date,
      montant: brut(Math.abs(o.montant)),
      tiers: o.tiers,
      banque: c,
      paye_le: o.date,
    });
  });
  sur("[data-choisir]", "click", e =>
    relier(
      O.find(x => x.id === Number(e.dataset.choisir)),
      seules,
      R.libres,
      R.ecart_admis,
    ),
  );
  sur("[data-ecart]", "click", e => {
    const o = O.find(x => x.id === Number(e.dataset.ecart));
    relier(o, seules, R.libres, R.ecart_admis, o.voisine.id);
  });
  sur("[data-tout]", "click", async e => {
    banqueTout = e.dataset.tout === "1";
    await afficher();
  });
  const calc = () => {
    const p = B.avant + B.lignes.filter(l => l.releve).reduce((s, l) => s + l.debit - l.credit, 0),
      t = B.avant + B.lignes.reduce((s, l) => s + l.debit - l.credit, 0),
      v = $('[name="solde"]').value;
    let e = null;
    try {
      if (v) e = centimes(v) - p;
    } catch {}
    const z = $("#ecart");
    z.className = `info ${e === 0 ? "ok" : ""}`;
    z.textContent =
      `Solde comptable : ${eur(t)} €. Solde pointé : ${eur(p)} €.` +
      (e === null ? "" : e === 0 ? " Le compte est rapproché." : ` Écart avec le relevé : ${eur(e)} €.`);
  };
  calc();
  $("#f").addEventListener("submit", e => e.preventDefault());
  $('[name="solde"]').addEventListener("input", calc);
  $$("[data-id]").forEach(x =>
    x.addEventListener("change", async () => {
      const l = B.lignes.find(y => y.id === Number(x.dataset.id)),
        r = x.checked ? $('[name="releve"]').value : null;
      try {
        await envoyer("pointer", {id: l.id, releve: r});
        l.releve = r;
      } catch (er) {
        x.checked = !x.checked;
        dire(er.message, true);
      }
      calc();
    }),
  );
}
