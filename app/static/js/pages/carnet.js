/* Page « Carnet d'entretien ». */
import {$, champs, page, sur} from "../outils/ecran.js";
import {S, vraiesCles} from "../outils/etat.js";
import {brut, centimes, fr, h, html} from "../outils/texte.js";
import {champ, choix, DATE, lien, options, tableau, tdMontantOuVide, titre} from "../outils/composants.js";
import {enregistrer} from "../outils/navigation.js";

const OBJET = "required";

const ANNEE = 'inputmode="numeric" pattern="[0-9]{4}" title="4 chiffres"';

const COUT = 'inputmode="decimal"';

const CARNET = {
  Contrat: [
    "Contrats et assurances",
    [
      ["objet", "Nature", OBJET],
      ["prestataire", "Entreprise (nom, adresse, téléphone)", "zone"],
      ["notes", "Numéro et caractéristiques", "zone"],
      ["fin", "Échéance", DATE, "court"],
    ],
  ],
  Équipement: [
    "Équipements",
    [
      ["objet", "Équipement", OBJET],
      ["notes", "Présence ou détail (oui, non…)"],
    ],
  ],
  Diagnostic: [
    "Diagnostics",
    [
      ["objet", "Nature", OBJET],
      ["debut", "Date", DATE, "court"],
      ["prestataire", "Intervenant", "zone"],
      ["notes", "Résultat", "zone"],
    ],
  ],
  Travaux: [
    "Travaux réalisés",
    [
      ["objet", "Nature", OBJET, "large"],
      ["decision", "Date de décision", DATE, "court"],
      ["debut", "Année de réalisation", ANNEE, "court"],
      ["prestataire", "Entreprise"],
      ["montant", "Coût TTC", COUT, "court"],
      ["notes", "Précisions", "", "large"],
    ],
  ],
  "Travaux prévus": [
    "Travaux prévus (programme pluriannuel)",
    [
      ["objet", "Nature", OBJET, "large"],
      ["decision", "Date de décision", DATE, "court"],
      ["debut", "Année prévue", ANNEE, "court"],
      ["prestataire", "Entreprise"],
      ["montant", "Coût estimé TTC", COUT, "court"],
      ["notes", "Précisions", "", "large"],
    ],
  ],
  "Conseil syndical": [
    "Conseil syndical",
    [
      ["objet", "Nom et prénom", OBJET],
      ["prestataire", "Téléphone"],
      ["notes", "Mail", 'type="email"'],
    ],
  ],
  Information: [
    "Autres informations",
    [
      ["debut", "Date", DATE, "court"],
      ["objet", "Décision ou information", OBJET, "large"],
      ["notes", "Précisions", "", "large"],
    ],
  ],
};

function blocImmeuble({p, oCles}) {
  return html`<div class="bloc">
    <h2>Immeuble et syndic</h2>
    <form id="imm">
      ${champ("carnet_syndic_nom", "Nom du syndic", p.carnet_syndic_nom)}
      ${champ("carnet_syndic_qualite", "Qualité", p.carnet_syndic_qualite || "Syndic bénévole")}
      ${champ("carnet_syndic_tel", "Téléphone du syndic", p.carnet_syndic_tel)}
      ${champ("carnet_construction", "Année de construction", p.carnet_construction)}
      ${champ("carnet_etages", "Étages (ex. RDC + 3)", p.carnet_etages)}
      ${champ("carnet_conseil_fin", "Conseil syndical élu jusqu'en", p.carnet_conseil_fin)}<label class="plein"
        >Règlement de copropriété (notaire, dates, modificatifs)<textarea name="carnet_reglement" rows="4">
${h(p.carnet_reglement)}</textarea></label
      >${choix("carnet_cle1", "Annexe des tantièmes, 1re colonne", oCles("carnet_cle1"))}
      ${choix("carnet_cle2", "2e colonne", oCles("carnet_cle2"))}
      ${champ("carnet_annexe_valeurs", "Tantièmes affichés à la place dans la 1re colonne (ex. 5 = 12, 6 = 8)", p.carnet_annexe_valeurs, "", "large")}<label
        class="plein"
        >Note sous le tableau de l'annexe<textarea name="carnet_annexe_note" rows="2">
${h(p.carnet_annexe_note)}</textarea></label
      ><button>Enregistrer</button>
    </form>
    <p class="sous suite">
      Les adresses et le mail viennent de la page <a href="#reglages">Coordonnées et courriers</a>, les lots et leurs
      surfaces de la page <a href="#lots">Lots et tantièmes</a>. Les tantièmes « affichés à la place » ne changent que
      le document : les appels et les répartitions utilisent toujours ceux de la page Lots et tantièmes.
    </p>
  </div>`;
}

