"""Pages de l'écran : chaque morceau de HTML écrit en JavaScript ferme ce qu'il ouvre."""

import re
import unittest
from collections import Counter
from pathlib import Path

JS = Path(__file__).parent.parent / "app" / "static" / "js"
SANS_FERMETURE = {"br", "col", "hr", "img", "input", "link", "meta"}
# Ce qui peut contenir une apostrophe inverse ou une accolade sans ouvrir de gabarit.
A_SAUTER = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""", re.S)
EXPRESSION = re.compile(r"/(?![/*])(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\n\[])+/")


def gabarits(source):
    """Liste (ligne, texte) des gabarits `…`, sans le contenu des ${…}, qui est lu à part."""
    trouves, pile, i = [], [], 0  # pile : [ligne, texte] pour un gabarit, nombre d'accolades pour un ${…}
    while i < len(source):
        c = source[i]
        if pile and isinstance(pile[-1], list):
            if c == "`":
                trouves.append(tuple(pile.pop()))
            elif source.startswith("${", i):
                pile.append(0)
                i += 1
            else:
                pas = 2 if c == "\\" else 1
                pile[-1][1] += source[i : i + pas]
                i += pas - 1
        elif saut := A_SAUTER.match(source, i):
            i = saut.end() - 1
        elif c == "/" and re.search(r"[(,=:\[!&|?{};\n]\s*$", source[max(0, i - 20) : i]):
            i = EXPRESSION.match(source, i).end() - 1
        elif c == "`":
            pile.append([source.count("\n", 0, i) + 1, ""])
        elif c == "{" and pile:
            pile[-1] += 1
        elif c == "}" and pile:
            if pile[-1]:
                pile[-1] -= 1
            else:
                pile.pop()
        i += 1
    assert not pile, "gabarit non terminé"
    return trouves


def desequilibre(texte):
    """Balises ouvertes et non fermées (nombre positif), ou fermées en trop (nombre négatif)."""
    solde = Counter()
    for ferme, nom in re.findall(r"<(/?)([a-z][a-z0-9]*)", texte):
        if nom not in SANS_FERMETURE:
            solde[nom] += -1 if ferme else 1
    return {nom: n for nom, n in solde.items() if n}


class Pages(unittest.TestCase):
    def test_detection(self):
        """Le contrôle voit un cadre fermé deux fois, y compris dans un morceau imbriqué."""
        source = 'const a = html`<div>${b ? html`<p>x</p></div>` : "`"}</div>`; // `'
        self.assertEqual([desequilibre(t) for _, t in gabarits(source)], [{"div": -1}, {}])

    def test_balises_fermees(self):
        fautes, lus = [], 0
        for f in sorted(JS.rglob("*.js")):
            for ligne, texte in gabarits(f.read_text(encoding="utf-8")):
                lus += 1
                if d := desequilibre(texte):
                    fautes.append(f"{f.name}, ligne {ligne} : {d}")
        self.assertGreater(lus, 500)
        self.assertEqual(fautes, [])


if __name__ == "__main__":
    unittest.main()
