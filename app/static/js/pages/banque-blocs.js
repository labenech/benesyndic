/* Page « Rapprochement bancaire » : chaque bloc de la page, du dépôt des relevés au pointage à la main. */
import {banqueTout} from "./banque.js";
import {btnEcriture} from "../communs/ecriture.js";
import {champ, choix, cotes, message, options, tableau, tdMontantOuVide} from "../outils/composants.js";
import {eur, fr, h, html, pluriel} from "../outils/texte.js";
import {nomCompte, oBanques, oCles, S} from "../outils/etat.js";

export function blocAjout({c}) {
  return html`<div class="bloc">
    <form id="imp">
      ${choix("compte", "Compte", oBanques(c))}<label class="large"
        >Relevés (PDF, CSV ou OFX)<input
          type="file"
          name="fichiers"
          multiple
          accept=".pdf,.csv,.ofx,.qfx,.txt"
          required /></label
      ><button>Lire les relevés</button>
    </form>
    <p class="vide suite">La lecture se fait sur votre ordinateur. Lire un relevé ne modifie aucune écriture.</p>
    <div id="lus"></div>
  </div>`;
}

// Les années clôturées sont masquées au départ.
export function ligneAnnees({R}) {
  return banqueTout
    ? html`<p class="sous">
        Toutes les années sont affichées. <button class="lien" data-tout="0">Masquer les années clôturées</button>
      </p>`
    : R.cachees
      ? html`<p class="sous">
          ${R.releves.length ? "Seuls les exercices ouverts sont affichés." : "Tous les relevés lus pour ce compte sont dans des années clôturées."}
          <button class="lien" data-tout="1">Voir les années clôturées</button>
        </p>`
      : "";
}

export function blocManquants({R}) {
  return R.ruptures.length
    ? html`<div class="info">
        ${R.ruptures.map(x => html`<p>Il manque un relevé entre le ${fr(x.fin)} et le ${fr(x.debut)} : le solde ne se suit pas${x.ecart === null ? "" : ` (${eur(x.ecart)} € d'opérations non lues)`}.</p>`).join("")}
      </div>`
    : "";
}

export function chiffres({R, O, liees, annulees, prop, seules}) {
  return R.releves.length
    ? html`<div class="grille">
        <div class="chiffre">
          <span>Opérations de la banque</span><strong>${O.length}</strong
          ><small>${pluriel(liees.length + annulees.length, "rapprochée")}</small>
        </div>
        <div class="chiffre"><span>Rapprochements proposés</span><strong>${prop.length}</strong></div>
        <div class="chiffre"><span>Absentes de la comptabilité</span><strong>${seules.length}</strong></div>
        <div class="chiffre"><span>Écritures absentes de la banque</span><strong>${R.absentes.length}</strong></div>
      </div>`
    : "";
}

