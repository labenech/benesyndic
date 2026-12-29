/* Python et l'application, à part de la page pour ne pas la figer pendant un calcul. */

const dire = etape => postMessage({etape});
let repondre;

async function demarrer({version, racine}) {
  dire("Chargement de Python (environ 7 Mo la première fois)…");
  const dossier = new URL(`pyodide/${version}/`, location.href).href;
  const {loadPyodide} = await import(`${dossier}pyodide.mjs`);
  const [py, app] = await Promise.all([
    loadPyodide({indexURL: dossier, env: {HOME: "/demo", SYNDIC_DONNEES: "/demo/donnees"}}),
    fetch(new URL("application.zip", location.href)).then(r => {
      if (!r.ok) throw new Error("L'application n'a pas pu être chargée.");
      return r.arrayBuffer();
    }),
  ]);
  dire("Ouverture de la copropriété fictive…");
  py.unpackArchive(app, "zip", {extractDir: "/demo"});
  py.runPython(`import sys
sys.path[:0] = ["/demo/app", "/demo/demo"]
import pont
pont.demarrer()`);
  const appeler = py.runPython("lambda m, c, d, r: pont.repondre(m, c, d.to_bytes(), r)");
  repondre = ({methode, chemin, corps}) => {
    const t = appeler(methode, chemin, new Uint8Array(corps), racine);
    try {
      const [code, entetes, contenu] = t.toJs({dict_converter: Object.fromEntries});
      return {code, entetes, contenu};
    } finally {
      t.destroy();
    }
  };
  postMessage({pret: true});
}

onmessage = async ({data}) => {
  if (data.version) {
    try {
      await demarrer(data);
    } catch (e) {
      postMessage({panne: String(e.message ?? e)});
    }
    return;
  }
  const {numero, ...demande} = data;
  try {
    postMessage({numero, ...repondre(demande)});
  } catch (e) {
    console.error(e);
    postMessage({numero, panne: true});
  }
};
