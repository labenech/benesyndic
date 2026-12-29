/* Les trois étapes communes aux appels, aux répartitions et aux relances : prévisualiser, valider et créer les documents, envoyer. */
import {$, dire, fenetre} from "../outils/ecran.js";
import {C, envoyer} from "../outils/serveur.js";
import {afficher, recharger} from "../outils/navigation.js";
import {choix, options} from "../outils/composants.js";
import {fr, h, html, pluriel} from "../outils/texte.js";
import {ouvrirEnvoi} from "./envoi.js";

async function creerCourriers(d) {
  let r;
  do {
    r = await envoyer("courriers_creer", d);
    if (r.reste) dire(`Création des PDF : encore ${r.reste}.`);
  } while (r.reste);
  return r;
}

export const adresseCourrier = (d, copro) =>
  `${C}/courrier.pdf?${new URLSearchParams({
    ...d,
    ...(d.niveaux
      ? {
          niveaux: Object.entries(d.niveaux)
            .map(x => x.join(":"))
            .join(","),
        }
      : {}),
    ...(copro ? {copro} : {}),
  })}`;

export async function montrerEtapes(z, O) {
  const E = O.d ? await envoyer("courriers_etat", O.d) : null;
  if (!z.isConnected) return;
  const L = E ? E.copros.filter(c => !O.choisis || O.choisis.includes(c.numero)) : [],
    sans = L.filter(c => !c.mail),
    partis = L.filter(c => c.envoye).length,
    pret = Boolean(E?.complet),
    manque = E ? E.manquants.length + (E.tous ? 0 : 1) : 0;
  const creer = E && !pret;
  z.innerHTML = html`<ol class="trois">
      <li>${O.apercu}${E ? "" : html`<small>Rien n'est enregistré.</small>`}</li>
      <li>
        <button data-faire ${pret || O.bloque ? "disabled" : ""}>
          ${creer ? "2. Créer les documents manquants" : O.action}</button
        ><small
          >${O.bloque ? h(O.bloque) : pret ? `Fait le ${fr(E.le || E.valide_le)}.` : creer ? `L'opération est déjà comptabilisée : aucune écriture ne sera ajoutée. ${manque} PDF à créer.` : O.note}</small
        >
      </li>
      <li>
        <button data-poste ${pret ? "" : "disabled"}>3. Envoyer par mail</button
        ><small
          >${!pret ? "Après l'étape 2. La liste des envois est montrée avant de partir." : `${pluriel(partis, "envoyé")} sur ${L.length}.${sans.length ? ` Sans adresse mail, à imprimer : ${sans.map(c => h(c.nom)).join(", ")}.` : ""}`}</small
        >
      </li>
    </ol>
    ${pret ? html`<div class="actions"><a class="bouton second petit" target="_blank" rel="noopener" href="${h(adresseCourrier(O.d))}">Imprimer tous les courriers</a><button class="second petit" data-dossier>Ouvrir le dossier</button><button class="second petit" data-renvoi>Renvoyer un document</button></div>` : ""}`;
  const clic = (s, f) =>
    $(s, z)?.addEventListener("click", async e => {
      const b = e.currentTarget;
      b.disabled = true;
      try {
        await f();
      } catch (x) {
        dire(x.message, true);
      } finally {
        if (b.isConnected) b.disabled = false;
      }
    });
  clic("[data-faire]", async () => {
    let d = O.d;
    if (!creer) {
      d = await O.faire();
      if (!d) return;
    }
    dire("Création des PDF en cours…");
    // L'opération comptable est faite : si les PDF échouent, elle reste, et l'étape 2 ne propose plus que de les créer.
    let message = creer ? "Documents créés." : `${O.fait} Documents créés.`,
      echec = false;
    try {
      await creerCourriers(d);
    } catch (x) {
      echec = true;
      message = `${creer ? "" : `${O.fait} `}Les PDF n'ont pas tous été créés : ${x.message} Cliquez sur « Créer les documents manquants » pour terminer.`;
    }
    if (!creer && O.apres) await O.apres();
    await recharger();
    dire(message, echec);
  });
  clic("[data-poste]", () => ouvrirEnvoi(O.d, O.choisis ?? null, null, afficher));
  clic("[data-dossier]", async () => dire(`Dossier : ${(await envoyer("courriers_ouvrir", O.d)).dossier}`));
  clic("[data-renvoi]", async () => renvoyer(O.d, E.titre, L));
}

// Un copropriétaire a perdu son document : on lui redonne le fichier d'origine, sans refaire de calcul.
export function renvoyer(d, nom, copros) {
  const w = fenetre(
    html`<h2>Renvoyer un document</h2>
      <p class="sous">${h(nom)}. Le document d'origine est redonné tel quel.</p>
      ${choix(
        "copro",
        "Copropriétaire",
        options(
          copros.map(c => [c.numero, c.nom]),
          copros[0].numero,
        ),
      )}
      <div class="actions">
        <button data-voir>Ouvrir ou imprimer</button><button class="second" data-poste>Envoyer par mail</button
        ><button class="second" data-fermer>Fermer</button>
      </div>
      <p class="doit" data-msg></p>`,
  );
  const qui = () => $("select", w).value;
  const faire = async f => {
    try {
      await envoyer("courriers_creer", {...d, copro: qui()});
      f();
    } catch (x) {
      $("[data-msg]", w).textContent = x.message;
    }
  }; // ne crée le fichier que s'il a disparu
  $("[data-voir]", w).addEventListener("click", () => {
    const f = window.open("about:blank", "_blank");
    return faire(() => {
      const u = adresseCourrier(d, qui());
      if (f) f.location = u;
      else location.href = u;
    }).then(() => {
      if ($("[data-msg]", w)?.textContent) f?.close();
    });
  });
  $("[data-poste]", w).addEventListener("click", () =>
    faire(() => {
      const c = qui();
      w.close();
      return ouvrirEnvoi(d, [c], null, afficher, true).catch(x => dire(x.message, true));
    }),
  );
}
