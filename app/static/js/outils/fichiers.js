/* Lecture des fichiers choisis sur cet ordinateur. Aucun fichier ne quitte l'ordinateur. */
import {envoyer} from "./serveur.js";

// Le texte des PDF est extrait ici, dans le navigateur, par pdf.js. Aucun fichier ne quitte l'ordinateur.
export async function textePdf(fichier) {
  const lib = await import("/static/pdfjs/pdf.min.mjs");
  lib.GlobalWorkerOptions.workerSrc = "/static/pdfjs/pdf.worker.min.mjs";
  const tache = lib.getDocument({
    data: new Uint8Array(await fichier.arrayBuffer()),
    isEvalSupported: false,
    disableFontFace: true,
    verbosity: 0,
  });
  let d;
  try {
    d = await tache.promise;
  } catch (e) {
    throw new Error(
      `${fichier.name} : ${e.name === "PasswordException" ? "ce PDF est protégé par un mot de passe." : "ce PDF est illisible."}`,
    );
  }
  const pages = [];
  for (let n = 1; n <= d.numPages; n++) {
    const t = await (await d.getPage(n)).getTextContent();
    pages.push(t.items.filter(x => x.str?.trim()).map(x => [x.transform[4], x.transform[5], x.width, x.str]));
  }
  await tache.destroy();
  return pages;
}

export const enBase64 = f =>
  new Promise((ok, ko) => {
    const l = new FileReader();
    l.onload = () => ok(l.result.split(",")[1] ?? "");
    l.onerror = () => ko(new Error(`${f.name} : fichier illisible.`));
    l.readAsDataURL(f);
  });

export const taille = o => (o >= 1e6 ? `${(o / 1e6).toFixed(1).replace(".", ",")} Mo` : `${Math.ceil(o / 1e3)} Ko`);

// Les PDF sont faits par petits lots : on relance jusqu'à la fin, en montrant ce qui reste.
export async function parLots(nom, d, montrer) {
  let r = await envoyer(nom, d);
  while (r.reste) {
    montrer(r);
    r = await envoyer(nom, {travail: r.travail});
  }
  return r;
}
