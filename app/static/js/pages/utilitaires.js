/* Page « Utilitaires » : toutes les tables, une ligne à la fois. Le serveur contrôle, copie la base et garde l'historique. */
import {$, $$, champs, dire, fenetre, page, sur} from "../outils/ecran.js";
import {C as COPRO, envoyer, lire} from "../outils/serveur.js";
import {afficher, rester} from "../outils/navigation.js";
import {centimes, eur, fr, h, html, nb, pluriel} from "../outils/texte.js";
import {champ, message, tableau, titre} from "../outils/composants.js";
import {nomCle, nomCompte, nomCopro, S} from "../outils/etat.js";

const vueUtil = {table: "", texte: "", tri: "", sens: "asc", page: 1};

const AVERTIR =
  "À n'utiliser que si les autres pages ne suffisent pas. Ici, rien n'empêche une valeur inhabituelle : les conséquences vous sont montrées avant d'enregistrer. Une copie de vos données est faite avant chaque changement, et chaque changement peut être annulé.";

function valeurUtil(c, v) {
  if (v === null || v === undefined) return html`<span class="vide">vide</span>`;
  if (c.genre === "montant") return eur(v);
  if (c.genre === "date") return fr(v);
  const t = String(v),
    nom =
      c.lien === "cle" || c.nom === "cle"
        ? nomCle(v)
        : c.lien === "compte" || c.nom === "contrepartie"
          ? nomCompte(t)
          : c.lien === "coproprietaire"
            ? nomCopro(t)
            : "";
  return h(t.length > 90 ? `${t.slice(0, 90)}…` : t) + (nom && nom !== t ? html`<br /><small>${h(nom)}</small>` : "");
}

