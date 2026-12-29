/* Démarrage : liste des pages du menu, puis ouverture de la copropriété demandée par l'adresse. */
import {ICI, lire} from "./outils/serveur.js";
import {afficher, declarerPages} from "./outils/navigation.js";
import {h, html} from "./outils/texte.js";
import {pageAccueil} from "./pages/accueil.js";
import {pageAppels} from "./pages/appels.js";
import {pageAssemblees} from "./pages/assemblees.js";
import {pageBalance} from "./pages/balance.js";
import {pageBanques} from "./pages/banques.js";
import {pageBanque} from "./pages/banque.js";
import {pageBudget} from "./pages/budget.js";
import {pageCarnet} from "./pages/carnet.js";
import {pageChoix, pageCoproprietes} from "./pages/coproprietes.js";
import {pageCles} from "./pages/cles.js";
import {pageCloture} from "./pages/cloture.js";
import {pageComptes} from "./pages/comptes.js";
import {pageControle} from "./pages/controle.js";
import {pageCopros} from "./pages/copros.js";
import {pageDebut} from "./pages/debut.js";
import {pageDepenses} from "./pages/depenses.js";
import {pageEau} from "./pages/eau.js";
import {pageEditions} from "./pages/editions.js";
import {pageEnvois} from "./pages/envois.js";
import {pageEtatDate} from "./pages/etatdate.js";
import {pageExtranet} from "./pages/extranet.js";
import {pageImpayes} from "./pages/impayes.js";
import {pageJournaux} from "./pages/journaux.js";
import {pageLivre} from "./pages/livre.js";
import {pageLots} from "./pages/lots.js";
import {pageMessagerie} from "./pages/messagerie.js";
import {pagePassation} from "./pages/passation.js";
import {pagePlan} from "./pages/plan.js";
import {pageReglages} from "./pages/reglages.js";
import {pageSaisie} from "./pages/saisie.js";
import {pageSauvegardes} from "./pages/sauvegardes.js";
import {pageSoldes} from "./pages/soldes.js";
import {pageTiers} from "./pages/tiers.js";
import {page} from "./outils/ecran.js";
import {relireEtat, S} from "./outils/etat.js";
import {utilitaires} from "./pages/utilitaires.js";

/** Pages du menu, dans l'ordre. rubrique : titre écrit au-dessus de la page dans le menu. */
declarerPages({
  accueil: {titre: "Tableau de bord", page: pageAccueil},

  saisie: {titre: "Factures et règlements", page: pageSaisie, rubrique: "Au quotidien"},
  appels: {titre: "Appels de fonds", page: pageAppels},
  impayes: {titre: "Impayés et relances", page: pageImpayes},
  banque: {titre: "Rapprochement bancaire", page: pageBanque},

  controle: {titre: "Contrôle des exercices", page: pageControle, rubrique: "Comptabilité"},
  balance: {titre: "Balance générale", page: pageBalance},
  depenses: {titre: "Relevé des dépenses", page: pageDepenses},
  livre: {titre: "Grand livre", page: pageLivre},
  journaux: {titre: "Journaux", page: pageJournaux},
  comptes: {titre: "Relevé d'un compte", page: pageComptes},
  soldes: {titre: "Soldes de départ", page: pageSoldes},

  budget: {titre: "Budgets", page: pageBudget, rubrique: "Exercice"},
  eau: {titre: "Relevés d'eau", page: pageEau},
  cloture: {titre: "Répartition et clôture", page: pageCloture},

  copros: {titre: "Copropriétaires", page: pageCopros, rubrique: "Copropriété"},
  lots: {titre: "Lots et tantièmes", page: pageLots},
  tiers: {titre: "Fournisseurs", page: pageTiers},
  carnet: {titre: "Carnet d'entretien", page: pageCarnet},
  assemblee: {titre: "Assemblées générales", page: pageAssemblees},
  etatdate: {titre: "États datés", page: pageEtatDate},
  editions: {titre: "Éditions", page: pageEditions},
  extranet: {titre: "Extranet", page: pageExtranet},
  envois: {titre: "Mails envoyés", page: pageEnvois},

  reglages: {titre: "Coordonnées et courriers", page: pageReglages, rubrique: "Paramètres"},
  cles: {titre: "Clés de répartition", page: pageCles},
  banques: {titre: "Banques et comptes", page: pageBanques},
  plan: {titre: "Plan comptable", page: pagePlan},
  messagerie: {titre: "Messagerie", page: pageMessagerie},
  sauvegardes: {titre: "Sauvegardes", page: pageSauvegardes},
  utilitaires: {titre: "Utilitaires", page: utilitaires},
  passation: {titre: "Passation", page: pagePassation},
  coproprietes: {titre: "Mes copropriétés", page: pageCoproprietes},
});

addEventListener("hashchange", () => {
  if (!S) return;
  page.scrollIntoView();
  afficher().then(() => page.focus());
});

/** Sans copropriété dans l'adresse : ouvre la seule qui existe, ou demande laquelle. */
async function choisirCopropriete() {
  const p = await lire("ping"),
    L = p.coproprietes;
  if (ICI) return pageDebut(p);
  if (L.length > 1) return pageChoix(p);
  location.replace(L.length ? `/c/${L[0].id}/${location.hash}` : "/c/nouvelle/");
}

try {
  if (!ICI || ICI === "nouvelle") await choisirCopropriete();
  else {
    await relireEtat();
    await afficher();
  }
} catch (e) {
  page.innerHTML = html`<div class="info err">
    <p>${h(e.message)}</p>
    <p><a href="/">Accueil de BénéSyndic</a></p>
  </div>`;
}
