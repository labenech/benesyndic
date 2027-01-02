/* Page « Assemblées générales » : une vue par étape, de l'ordre du jour au procès-verbal. */
import {$, $$, champs, dire, page, sur} from "../outils/ecran.js";
import {afficher, enQuittant, enregistrer} from "../outils/navigation.js";
import {champ, choix, lien, message, options, tableau, titre, zone} from "../outils/composants.js";
import {cleCourante, nomCle, oAnnees, oCles, S} from "../outils/etat.js";
import {envoyer, lire} from "../outils/serveur.js";
import {fr, h, html, nb} from "../outils/texte.js";
import {ouvrirEnvoi} from "../communs/envoi.js";

let vueAg = null;

enQuittant(() => {
  vueAg = null;
});

const VUES_AG = {
  prep: "1. Ordre du jour",
  envoi: "2. Convocation",
  pres: "3. Présences",
  votes: "4. Votes",
  pv: "5. Procès-verbal",
};

const NATURES_AG = [
  ["annuelle", "Annuelle"],
  ["ordinaire", "Ordinaire"],
  ["extraordinaire", "Extraordinaire"],
];

const texteHtml = t => h(t).replace(/\n/g, "<br>");

export function pageAssemblees(arg) {
  return arg ? pageAssemblee(Number(arg)) : pageListeAg();
}

async function pageListeAg() {
  vueAg = null;
  const R = await lire("assemblees"),
    p = S.parametres,
    derniere = R.assemblees[0];
  page.innerHTML =
    titre(
      "Assemblées générales",
      "Préparez l'ordre du jour, envoyez les convocations, notez les présences et les votes : l'application calcule les majorités et rédige le procès-verbal.",
    ) +
    html`<div class="bloc">
        ${tableau(
          ["Date", "Assemblée", "État", ""],
          R.assemblees.map(
            a =>
              html`<tr>
                <td>${fr(a.date)}</td>
                <td><a href="#assemblee/${a.id}">Assemblée générale ${h(a.nature)}</a></td>
                <td>${a.terminee_le ? "Terminée" : "En préparation"}</td>
                <td class="n">
                  <button class="danger petit" data-x="${a.id}" data-d="${fr(a.date)}">Supprimer</button>
                </td>
              </tr>`,
          ),
          "Aucune assemblée pour le moment.",
        )}
      </div>
      <div class="bloc">
        <h2>Nouvelle assemblée</h2>
        <form id="neuf-ag">
          ${champ("date", "Date", "", 'type="date" required', "court")}
          ${champ("heure", "Heure", derniere?.heure || "19:00", 'type="time"', "court")}
          ${champ("lieu", "Lieu", derniere?.lieu ?? "")}
          ${choix("nature", "Nature", options(NATURES_AG, "annuelle"), "", "court")}
          ${choix("annee", "Exercice à approuver", oAnnees(new Date().getFullYear() - 1), "", "court")}
          ${choix("cle", "Tantièmes de vote", oCles(derniere?.cle ?? cleCourante()))}
          ${choix("source", "Ordre du jour de départ", options([["habituel", "Questions habituelles d'une assemblée annuelle"], ...R.assemblees.map(a => [a.id, `Reprendre celui du ${fr(a.date)}`]), ["vide", "Vide, pour cocher les points un par un"]], derniere?.id ?? "habituel"))}<button>
            Créer l'assemblée
          </button>
        </form>
        <p class="sous suite">
          Chaque copropriétaire vote selon sa quote-part des parties communes, fixée par le règlement de copropriété
          (loi du 10 juillet 1965, article 22). Elle peut différer des tantièmes de charges : choisissez la bonne clé.
        </p>
      </div>
      <div class="bloc">
        <h2>Réglages des assemblées</h2>
        <form id="reg-ag">
          ${choix(
            "ag_syndic",
            "Le syndic est",
            options(
              R.coproprietaires.map(c => [c.numero, c.nom]),
              p.ag_syndic,
              "Aucun des copropriétaires",
            ),
          )}${choix(
            "ag_numerotation",
            "Repères des questions",
            options(
              [
                ["lettres", "A, B, C…"],
                ["chiffres", "1, 2, 3…"],
              ],
              p.ag_numerotation ?? "lettres",
            ),
            "",
            "court",
          )}
          ${zone("ag_texte_convocation", "Début de la convocation ({nature} et {adresse} sont remplacés ; vide : texte d'origine)", p.ag_texte_convocation || "", 3, `placeholder="${h(R.intro)}"`)}<button
            class="second"
          >
            Enregistrer
          </button>
        </form>
      </div>`;
  sur("#neuf-ag", "submit", async f => {
    const r = await envoyer("assemblee_creer", champs(f));
    vueAg = "prep";
    location.hash = `assemblee/${r.id}`;
    dire("Assemblée créée. Relisez les textes proposés.");
  });
  sur("#reg-ag", "submit", async f => {
    await enregistrer("parametres", {valeurs: champs(f)}, "Réglages enregistrés.");
  });
  sur("[data-x]", "click", async e => {
    if (
      confirm(
        `Supprimer l'assemblée du ${e.dataset.d}, avec ses présences et ses votes ? Une copie des données est faite avant.`,
      )
    ) {
      await envoyer("assemblee_supprimer", {id: Number(e.dataset.x)});
      await afficher();
      dire("Assemblée supprimée.");
    }
  });
}

