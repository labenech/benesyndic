/* Page « Messagerie ». */
import {$, $$, page, sur} from "../outils/ecran.js";
import {S} from "../outils/etat.js";
import {casePropre, reglagesCommuns} from "../communs/reglages.js";
import {champ, choix, message, options, titre} from "../outils/composants.js";
import {enregistrer} from "../outils/navigation.js";
import {envoyer} from "../outils/serveur.js";
import {h, html} from "../outils/texte.js";

function blocEnvoi({D, p}) {
  return html`<div class="bloc">
    <h2>Comment envoyer</h2>
    <div class="modes">
      <label
        ><input type="radio" name="mode" value="thunderbird" ${D ? "" : "checked"} /><span
          ><b>Avec Thunderbird.</b> Aucun réglage à faire : chaque message s'ouvre prêt à partir, et vous cliquez sur
          Envoyer.</span
        ></label
      >
      <label
        ><input type="radio" name="mode" value="direct" ${D ? "checked" : ""} /><span
          ><b>Envoi direct.</b> BénéSyndic envoie tout sans autre clic, avec le serveur de votre fournisseur de
          messagerie.</span
        ></label
      >
    </div>
    <div data-mode="thunderbird" ${D ? "hidden" : ""}>
      ${p.thunderbird ? message(`Thunderbird est installé sur cet ordinateur.`, "ok") : message(`Thunderbird n'est pas trouvé sur cet ordinateur.`, "err")}
      <form id="mt">
        <input
          type="hidden"
          name="smtp_mode"
          value="thunderbird"
        />${champ("smtp_expediteur", "Adresse d'envoi, si Thunderbird en a plusieurs (facultatif)", p.smtp_expediteur ?? "", 'type="email"', "large")}
        ${casePropre("messagerie")}<button>Enregistrer</button>
      </form>
    </div>
    <div data-mode="direct" ${D ? "" : "hidden"}>
      <p class="sous">
        Votre fournisseur indique le serveur d'envoi et le port. Certains demandent une étape de plus : activer
        l'authentification SMTP dans l'espace client (Free) ou créer un mot de passe d'application (Gmail). Sous
        Windows, le mot de passe est enregistré chiffré sur ce PC ; ailleurs, il est demandé à chaque lancement.
      </p>
      <form id="m">
        <input
          type="hidden"
          name="smtp_mode"
          value="direct"
        />${champ("smtp_expediteur", "Adresse d'envoi", p.smtp_expediteur ?? p.email, 'type="email" required')}
        ${champ("smtp_utilisateur", "Identifiant (souvent l'adresse)", p.smtp_utilisateur ?? p.email)}
        ${champ("smtp_mot", p.smtp_pret ? "Mot de passe (déjà enregistré)" : "Mot de passe", "", `type="password" autocomplete="off" ${p.smtp_pret ? "" : "required"}`)}
        ${champ("smtp_serveur", "Serveur d'envoi (SMTP)", p.smtp_serveur ?? "", "required")}
        ${champ("smtp_port", "Port", p.smtp_port ?? "465", 'inputmode="numeric" required', "court")}
        ${choix(
          "smtp_securite",
          "Sécurité",
          options(
            [
              ["ssl", "SSL (port 465)"],
              ["starttls", "STARTTLS (port 587)"],
            ],
            p.smtp_securite ?? "ssl",
          ),
          "",
          "court",
        )}${choix(
          "smtp_copie",
          "Copie cachée à l'adresse d'envoi",
          options(
            [
              ["oui", "Oui"],
              ["non", "Non"],
            ],
            p.smtp_copie ?? "oui",
          ),
          "",
          "court",
        )}
        <p class="info plein" id="port-dit" hidden></p>
        <fieldset class="plein">
          <legend>Messages envoyés</legend>
          <label class="case plein"
            ><input type="checkbox" name="imap_copie" value="oui" ${p.imap_copie === "oui" ? "checked" : ""} />Ranger
            une copie dans les messages envoyés</label
          >
          <div class="ligne plein" id="imap" ${p.imap_copie === "oui" ? "" : "hidden"}>
            <p class="sous plein">
              BénéSyndic dépose le message et ses pièces jointes dans le dossier des messages envoyés de votre
              messagerie, avec le même identifiant et le même mot de passe. Gmail le fait déjà tout seul : laissez alors
              la case décochée, sinon les messages y seront peut-être en double.
            </p>
            ${champ("imap_serveur", "Serveur de réception (IMAP)", p.imap_serveur ?? "")}
            ${champ("imap_port", "Port IMAP", p.imap_port ?? "993", 'inputmode="numeric"', "court")}
            ${champ("imap_dossier", "Dossier (vide : trouvé tout seul)", p.imap_dossier ?? "")}
          </div>
        </fieldset>
        ${casePropre("messagerie")}<button>Enregistrer</button>
      </form>
      ${
        p.imap_copie === "oui"
          ? html`<div class="actions">
                <button class="second" id="essai-imap">Vérifier le dossier des messages envoyés</button>
              </div>
              <div id="imap-dit"></div>`
          : ""
      }
    </div>
  </div>`;
}

function blocEssai({D, p}) {
  return html`<div class="bloc">
    <h2>Essayer la messagerie</h2>
    <p class="sous">
      Un message simple, sans document, ${D ? "envoyé" : "ouvert dans Thunderbird,"} à votre propre adresse. Aucun
      copropriétaire ne le reçoit. L'essai utilise les réglages enregistrés, votre signature et le début de l'objet
      choisis dans <a href="#reglages">Coordonnées et courriers</a>.
    </p>
    <button
      class="second"
      id="essai-mail"
      ${D ? (p.smtp_pret && p.smtp_serveur && p.smtp_expediteur ? "" : "disabled") : p.thunderbird ? "" : "disabled"}
    >
      M'envoyer un essai
    </button>
    <div id="essai-dit"></div>
  </div>`;
}

export function pageMessagerie() {
  const p = S.parametres;
  const D = p.smtp_mode === "direct";
  const vue = {D, p};
  page.innerHTML = [
    titre("Messagerie", "Pour envoyer les courriers en PDF depuis BénéSyndic."),
    blocEnvoi(vue),
    blocEssai(vue),
  ].join("");
  sur("#essai-mail", "click", async () => {
    const z = $("#essai-dit"),
      montrer = (k, t) => {
        z.innerHTML = html`<div class="info ${k} suite"><p>${h(t)}</p></div>`;
      };
    montrer("", "Essai en cours…");
    try {
      const r = await envoyer("essai_mail", {});
      montrer(
        r.avertissement ? "" : "ok",
        r.ouvert
          ? `Le message d'essai est ouvert dans Thunderbird, pour ${r.destinataires.join(", ")}. Cliquez sur Envoyer.`
          : `Essai envoyé à ${r.destinataires.join(", ")}. Vérifiez votre boîte de réception, et les indésirables. ${r.avertissement || (p.imap_copie === "oui" && D ? "Une copie est rangée dans les messages envoyés." : "")}`,
      );
    } catch (e) {
      montrer("err", e.message);
    }
  });
  $$('[name="mode"]').forEach(r =>
    r.addEventListener("change", () =>
      $$("[data-mode]").forEach(z => {
        z.hidden = z.dataset.mode !== r.value;
      }),
    ),
  );
  sur("#mt", "submit", async f => {
    await enregistrer("parametres", reglagesCommuns(f), "Les mails s'ouvriront dans Thunderbird.");
  });
  // Le port suit la sécurité. Un port particulier, tapé à la main, est gardé, avec un avertissement.
  const f = $("#m"),
    P = f.elements.smtp_port,
    X = f.elements.smtp_securite,
    USUELS = {ssl: "465", starttls: "587"},
    C = f.elements.imap_copie;
  const montrerPort = () => {
    const v = P.value.trim(),
      autre = X.value === "ssl" ? "starttls" : "ssl",
      z = $("#port-dit"),
      nom = {ssl: "SSL", starttls: "STARTTLS"};
    z.hidden = !v || v === USUELS[X.value];
    z.textContent =
      v === USUELS[autre]
        ? `Le port ${v} sert d'habitude avec la sécurité ${nom[autre]}. Avec ${nom[X.value]}, c'est le ${USUELS[X.value]}.`
        : `Port ${v} gardé. Avec ${nom[X.value]}, le port habituel est le ${USUELS[X.value]} : vérifiez celui de votre fournisseur.`;
  };
  X.addEventListener("change", () => {
    if (["", "25", ...Object.values(USUELS)].includes(P.value.trim())) P.value = USUELS[X.value];
    montrerPort();
  });
  P.addEventListener("input", montrerPort);
  montrerPort();
  const montrerImap = () => {
    $("#imap").hidden = !C.checked;
    f.elements.imap_serveur.required = f.elements.imap_port.required = C.checked;
  };
  C.addEventListener("change", () => {
    const s = f.elements.imap_serveur,
      e = f.elements.smtp_serveur.value.trim();
    if (C.checked && !s.value && /^smtp\./i.test(e)) s.value = e.replace(/^smtp\./i, "imap.");
    montrerImap();
  });
  montrerImap();
  sur("#essai-imap", "click", async () => {
    const z = $("#imap-dit"),
      montrer = (k, t) => {
        z.innerHTML = html`<div class="info ${k} suite"><p>${h(t)}</p></div>`;
      };
    montrer("", "Vérification en cours…");
    try {
      const r = await envoyer("essai_mail", {envoyes: true});
      montrer("ok", `Le dossier « ${r.dossier} » est trouvé. Les copies y seront rangées. Rien n'a été déposé.`);
    } catch (e) {
      montrer("err", e.message);
    }
  });
  sur("#m", "submit", async formulaire => {
    const q = reglagesCommuns(formulaire);
    q.valeurs.imap_copie = C.checked ? "oui" : "non";
    if (!C.checked) q.valeurs.imap_port ||= "993";
    await enregistrer(
      "parametres",
      q,
      "Messagerie enregistrée. Le bouton « M'envoyer un essai » est en bas de cette page.",
    );
  });
}
