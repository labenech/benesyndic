"""Démarrage : adresses de l'application, et lanceur Windows."""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

from commun import Copropriete  # isort: skip  (en premier : il indique où est l'application)

from web import routes

LANCEUR = pathlib.Path(__file__).parent.parent / "Lancer BeneSyndic.bat"


class TestLancement(Copropriete):
    def test_deux_fonctions_du_meme_nom(self):
        un, deux = types.ModuleType("un"), types.ModuleType("deux")
        un.post_a = deux.post_b = lambda db, d: None
        deux.post_a = un.post_a  # la même fonction, importée par un second module, ne gêne pas
        self.assertEqual(set(routes._fonctions("post_", un, deux)), {"a", "b"})
        deux.post_a = lambda db, d: None
        self.assertRaisesRegex(RuntimeError, "post_a", routes._fonctions, "post_", un, deux)

    def _demarre(self, python):
        try:
            return subprocess.run([str(python), "-c", ""], capture_output=True, timeout=60).returncode == 0
        except OSError:
            return False

    @unittest.skipUnless(os.name == "nt", "lanceur propre à Windows")
    def test_lanceur_windows(self):
        """Le lanceur passe au Python suivant quand le premier ne démarre pas."""
        systeme = os.path.join(os.environ["SystemRoot"], "System32")
        sans_py = {k: v for k, v in os.environ.items() if not k.upper().startswith("PY")}
        en_panne = sans_py | {"PY_PYTHON3": "3.99"}  # « py -3 » existe, mais ne trouve pas ce Python
        python = sys.base_prefix  # le vrai Python : celui d'un environnement virtuel ne marche que dans son dossier
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            dossier = pathlib.Path(d, "Bénévole & co")
            (dossier / "app").mkdir(parents=True)
            shutil.copy(LANCEUR, dossier)
            (dossier / "app" / "serveur.py").write_text("print('DEMARRE')", encoding="utf-8")
            local, vide = pathlib.Path(d, "local"), pathlib.Path(d, "vide")
            (local / "Programs" / "Python").mkdir(parents=True)
            vide.mkdir()
            lien = local / "Programs" / "Python" / "Python399"
            subprocess.run(["cmd", "/c", "mklink", "/J", str(lien), python], check=True, capture_output=True)
            # Le Python du Microsoft Store, par exemple, ne démarre pas depuis un autre dossier.
            ailleurs = self._demarre(lien / "python.exe")
            windows = f"{os.environ['SystemRoot']};{systeme}"
            for nom, env, attendu in (
                ("ordinaire", sans_py | {"PATH": f"{python};{windows}"}, "DEMARRE"),
                ("py en panne", en_panne | {"PATH": f"{python};{windows}"}, "DEMARRE"),
                ("hors du PATH", en_panne | {"PATH": windows, "LOCALAPPDATA": str(local)}, "DEMARRE"),
                (
                    "absent",
                    en_panne | {"PATH": systeme, "LOCALAPPDATA": str(vide), "ProgramFiles": str(vide)},
                    "introuvable",
                ),
            ):
                with self.subTest(nom):
                    if nom == "hors du PATH" and not ailleurs:
                        self.skipTest("ce Python ne démarre pas depuis un autre dossier")
                    r = subprocess.run(
                        ["cmd", "/c", LANCEUR.name],
                        cwd=dossier,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        timeout=120,
                    )
                    self.assertIn(attendu, r.stdout.decode("utf-8", "replace"), r.stderr)
                    self.assertEqual(r.stdout.count(b"DEMARRE"), int(attendu == "DEMARRE"))
            os.rmdir(lien)  # retire le lien seul, avant le nettoyage du dossier


if __name__ == "__main__":
    unittest.main()