async function pageAssemblee(id) {
  const A = await lire("assemblee", {id}),
    a = A.assemblee;
  vueAg ??= a.terminee_le ? "pv" : "prep";
  page.innerHTML =
    html`<p class="retour"><a href="#assemblee">Toutes les assemblées</a></p>` +
    titre(
      `Assemblée générale ${a.nature} du ${fr(a.date)}`,
      `${A.participants.length} copropriétaires, ${nb(A.total)} voix (${nomCle(a.cle)})${A.sans_voix.length ? `. Sans voix, car propriété du syndicat : lot${A.sans_voix.length > 1 ? "s" : ""} ${A.sans_voix.join(", ")}` : ""}.`,
    ) +
    html`<div class="onglets">
      ${Object.entries(VUES_AG)
        .map(([k, t]) => html`<button data-vue="${k}" aria-pressed="${k === vueAg}">${t}</button>`)
        .join("")}
    </div>` +
    (a.terminee_le
      ? message(
          html`Assemblée terminée : les voix et les votes sont figés.
            <button class="second petit" id="rouvrir">Rouvrir pour corriger</button>`,
          "ok",
        )
      : "") +
    html`<div id="ag"></div>`;
  sur("[data-vue]", "click", b => {
    vueAg = b.dataset.vue;
    return pageAssemblee(id);
  });
  sur("#rouvrir", "click", async () => {
    if (confirm("Rouvrir l'assemblée ? Les voix seront recalculées d'après les lots possédés à sa date.")) {
      await envoyer("assemblee_rouvrir", {id});
      await pageAssemblee(id);
    }
  });
  const refaire = async (m, y = window.scrollY) => {
    await pageAssemblee(id);
    window.scrollTo(0, y);
    if (m) dire(m);
  };
  ({prep: agPreparer, envoi: agConvoquer, pres: agPresences, votes: agVotes, pv: agPv})[vueAg]($("#ag"), A, a, refaire);
  if (a.terminee_le)
    $$(
      "#ag form input, #ag form select, #ag form textarea, #ag form button:not([data-libre]), #ag [data-edit]",
    ).forEach(e => {
      e.disabled = true;
    });
}

