/* Relais (« service worker ») : les demandes de l'application, au lieu de partir sur Internet, vont à la page de la démo,
   où Python tourne. Chaque démo ouverte a son numéro, écrit dans l'adresse : /…/s/numéro/… */

const RACINE = new URL("s/", registration.scope).pathname;
const FERMEE = "Cette démo a été fermée ou rechargée. Revenez à sa page pour recommencer.";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (u.origin === location.origin && u.pathname.startsWith(RACINE)) e.respondWith(relayer(e.request, u));
});

function fermee(chemin) {
  return chemin.includes("/api/")
    ? Response.json({erreur: FERMEE}, {status: 503})
    : new Response(
        `<!doctype html><html lang="fr"><meta charset="utf-8"><title>Démo fermée</title><p>${FERMEE}</p><p><a href="${registration.scope}">Ouvrir la démo</a></p></html>`,
        {status: 503, headers: {"Content-Type": "text/html; charset=utf-8"}},
      );
}

async function relayer(requete, u) {
  const reste = u.pathname.slice(RACINE.length),
    coupe = reste.indexOf("/"),
    chemin = reste.slice(coupe) + u.search;
  if (coupe < 1) return fermee(chemin);
  const corps = await requete.arrayBuffer(),
    numero = crypto.randomUUID(),
    canal = new BroadcastChannel(`demo-${reste.slice(0, coupe)}`);
  try {
    const r = await new Promise(ok => {
      // La page répond tout de suite qu'elle a reçu la demande. Sans ce signe, elle n'est plus ouverte.
      const attente = setTimeout(ok, 5000);
      canal.onmessage = ({data}) => {
        if (data.numero !== numero) return;
        if (data.recu) clearTimeout(attente);
        else ok(data);
      };
      canal.postMessage({numero, methode: requete.method, chemin, corps});
    });
    if (!r) return fermee(chemin);
    if (r.panne) return Response.json({erreur: "La démo a rencontré un problème. Rechargez sa page."}, {status: 500});
    return new Response(r.contenu, {status: r.code, headers: r.entetes});
  } finally {
    canal.close();
  }
}