function blocsRubriques({cellule}) {
  return Object.entries(CARNET)
    .map(
      ([k, [t, cols]]) =>
        html`<div class="bloc">
          <h2>${h(t)}</h2>
          ${tableau(
            [...cols.map(([n, l]) => (n === "montant" ? ">" : "") + l), ""],
            S.carnet
              .filter(f => f.rubrique === k)
              .map(
                f =>
                  html`<tr>
                    ${cols.map(c => cellule(f, c)).join("")}
                    <td class="n">
                      <button class="second petit" data-m="${f.id}">Modifier</button>
                      <button class="danger petit" data-s="${f.id}">Supprimer</button>
                    </td>
                  </tr>`,
              ),
            "Rien pour le moment.",
          )}
          <div class="actions"><button class="second petit" data-r="${h(k)}">Ajouter</button></div>
        </div>`,
    )
    .join("");
}

export function pageCarnet() {
  const p = S.parametres,
    oCles = k =>
      options(
        vraiesCles()
          .filter(c => c.active || String(c.id) === p[k])
          .map(c => [c.id, c.libelle]),
        p[k],
        "Aucune",
      );
  const cellule = (f, [n, , x]) =>
    n === "montant"
      ? tdMontantOuVide(f[n])
      : x === DATE
        ? html`<td>
            ${fr(f[n])}${n === "fin" && f[n] && f[n] < S.aujourdhui ? html`<br /><span class="doit">échéance passée</span>` : ""}
          </td>`
        : html`<td>${h(f[n]).replace(/\n/g, "<br>")}</td>`;
  const vue = {p, oCles, cellule};
  page.innerHTML = [
    titre(
      "Carnet d'entretien",
      "Remplissez les rubriques utiles : le document imprimé reprend tout ce qui est ici, et laisse de côté les rubriques vides.",
    ),
    html`<div class="actions tete">${lien("Imprimer le carnet", "carnet", {}, "")}</div>`,
    blocImmeuble(vue),
    html`<div class="bloc" id="saisie">
      <h2></h2>
      <form id="fic"></form>
    </div>`,
    blocsRubriques(vue),
  ].join("");
  let id = null;
  const formulaire = (rub, f) => {
    id = f ? f.id : null;
    $("#saisie h2").textContent = f ? `Modifier : ${f.objet}` : "Ajouter au carnet";
    $("#fic").innerHTML =
      choix(
        "rubrique",
        "Rubrique",
        options(
          Object.entries(CARNET).map(([k, [t]]) => [k, t]),
          rub,
        ),
        f ? "disabled" : "",
      ) +
      CARNET[rub][1]
        .map(([n, l, x, c]) => {
          const v = n === "montant" ? brut(f?.[n]) : (f?.[n] ?? "");
          return x === "zone"
            ? html`<label class="${c || ""}">${h(l)}<textarea name="${n}" rows="3">${h(v)}</textarea></label>`
            : champ(n, l, v, x || "", c || "");
        })
        .join("") +
      html`<button>Enregistrer</button
        >${f ? html` <button type="button" class="second" id="ann">Annuler</button>` : ""}`;
    $("#fic").dataset.rub = rub;
    $('#fic [name="rubrique"]').addEventListener("change", e => formulaire(e.target.value));
    $("#ann")?.addEventListener("click", () => formulaire(rub));
  };
  const montrer = () => {
    $("#saisie").scrollIntoView({behavior: "smooth", block: "center"});
    $('#fic [name="objet"]').focus({preventScroll: true});
  };
  formulaire("Contrat");
  sur("[data-r]", "click", e => {
    formulaire(e.dataset.r);
    montrer();
  });
  sur("[data-m]", "click", e => {
    const f = S.carnet.find(x => x.id === Number(e.dataset.m));
    formulaire(f.rubrique, f);
    montrer();
  });
  sur("[data-s]", "click", async e => {
    if (confirm("Supprimer cette ligne du carnet ?")) {
      await enregistrer("supprimer", {table: "carnet", id: Number(e.dataset.s)}, "Ligne supprimée.");
    }
  });
  sur("#imm", "submit", async f => {
    await enregistrer("parametres", {valeurs: champs(f)}, "Informations enregistrées.");
  });
  sur("#fic", "submit", async f => {
    const v = {...champs(f), rubrique: f.dataset.rub};
    if ("montant" in v) v.montant = v.montant.trim() ? centimes(v.montant) : 0;
    await enregistrer("fiche", {table: "carnet", id, valeurs: v}, "Carnet enregistré.");
  });
}