function agPreparer(z, A, a, refaire) {
  const M = Object.entries(A.majorites);
  z.innerHTML =
    html`<div class="bloc">
        <h2>Questions à l'ordre du jour</h2>
        ${
          A.resolutions
            .map(
              r =>
                html`<div class="question${r.sous ? " sous-question" : ""}">
                  <div>
                    <b>${h(r.repere)}) ${h(r.titre)}</b>
                    <small>(${h(A.majorites[r.majorite])}${r.cle ? `, ${h(nomCle(r.cle))}` : ""})</small
                    >${r.texte ? html`<p>${texteHtml(r.texte)}</p>` : ""}
                  </div>
                  <div class="n">
                    <button class="second petit" data-edit data-haut="${r.id}" aria-label="Monter ${h(r.titre)}">
                      ↑
                    </button>
                    <button class="second petit" data-edit data-bas="${r.id}" aria-label="Descendre ${h(r.titre)}">
                      ↓
                    </button>
                    <button class="second petit" data-edit data-mod="${r.id}">Modifier</button>
                    <button class="danger petit" data-edit data-sup="${r.id}">Retirer</button>
                  </div>
                </div>`,
            )
            .join("") || html`<p class="vide">Cochez les points classiques ci-dessous, ou ajoutez une question.</p>`
        }
      </div>
      <div class="bloc" id="bloc-classiques">
        <h2>Ajouter des points classiques</h2>
        <p class="sous">
          Cochez ceux à inclure. Chacun se range à sa place habituelle et reste modifiable. Complétez ensuite les « … »
          des textes proposés.
        </p>
        <form id="classiques">
          <div class="classiques plein">
            ${A.classiques
              .map(
                x =>
                  html`<label class="case"
                    ><input
                      type="checkbox"
                      name="code"
                      value="${x.code}"
                      ${x.present || x.propose ? "checked" : ""}
                      ${x.present ? "disabled" : ""}
                    /><span
                      >${h(x.titre)}
                      <small>${x.present ? "déjà à l'ordre du jour" : h(A.majorites[x.majorite])}</small></span
                    ></label
                  >`,
              )
              .join("")}
          </div>
          <button>Ajouter les points cochés</button>
        </form>
      </div>
      <div class="bloc" id="bloc-q">
        <h2>Ajouter une question</h2>
        <form id="q">
          ${choix(
            "modele",
            "Partir d'un modèle",
            options(
              A.modeles.filter(x => x.titre).map(x => [x.code, x.titre]),
              "",
              "Question libre",
            ),
          )}
          ${choix("majorite", "Majorité", options(M, "24"), "", "court")}
          ${choix("cle", "Votent", oCles("", "Tous les copropriétaires"))}
          <label id="candidat" hidden
            >Candidat<select>
              ${options([...A.personnes.map(x => [x, x]), ["*", "Autre personne"]], "", "À choisir")}
            </select></label
          >
          ${champ("titre", "Intitulé", "", 'required maxlength="200"', "plein")}
          ${zone("texte", "Projet de résolution (une ligne qui commence par un tiret devient une puce)", "", 6)}
          <label class="case"
            ><input type="checkbox" name="sous" value="1" />Vote séparé rattaché à la question précédente (par exemple
            un candidat)</label
          ><button>Enregistrer la question</button>
          <button type="button" class="second" id="annuler-q" hidden>Annuler</button>
        </form>
        <p class="sous suite">
          Article 24 : majorité des voix exprimées. Article 25 : plus de la moitié de toutes les voix, absents compris.
          Article 26 : plus de la moitié des copropriétaires et deux tiers des voix. Dans un texte, {président},
          {scrutateurs} et {secrétaire} sont remplacés par les personnes désignées.
        </p>
      </div>` + agPoints(A);
  sur("#classiques", "submit", async f => {
    const r = await envoyer("points_classiques", {assemblee: a.id, codes: new FormData(f).getAll("code")});
    await refaire(r.nombre > 1 ? `${r.nombre} points ajoutés.` : "Point ajouté.");
  });
  let id = null;
  const f = $("#q"),
    E = f.elements;
  // Pour « Élection de … », le nom choisi remplace celui de l'intitulé et du texte.
  const CANDIDAT = "Élection de ",
    listeC = $("#candidat select"),
    nomC = () => E.titre.value.slice(CANDIDAT.length).trim();
  const montrerCandidat = () => {
    const vote = E.titre.value.startsWith(CANDIDAT);
    $("#candidat").hidden = !vote;
    listeC.value = !vote || nomC() === "…" || !nomC() ? "" : A.personnes.includes(nomC()) ? nomC() : "*";
  };
  listeC.addEventListener("change", () => {
    if (listeC.value === "*") {
      E.titre.focus();
      return dire("Écrivez le nom de cette personne dans l'intitulé et dans le texte.");
    }
    const avant = nomC(),
      nom = listeC.value || "…";
    if (avant) E.texte.value = E.texte.value.replaceAll(avant, nom);
    E.titre.value = CANDIDAT + nom;
  });
  E.titre.addEventListener("change", montrerCandidat);
  E.modele.addEventListener("change", () => {
    const x = A.modeles.find(y => y.code === E.modele.value);
    if (x) {
      E.titre.value = x.titre;
      E.texte.value = x.texte;
      E.majorite.value = x.majorite;
      E.sous.checked = x.code === "candidat";
    }
    montrerCandidat();
  });
  sur("[data-mod]", "click", b => {
    const r = A.resolutions.find(x => x.id === Number(b.dataset.mod));
    id = r.id;
    E.modele.value = "";
    E.titre.value = r.titre;
    E.texte.value = r.texte;
    E.majorite.value = r.majorite;
    E.cle.value = r.cle ?? "";
    E.sous.checked = Boolean(r.sous);
    montrerCandidat();
    $("#bloc-q h2").textContent = `Modifier : ${r.repere}) ${r.titre}`;
    $("#annuler-q").hidden = false;
    $("#bloc-q").scrollIntoView({behavior: "smooth"});
  });
  sur("#annuler-q", "click", () => refaire());
  sur("#q", "submit", async () => {
    await envoyer("resolution", {
      id,
      assemblee: a.id,
      valeurs: {
        titre: E.titre.value.trim(),
        texte: E.texte.value.trim(),
        majorite: E.majorite.value,
        cle: E.cle.value,
        sous: E.sous.checked ? 1 : 0,
      },
    });
    await refaire("Question enregistrée.");
  });
  const deplacer = (sel, k, sens) =>
    sur(sel, "click", async b => {
      await envoyer("resolution_deplacer", {id: Number(b.dataset[k]), sens});
      await refaire();
    });
  deplacer("[data-haut]", "haut", -1);
  deplacer("[data-bas]", "bas", 1);
  sur("[data-sup]", "click", async b => {
    if (confirm("Retirer cette question de l'ordre du jour ?")) {
      await envoyer("resolution_supprimer", {id: Number(b.dataset.sup)});
      await refaire("Question retirée.");
    }
  });
}

