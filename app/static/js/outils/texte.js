/* Mise en forme des textes, des montants et des dates. Les montants sont en centimes entiers. */

export const MOIS = [
  "janvier",
  "février",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "août",
  "septembre",
  "octobre",
  "novembre",
  "décembre",
];

export const h = v =>
  String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);

export const eur = c => (c / 100).toLocaleString("fr-FR", {minimumFractionDigits: 2, maximumFractionDigits: 2});

export const vide = c => (c ? eur(c) : "");

export const fr = d => (d ? d.split("-").reverse().join("/") : "");

export const nb = v => Number(v).toLocaleString("fr-FR");

export const brut = c => (c ? (c / 100).toFixed(2).replace(".", ",") : "");

export function nombre(t) {
  const s = String(t)
    .replace(/[\s\u202f€]/g, "")
    .replace(",", ".");
  if (!/^-?\d+(\.\d+)?$/.test(s)) throw new Error(`« ${t} » n'est pas un nombre.`);
  return Number(s);
}

export function centimes(t) {
  const s = String(t)
    .replace(/[\s\u202f€]/g, "")
    .replace(",", ".");
  if (!/^-?\d+(\.\d{1,2})?$/.test(s))
    throw new Error(t ? `« ${t} » n'est pas un montant valide.` : "Indiquez un montant.");
  return Math.round(Number(s) * 100);
}

/**
 * Étiquette des gabarits HTML : le texte est rendu tel quel. Elle sert aux éditeurs de code et à Prettier, qui le reconnaissent.
 * Une valeur qui vient des données doit passer par h() ; les montants et les dates mis en forme n'en ont pas besoin.
 */
export const html = (morceaux, ...valeurs) => String.raw({raw: morceaux}, ...valeurs);

/** « 1 compte débiteur », « 3 comptes débiteurs » : chaque mot prend un s au pluriel. */
export const pluriel = (n, mots) => n + " " + (n > 1 ? mots.replaceAll(" ", "s ") + "s" : mots);
