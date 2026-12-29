/* Page de la démo : charge Python, puis montre l'application dans un cadre. Rien n'est gardé quand la page est rechargée. */

const attente = document.getElementById("attente"),
  etape = document.getElementById("etape");
let ouvrier;

function panne(texte) {
  ouvrier?.terminate(); // sinon la suite du chargement effacerait ce message
  attente.classList.add("panne");
  etape.textContent = texte;
}

async function demarrer() {
  if (!navigator.serviceWorker)
    return panne(
      "Ce navigateur ne permet pas la démo, peut-être à cause de la navigation privée. Essayez une fenêtre ordinaire, avec une version récente de Chrome, Edge, Firefox ou Safari.",
    );
  const numero = crypto.randomUUID().slice(0, 8),
    racine = new URL(`s/${numero}`, location.href).pathname,
    canal = new BroadcastChannel(`demo-${numero}`);
  ouvrier = new Worker("ouvrier.mjs", {type: "module"});
  canal.onmessage = ({data}) => {
    if (!data.methode) return;
    canal.postMessage({numero: data.numero, recu: true});
    ouvrier.postMessage(data);
  };
  const pret = new Promise((ok, ko) => {
    ouvrier.onerror = () => ko(new Error("Python n'a pas pu démarrer."));
    ouvrier.onmessage = ({data}) => {
      if (data.numero) canal.postMessage(data);
      else if (data.etape) etape.textContent = data.etape;
      else if (data.pret) ok();
      else if (data.panne) ko(new Error(data.panne));
    };
  });
  ouvrier.postMessage({version: document.documentElement.dataset.pyodide, racine});
  await Promise.all([
    pret,
    navigator.serviceWorker.register("relais.js", {updateViaCache: "none"}).then(
      () => navigator.serviceWorker.ready,
      e => {
        console.error(e);
        throw new Error("Ce navigateur a bloqué une partie de la démo : essayez avec un autre.");
      },
    ),
  ]);
  const cadre = document.createElement("iframe");
  cadre.title = "BénéSyndic, copropriété fictive";
  cadre.src = `${racine}/c/1/`;
  cadre.addEventListener("load", () => attente.remove(), {once: true});
  document.body.append(cadre);
}

document.getElementById("recommencer").addEventListener("click", () => {
  if (confirm("Effacer vos essais et revenir à l'exemple de départ ?")) location.reload();
});

demarrer().catch(e => {
  console.error(e);
  panne(`La démo n'a pas pu s'ouvrir. ${e.message} Vérifiez aussi votre connexion, puis rechargez la page.`);
});
