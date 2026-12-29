/* Page « Passation » : dossier remis au syndic suivant. */
import {$, $$, champs, dire, page, sur} from "../outils/ecran.js";
import {C, lire} from "../outils/serveur.js";
import {S} from "../outils/etat.js";
import {champ, choix, message, options, tableau, titre} from "../outils/composants.js";
import {fr, h, html, nb, pluriel} from "../outils/texte.js";
import {parLots, taille} from "../outils/fichiers.js";

// Page « Passation » : dossier remis au syndic suivant. Et bloc « Dossier de secours » de la page « Extranet ».
const passer = {fin: "", annees: "10", etapes: ["1", "2", "3"], complements: {}, resultat: null, ident: ""};

export async function pagePassation() {
  const v = passer;
  if (v.ident !== S.copropriete)
    Object.assign(v, {
      ident: S.copropriete,
      fin: "",
      annees: "10",
      etapes: ["1", "2", "3"],
      complements: {},
      resultat: null,
    });
  v.fin ||= S.aujourdhui;
  const E = await lire("passation", {fin: v.fin, annees: v.annees}),
    manque = E.controles.filter(c => !c.ok).length,
    r = v.resultat;
  const nombres = [...new Set([10, 5, 3, 1])]
    .filter(n => n < E.total || n === 10)
    .map(n => [n, n === 1 ? "1 an" : `${n} ans`]);
  page.innerHTML =
    titre(
      "Passation à un nouveau syndic",
      "Un seul fichier compressé, avec les comptes et les documents à remettre à un syndic professionnel ou à un autre bénévole. Rien n'est changé dans vos données.",
    ) +
    html`<div class="bloc">
        <form id="pas-choix">
          ${champ("fin", "Fin de votre mandat", v.fin, 'type="date" required')}
          ${choix("annees", "Années à remettre", options([...nombres, [0, `Toutes (${E.total})`]], v.annees), "", "court")}<button
            class="second"
          >
            Actualiser
          </button>
        </form>
        <p class="sous suite">
          Exercice${E.exercices.length > 1 ? "s" : ""} :
          ${E.exercices.length > 1 ? `${E.exercices[0]} à ${E.exercices.at(-1)}` : E.exercices[0]}.
        </p>
      </div>
      <div class="bloc">
        <h2>1. Les trois étapes</h2>
        <p class="sous">
          Délais de l'article 18-2 de la loi du 10 juillet 1965, comptés depuis la fin du mandat. Vous pouvez tout
          remettre d'un coup, ou une étape à la fois.
        </p>
        ${tableau(
          ["", "Étape", "Contenu", "Date limite", ">Pièces"],
          E.etapes.map(
            e =>
              html`<tr>
                <td>
                  <input
                    type="checkbox"
                    data-etape="${e.numero}"
                    aria-label="Inclure : ${h(e.titre)}"
                    ${v.etapes.includes(String(e.numero)) ? "checked" : ""}
                  />
                </td>
                <td><b>${h(e.titre)}</b></td>
                <td>${h(e.contenu)}</td>
                <td>${fr(e.limite)}<br /><small>${h(e.delai)}</small></td>
                <td class="n">${nb(e.pieces)}</td>
              </tr>`,
          ),
          "",
          "fixe",
        )}
        <p class="vide">
          Avec les étapes 2 ou 3, ${E.donnees} fichiers de données sont ajoutés (tableurs et écritures), pour reprendre
          la comptabilité dans un autre logiciel.
        </p>
      </div>
      <div class="bloc">
        <h2>2. À vérifier avant</h2>
        <p class="sous">
          ${manque ? `${pluriel(manque, "point")} à regarder. Rien ne vous empêche de créer le dossier.` : "Tout est en ordre."}
        </p>
        ${tableau(
          ["Contrôle", "Résultat", ""],
          E.controles.map(
            c =>
              html`<tr>
                <td>${h(c.titre)}</td>
                <td class="${c.ok ? "" : "doit"}">${h(c.texte)}</td>
                <td class="n">${!c.ok && c.lien ? html`<a href="#${h(c.lien)}">Voir</a>` : ""}</td>
              </tr>`,
          ),
          "",
          "fixe",
        )}
      </div>
      <div class="bloc">
        <h2>3. Vos autres documents</h2>
        ${E.generaux.dossier ? (E.generaux.present ? html`<p class="sous">Les fichiers que vous mettez dans <b>${h(E.generaux.dossier)}</b> sont listés ici et joints au dossier (${taille(E.generaux.taille)}). Ils ne sont ni modifiés ni supprimés.</p>` : message(`Le dossier ${h(E.generaux.dossier)} n'est pas accessible. Vérifiez que Google Drive est ouvert et connecté, puis actualisez.`)) : html`<p class="sous">Avec un <a href="#extranet">extranet</a>, les plans, diagnostics et contrats rangés dans ses documents généraux sont listés ici.</p>`}
        <p class="sous">
          Ces lignes sont reprises dans le bordereau. Vous pouvez les laisser vides et les remplir à la main sur le PDF.
          N'écrivez aucun mot de passe.
        </p>
        <form id="pas-comp">
          ${tableau(
            ["Pièce", "Remise", "Précisions"],
            E.a_completer.map(c => {
              const x = v.complements[c.cle] ?? {};
              return html`<tr data-comp="${h(c.cle)}">
                <td>
                  ${h(c.titre)}${
                    c.fichiers.length
                      ? html`<ul class="fichiers">
                          ${c.fichiers.map(f => html`<li><a href="${C}/document-general?${h(new URLSearchParams({chemin: f.chemin}))}" target="_blank" rel="noopener">${h(f.chemin)}</a>${f.lien ? html` <span class="doit">document Google, à exporter en PDF</span>` : f.taille === null ? html` <span class="doit">illisible</span>` : ""}</li>`).join("")}
                        </ul>`
                      : ""
                  }
                </td>
                <td>
                  <select aria-label="Remise : ${h(c.titre)}">
                    ${options(
                      [
                        ["oui", "oui"],
                        ["non", "non"],
                        ["sans objet", "sans objet"],
                      ],
                      x.remis ?? (c.fichiers.some(f => !f.lien) ? "oui" : ""),
                      "à compléter",
                    )}
                  </select>
                </td>
                <td class="reponse">
                  <input maxlength="300" aria-label="Précisions : ${h(c.titre)}" value="${h(x.precision ?? "")}" />
                </td>
              </tr>`;
            }),
            "",
            "fixe",
          )}
        </form>
      </div>
      <div class="bloc">
        <h2>4. Créer le dossier</h2>
        <div class="info">
          <p>
            Ce dossier contient les noms, adresses, mails et comptes des copropriétaires. Remettez-le seulement au
            nouveau syndic, et le bordereau au conseil syndical. Aucun mot de passe n'y est mis.
          </p>
        </div>
        <div class="actions"><button id="pas-go">Créer le dossier de passation</button></div>
        <p class="vide suite">
          Il sera enregistré dans ${h(E.dossier)}. Comptez une à quelques minutes selon le nombre d'années.
        </p>
        ${
          r
            ? html`<div class="info ok">
                  <p><b>Dossier créé :</b> ${h(r.fichier)} (${taille(r.taille)}, ${r.pieces} pièces).</p>
                </div>
                ${
                  r.manquants.length
                    ? html`<details>
                        <summary>
                          ${pluriel(r.manquants.length, "pièce")} non produite${r.manquants.length > 1 ? "s" : ""},
                          notée${r.manquants.length > 1 ? "s" : ""} dans le bordereau
                        </summary>
                        ${tableau(
                          ["Pièce", "Raison"],
                          r.manquants.map(
                            x =>
                              html`<tr>
                                <td>${h(x.piece)}</td>
                                <td>${h(x.raison)}</td>
                              </tr>`,
                          ),
                        )}
                      </details>`
                    : ""
                }`
            : ""
        }
      </div>`;
  const retenir = () => {
    for (const t of $$("[data-comp]"))
      v.complements[t.dataset.comp] = {remis: $("select", t).value, precision: $("input", t).value};
  };
  sur("#pas-comp", "submit", retenir);
  sur("#pas-comp", "input", retenir);
  sur("#pas-choix", "submit", f => {
    retenir();
    Object.assign(v, champs(f), {resultat: null});
    return pagePassation();
  });
  sur("[data-etape]", "change", () => {
    v.etapes = $$("[data-etape]:checked").map(x => x.dataset.etape);
  });
  sur("#pas-go", "click", async b => {
    if (!v.etapes.length) throw new Error("Choisissez au moins une étape.");
    retenir();
    b.textContent = "Préparation…";
    try {
      v.resultat = await parLots(
        "passation_creer",
        {fin: v.fin, annees: Number(v.annees), etapes: v.etapes.map(Number), complements: v.complements, ouvrir: true},
        x => {
          b.textContent = `${x.reste} PDF restants sur ${x.total}…`;
        },
      );
    } finally {
      b.textContent = "Créer le dossier de passation";
    }
    await pagePassation();
    dire("Dossier de passation créé.");
  });
}
