/* Page « Extranet » : BénéSyndic range les fichiers, Google Drive les met en ligne, l'utilisateur partage les dossiers une fois. */
import {$, $$, champs, dire, page, sur} from "../outils/ecran.js";
import {C, doc, envoyer, lire} from "../outils/serveur.js";
import {blocSecours, brancherSecours, copierSecours} from "../communs/secours.js";
import {champ, choix, message, options, tableau, titre} from "../outils/composants.js";
import {h, html, pluriel} from "../outils/texte.js";
import {nomCopro, S} from "../outils/etat.js";

// Extranet : BénéSyndic range les fichiers, Google Drive les met en ligne, l'utilisateur partage les dossiers une fois.
const ETATS = {a_jour: "En place", creer: "À ajouter", refaire: "À mettre à jour", bloque: "Bloqué", non: "Non publié"};

function blocDossier({E}) {
  return html`<div class="bloc">
    <h2>1. Le dossier</h2>
    <form id="dos">
      ${champ("dossier", "Dossier synchronisé par Google Drive", E.dossier || E.proposition, 'required placeholder="G:\\Mon Drive\\Extranet"', "large")}
      ${choix(
        "depuis",
        "À partir de l'année",
        options(
          E.annees.map(a => [a, a]),
          E.depuis,
        ),
        "",
        "court",
      )}<button class="${E.dossier ? "second" : ""}">Enregistrer</button>
    </form>
    ${E.dossier ? "" : html`<p class="vide suite">Installez d'abord <a href="https://www.google.com/drive/download/" target="_blank" rel="noopener">Google Drive pour ordinateur</a> et connectez-le au compte Google de la copropriété. Le dossier sera créé s'il n'existe pas.</p>`}
  </div>`;
}

// Documents à publier, puis partage de chaque dossier.
function blocsPublication({E, groupes, bloc, prives, faire, aPartager}) {
  return !E.dossier
    ? ""
    : html`<div class="bloc">
          <h2>2. Les documents</h2>
          <p class="sous">
            Relisez avant de publier : ce qui est coché dans le dossier commun sera visible de tous. Décochez une
            facture qui concerne une seule personne. Un document décoché est retiré à la prochaine mise à jour.
          </p>
          ${groupes
            .map(g =>
              bloc(
                g,
                E.docs.filter(d => !d.prive && d.groupe === g),
                g === "Documents généraux" || g === String(S.exercice.annee),
              ),
            )
            .join("")}
          <h2 class="suite">Dossiers privés</h2>
          ${
            prives.length
              ? prives
                  .map(n =>
                    bloc(
                      nomCopro(n),
                      E.docs.filter(d => d.prive === n),
                    ),
                  )
                  .join("")
              : html`<p class="vide">Aucun courrier à publier.</p>`
          }
          ${
            E.retirer.length
              ? html`<div class="info">
                  <p>${pluriel(E.retirer.length, "fichier")} à retirer :</p>
                  <ul>
                    ${E.retirer.map(c => html`<li>${h(c)}</li>`).join("")}
                  </ul>
                </div>`
              : ""
          }
          ${E.renommer.length ? message(`À la prochaine mise à jour du dossier, ${E.renommer.map(([x, y]) => `« ${h(x)} » sera renommé « ${h(y)} »`).join(" et ")}. Le contenu et les partages sont gardés.`) : ""}
          <div class="actions">
            <button id="ranger" ${E.present ? "" : "disabled"}>
              ${faire || E.retirer.length || E.renommer.length ? `Mettre le dossier à jour${faire + E.retirer.length ? ` (${faire + E.retirer.length})` : ""}` : "Vérifier le dossier"}
            </button>
          </div>
          <p class="vide suite">
            Déposez vous-même les autres documents (règlement, plans, diagnostics, anciennes factures, anciens appels)
            dans les dossiers créés. BénéSyndic n'y touche pas. Ne mettez rien de personnel dans « 1 Dossiers communs ».
          </p>
        </div>
        <div class="bloc">
          <h2>3. Le partage</h2>
          <p class="sous">
            À faire une fois par dossier sur
            <a href="https://drive.google.com" target="_blank" rel="noopener">drive.google.com</a> : clic droit sur le
            dossier, « Partager », collez les adresses, choisissez « Lecteur », et laissez l'accès général sur « Limité
            ». Ne partagez jamais « 2 Dossiers privés » en entier. Notez ensuite le partage ici : BénéSyndic vous
            préviendra en cas de vente ou de changement d'adresse.
          </p>
          ${tableau(
            ["Dossier", "Partager avec", "État", ""],
            E.partages.map(
              (p, i) =>
                html`<tr>
                  <td>${h(p.dossier)}</td>
                  <td>
                    ${p.mails.map(h).join("<br>") || (p.cle === "commun" || p.retirer.length ? "" : html`<span class="doit">aucune adresse mail</span>`)}${p.sans_mail.length ? html`<br /><small>Sans adresse mail : ${p.sans_mail.map(h).join(", ")}</small>` : ""}
                  </td>
                  <td>
                    ${p.ajouter.length ? html`<span class="doit">Ajouter : ${p.ajouter.map(h).join(", ")}</span><br />` : ""}
                    ${p.retirer.length ? html`<span class="doit">Retirer l'accès : ${p.retirer.map(h).join(", ")}</span>` : ""}
                    ${!p.ajouter.length && !p.retirer.length && p.mails.length ? "Partagé" : ""}
                  </td>
                  <td class="n">
                    ${p.ajouter.length ? html`<button class="second petit" data-cop="${i}">Copier</button> ` : ""}
                    ${p.ajouter.length || p.retirer.length ? html`<button class="petit" data-par="${i}">C'est fait</button>` : ""}
                  </td>
                </tr>`,
            ),
          )}
          ${aPartager ? "" : html`<p class="vide">Tous les partages sont à jour.</p>`}
          <details class="suite">
            <summary>Message à envoyer aux copropriétaires</summary>
            ${champ("objet-msg", "Objet", E.invitation.objet, "", "plein")}<textarea
              id="msg"
              rows="12"
              aria-label="Message"
            >
${h(E.invitation.message)}</textarea>
            <div class="actions">
              <button class="second" id="cop-obj">Copier l'objet</button
              ><button class="second" id="cop-msg">Copier le message</button>
            </div>
          </details>
        </div>`;
}

export async function pageExtranet() {
  const E = await lire("extranet"),
    faire = E.docs.filter(d => ["creer", "refaire"].includes(d.etat)).length,
    aPartager = E.partages.filter(p => p.ajouter.length || p.retirer.length).length;
  const groupes = [...new Set(E.docs.filter(d => !d.prive).map(d => d.groupe))],
    prives = [...new Set(E.docs.filter(d => d.prive).map(d => d.prive))];
  const ligneDoc = d =>
    html`<tr>
      <td>
        ${
          d.fixe
            ? ""
            : html`<input
                type="checkbox"
                data-doc-x="${h(d.cle)}"
                aria-label="Publier ${h(d.titre)}"
                ${d.choisi ? "checked" : ""}
              />`
        }
      </td>
      <td>${h(d.titre)}${d.note ? html`<br /><small>${h(d.note)}</small>` : ""}</td>
      <td class="${d.etat === "bloque" ? "doit" : ""}">${ETATS[d.etat]}</td>
      <td class="n">
        ${d.remplacer ? html`<button class="second petit" data-remplacer="${h(d.cle)}">Remplacer</button> ` : ""}<a
          target="_blank"
          rel="noopener"
          href="${d.facture ? `${C}/facture/${d.facture}` : d.original ? h(`${C}/courrier.pdf?${new URLSearchParams({genre: d.doc, ...d.q})}`) : h(doc(d.doc, d.q))}"
          >Voir</a
        >
      </td>
    </tr>`;
  const bloc = (t, L, ouvert) =>
    html`<details ${ouvert ? "open" : ""}>
      <summary>${h(t)} : ${L.filter(d => d.choisi).length} sur ${L.length}</summary>
      ${tableau(["", "Document", "État", ""], L.map(ligneDoc))}
    </details>`;
  const vue = {E, groupes, bloc, prives, faire, aPartager};
  page.innerHTML = [
    titre(
      "Extranet",
      "BénéSyndic range les documents dans un dossier de cet ordinateur. Google Drive le met en ligne, et vous choisissez qui voit chaque dossier.",
    ),
    E.dossier && !E.present
      ? message(
          `Le dossier ${h(E.dossier)} est introuvable. Ouvrez Google Drive pour ordinateur, puis rechargez cette page.`,
          "err",
        )
      : "",
    E.problemes.map(p => message(h(p), "err")).join(""),
    blocDossier(vue),
    blocsPublication(vue),
    blocSecours(E.secours, E.dossier),
  ].join("");
  const copier = async t => {
    await navigator.clipboard.writeText(t);
    dire("Copié.");
  };
  sur("#dos", "submit", async f => {
    await envoyer("extranet_reglages", champs(f));
    await pageExtranet();
    dire("Dossier enregistré.");
  });
  sur("[data-doc-x]", "change", async c => {
    const o = $$("details").map(d => d.open);
    await envoyer("extranet_choix", {cles: [c.dataset.docX], valeur: c.checked});
    await pageExtranet();
    $$("details").forEach((d, i) => {
      d.open = o[i];
    });
  });
  sur("[data-remplacer]", "click", async b => {
    if (!confirm("Le fichier déjà présent dans le dossier sera remplacé par celui de BénéSyndic. Continuer ?")) return;
    await envoyer("extranet_remplacer", {cle: b.dataset.remplacer});
    await pageExtranet();
    dire("C'est noté. Cliquez sur « Mettre le dossier à jour » pour le remplacer.");
  });
  sur("#ranger", "click", async b => {
    let r,
      faits = 0,
      retires = 0;
    do {
      r = await envoyer("extranet_ranger", {ouvrir: true});
      faits += r.faits;
      retires += r.retires;
      b.textContent = `${r.reste} PDF restants…`;
    } while (r.reste);
    if (E.secours.actif) await copierSecours(b);
    await pageExtranet();
    dire(`${pluriel(faits, "document rangé")}, ${pluriel(retires, "retiré")}. Google Drive les envoie en ligne.`);
    if (r.manquantes)
      dire(`${r.manquantes} facture(s) introuvable(s) dans le dossier « factures » de cette copropriété.`, true);
  });
  sur("[data-cop]", "click", b => copier(E.partages[b.dataset.cop].ajouter.join(", ")));
  sur("[data-par]", "click", async b => {
    const p = E.partages[b.dataset.par];
    await envoyer("extranet_partage", {cle: p.cle, mails: p.mails});
    await pageExtranet();
  });
  sur("#cop-obj", "click", () => copier($('[name="objet-msg"]').value));
  sur("#cop-msg", "click", () => copier($("#msg").value));
  brancherSecours(pageExtranet);
}