const agPoints = A =>
  A.points.length
    ? html`<div class="info">
        <p><strong>À vérifier</strong></p>
        <ul>
          ${A.points.map(p => html`<li>${h(p)}</li>`).join("")}
        </ul>
      </div>`
    : "";

function agConvoquer(z, A, a, refaire) {
  const pieces = a.pieces.split(","),
    autres = a.autres_pieces.trim();
  z.innerHTML =
    message(
      html`Dernier jour pour remettre ou présenter la convocation : <strong>${fr(A.limites.convocation)}</strong>.
        Prévoyez quelques jours de plus pour un envoi postal.<br />Dernier jour pour recevoir un vote par correspondance
        : <strong>${fr(A.limites.vote)}</strong>.`,
    ) +
    agPoints(A) +
    html`<div class="bloc">
        <h2>Convocation</h2>
        <form id="conv">
          ${champ("date", "Date de l'assemblée", a.date, 'type="date" required', "court")}
          ${champ("heure", "Heure", a.heure, 'type="time"', "court")} ${champ("lieu", "Lieu", a.lieu)}
          ${choix("nature", "Nature", options(NATURES_AG, a.nature), "", "court")}
          ${choix("cle", "Tantièmes de vote", oCles(a.cle))}
          ${choix("annee", "Exercice à approuver", oAnnees(a.annee), "", "court")}
          ${champ("convoquee_le", "Date de la convocation", a.convoquee_le, 'type="date"', "court")}
          ${zone("precisions", "Précisions (accès, lien de visioconférence…)", a.precisions, 2)}
          ${champ("consultation", "Les pièces justificatives peuvent être consultées…", a.consultation, "", "plein")}
          <fieldset class="plein">
            <legend>Pièces jointes préparées par l'application</legend>
            ${Object.entries(A.pieces)
              .map(
                ([k, t]) =>
                  html`<label class="case"
                    ><input
                      type="checkbox"
                      name="piece"
                      value="${k}"
                      ${pieces.includes(k) ? "checked" : ""}
                    />${h(t)}</label
                  >`,
              )
              .join("")}
          </fieldset>
          ${zone("autres_pieces", "Autres pièces à joindre vous-même, une par ligne (devis, contrat du syndic…)", a.autres_pieces, 2)}<button>
            Enregistrer
          </button>
        </form>
      </div>
      <div class="bloc">
        <h2>Documents</h2>
        <div class="actions">
          ${lien("Convocations", "convocation", {id: a.id})} ${lien("Pouvoirs", "pouvoir", {id: a.id})}
          ${lien("Votes par correspondance", "vote", {id: a.id})}<button class="second" id="pdf-ag">
            Créer un dossier par copropriétaire</button
          ><button id="mail-ag">Envoyer par mail</button>
        </div>
        ${autres ? html`<p class="doit">Vos autres pièces ne partent pas avec l'envoi par mail de l'application : ${h(autres.split("\n").join(", "))}. Envoyez-les en même temps.</p>` : ""}
      </div>`;
  sur("#conv", "submit", async f => {
    const v = champs(f);
    delete v.piece;
    await envoyer("assemblee_modifier", {id: a.id, valeurs: {...v, pieces: new FormData(f).getAll("piece").join(",")}});
    await refaire("Convocation enregistrée.");
  });
  sur("#pdf-ag", "click", async () => {
    dire("Création des PDF en cours…");
    const r = await envoyer("pdf", {genre: "convocation", id: a.id, ouvrir: true});
    dire(`Dossier de ${r.nombre} copropriétaires créé dans ${r.dossier}.`);
  });
  let date = a.convoquee_le;
  sur("#mail-ag", "click", () =>
    ouvrirEnvoi({genre: "convocation", id: a.id}, null, async () => {
      if (!date && !a.terminee_le) {
        date = S.aujourdhui;
        await envoyer("assemblee_modifier", {id: a.id, valeurs: {convoquee_le: date}});
      }
    }),
  );
}

