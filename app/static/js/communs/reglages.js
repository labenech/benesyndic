/* Messagerie et enveloppe : réglages du logiciel, communs à toutes les copropriétés sauf si l'une d'elles a les siens. */
import {S} from "../outils/etat.js";
import {champs} from "../outils/ecran.js";
import {h, html} from "../outils/texte.js";

export const casePropre = g => {
  const o = S.parametres[`${g}_propre`] === "oui";
  return S.coproprietes.length > 1 || o
    ? html`<label class="case plein"
        ><input type="checkbox" name="propre" ${o ? "checked" : ""} />Seulement pour ${h(S.parametres.immeuble)}. Sans
        cette coche, le réglage est commun à toutes vos copropriétés.</label
      >`
    : "";
};

export const reglagesCommuns = f => {
  const {propre, ...valeurs} = champs(f);
  return {valeurs, propre: !!f.querySelector("[name=propre]")?.checked};
};
