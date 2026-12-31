/* Fenêtre d'envoi des documents par mail. */
import {$, $$, champs, dire, fenetre} from "../outils/ecran.js";
import {adresseCourrier} from "./courriers.js";
import {champ, message, tableau} from "../outils/composants.js";
import {envoyer} from "../outils/serveur.js";
import {fr, h, html, pluriel} from "../outils/texte.js";

// Fenêtre d'envoi : on voit les destinataires et le message avant tout départ.
export async function ouvrirEnvoi(d, choisis, apres, fini, renvoi) {
  const R = await envoyer("preparer_envoi", d),
    tb = R.mode === "thunderbird",
    E = choisis ? R.envois.filter(e => choisis.includes(e.coproprietaire)) : R.envois;
  const w = fenetre(
    html`<h2>Envoyer : ${h(R.titre)}</h2>
      ${R.pret ? html`<p class="sous">${tb ? "Les messages s'ouvrent dans Thunderbird avec leurs pièces jointes. Relisez-les, puis cliquez sur Envoyer dans chacun." : `Depuis ${h(R.expediteur)}.`} Chaque copropriétaire reçoit uniquement ses documents.</p>` : message(html`Renseignez d'abord votre <a href="#messagerie">messagerie</a>.`)}${R.rappel ? message(h(R.rappel)) : ""}
      <form id="env">
        ${champ("objet", "Objet", R.objet, "required", "plein")}<label class="plein"
          >Message<textarea name="message" rows="6" required>${h(R.message)}</textarea>
        </label>
        ${
          tb
            ? html`<p class="sous plein">
                Pour demander un accusé, ouvrez le menu Options de chaque message dans Thunderbird : « Demander un
                accusé de réception » pour la lecture, « Notification de l'état de la distribution » pour la
                distribution.
              </p>`
            : html`<label class="case"
                  ><input type="checkbox" name="accuse_lecture" value="1" />Demander un accusé de lecture</label
                ><label class="case"
                  ><input type="checkbox" name="accuse_distribution" value="1" />Demander un accusé de
                  distribution</label
                >
                <p class="sous plein">
                  Les accusés arrivent dans votre boîte mail. Le destinataire peut refuser l'accusé de lecture, et
                  certains serveurs n'envoient pas l'accusé de distribution.
                </p>`
        }
      </form>
      <div class="defile basse">
        ${tableau(
          ["", "Copropriétaire", "Destinataires", "Pièces jointes", "État"],
          E.map(
            e =>
              html`<tr data-c="${h(e.coproprietaire)}">
                <td>
                  <input
                    type="checkbox"
                    aria-label="Envoyer à ${h(e.nom)}"
                    ${e.destinataires.length ? (e.deja && !renvoi ? "" : "checked") : "disabled"}
                  />
                </td>
                <td>${h(e.nom)}</td>
                <td>
                  ${e.destinataires.length ? e.destinataires.map(h).join("<br>") : html`<span class="doit">${h(e.probleme || "aucune adresse")}</span>${["appel", "repartition", "relance"].includes(d.genre) ? html`<br /><a target="_blank" rel="noopener" href="${h(adresseCourrier(d, e.coproprietaire))}">Ouvrir pour l'imprimer</a>` : ""}`}
                </td>
                <td>${e.pieces.map(h).join("<br>")}</td>
                <td data-etat>
                  ${e.deja ? `Déjà envoyé le ${fr(e.deja.slice(0, 10))}` : e.avant ? `Version d'avant la clôture envoyée le ${fr(e.avant.slice(0, 10))}` : ""}
                </td>
              </tr>`,
          ),
        )}
      </div>
      <div class="actions">
        <button data-go ${R.pret ? "" : "disabled"}>${tb ? "Ouvrir dans Thunderbird" : "Envoyer"}</button
        ><button
          class="second"
          data-essai
          ${tb ? "hidden" : ""}
          ${R.pret && E.some(e => e.destinataires.length) ? "" : "disabled"}
        >
          M'envoyer un essai</button
        ><button class="second" data-fermer>Fermer</button>
      </div>`,
  );
  let occupe = false;
  const v = () => {
      const f = $("#env", w);
      if (!f.reportValidity()) throw new Error("Complétez l'objet et le message.");
      return {...d, ...champs(f)};
    },
    fermer = () => {
      if (!occupe) w.close();
    };
  // L'application ne voit pas ce qui part de Thunderbird : c'est l'utilisateur qui le confirme.
  const ouverts = new Set();
  const versThunderbird = async (T, total, x) => {
    if (total > T.length) dire(`Les ${T.length} premiers messages s'ouvrent. Cliquez à nouveau pour les suivants.`);
    for (const t of T) {
      const z = $("[data-etat]", t);
      z.className = "";
      z.textContent = "Ouverture…";
      try {
        await envoyer("envoyer", {...x, coproprietaire: t.dataset.c});
        z.textContent = "Ouvert dans Thunderbird";
        $("input", t).checked = false;
        ouverts.add(t.dataset.c);
      } catch (e) {
        z.textContent = e.message;
        z.className = "doit";
      }
    }
    if (!ouverts.size) return;
    $("[data-faits]", w)?.remove();
    const b = document.createElement("div");
    b.className = "info";
    b.dataset.faits = "";
    b.innerHTML = html`<p>
        Quand vous avez cliqué sur Envoyer dans Thunderbird, notez-le ici pour garder la trace des envois.
      </p>
      <button class="second">
        Noter ${ouverts.size > 1 ? `ces ${ouverts.size} messages comme envoyés` : "ce message comme envoyé"}
      </button>`;
    $("button", b).addEventListener(
      "click",
      agir(async () => {
        const faits = [...ouverts];
        await envoyer("envois_faits", {...x, coproprietaires: faits});
        for (const c of faits) {
          $(
            "[data-etat]",
            $$("tr[data-c]", w).find(t => t.dataset.c === c),
          ).textContent = "Envoyé";
          if (apres) await apres(c);
        }
        ouverts.clear();
        b.remove();
        dire("Envois notés.");
      }),
    );
    $(".actions", w).before(b);
  };
  const agir = f => async () => {
    if (occupe) return;
    occupe = true;
    const bs = $$("button", w);
    bs.forEach(b => {
      b.disabled = true;
    });
    try {
      await f();
    } catch (e) {
      $("[data-msg]", w)?.remove();
      const m = document.createElement("div");
      m.className = "info err";
      m.dataset.msg = "";
      m.textContent = e.message;
      $(".actions", w).before(m);
    } finally {
      occupe = false;
      bs.forEach(b => {
        b.disabled = false;
      });
    }
  };
  w.addEventListener("cancel", e => {
    if (occupe) e.preventDefault();
  });
  if (fini) w.addEventListener("close", () => fini());
  $$('a[href^="#"]', w).forEach(a => a.addEventListener("click", fermer));
  $("[data-essai]", w).addEventListener(
    "click",
    agir(async () => {
      const c = (
        $$("tr[data-c]", w).find(t => $("input", t).checked) || $$("tr[data-c]", w).find(t => !$("input", t).disabled)
      ).dataset.c;
      $("[data-msg]", w)?.remove();
      const r = await envoyer("envoyer", {...v(), coproprietaire: c, essai: true}),
        m = document.createElement("div");
      m.className = `info ${r.avertissement ? "" : "ok"}`;
      m.dataset.msg = "";
      m.textContent = `Essai envoyé à ${r.destinataires.join(", ")}. ${r.avertissement ?? ""}`;
      $(".actions", w).before(m);
    }),
  );
  $("[data-go]", w).addEventListener(
    "click",
    agir(async () => {
      const T = $$("tr[data-c]", w).filter(t => $("input", t).checked),
        x = v();
      if (!T.length) throw new Error("Cochez au moins un copropriétaire.");
      if (tb) return versThunderbird(T.slice(0, 10), T.length, x);
      if (!confirm(`Envoyer maintenant à ${pluriel(T.length, "copropriétaire")} ?`)) return;
      $("[data-msg]", w)?.remove();
      let ok = 0;
      for (const t of T) {
        const z = $("[data-etat]", t);
        z.textContent = "Envoi…";
        try {
          const r = await envoyer("envoyer", {...x, coproprietaire: t.dataset.c});
          z.textContent = r.avertissement ? `Envoyé. ${r.avertissement}` : "Envoyé";
          $("input", t).checked = false;
          ok++;
          if (apres) await apres(t.dataset.c);
        } catch (e) {
          z.textContent = e.message;
          z.className = "doit";
        }
      }
      dire(`${pluriel(ok, "envoi")} sur ${T.length} réussi${ok > 1 ? "s" : ""}.`, ok < T.length);
    }),
  );
}
