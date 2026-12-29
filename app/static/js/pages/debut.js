/* Premier lancement : créer sa copropriété, essayer avec des données fictives ou recharger une sauvegarde. */
import {champ, titre} from "../outils/composants.js";
import {champs, menu, page, sur} from "../outils/ecran.js";
import {choixEau} from "../communs/eau.js";
import {choixSauvegarde, montrerSauvegarde} from "../communs/sauvegarde.js";
import {envoyer} from "../outils/serveur.js";
import {h, html, MOIS} from "../outils/texte.js";

function blocCreer({an}) {
  return html`<div class="bloc">
    <h2>Créer ma copropriété</h2>
    <form id="n">
      ${champ("immeuble", "Nom de l'immeuble", "", "required")} ${champ("immeuble_adresse", "Adresse de l'immeuble")}
      ${champ("syndicat", "Nom du syndicat", "Syndicat des copropriétaires")}
      ${champ("adresse", "Adresse du syndic, pour les courriers")} ${champ("cp", "Code postal", "", "", "court")}
      ${champ("ville", "Ville")} ${champ("email", "Mail du syndic", "", 'type="email"')}
      ${champ("debut", "Début de l'exercice en cours", `${an}-01-01`, 'type="date" required', "court")}
      ${champ("banques", "Comptes bancaires, séparés par des virgules", "Compte courant, Livret fonds de travaux", "required", "large")}
      ${champ("cles", "Clés en plus des charges générales, séparées par des virgules", "", 'placeholder="Bâtiment A, Ascenseur"', "large")}
      <fieldset class="plein">
        <legend>Mois des appels de fonds</legend>
        ${MOIS.map((x, i) => html`<label class="case"><input type="checkbox" name="mois" value="${i + 1}" ${i % 3 ? "" : "checked"} />${x}</label>`).join("")}
      </fieldset>
      ${choixEau("commune")}<button>Créer la copropriété</button>
    </form>
  </div>`;
}

function blocEssayer() {
  return html`<div class="bloc">
    <h2>Essayer d'abord</h2>
    <p class="sous">Une petite copropriété inventée, à effacer d'un clic quand vous voulez.</p>
    <button class="second" id="essai">Ouvrir l'exemple</button>
  </div>`;
}

function blocRecharger() {
  return html`<div class="bloc">
    <h2>Recharger une sauvegarde</h2>
    <p class="sous">
      Par exemple après un changement d'ordinateur. Choisissez un fichier .sqlite du dossier « sauvegardes ».
    </p>
    <form id="rs">
      <label class="large">Fichier de sauvegarde<input type="file" name="fichier" accept=".sqlite" /></label
      ><button class="second">Voir son contenu</button>
    </form>
    <div id="rs2"></div>
  </div>`;
}

export function pageDebut({version, coproprietes}) {
  const autres = coproprietes.length > 0;
  menu.innerHTML = html`<b>BénéSyndic</b><small>Version ${h(version)}</small>`;
  const an = new Date().getFullYear();
  const vue = {an};
  page.innerHTML = [
    autres
      ? titre("Ajouter une copropriété", "Elle aura ses propres données. Les autres copropriétés ne changent pas.") +
        html`<p><a href="/">Revenir à mes copropriétés</a></p>`
      : titre("Bienvenue", "Vos données restent sur cet ordinateur. Choisissez comment commencer."),
    blocCreer(vue),
    blocEssayer(),
    blocRecharger(),
  ].join("");
  const ouvrir = r => {
      location.href = `/c/${r.copropriete}/`;
    },
    liste = v =>
      v
        .split(",")
        .map(x => x.trim())
        .filter(Boolean);
  sur("#n", "submit", async f => {
    const v = champs(f);
    ouvrir(
      await envoyer("creer", {
        ...v,
        banques: liste(v.banques),
        cles: liste(v.cles),
        mois: new FormData(f).getAll("mois"),
      }),
    );
  });
  sur("#essai", "click", async () => ouvrir(await envoyer("essai", {})));
  sur("#rs", "submit", async f => {
    const d = await choixSauvegarde(f);
    montrerSauvegarde(d, await envoyer("apercu_sauvegarde", d));
  });
}
