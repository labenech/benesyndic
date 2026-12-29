/* Page « Rapprochement bancaire » : fenêtres du virement interne et du choix des écritures. */
import {$, $$, champs, dire, fenetre} from "../outils/ecran.js";
import {champ, choix, message, options, tableau, tdMontant} from "../outils/composants.js";
import {envoyer} from "../outils/serveur.js";
import {eur, fr, h, html} from "../outils/texte.js";
import {nomCompte, S} from "../outils/etat.js";
import {recharger, rester} from "../outils/navigation.js";

// Virement entre deux comptes de la copropriété : une seule écriture, à la date de la banque.
export function virementInterne(o, ici) {
  const A = S.banques.filter(b => b.numero !== ici);
  const w = fenetre(
    html`<h2>Virement entre comptes : ${eur(Math.abs(o.montant))} €</h2>
      <p class="sous">
        ${fr(o.date)}, ${h(o.libelle)}. Une seule écriture est passée. Le fonds de travaux n'est pas modifié : il est
        crédité par les appels.
      </p>
      <form>
        ${choix(
          "autre",
          o.montant > 0 ? "Compte d'où vient l'argent" : "Compte qui reçoit l'argent",
          options(
            A.map(b => [b.numero, `${b.numero} ${b.libelle}`]),
            o.en_face?.banque ?? (A.length === 1 ? A[0].numero : ""),
            "Choisir",
          ),
          "required",
          "large",
        )}${champ("libelle", "Libellé", "Virement entre comptes", 'required maxlength="120"', "large")}
        <div class="plein" data-ecr></div>
        <div class="plein" data-double></div>
        <div class="actions plein">
          <button>Enregistrer le virement</button><button type="button" class="second" data-fermer>Fermer</button>
        </div>
      </form>`,
  );
  const f = $("form", w),
    nom = n => (n ? `${h(n)} ${h(nomCompte(n))}` : "à choisir"),
    sensDe = a => (o.montant > 0 ? [ici, a] : [a, ici]);
  const montrer = async () => {
    const a = f.elements.autre.value,
      [d, k] = sensDe(a);
    $("[data-ecr]", w).innerHTML = tableau(
      ["Date", "Compte débité (reçoit)", "Compte crédité (verse)", ">Montant (€)"],
      [
        html`<tr>
          <td>${fr(o.date)}</td>
          <td>${nom(d)}</td>
          <td>${nom(k)}</td>
          ${tdMontant(Math.abs(o.montant))}
        </tr>`,
      ],
      "",
      "fixe",
    );
    $("[data-double]", w).innerHTML = "";
    if (!a) return;
    const {semblables: L} = await envoyer("semblables", {
      genre: "od",
      debit: d,
      credit: k,
      montant: Math.abs(o.montant),
      date: o.date,
    });
    if (L.length)
      $("[data-double]", w).innerHTML = message(
        `Déjà saisi ? ${L.map(x => `${fr(x.date)}, ${h(x.libelle)} : ${eur(x.montant)} €`).join(" ; ")}.`,
        "err",
      );
  };
  montrer();
  f.elements.autre.addEventListener("change", montrer);
  f.addEventListener("submit", async x => {
    x.preventDefault();
    try {
      const r = await envoyer("releve_virement", {...champs(f), ligne: o.id});
      w.close();
      await rester(
        r.deux_cotes
          ? "Virement enregistré et rapproché sur les deux comptes."
          : "Virement enregistré et rapproché sur ce compte.",
      );
    } catch (e) {
      w.close();
      dire(e.message, true);
    }
  });
}

// Une remise de chèques correspond souvent à plusieurs écritures ; une écriture, parfois à plusieurs virements.
export function relier(o, autres, libres, admis, choisie) {
  const proche = (a, b) =>
    Math.abs(new Date(a.date) - new Date(o.date)) - Math.abs(new Date(b.date) - new Date(o.date));
  const E = libres.filter(e => e.montant * o.montant > 0).sort(proche),
    A = autres.filter(a => a.id !== o.id && a.montant * o.montant > 0).sort(proche);
  const cases = (L, type) =>
    tableau(
      ["", "Date", "Libellé", ">Montant"],
      L.map(
        e =>
          html`<tr>
            <td>
              <input
                type="checkbox"
                data-t="${type}"
                value="${e.id}"
                aria-label="${h(e.libelle)}"
                ${type === "e" && e.id === choisie ? "checked" : ""}
              />
            </td>
            <td>${fr(e.date)}</td>
            <td>${h(e.libelle)}</td>
            ${tdMontant(e.montant)}
          </tr>`,
      ),
      "Aucune écriture libre dans ce sens.",
    );
  const w = fenetre(
    html`<h2>${fr(o.date)}, ${h(o.libelle)} : ${eur(o.montant)} €</h2>
      <p class="sous">
        Cochez l'écriture ou les écritures qui correspondent à cette opération. Les totaux doivent être les mêmes. Un
        petit écart, de ${eur(admis)} € au plus, est accepté si vous en donnez la raison : aucune écriture ne change, et
        l'écart reste visible dans le contrôle du solde.
      </p>
      <div class="defile haute">
        ${cases(E, "e")}${
          A.length
            ? html`<details>
                <summary>Ajouter d'autres opérations de la banque, si une seule écriture les regroupe</summary>
                ${cases(A, "a")}
              </details>`
            : ""
        }
      </div>
      <p data-total></p>
      <label class="plein" data-raison hidden
        >Raison de l'écart<input name="raison" maxlength="200" placeholder="ex. montant estimé à la saisie"
      /></label>
      <div class="actions">
        <button data-ok disabled>Rapprocher</button><button class="second" data-fermer>Fermer</button>
      </div>`,
  );
  const pris = (t, L) => $$(`[data-t="${t}"]:checked`, w).map(x => L.find(e => e.id === Number(x.value))),
    somme = L => L.reduce((s, e) => s + e.montant, 0);
  const calc = () => {
    const e = pris("e", E),
      a = [o, ...pris("a", A)];
    const x = somme(a) - somme(e),
      petit = e.length > 0 && x !== 0 && Math.abs(x) <= admis;
    $("[data-total]", w).textContent =
      `Banque : ${eur(somme(a))} €. Écritures choisies : ${eur(somme(e))} €.${e.length && x ? ` Écart : ${eur(x)} €.` : ""}`;
    $("[data-raison]", w).hidden = !petit;
    $("[data-ok]", w).disabled =
      !e.length || (x !== 0 && !(petit && $('[name="raison"]', w).value.trim())) || (e.length > 1 && a.length > 1);
  };
  calc();
  w.addEventListener("input", calc);
  $("[data-ok]", w).addEventListener("click", async () => {
    const lien = {
      lignes: [o, ...pris("a", A)].map(x => x.id),
      ecritures: pris("e", E).map(x => x.id),
      motif: $("[data-raison]", w).hidden ? "" : $('[name="raison"]', w).value,
    };
    try {
      await envoyer("releve_valider", {liens: [lien]});
      w.close();
      await recharger("Rapprochement validé.");
    } catch (e) {
      w.close();
      dire(e.message, true);
    }
  });
}