function agPresences(z, A, a, refaire) {
  const P = A.participants,
    venus = P.filter(p => p.mode !== "absent"),
    somme = L => nb(Math.round(L.reduce((s, p) => s + p.voix, 0) * 1e6) / 1e6);
  z.innerHTML =
    html`<div class="grille">
        <div class="chiffre">
          <span>Présents, représentés ou votant par correspondance</span
          ><strong>${venus.length} sur ${P.length}</strong>
        </div>
        <div class="chiffre"><span>Voix</span><strong>${somme(venus)} sur ${nb(A.total)}</strong></div>
      </div>
      <div class="bloc">
        <form id="pres">
          ${tableau(
            ["Copropriétaire", ">Voix", "Participation", "Précisions"],
            P.map(p => {
              const c = `data-c="${h(p.numero)}"`;
              return html`<tr>
                <td>${h(p.nom)}<br /><small>Lot${p.lots.length > 1 ? "s" : ""} ${p.lots.join(", ")}</small></td>
                <td class="n">${nb(p.voix)}</td>
                <td>
                  <select ${c} data-k="mode" aria-label="Participation de ${h(p.nom)}">
                    ${options(Object.entries(A.modes), p.mode)}
                  </select>
                </td>
                <td>
                  <div class="ligne">
                    ${
                      p.mode === "represente"
                        ? html`<label
                              >Mandataire<select ${c} data-k="mandataire">
                                ${options(
                                  P.filter(x => x.numero !== p.numero && x.numero !== S.parametres.ag_syndic).map(x => [
                                    x.numero,
                                    x.nom,
                                  ]),
                                  p.mandataire,
                                  "Autre personne",
                                )}
                              </select></label
                            >${p.mandataire ? "" : html`<label>Nom<input ${c} data-k="mandataire_nom" class="texte" value="${h(p.mandataire_nom)}" /></label>`}<label
                              class="case"
                              ><input type="checkbox" ${c} data-k="en_blanc" ${p.en_blanc ? "checked" : ""} />Pouvoir
                              reçu en blanc</label
                            >`
                        : p.mode === "correspondance"
                          ? html`<label
                                >Reçu le<input
                                  type="date"
                                  ${c}
                                  data-k="recu_le"
                                  class="texte"
                                  value="${h(p.recu_le)}" /></label
                              ><label class="case"
                                ><input
                                  type="checkbox"
                                  ${c}
                                  data-k="second_vote"
                                  ${p.second_vote ? "checked" : ""}
                                />Garde son vote au second tour</label
                              >`
                          : ""
                    }${
                      ["present", "visio", "represente"].includes(p.mode)
                        ? html`<label class="court"
                              >Arrivée<input type="time" ${c} data-k="arrivee" value="${h(p.arrivee)}" /></label
                            ><label class="court"
                              >Départ<input type="time" ${c} data-k="depart" value="${h(p.depart)}"
                            /></label>`
                        : ""
                    }
                  </div>
                </td>
              </tr>`;
            }),
          )}
        </form>
        <p class="sous">
          Un vote par correspondance ne compte plus si son auteur vient ou se fait représenter. Indiquez une heure
          d'arrivée ou de départ seulement en dehors des horaires normaux, puis notez « N'a pas voté » pour les
          questions concernées.
        </p>
      </div>
      <div class="bloc">
        <form id="bureau">
          ${agPersonne(A, "president", "Président de séance", a.president)}
          ${agScrutateurs(a.scrutateurs)
            .map((nom, i) => agPersonne(A, "scrutateurs", i ? "Autre scrutateur" : "Scrutateur", nom))
            .join("")}
          ${agPersonne(A, "secretaire", "Secrétaire", a.secretaire)}<button>Enregistrer le bureau</button>
        </form>
        <p class="sous suite">
          Les noms viennent des fiches des copropriétaires. Pour quelqu'un d'autre, choisissez « Autre personne ».
        </p>
        <div class="actions">${lien("Feuille de présence", "presence", {id: a.id})}</div>
      </div>` + agPoints(A);
  // Le mandataire est obligatoire : on le demande avant d'enregistrer « Représenté ».
  sur("#pres [data-k]", "change", async e => {
    const p = P.find(x => x.numero === e.dataset.c),
      v = {[e.dataset.k]: e.type === "checkbox" ? e.checked : e.value};
    if (v.mode === "represente") {
      const td = e.closest("tr").cells[3],
        libres = P.filter(x => x.numero !== p.numero && x.numero !== S.parametres.ag_syndic);
      td.innerHTML = html`<div class="ligne">
        <label
          >Mandataire<select>
            ${options(
              libres.map(x => [x.numero, x.nom]),
              "",
              "Autre personne",
            )}
          </select></label
        ><label>Nom, si c'est une autre personne<input class="texte" /></label
        ><button type="button">Enregistrer le pouvoir</button>
      </div>`;
      $("button", td).addEventListener("click", async () => {
        try {
          await envoyer("assemblee_presence", {
            id: a.id,
            coproprietaire: p.numero,
            valeurs: {mode: "represente", mandataire: $("select", td).value, mandataire_nom: $("input", td).value},
          });
          await refaire("Pouvoir enregistré.");
        } catch (er) {
          dire(er.message, true);
        }
      });
      return;
    }
    if (e.dataset.k === "mandataire" && !e.value) {
      const n = prompt("Nom du mandataire :");
      if (!n) return refaire();
      v.mandataire_nom = n;
    }
    const dedans = m => ["present", "visio", "represente"].includes(m);
    if (
      v.mode &&
      v.mode !== p.mode &&
      !(dedans(v.mode) && dedans(p.mode)) &&
      A.resolutions.some(r => r.votes[`${p.numero}|1`]) &&
      !confirm(`Les votes déjà saisis de ${p.nom} seront effacés. Continuer ?`)
    )
      return refaire();
    try {
      await envoyer("assemblee_presence", {id: a.id, coproprietaire: p.numero, valeurs: v});
    } catch (er) {
      await refaire();
      throw er;
    }
    await refaire();
  });
  sur("#bureau [data-qui]", "change", liste => {
    const autre = liste.value === "*";
    saisie(liste).closest("label").hidden = !autre;
    if (autre) saisie(liste).focus();
  });
  sur("#bureau", "submit", async f => {
    const noms = qui => [...new Set($$(`[data-qui="${qui}"]`, f).map(personneChoisie).filter(Boolean))].join(", ");
    await envoyer("assemblee_modifier", {
      id: a.id,
      valeurs: {president: noms("president"), scrutateurs: noms("scrutateurs"), secretaire: noms("secretaire")},
    });
    await refaire("Bureau enregistré.");
  });
}

