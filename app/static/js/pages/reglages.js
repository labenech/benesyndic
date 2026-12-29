/* Page « Coordonnées et courriers ». */
import {$, champs, page, sur} from "../outils/ecran.js";
import {S} from "../outils/etat.js";
import {casePropre, reglagesCommuns} from "../communs/reglages.js";
import {champ, choix, lien, options, titre} from "../outils/composants.js";
import {enregistrer} from "../outils/navigation.js";
import {h, html} from "../outils/texte.js";

function blocCoordonnees({T, p, U}) {
  return html`<div class="bloc">
    <h2>Coordonnées et textes des courriers</h2>
    <form id="p">
      ${Object.entries(T)
        .map(([k, t]) => champ(k, t, p[k]))
        .join("")}${Object.entries(U)
        .map(([k, t]) => html`<label class="plein">${t}<textarea name="${k}" rows="2">${h(p[k])}</textarea></label>`)
        .join("")}<button>Enregistrer</button>
    </form>
  </div>`;
}

function blocMails({p}) {
  return html`<div class="bloc">
    <h2>Mails</h2>
    <p class="sous">Ces réglages ne changent que les mails. Le nom du syndicat reste sur les courriers.</p>
    <form id="mails">
      ${champ("nom_expediteur", "Nom affiché de l'expéditeur (envoi direct)", p.nom_expediteur, 'maxlength="100" placeholder="ex. Copropriété des Lilas"')}
      ${champ("objet_mail", "Début de l'objet des mails", p.objet_mail, 'maxlength="100" placeholder="ex. [Copropriété des Lilas]"')}<label
        class="plein"
        >Signature, sur plusieurs lignes si besoin<textarea name="signature_mail" rows="4" maxlength="1000">
${h(p.signature_mail)}</textarea></label
      ><label class="plein"
        >Message des mails (vide : message automatique)<textarea name="texte_mail" rows="4">
${h(p.texte_mail)}</textarea></label
      ><button>Enregistrer</button>
    </form>
    <p class="sous suite">
      Avec Thunderbird, le nom affiché est celui de votre compte Thunderbird. La signature n'est pas ajoutée si le
      message la contient déjà.
    </p>
    <details>
      <summary>Voir un mail avec ces réglages</summary>
      <p class="tel-quel">${h(p.mail_exemple)}</p>
    </details>
  </div>`;
}

function blocEnveloppe({p}) {
  return html`<div class="bloc">
    <h2>Courriers et enveloppes à fenêtre</h2>
    <p class="sous">
      Les réglages d'origine conviennent à l'enveloppe DL (110 x 220 mm) avec fenêtre à droite. Imprimez la page d'essai
      avant le premier envoi.
    </p>
    <form id="env">
      ${choix(
        "plis",
        "Repères de pliage",
        options(
          [
            ["3", "En trois (enveloppe DL)"],
            ["2", "En deux (enveloppe C5)"],
            ["0", "Aucun"],
          ],
          p.plis || "3",
        ),
      )}
      ${champ("adresse_gauche", "Adresse, depuis le bord gauche (mm)", p.adresse_gauche || "104", 'inputmode="decimal" required', "court")}
      ${champ("adresse_haut", "Adresse, depuis le haut (mm)", p.adresse_haut || "56", 'inputmode="decimal" required', "court")}
      ${casePropre("enveloppe")}<button>Enregistrer</button>${lien("Page d'essai", "gabarit")}
    </form>
  </div>`;
}

export function pageReglages() {
  const p = S.parametres,
    T = {
      syndicat: "Nom du syndicat",
      adresse: "Adresse du syndic",
      cp: "Code postal",
      ville: "Ville",
      email: "Mail",
      immeuble: "Immeuble",
      immeuble_adresse: "Adresse de l'immeuble",
      ordre: "Nom du compte bancaire (ordre)",
      iban: "IBAN",
      bic: "BIC",
    };
  const U = {
    texte_appel: "Texte ajouté aux appels de fonds (facultatif)",
    texte_repartition: "Texte ajouté aux répartitions (facultatif)",
    texte_relance: "Texte des relances",
  };
  const vue = {T, p, U};
  page.innerHTML = [
    titre("Coordonnées et courriers", "Ces informations figurent sur les courriers, les états et les mails."),
    blocCoordonnees(vue),
    blocMails(vue),
    blocEnveloppe(vue),
  ].join("");
  sur("#p", "submit", async f => {
    await enregistrer("parametres", {valeurs: champs(f)}, "Réglages enregistrés.");
  });
  sur("#mails", "submit", async f => {
    await enregistrer("parametres", {valeurs: champs(f)}, "Réglages des mails enregistrés.");
    $("#mails").parentNode.querySelector("details").open = true;
  });
  sur("#env", "submit", async f => {
    await enregistrer(
      "parametres",
      reglagesCommuns(f),
      "Position de l'adresse enregistrée. Vérifiez avec la page d'essai.",
    );
  });
}
