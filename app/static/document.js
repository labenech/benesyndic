document.getElementById("imprimer").addEventListener("click", () => window.print());
document.getElementById("fermer").addEventListener("click", () => {
  window.close();
  // Certains navigateurs refusent de fermer un onglet qu'un script n'a pas ouvert.
  setTimeout(() => {
    document.getElementById("fermer-aide").hidden = false;
  }, 400);
});

// Le coupon est au bas de la dernière page de chaque lettre. Le nombre de pages se mesure en disposant la lettre en colonnes
// de la taille d'une page : le navigateur coupe les colonnes et les pages de la même façon.
for (const lettre of document.querySelectorAll(".lettre")) {
  const coupon = lettre.querySelector(".bas"),
    reserve = lettre.querySelector(".reserve");
  if (!coupon) continue;
  const hauteur = coupon.offsetHeight + 8;
  reserve.style.height = `${hauteur}px`;
  lettre.classList.add("mesure");
  const debut = lettre.querySelector(".tete").getBoundingClientRect();
  const pages = () => 1 + Math.round((reserve.getBoundingClientRect().left - debut.left) / debut.width);
  // Sur chaque page de suite, l'impression répète l'en-tête du tableau, ce que les colonnes ne font pas.
  const tetes = Math.max(0, ...[...lettre.querySelectorAll("thead")].map(t => t.offsetHeight));
  reserve.style.height = `${hauteur + (pages() - 1) * tetes}px`;
  const n = pages();
  reserve.style.height = `${hauteur}px`;
  lettre.classList.remove("mesure");
  lettre.style.setProperty("--pages", n);
}