/** Choix d'une personne dans les fiches des copropriétaires, ou d'une autre dont on écrit le nom. */
const agPersonne = (A, qui, lib, nom) => {
  const autre = Boolean(nom) && !A.personnes.includes(nom);
  return html`<label
      >${h(lib)}<select data-qui="${qui}">
        ${options([...A.personnes.map(x => [x, x]), ["*", "Autre personne"]], autre ? "*" : nom, "À désigner")}
      </select></label
    ><label ${autre ? "" : "hidden"}
      >Nom de cette personne<input value="${h(autre ? nom : "")}" maxlength="120"
    /></label>`;
};

const saisie = liste => $("input", liste.closest("label").nextElementSibling);
const personneChoisie = liste => (liste.value === "*" ? saisie(liste).value.trim() : liste.value);

/** Les scrutateurs déjà désignés, et une ligne de plus. */
const agScrutateurs = texte => [
  ...texte
    .split(/\s*[,;]\s*|\s+et\s+(?=(?:M|Mme|Mlle)\b)/)
    .map(x => x.trim())
    .filter(Boolean),
  "",
];

const VOTES_AG = [
  ["pour", "Pour"],
  ["contre", "Contre"],
  ["abstention", "Abstention"],
  ["absent", "N'a pas voté"],
];

