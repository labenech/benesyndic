/* Dossier de secours : copie des données dans un dossier synchronisé, si l'utilisateur l'a activée. */
import {champ, message, tableau} from "../outils/composants.js";
import {champs, dire, sur} from "../outils/ecran.js";
import {envoyer} from "../outils/serveur.js";
import {h, html} from "../outils/texte.js";
import {parLots, taille} from "../outils/fichiers.js";
import {relireEtat, S} from "../outils/etat.js";

export function blocSecours(X, pret) {
  if (!pret) return "";
  const p = X.partage,
    derniere = X.copies[0];
  return html`<div class="bloc secours">
    <h2>4. Le dossier de secours</h2>
    <p class="sous">
      Si vous n'êtes plus là, la copropriété peut continuer : l'application, vos données, la documentation, un dossier
      de passation et un guide pour une personne qui n'y connaît rien.
    </p>
    <div class="info err">
      <p>
        <b>À ne pas partager avec tous les copropriétaires.</b> « ${h(X.dossier)} » contient les comptes, adresses et
        mails de chacun. Partagez-le seulement avec une ou deux personnes de confiance, par exemple du conseil syndical.
        Ne partagez jamais le dossier Extranet entier : tout ce qu'il contient serait visible.
      </p>
    </div>
    ${X.a_relire.length ? message(`Un mot de passe ou un code est peut-être noté ici : ${X.a_relire.slice(0, 8).map(h).join(", ")}. Il serait dans le dossier de secours : retirez-le d'abord.`, "err") : ""}
    <form id="sec">
      <label class="plein"
        ><span
          ><input type="checkbox" name="actif" ${X.actif ? "checked" : ""} /> Activer le dossier de secours</span
        ></label
      >
      ${champ("mail1", "Première personne de confiance (mail)", X.personnes[0] ?? "", 'list="sec-mails"', "large")}
      ${champ("mail2", "Seconde personne (facultatif)", X.personnes[1] ?? "", 'list="sec-mails"', "large")}
      <datalist id="sec-mails">
        ${S.coproprietaires
          .filter(c => c.lots)
          .flatMap(c =>
            (c.emails || c.email || "")
              .split(/\s+/)
              .filter(Boolean)
              .map(a => html`<option value="${h(a)}">${h(c.nom_complet)}</option>`),
          )
          .join("")}
      </datalist>
      <label class="plein"
        >Qui prévenir (noms, téléphones)<textarea name="prevenir" rows="3" maxlength="1000">${h(X.prevenir)}</textarea>
      </label>
      <label class="plein"
        >Où trouver les accès (un endroit ou une personne, jamais le mot de passe lui-même)<textarea
          name="acces"
          rows="3"
          maxlength="1000"
          placeholder="Exemple : enveloppe fermée chez la présidente du conseil syndical"
        >
${h(X.acces)}</textarea>
      </label>
      <button class="second">Enregistrer</button>
    </form>
    ${
      X.actif
        ? html`<h3 class="suite">Copies</h3>
            ${X.vieille ? message(derniere ? "La dernière copie a plus d'un mois et vos données ont changé." : "Aucune copie n'est encore faite.", "err") : ""}
            ${tableau(
              ["Copie", "Taille", "État"],
              X.copies.map(
                (c, i) =>
                  html`<tr>
                    <td>${h(c.nom)}</td>
                    <td>${taille(c.taille)}</td>
                    <td>${i ? "Copie précédente" : X.a_jour ? "À jour" : "Vos données ont changé depuis"}</td>
                  </tr>`,
              ),
              "Aucune copie pour l'instant.",
              "fixe",
            )}
            <div class="actions">
              <button id="sec-go">${X.a_jour ? "Vérifier" : "Mettre à jour maintenant"}</button>
            </div>
            <p class="vide suite">
              La copie se fait aussi quand vous mettez l'extranet à jour et après une clôture, seulement si vos données
              ont changé. Les 3 dernières sont gardées. Vos mots de passe n'y sont jamais.
            </p>
            <h3 class="suite">Partage</h3>
            <p class="sous">
              Sur drive.google.com, clic droit sur « ${h(X.dossier)} », « Partager », « Lecteur », accès général «
              Limité ». Aucun partage n'est fait par BénéSyndic.
            </p>
            ${p.alertes.map(a => message(h(a), "err")).join("")}
            ${
              p.mails.length || p.retirer.length
                ? html`<p>
                      ${p.ajouter.length ? html`<span class="doit">Ajouter : ${p.ajouter.map(h).join(", ")}</span><br />` : ""}
                      ${p.retirer.length ? html`<span class="doit">Retirer l'accès : ${p.retirer.map(h).join(", ")}</span>` : ""}
                      ${!p.ajouter.length && !p.retirer.length ? `Partagé avec ${p.mails.map(h).join(" et ")}.` : ""}
                    </p>
                    ${p.ajouter.length || p.retirer.length ? html`<button class="petit" id="sec-par">C'est fait</button>` : ""}`
                : html`<p class="vide">
                    Aucune personne choisie : le dossier n'est visible que depuis votre compte Google.
                  </p>`
            }`
        : X.copies.length
          ? html`<p class="vide">
              Désactivé. Les copies déjà faites restent dans l'extranet : supprimez-les vous-même si vous n'en voulez
              plus, et retirez les partages.
            </p>`
          : ""
    }
  </div>`;
}

export async function copierSecours(b, montrer) {
  const avant = b?.textContent;
  try {
    return await parLots(
      "secours_copier",
      {},
      montrer ??
        (x => {
          if (b) b.textContent = `Dossier de secours : ${x.reste} PDF restants…`;
        }),
    );
  } finally {
    if (b) b.textContent = avant;
  }
}

export function brancherSecours(ouvrirPage) {
  const rouvrir = async () => {
    await relireEtat();
    await ouvrirPage();
  }; // le tableau de bord et la clôture en tiennent compte aussitôt
  sur("#sec", "submit", async f => {
    const d = champs(f);
    if (
      d.actif &&
      !confirm(
        "Activer le dossier de secours ? Toutes les données de la copropriété seront copiées, sans mot de passe, dans le dossier de l'extranet. Vérifiez que le dossier Extranet n'est pas partagé en entier.",
      )
    )
      return;
    await envoyer("secours_reglages", {
      actif: Boolean(d.actif),
      mails: [d.mail1, d.mail2],
      prevenir: d.prevenir,
      acces: d.acces,
    });
    await rouvrir();
    dire("Réglages du dossier de secours enregistrés.");
  });
  sur("#sec-go", "click", async b => {
    const r = await copierSecours(b);
    await rouvrir();
    dire(
      r.inchange
        ? "Vos données n'ont pas changé : la dernière copie est bonne."
        : `Dossier de secours mis à jour : ${r.copie}.`,
    );
  });
  sur("#sec-par", "click", async () => {
    await envoyer("secours_partage", {});
    await rouvrir();
  });
}

// La clôture est déjà enregistrée : une copie impossible (Google Drive fermé, par exemple) est signalée, sans la remettre en cause.
export async function secoursApresCloture() {
  if (!S.secours_actif) return;
  dire("Clôture enregistrée. Mise à jour du dossier de secours…");
  try {
    await copierSecours(null, x => dire(`Dossier de secours : ${x.reste} PDF restants, laissez cette page ouverte.`));
  } catch (e) {
    alert(`La clôture est enregistrée, mais le dossier de secours n'a pas été mis à jour : ${e.message}`);
  }
}