export async function utilitaires(arg) {
  const [table] = (arg || "").split("?"),
    v = vueUtil;
  if (!table) return accueilUtil();
  if (v.table !== table) Object.assign(v, {table, texte: "", tri: "", sens: "asc", page: 1});
  const q = {table, texte: v.texte, tri: v.tri, sens: v.sens},
    R = await lire("utilitaires", {...q, page: v.page}),
    T = R.table,
    C = R.colonnes;
  page.innerHTML =
    titre(`Utilitaires : ${table}`, T.aide || "Contenu de la table, tel qu'il est enregistré.") +
    html`<div class="bloc">
        <form id="uf">
          <a class="bouton second" href="#utilitaires">Toutes les tables</a
          >${champ("texte", "Rechercher (mot, date 31/12/2026, montant 12,50)", v.texte, "", "large")}<button
            class="second"
          >
            Rechercher</button
          ><a class="bouton second" href="${C_UTIL(q)}">Exporter en CSV</a
          >${T.lecture_seule ? "" : html`<button type="button" id="u-ajout">Ajouter une ligne</button>`}
        </form>
      </div>
      <div class="bloc">
        <p class="sous">
          ${nb(R.total)} ligne${R.total > 1 ? "s" : ""}${R.pages > 1 ? `, page ${R.page} sur ${R.pages}` : ""}. Cliquez
          sur un titre de colonne pour trier.
        </p>
        ${
          R.total
            ? html`<div class="defile pleine">
                <table class="util">
                  <thead>
                    <tr>
                      <th></th>
                      ${C.map(c => html`<th${c.genre === "montant" ? ' class="n"' : ""} title="${h(c.aide)}"${v.tri === c.nom ? ` aria-sort="${v.sens === "asc" ? "ascending" : "descending"}"` : ""}><button type="button" class="titre-tri" data-tri-col="${h(c.nom)}">${h(c.nom)}</button></th>`).join("")}
                    </tr>
                  </thead>
                  <tbody>
                    ${R.lignes
                      .map(
                        (l, i) =>
                          html`<tr>
                            <td>
                              ${T.lecture_seule ? "" : html`<button class="second petit" data-u="${i}">Modifier</button>`}
                            </td>
                            ${C.map(c => html`<td class="${c.genre === "montant" ? "n" : c.genre === "texte" ? "" : "court"}">${valeurUtil(c, l[c.nom])}</td>`).join("")}
                          </tr>`,
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>`
            : html`<p class="vide">Aucune ligne.</p>`
        }
        ${R.pages > 1 ? html`<div class="actions"><button class="second" data-pg="${R.page - 1}" ${R.page <= 1 ? "disabled" : ""}>Page précédente</button><button class="second" data-pg="${R.page + 1}" ${R.page >= R.pages ? "disabled" : ""}>Page suivante</button></div>` : ""}
      </div>
      <div class="bloc">
        <details>
          <summary>Que contient chaque colonne ?</summary>
          ${tableau(
            ["Colonne", "Contenu"],
            C.map(
              c =>
                html`<tr>
                  <td><b>${h(c.nom)}</b></td>
                  <td>${h(c.aide)}${c.calculee ? " (calculée, non modifiable)" : ""}</td>
                </tr>`,
            ),
            "",
            "fixe",
          )}
        </details>
      </div>`;
  sur("#uf", "submit", f => {
    v.texte = champs(f).texte;
    v.page = 1;
    return afficher();
  });
  sur("[data-tri-col]", "click", b => {
    const n = b.dataset.triCol;
    v.sens = v.tri === n && v.sens === "asc" ? "desc" : "asc";
    v.tri = n;
    v.page = 1;
    return afficher();
  });
  sur("[data-pg]", "click", b => {
    v.page = Number(b.dataset.pg);
    return afficher();
  });
  sur("[data-u]", "click", b => ficheUtil(T, C, R.lignes[Number(b.dataset.u)]));
  sur("#u-ajout", "click", () => ficheUtil(T, C, null));
}

const C_UTIL = q => h(`${COPRO}/utilitaires.csv?${new URLSearchParams(q)}`);

async function accueilUtil() {
  const R = await lire("utilitaires"),
    G = [...new Set(R.tables.map(t => t.rubrique))];
  const etat = r =>
    r
      ? Object.entries(r)
          .filter(([, x]) => x !== null && x !== "")
          .map(([k, x]) => `${h(k)} : ${h(x)}`)
          .join(", ")
      : "";
  // Pour une modification, seules les colonnes qui ont changé sont utiles à lire.
  const change = l =>
    !l.avant
      ? html`<b>Ajout</b> : ${etat(l.apres)}`
      : !l.apres
        ? html`<b>Suppression</b> : ${etat(l.avant)}`
        : Object.keys(l.apres)
            .filter(k => l.avant[k] !== l.apres[k])
            .map(k => html`<b>${h(k)}</b> : ${montrerUtil(k, l.avant[k])} devient ${montrerUtil(k, l.apres[k])}`)
            .join("<br>");
  page.innerHTML =
    titre(
      "Utilitaires",
      "Voir toutes les données enregistrées et corriger une ligne, pour sortir d'un cas compliqué.",
    ) +
    message(AVERTIR) +
    html`<div class="bloc">
      <h2>Contrôle des données</h2>
      ${
        R.anomalies.length
          ? html`<p class="sous">
                ${pluriel(R.anomalies.length, "point")} à regarder. Certains peuvent venir de l'ancien logiciel.
              </p>
              <details>
                <summary>Voir la liste</summary>
                <ul>
                  ${R.anomalies
                    .slice(0, 200)
                    .map(x => html`<li>${h(x)}</li>`)
                    .join("")}
                </ul>
              </details>`
          : message(
              `Pièces équilibrées, liens entre les tables, rapprochements et avances par lot : rien à signaler.`,
              "ok",
            )
      }
    </div>` +
    G.map(
      g =>
        html`<div class="bloc">
          <h2>${h(g)}</h2>
          ${tableau(
            ["Table", "Contenu", ">Lignes"],
            R.tables
              .filter(t => t.rubrique === g)
              .map(
                t =>
                  html`<tr>
                    <td><a href="#utilitaires/${h(t.nom)}">${h(t.nom)}</a></td>
                    <td>${h(t.aide)}</td>
                    <td class="n">${nb(t.lignes)}</td>
                  </tr>`,
              ),
          )}
        </div>`,
    ).join("") +
    html`<div class="bloc">
      <h2>Historique des modifications</h2>
      <p class="sous">Écritures modifiées et changements faits dans cette page, les plus récents d'abord.</p>
      ${tableau(
        ["Date", "Table", "Changement", ""],
        R.historique.map(
          g =>
            html`<tr>
              <td>${fr(g.le.slice(0, 10))} ${h(g.le.slice(11))}</td>
              <td>${h([...new Set(g.lignes.map(l => l.table))].join(", "))}</td>
              <td>${g.lignes.map(l => `Ligne ${l.ligne}. ${change(l)}`).join("<br>")}</td>
              <td class="n">
                ${g.annulee_le ? `annulé le ${fr(g.annulee_le.slice(0, 10))}` : html`<button class="second petit" data-ann="${g.groupe}">Annuler</button>`}
              </td>
            </tr>`,
        ),
        "Aucune modification pour l'instant.",
      )}
    </div>`;
  sur("[data-ann]", "click", async b => {
    const d = {groupe: Number(b.dataset.ann)};
    confirmerUtil("Annuler cette modification", await envoyer("utilitaires_annuler", d), () =>
      envoyer("utilitaires_annuler", {...d, confirme: true}),
    );
  });
}

const CENTIMES_UTIL = [
  "montant",
  "debit",
  "credit",
  "tva",
  "solde",
  "solde_avant",
  "solde_apres",
  "appele",
  "a_repartir",
];

const montrerUtil = (k, v) =>
  v === null || v === "" || v === undefined
    ? "<i>vide</i>"
    : `« ${h(CENTIMES_UTIL.includes(k) && Number.isInteger(v) ? eur(v) : /^\d{4}-\d\d-\d\d$/.test(v) ? fr(v) : v)} »`;

function ficheUtil(T, C, l) {
  const L = C.filter(c => !c.calculee),
    brutUtil = c =>
      l === null || l[c.nom] === null
        ? ""
        : c.genre === "montant"
          ? (l[c.nom] / 100).toFixed(2).replace(".", ",")
          : c.genre === "nombre"
            ? String(l[c.nom]).replace(".", ",")
            : l[c.nom];
  const listes = {
    compte: S.comptes.map(x => [x.numero, x.libelle]),
    cle: S.cles.map(x => [x.id, x.libelle]),
    coproprietaire: S.coproprietaires.map(x => [x.numero, x.nom_complet]),
    journal: S.journaux.map(x => [x.code, x.libelle]),
  };
  const source = c =>
    listes[c.lien] ? c.lien : c.nom === "contrepartie" ? "compte" : listes[c.nom] && T.nom !== c.nom ? c.nom : "";
  const w = fenetre(
    html`<h2>${l ? "Modifier" : "Ajouter"} une ligne : ${h(T.nom)}</h2>
      <p class="sous">
        ${l ? "" : "Une colonne laissée vide prend sa valeur habituelle. "}Les montants sont en euros. Rien n'est
        enregistré avant votre confirmation.
      </p>
      <form class="fiche-util">
        ${L.map(c => {
          const s = source(c),
            v = brutUtil(c);
          return html`<label class="plein"
            ><span><b>${h(c.nom)}</b>${c.obligatoire && !c.cle ? " *" : ""} ${h(c.aide)}</span
            >${String(v).includes("\n") || String(v).length > 90 ? html`<textarea name="${h(c.nom)}" rows="4">${h(v)}</textarea>` : html`<input name="${h(c.nom)}" value="${h(v)}" ${c.genre === "date" ? 'type="date"' : ""} ${s ? `list="ul-${s}"` : ""} />`}</label
          >`;
        }).join("")}
        ${Object.entries(listes)
          .map(
            ([k, x]) =>
              html`<datalist id="ul-${k}">
                ${x.map(([v, t]) => html`<option value="${h(v)}">${h(t)}</option>`).join("")}
              </datalist>`,
          )
          .join("")}
        <div class="actions plein">
          <button>Vérifier</button
          ><button type="button" class="second" data-fermer>Fermer</button
          >${l ? html`<button type="button" class="danger" data-suppr>Supprimer la ligne</button>` : ""}
        </div>
      </form>`,
  );
  // La ligne telle qu'elle est affichée : si elle a changé entre-temps, le serveur refuse.
  const base = {
    table: T.nom,
    ...(l ? {ligne: l._ligne, attendu: Object.fromEntries(L.map(c => [c.nom, l[c.nom]]))} : {}),
  };
  const essayer = async (d, quoi) => {
    const montrer = async contrepartie => {
      const x = {...d, contrepartie},
        r = await envoyer("utilitaires_modifier", x);
      confirmerUtil(quoi, r, () => envoyer("utilitaires_modifier", {...x, confirme: true}), montrer);
    };
    await montrer(true);
    w.close();
  };
  const signaler = f => async x => {
    x.preventDefault();
    try {
      await f();
    } catch (e) {
      $("[data-err]", w)?.remove();
      $("form", w).insertAdjacentHTML(
        "beforeend",
        html`<div class="info err plein" data-err><p>${h(e.message)}</p></div>`,
      );
    }
  };
  $("form", w).addEventListener(
    "submit",
    signaler(() => {
      const f = $("form", w).elements,
        valeurs = {};
      // Seules les colonnes touchées partent : une valeur vide et une valeur absente ne se confondent pas.
      for (const c of L)
        if (String(f[c.nom].value) !== String(brutUtil(c)).replace(/\r\n/g, "\n"))
          valeurs[c.nom] = c.genre === "montant" && f[c.nom].value.trim() ? centimes(f[c.nom].value) : f[c.nom].value;
      if (!Object.keys(valeurs).length) throw new Error("Rien n'a changé.");
      return essayer(
        {...base, action: l ? "modifier" : "ajouter", valeurs},
        l ? "Modifier cette ligne" : "Ajouter cette ligne",
      );
    }),
  );
  $("[data-suppr]", w)?.addEventListener(
    "click",
    signaler(() => essayer({...base, action: "supprimer"}, "Supprimer cette ligne")),
  );
}

// Avant d'enregistrer : la ligne avant et après, l'exercice clôturé, et ce que les contrôles trouvent en plus ou en moins.
function confirmerUtil(quoi, R, appliquer, choisir) {
  const K = R.contrepartie,
    montants = x => (x.debit ? `${eur(x.debit)} au débit` : `${eur(x.credit)} au crédit`);
  const suite = x =>
    !x.apres
      ? "supprimée"
      : Object.keys(x.apres)
          .filter(k => x.avant[k] !== x.apres[k])
          .map(k => `${h(k)} : ${montrerUtil(k, x.avant[k])} devient ${montrerUtil(k, x.apres[k])}`)
          .join("<br>");
  const contrepartie = !K
    ? ""
    : (K.lignes.length || K.notes.length ? html`<h3>Contrepartie</h3>` : "") +
      (K.lignes.length
        ? html`<p class="sous">
              ${K.lignes.length > 1 ? `${K.lignes.length} autres lignes de la même pièce sont concernées.` : "Une autre ligne de la même opération est concernée."}
            </p>
            <div class="defile basse">
              ${tableau(
                ["Ligne", "Date", "Compte", "Libellé", "Montant", K.suivie ? "Ce qui change" : "Ce qui changerait"],
                K.lignes.map(
                  x =>
                    html`<tr>
                      <td>${x.avant.id}</td>
                      <td>${fr(x.avant.date)}</td>
                      <td>${h(x.avant.compte)}<br /><small>${h(nomCompte(x.avant.compte))}</small></td>
                      <td>${h(x.avant.libelle)}</td>
                      <td>${montants(x.avant)}</td>
                      <td>${suite(x)}</td>
                    </tr>`,
                ),
                "",
                "fixe",
              )}
            </div>
            <fieldset class="choix-util">
              <legend>Appliquer à</legend>
              <label
                ><input type="radio" name="contrepartie" value="1" ${K.suivie ? "checked" : ""} /> la ligne et sa
                contrepartie</label
              ><label
                ><input type="radio" name="contrepartie" value="" ${K.suivie ? "" : "checked"} /> cette ligne
                seulement</label
              >
            </fieldset>`
        : "") +
      (K.notes.length
        ? html`<div class="info">
            <ul>
              ${K.notes.map(x => html`<li>${h(x)}</li>`).join("")}
            </ul>
          </div>`
        : "");
  const etat = x => {
    const change = k => !x.avant || !x.apres || x.avant[k] !== x.apres[k],
      ks = [...new Set([...Object.keys(x.avant ?? {}), ...Object.keys(x.apres ?? {})])]
        .sort((a, b) => change(b) - change(a))
        .filter(
          k =>
            !K ||
            (change(k) && ((x.avant && x.apres) || x.avant?.[k] || x.apres?.[k])) ||
            ["id", "date", "compte"].includes(k),
        );
    return tableau(
      ["Colonne", "Avant", "Après"],
      ks.map(k => {
        const a = x.avant?.[k],
          b = x.apres?.[k];
        return html`<tr${change(k) ? ' class="change"' : ""}><td>${h(k)}</td><td>${x.avant ? montrerUtil(k, a) : "<i>absente</i>"}</td><td>${x.apres ? montrerUtil(k, b) : "<i>supprimée</i>"}</td></tr>`;
      }),
      "",
      "fixe",
    );
  };
  const w = fenetre(
    html`<h2>${h(quoi)}</h2>
      <div class="defile ${K?.lignes.length ? "basse" : "haute"}">
        ${(K?.suivie ? R.touchees.slice(0, 1) : R.touchees)
          .map(
            x =>
              html`<h3>Table ${h(x.table)}</h3>
                ${etat(x)}`,
          )
          .join("")}
      </div>
      ${contrepartie}
      ${R.approbations.length ? message(html`<b>L'approbation des comptes ${R.approbations.join(", ")} sera annulée</b>, car leurs écritures changent. Vous pourrez les approuver à nouveau dans « Contrôle des exercices ».`, "err") : ""}
      ${R.clos.length ? message(html`<b>Exercice ${R.clos.join(", ")} clôturé.</b> Les comptes approuvés et les documents déjà remis aux copropriétaires ne correspondront plus à ce qui est affiché.`, "err") : ""}
      ${
        R.creees.length
          ? html`<div class="info err">
              <p><b>Ce changement crée ${R.creees.length > 1 ? "des incohérences" : "une incohérence"} :</b></p>
              <ul>
                ${R.creees
                  .slice(0, 12)
                  .map(x => html`<li>${h(x)}</li>`)
                  .join("")}
              </ul>
              <p>Vous pouvez l'enregistrer quand même, par exemple si une autre ligne doit être corrigée ensuite.</p>
            </div>`
          : message(`Les contrôles ne trouvent aucune incohérence nouvelle.`, "ok")
      }
      ${
        R.resolues.length
          ? html`<div class="info ok">
              <p>Ce changement corrige :</p>
              <ul>
                ${R.resolues
                  .slice(0, 12)
                  .map(x => html`<li>${h(x)}</li>`)
                  .join("")}
              </ul>
            </div>`
          : ""
      }
      <div class="actions">
        <button data-ok class="${R.clos.length || R.creees.length ? "danger" : ""}">
          ${h(K?.suivie ? quoi.replace("cette ligne", "la ligne et sa contrepartie") : quoi)}</button
        ><button type="button" class="second" data-fermer>Ne rien changer</button>
      </div>`,
  );
  $$("[name=contrepartie]", w).forEach(x =>
    x.addEventListener("change", async () => {
      try {
        await choisir(x.value === "1");
      } catch (er) {
        dire(er.message, true);
      }
      w.close();
    }),
  );
  $("[data-ok]", w).addEventListener("click", async e => {
    e.target.disabled = true;
    try {
      const r = await appliquer();
      w.close();
      await rester(`Modification enregistrée. Copie d'avant : ${r.copie}.`);
    } catch (er) {
      w.close();
      dire(er.message, true);
    }
  });
}