function agResultat(A, d) {
  const v = d.voix,
    detail = `${nb(v.pour)} pour, ${nb(v.contre)} contre, ${nb(v.abstention)} abstention${v.defaillant ? `, ${nb(v.defaillant)} assimilé défaillant` : ""}, sur ${nb(d.total)} voix`;
  const etat = d.en_attente
    ? ["", `Vote à compléter (${d.manquants.length})`]
    : d.adoptee
      ? ["ok", "Approuvée"]
      : ["err", "Rejetée"];
  return html`<div class="info ${etat[0]}">
    <p>
      <strong>${etat[1]}</strong>, ${h(A.majorites[d.majorite])} :
      ${detail}${d.majorite === "26" ? `, ${d.qui.pour.length} copropriétaires sur ${d.nombre}` : ""}.
    </p>
  </div>`;
}

function agVotes(z, A, a, refaire) {
  const V = A.participants.filter(p => p.mode !== "absent");
  if (!V.length) {
    z.innerHTML = message(`Notez d'abord les présences.`);
    return;
  }
  const saisie = (r, tour) =>
    html`<div class="votes">
        ${V.filter(p => r.voix[p.numero] && !(tour === 2 && p.mode === "correspondance"))
          .map(
            p =>
              html`<label
                >${h(p.nom)}
                (${nb(r.voix[p.numero])})${p.mode === "correspondance" ? ", par correspondance" : ""}<select
                  data-edit
                  data-v="${r.id}"
                  data-t="${tour}"
                  data-c="${h(p.numero)}"
                >
                  ${options(VOTES_AG, r.votes[`${p.numero}|${tour}`], "À saisir")}
                </select></label
              >`,
          )
          .join("")}
      </div>
      <div class="actions">
        <button class="second petit" data-edit data-tous="${r.id}" data-t="${tour}">Compléter par « Pour »</button>
      </div>`;
  z.innerHTML = A.resolutions
    .map(r => {
      const vote = r.majorite !== "sans" && !r.retiree,
        [d1, d2] = r.resultats;
      return html`<div class="bloc" id="r${r.id}">
        <h2>${h(r.repere)}) ${h(r.titre)}</h2>
        ${
          r.texte
            ? html`<details>
                <summary>Projet de résolution</summary>
                <p>${texteHtml(r.texte)}</p>
              </details>`
            : ""
        }
        ${vote ? saisie(r, 1) + agResultat(A, d1) : ""}
        ${
          vote && d1.second_possible
            ? r.second
              ? html`<h2>Second vote, ${h(A.majorites[d2.majorite])}</h2>
                  ${saisie(r, 2)}${agResultat(A, d2)}<button
                    class="second petit"
                    data-edit
                    data-second="${r.id}"
                    data-s="0"
                  >
                    Annuler le second vote
                  </button>`
              : message(
                  html`La majorité n'est pas atteinte, mais un second vote immédiat est possible.
                    <button class="petit" data-edit data-second="${r.id}" data-s="1">Procéder au second vote</button>`,
                )
            : ""
        }
        <details ${r.commentaire || r.amendee || r.retiree ? "open" : ""}>
          <summary>${vote ? "Amendement, commentaires ou réserves" : "Compte rendu"}</summary>
          <form data-r="${r.id}">
            ${r.majorite === "sans" ? "" : zone("texte_adopte", "Texte amendé en séance (vide : texte inchangé). Un vote par correspondance favorable ne compte alors plus.", r.texte_adopte, 3)}
            ${zone("commentaire", r.majorite === "sans" ? "Ce qui a été dit" : "Commentaires et réserves, repris au procès-verbal", r.commentaire, 2)}<label
              class="case"
              ><input type="checkbox" name="retiree" value="1" ${r.retiree ? "checked" : ""} />Question non traitée en
              séance</label
            ><button class="second">Enregistrer</button>
          </form>
        </details>
      </div>`;
    })
    .join("");
  sur("[data-v]", "change", async e => {
    await envoyer("vote", {id: Number(e.dataset.v), tour: Number(e.dataset.t), votes: {[e.dataset.c]: e.value}});
    await refaire();
  });
  sur("[data-tous]", "click", async b => {
    const S2 = $$(`[data-v="${b.dataset.tous}"][data-t="${b.dataset.t}"]`).filter(x => !x.value);
    const corr = new Set(V.filter(p => p.mode === "correspondance").map(p => p.numero));
    await envoyer("vote", {
      id: Number(b.dataset.tous),
      tour: Number(b.dataset.t),
      votes: Object.fromEntries(S2.filter(x => !corr.has(x.dataset.c)).map(x => [x.dataset.c, "pour"])),
    });
    await refaire(
      S2.some(x => corr.has(x.dataset.c))
        ? "Les votes par correspondance se saisissent un par un, d'après le formulaire."
        : "",
    );
  });
  sur("[data-second]", "click", async b => {
    await envoyer("resolution", {id: Number(b.dataset.second), valeurs: {second: Number(b.dataset.s)}});
    await refaire();
  });
  sur("[data-r]", "submit", async f => {
    const v = champs(f);
    await envoyer("resolution", {id: Number(f.dataset.r), valeurs: {...v, retiree: v.retiree ? 1 : 0}});
    await refaire("Enregistré.");
  });
}

