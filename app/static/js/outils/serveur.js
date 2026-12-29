/* Échanges avec le serveur local : lire, enregistrer, et adresses des documents. */

// L'adresse de la page désigne la copropriété : /c/1/, /c/2/… Chaque onglet du navigateur garde donc la sienne.
export const ICI = location.pathname.match(/^\/c\/(\d+|nouvelle)\//)?.[1],
  C = ICI ? `/c/${ICI}` : "";

async function reponse(r) {
  const j = await r.json();
  if (!r.ok) throw new Error(j.erreur || "Erreur inconnue.");
  return j;
}

const joindre = p =>
  p.catch(e => {
    throw e instanceof TypeError
      ? new Error("L'application ne répond plus. Relancez-la avec « Lancer BeneSyndic ».")
      : e;
  });

export const lire = (n, q = {}) => joindre(fetch(`${C}/api/${n}?${new URLSearchParams(q)}`)).then(reponse);

export const envoyer = (n, d) =>
  joindre(
    fetch(`${C}/api/${n}`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)}),
  ).then(reponse);

export const doc = (n, q = {}) => `${C}/doc/${n}?${new URLSearchParams(q)}`;
