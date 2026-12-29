/* Accès à la page : zones de l'écran, recherche d'éléments, branchement des boutons, messages et fenêtres. */

export const page = document.getElementById("page"),
  menu = document.getElementById("menu"),
  avis = document.getElementById("avis");

export function dire(texte, erreur) {
  const d = document.createElement("div");
  d.textContent = texte;
  if (erreur) d.className = "e";
  avis.append(d);
  setTimeout(() => d.remove(), erreur ? 9000 : 4500);
}

export const champs = f => Object.fromEntries(new FormData(f));

export const $ = (s, r = page) => r.querySelector(s),
  $$ = (s, r = page) => [...r.querySelectorAll(s)];

export const sur = (s, ev, f) =>
  $$(s).forEach(e =>
    e.addEventListener(ev, async x => {
      if (ev === "submit") x.preventDefault();
      const b = ev === "submit" ? x.submitter : ev === "click" ? e : null;
      if (b) b.disabled = true;
      try {
        await f(e, x);
      } catch (er) {
        dire(er.message, true);
      } finally {
        if (b) b.disabled = false;
      }
    }),
  );

/** Ouvre une fenêtre par-dessus la page. Un bouton « data-fermer » la ferme. */
export function fenetre(contenu) {
  const w = document.createElement("dialog");
  w.innerHTML = contenu;
  document.body.append(w);
  w.showModal();
  w.addEventListener("close", () => w.remove());
  $("[data-fermer]", w)?.addEventListener("click", () => w.close());
  return w;
}