function agPv(z, A, a, refaire) {
  z.innerHTML =
    agPoints(A) +
    html`<div class="bloc">
        <h2>Résultats</h2>
        ${tableau(
          ["Question", "Majorité", ">Pour", ">Contre", ">Abstention", "Résultat"],
          A.resolutions.map(r => {
            const d = r.resultats.at(-1);
            return html`<tr>
              <td>${h(r.repere)}) ${h(r.titre)}</td>
              <td>${h(A.majorites[d?.majorite ?? r.majorite])}${d?.tour === 2 ? ", second vote" : ""}</td>
              ${
                d
                  ? html`<td class="n">${nb(d.voix.pour)}</td>
                      <td class="n">${nb(d.voix.contre)}</td>
                      <td class="n">${nb(d.voix.abstention)}</td>
                      <td>
                        ${d.en_attente ? "À compléter" : d.adoptee ? "Approuvée" : html`<span class="doit">Rejetée</span>`}
                      </td>`
                  : html`<td></td>
                      <td></td>
                      <td></td>
                      <td>${r.retiree ? "Non traitée" : "Sans vote"}</td>`
              }
            </tr>`;
          }),
        )}
      </div>
      <div class="bloc">
        <h2>Procès-verbal</h2>
        <form id="fpv">
          ${champ("ouverture", "Séance ouverte à", a.ouverture || a.heure, 'type="time"', "court")}
          ${champ("cloture", "Séance levée à", a.cloture, 'type="time"', "court")}<button class="second">
            Enregistrer les heures
          </button>
        </form>
        <div class="actions">
          ${lien(a.terminee_le ? "Procès-verbal" : "Voir le projet de procès-verbal", "pv", {id: a.id})}
          ${lien("Feuille de présence", "presence", {id: a.id})}${a.terminee_le ? html`${lien("Lettres de notification", "notification", {id: a.id})}<button id="mail-pv">Envoyer par mail</button>` : html`<button id="fin">Terminer l'assemblée</button>`}
        </div>
        <p class="sous suite">
          Le président, le secrétaire et les scrutateurs signent le procès-verbal en fin de séance ou dans les huit
          jours. Il est notifié au plus tard le <strong>${fr(A.limites.notification)}</strong> ; ce délai et celui de
          deux mois pour contester figurent dans la lettre jointe.
        </p>
      </div>`;
  sur("#fpv", "submit", async f => {
    await envoyer("assemblee_modifier", {id: a.id, valeurs: champs(f)});
    await refaire("Heures enregistrées.");
  });
  sur("#fin", "click", async () => {
    const v = champs($("#fpv"));
    if (
      confirm(
        "Terminer l'assemblée ? Les voix et les votes seront figés. Vous pourrez la rouvrir pour corriger une erreur.",
      )
    ) {
      await envoyer("assemblee_modifier", {id: a.id, valeurs: v});
      await envoyer("assemblee_terminer", {id: a.id});
      await refaire("Assemblée terminée. Le procès-verbal est prêt.");
    }
  });
  sur("#mail-pv", "click", () => ouvrirEnvoi({genre: "pv", id: a.id}));
}
