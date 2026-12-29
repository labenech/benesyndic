/* Saisie de la TVA d'une dépense. */
import {centimes, nombre} from "../outils/texte.js";

// « 12,50 » est un montant, « 20 % » un taux appliqué au prix TTC, « 0 » une dépense sans TVA. Vide : non renseignée.
export const CONFIRMER_TVA =
  "La TVA dépasse 20 % du prix hors taxe. C'est possible si une remise ou une pénalité n'est pas soumise à la TVA. Est-ce bien le montant écrit sur la facture ?";

export function lireTva(t, ttc) {
  if (!t?.trim()) return null;
  if (!t.includes("%")) return centimes(t);
  const taux = nombre(t.replace("%", ""));
  return Math.round((Math.abs(ttc) * taux) / (100 + taux));
}