export function blocProposes({prop, banque, ecr, sens}) {
  return prop.length
    ? html`<div class="bloc">
        <h2>Rapprochements proposés</h2>
        <p class="sous">Décochez ceux qui ne vont pas, puis validez. Les lignes « à vérifier » ne sont pas cochées.</p>
        ${tableau(
          ["", "Banque", "Opération", "Écriture trouvée", ">Montant", ""],
          prop.map(
            o =>
              html`<tr>
                <td>
                  <input
                    type="checkbox"
                    data-p="${o.id}"
                    aria-label="Rapprocher ${h(o.libelle)}"
                    ${o.sur ? "checked" : ""}
                  />
                </td>
                <td>${fr(o.date)}</td>
                <td>${banque(o)}</td>
                <td>
                  ${ecr(o.proposee)}${o.sur ? "" : html`<br /><span class="doit">à vérifier${o.jours > 31 ? ` : ${o.jours} jours d'écart` : ""}</span>`}
                </td>
                ${sens(o.montant)}
                <td class="n">
                  ${o.jours > 7 ? html`<button class="second petit" data-datebq="${o.id}">Prendre la date de la banque</button> ` : ""}${btnEcriture(o.proposee)}
                </td>
              </tr>`,
          ),
        )}
        <div class="actions"><button id="val">Valider les rapprochements cochés</button></div>
      </div>`
    : "";
}

// Versements qui correspondent exactement à ce que doit un copropriétaire.
export function blocReconnus({reconnus, banque, ecr, sens, R}) {
  return reconnus.length
    ? html`<div class="bloc">
        <h2>Règlements reconnus</h2>
        <p class="sous">
          Ces versements correspondent exactement à ce que doit un copropriétaire. Vérifiez, puis enregistrez : le
          règlement est ajouté à la comptabilité et rapproché de la banque. Les lignes « à vérifier » ne sont pas
          cochées.
        </p>
        ${tableau(
          ["", "Banque", "Opération", "Règlement proposé", ">Montant", ""],
          reconnus.map(o => {
            const r = o.reglement,
              un = r.choix.length === 1 ? r.choix[0] : null;
            return html`<tr>
              <td>
                <input
                  type="checkbox"
                  data-r="${o.id}"
                  aria-label="Enregistrer le règlement de ${eur(o.montant)} €"
                  ${r.sur ? "checked" : ""}
                />
              </td>
              <td>${fr(o.date)}</td>
              <td>${banque(o)}</td>
              <td>
                ${
                  un
                    ? html`${h(un.nom)}<br /><small>${un.dettes.map(h).join(", ")}</small>`
                    : html`<select data-qui="${o.id}" aria-label="Copropriétaire">
                        ${options(
                          r.choix.map(x => [x.compte, x.nom]),
                          "",
                          "Choisir",
                        )}
                      </select>`
                }${r.sur ? "" : html`<br /><span class="doit">${!un ? "plusieurs copropriétaires doivent cette somme" : un.deja ? `déjà saisi ? Règlement du ${fr(un.deja.date)}, ${eur(un.deja.montant)} €` : o.voisine ? `écriture proche : ${ecr(o.voisine)}, ${eur(o.voisine.montant)} €` : "à vérifier : seul le montant correspond"}</span>`}
              </td>
              ${sens(o.montant)}
              <td class="n">
                <button class="second petit" data-saisir="${o.id}">Saisir autrement</button>
                ${R.libres.length ? html`<button class="second petit" data-choisir="${o.id}">Choisir des écritures</button>` : ""}
              </td>
            </tr>`;
          }),
        )}
        <div class="actions"><button id="regler">Enregistrer les règlements cochés</button></div>
      </div>`
    : "";
}

export function blocsInterets({interets, R}) {
  return interets
    .map(o => {
      const x = o.interets;
      return html`<div class="bloc">
        <h2>Intérêts reçus le ${fr(o.date)} : ${eur(o.montant)} €</h2>
        <p class="sous">
          ${h(o.libelle)}. Vérifiez les écritures, puis enregistrez : l'opération est rapprochée de la banque. Vos choix
          sont gardés pour la prochaine fois.
        </p>
        ${x.deja ? message(`Déjà saisis ? Écriture du ${fr(x.deja.date)}, ${h(x.deja.libelle)} : ${eur(x.deja.montant)} €.`, "err") : ""}
        <form data-int="${o.id}">
          ${choix("fonds", "Fonds de travaux à créditer", options([...S.comptes.filter(k => k.numero.startsWith("105")).map(k => [k.numero, `${k.numero} ${k.libelle}`]), ["aucun", "Aucun : laisser en produits"]], x.fonds === "" ? "aucun" : x.fonds || "", "Choisir"), "required")}
          ${choix("cle", "Clé de répartition", oCles(x.cle || "", "Choisir"), "required")}
          ${champ("libelle", "Libellé", x.libelle, 'required maxlength="120"')}
          <div class="plein" data-ecr></div>
          <button>Saisir les intérêts</button>
          <button type="button" class="second" data-saisir="${o.id}">Saisir autrement</button
          >${R.libres.length ? html` <button type="button" class="second" data-choisir="${o.id}">Choisir des écritures</button>` : ""}
        </form>
      </div>`;
    })
    .join("");
}

export function blocCompensations({R, O, banque, sens}) {
  return R.compensations.length
    ? html`<div class="bloc">
        <h2>Opérations qui s'annulent ?</h2>
        <p class="sous">
          Même montant, en sens opposé, sur le même compte : par exemple un virement parti puis revenu. Si c'est bien le
          cas, rapprochez-les l'une avec l'autre. Aucune écriture n'est ajoutée.
        </p>
        ${tableau(
          ["Première opération", "Seconde opération", ">Montant", ""],
          R.compensations.map(x => {
            const [a, z] = x.lignes.map(i => O.find(o => o.id === i));
            return html`<tr>
              <td>${fr(a.date)}, ${banque(a)}</td>
              <td>${fr(z.date)}, ${banque(z)}</td>
              ${sens(a.montant)}
              <td class="n"><button class="second petit" data-comp="${a.id}|${z.id}">Elles s'annulent</button></td>
            </tr>`;
          }),
        )}
      </div>`
    : "";
}

export function blocOperationsAbsentes({autres, banque, ecr, R, sens}) {
  return autres.length
    ? html`<div class="bloc">
        <h2>Opérations de la banque absentes de la comptabilité</h2>
        ${tableau(
          ["Banque", "Opération", ">Montant", ""],
          autres.map(
            o =>
              html`<tr>
                <td>${fr(o.date)}</td>
                <td>
                  ${banque(o)}${o.voisine ? html`<br /><span class="doit">Montant différent ? Écriture du ${ecr(o.voisine)} : ${eur(o.voisine.montant)} €</span>${Math.abs(o.montant - o.voisine.montant) <= R.ecart_admis ? html` <button class="second petit" data-ecart="${o.id}">Rapprocher avec un écart</button>` : ""}` : ""}
                  ${o.en_face ? html`<br /><small>Virement entre comptes ? Le ${fr(o.en_face.date)} sur ${h(nomCompte(o.en_face.banque))} : ${eur(o.en_face.montant)} €</small>` : ""}
                </td>
                ${sens(o.montant)}
                <td class="n">
                  <button class="second petit" data-saisir="${o.id}">Saisir</button>
                  ${S.banques.length > 1 ? html`<button class="second petit" data-virer="${o.id}">Virement entre comptes</button> ` : ""}
                  ${R.libres.length ? html`<button class="second petit" data-choisir="${o.id}">Choisir des écritures</button>` : ""}
                </td>
              </tr>`,
          ),
        )}
      </div>`
    : "";
}

export function blocEcrituresAbsentes({R, sens}) {
  return R.absentes.length
    ? html`<div class="bloc">
        <h2>Écritures absentes de la banque</h2>
        <p class="sous">
          Écritures de la période des relevés que la banque n'a pas passées : chèque pas encore encaissé, date ou
          montant à corriger, écriture en trop.
        </p>
        ${tableau(
          ["Date", "Journal", "Libellé", ">Montant", "", ""],
          R.absentes.map(
            e =>
              html`<tr>
                <td>${fr(e.date)}</td>
                <td>${h(e.journal)}</td>
                <td>${h(e.libelle)}</td>
                ${sens(e.montant)}
                <td>
                  <details>
                    <summary>Régularisation</summary>
                    <form data-reg="${e.id}">
                      <p class="sous plein">
                        Pour une correction comptable qui n'aura jamais d'opération à la banque. Aucun montant ne
                        change.
                      </p>
                      ${champ("motif", "Raison", "", 'required maxlength="200" placeholder="ex. décision d\'assemblée"', "large")}<button
                        class="second petit"
                      >
                        Marquer sans opération bancaire
                      </button>
                    </form>
                  </details>
                </td>
                <td class="n">${btnEcriture(e)}</td>
              </tr>`,
          ),
        )}
      </div>`
    : "";
}

export function blocRegularisations({R, sens}) {
  return R.regularisations.length
    ? html`<div class="bloc">
        <details id="regul">
          <summary>Voir les régularisations sans opération bancaire (${R.regularisations.length})</summary>
          <p class="sous">Écritures que vous avez marquées : la banque n'a pas d'opération en face, et c'est normal.</p>
          ${tableau(
            ["Date", "Libellé", "Raison", ">Montant", ""],
            R.regularisations.map(
              e =>
                html`<tr>
                  <td>${fr(e.date)}</td>
                  <td>${h(e.libelle)}</td>
                  <td>${h(e.motif)}</td>
                  ${sens(e.montant)}
                  <td class="n"><button class="second petit" data-dereg="${e.id}">Retirer la marque</button></td>
                </tr>`,
            ),
          )}
        </details>
      </div>`
    : "";
}

// Du solde de la banque au solde comptable, à la date du dernier relevé.
export function blocSolde({b, ligneB, R, O, prop}) {
  return b
    ? html`<div class="bloc">
        <h2>Contrôle du solde au ${fr(b.date)}</h2>
        ${tableau(
          ["", ">Montant (€)"],
          [
            ligneB("Solde de la banque", b.banque),
            ligneB("Opérations de la banque absentes de la comptabilité, à retirer", -b.manque),
            ligneB("Écritures absentes de la banque, à ajouter", b.en_trop),
            ...(R.regularisations.length
              ? [ligneB("Régularisations sans opération bancaire, à ajouter", b.regularise)]
              : []),
            ...(O.some(o => o.ecart)
              ? [
                  ligneB(
                    `Petits écarts acceptés (${O.filter(o => o.ecart)
                      .map(o => h(o.ecart.motif))
                      .join(" ; ")})`,
                    b.admis,
                  ),
                ]
              : []),
            ...(R.ruptures.length ? [ligneB("Opérations des relevés manquants, à retirer", -b.trous)] : []),
            ...(!R.ouverts
              ? [
                  ligneB(
                    `Écart déjà présent avant le ${fr(b.debut)} : ajoutez les relevés précédents pour le trouver`,
                    b.reste,
                  ),
                ]
              : b.reste
                ? [ligneB("Écart venant des années clôturées", b.reste)]
                : []),
            ligneB(`Solde comptable au dernier relevé (${fr(b.date)})`, b.compta, "total"),
          ],
        )}${!b.manque && !b.en_trop && !b.reste && !R.ruptures.length && !prop.length ? html`<div class="info ok suite"><p>La comptabilité est d'accord avec la banque.</p></div>` : ""}
      </div>`
    : "";
}

// Écritures plus récentes que le dernier relevé : la banque ne les a pas encore montrées.
export function blocAttente({R, sens}) {
  return R.attente.length
    ? html`<div class="bloc" id="attente">
        <h2>En attente du prochain relevé</h2>
        <p class="sous">
          ${R.releves.length || banqueTout ? "Ces écritures sont plus récentes que le dernier relevé lu" : "Aucun relevé récent n'est chargé pour ce compte. Ces écritures ne sont ni rapprochées ni pointées"}
          : c'est normal. Elles se rapprocheront quand vous ajouterez le relevé.
        </p>
        ${tableau(
          ["Date", "Journal", "Libellé", ">Montant", ""],
          [
            ...R.attente.map(
              e =>
                html`<tr>
                  <td>${fr(e.date)}</td>
                  <td>${h(e.journal)}</td>
                  <td>${h(e.libelle)}</td>
                  ${sens(e.montant)}
                  <td class="n">${btnEcriture(e)}</td>
                </tr>`,
            ),
            html`<tr class="total">
              <td></td>
              <td></td>
              <td>Total en attente</td>
              ${sens(R.attente.reduce((s, e) => s + e.montant, 0))}
              <td></td>
            </tr>`,
          ],
        )}
        ${R.attendu === null ? "" : html`<p>Solde en banque après prise en compte de ces mouvements : <strong>${eur(R.attendu)} €</strong></p>`}
      </div>`
    : "";
}

export function blocReleves({R, liees, ecr, sens, annulees}) {
  return R.releves.length
    ? html`<div class="bloc">
        <h2>Relevés lus</h2>
        ${tableau(
          ["Période", "Fichier", ">Ancien solde", ">Nouveau solde", ">Solde comptable", ""],
          R.releves.map(
            r =>
              html`<tr>
                <td>${fr(r.debut)} au ${fr(r.fin)}</td>
                <td>${h(r.fichier)}</td>
                <td class="n">${r.solde_avant === null ? "non indiqué" : eur(r.solde_avant)}</td>
                <td class="n">${r.solde_apres === null ? "non indiqué" : eur(r.solde_apres)}</td>
                <td class="n">
                  ${eur(r.compta)}${r.compta === r.solde_apres ? html`<br /><small>d'accord</small>` : ""}
                </td>
                <td class="n"><button class="danger petit" data-sup="${r.id}">Retirer</button></td>
              </tr>`,
          ),
        )}
        ${
          liees.length
            ? html`<details>
                <summary>Voir les ${liees.length} opérations rapprochées</summary>
                ${tableau(
                  ["Banque", "Opération", "Écritures", ">Montant", ""],
                  liees.map(
                    o =>
                      html`<tr>
                        <td>${fr(o.date)}</td>
                        <td>${h(o.libelle)}</td>
                        <td>
                          ${o.liees.map(ecr).join("<br>")}${o.ecart ? html`<br /><span class="doit">Écart de ${eur(o.ecart.montant)} € avec la banque : ${h(o.ecart.motif)}</span>` : ""}
                        </td>
                        ${sens(o.montant)}
                        <td class="n"><button class="second petit" data-def="${o.id}">Défaire</button></td>
                      </tr>`,
                  ),
                )}
              </details>`
            : ""
        }
        ${
          annulees.length
            ? html`<details>
                <summary>Voir les ${annulees.length} opérations qui s'annulent</summary>
                ${tableau(
                  ["Banque", "Opération", ">Montant", ""],
                  annulees.map(
                    o =>
                      html`<tr>
                        <td>${fr(o.date)}</td>
                        <td>${h(o.libelle)}</td>
                        ${sens(o.montant)}
                        <td class="n"><button class="second petit" data-separer="${o.id}">Défaire</button></td>
                      </tr>`,
                  ),
                )}
              </details>`
            : ""
        }
      </div>`
    : "";
}

export function blocPointage({R, B}) {
  return html`<div class="bloc">
    <details ${R.releves.length ? "" : "open"}>
      <summary>Pointer à la main, sans fichier</summary>
      <p class="sous">Cochez les opérations présentes sur votre relevé papier. L'écart doit arriver à zéro.</p>
      <form id="f">
        ${champ("releve", "Date du relevé", S.aujourdhui, 'type="date" required', "court")}
        ${champ("solde", "Solde du relevé (€)", "", 'inputmode="decimal"', "court")}
      </form>
      <p id="ecart" class="info suite"></p>
      ${tableau(
        ["Relevé", "Date", "Libellé", ">Entrée", ">Sortie"],
        [
          html`<tr class="titre">
            <td></td>
            <td>${fr(B.depart)}</td>
            <td>Solde de départ</td>
            ${cotes(B.avant)}
          </tr>`,
          ...B.lignes.map(
            l =>
              html`<tr>
                <td>
                  <input
                    type="checkbox"
                    data-id="${l.id}"
                    aria-label="Pointer ${h(l.libelle)}"
                    ${l.releve ? "checked" : ""}
                  />
                </td>
                <td>${fr(l.date)}</td>
                <td>${h(l.libelle)}</td>
                ${tdMontantOuVide(l.debit)}${tdMontantOuVide(l.credit)}
              </tr>`,
          ),
        ],
      )}
    </details>
  </div>`;
}
