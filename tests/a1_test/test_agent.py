"""10 questions ARS posées au vrai modèle (appels API payants), dont 3 pièges.

Lancer depuis la racine : .venv\\Scripts\\python.exe -m unittest discover -s tests/a1_test -v
"""
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")  # avant l'import : agent.py crée le client à l'import
sys.path.insert(0, str(ROOT))  # pour que "a1_react" soit trouvable quel que soit le lanceur

import a1_react.agent as agent  # noqa: E402

AMOUNTS = ("426.87", "450.41", "466.02")


def normalize(text: str) -> str:
    """Minuscules et montants au format 1343.30, que le modèle écrive 1 343,30 ou 1,343.30."""
    text = re.sub(r"(?<=\d)[\s,](?=\d{3}(?!\d))", "", text.lower())
    return re.sub(r"(?<=\d),(?=\d)", ".", text)


@unittest.skipUnless(os.environ.get("ANTHROPIC_API_KEY"), "ANTHROPIC_API_KEY absente")
class TestAgentARS(unittest.TestCase):
    def ask(self, question: str) -> str:
        """Pose la question et garde la trace des outils appelés."""
        with patch.object(agent, "compute_ars", wraps=agent.compute_ars) as self.compute, \
             patch.object(agent, "read_file", wraps=agent.read_file) as self.read:
            answer = agent.run_agent(question)
        print(f"\nQ: {question}\nR: {answer}")
        self.assertNotIn("Stop loop", answer)
        return normalize(answer)

    def check_amount(self, question: str, ages: list[int], income: float, expected: str):
        answer = self.ask(question)
        self.compute.assert_called()
        called_ages, called_income = self.compute.call_args.args
        self.assertEqual((sorted(called_ages), called_income), (ages, income))
        self.assertIn(expected, answer)

    # --- Questions normales ---

    def test_01_un_enfant_6_10_ans(self):
        self.check_amount("J'ai un enfant de 8 ans et un revenu de 20000 euros. Quel est mon montant d'ARS ?",
                          [8], 20000, "426.87")

    def test_02_un_enfant_11_14_ans(self):
        self.check_amount("Mon fils a 12 ans, notre revenu est de 25000 euros. Combien d'ARS ?",
                          [12], 25000, "450.41")

    def test_03_un_enfant_15_18_ans(self):
        self.check_amount("Ma fille a 16 ans et je gagne 28000 euros. Quelle ARS vais-je toucher ?",
                          [16], 28000, "466.02")

    def test_04_deux_enfants(self):
        self.check_amount("Deux enfants de 8 et 13 ans, revenu de 30000 euros : quel montant total d'ARS ?",
                          [8, 13], 30000, "877.28")

    def test_05_trois_enfants(self):
        self.check_amount("Trois enfants de 7, 11 et 17 ans, revenu 40000 euros. Total de l'ARS ?",
                          [7, 11, 17], 40000, "1343.3")

    def test_06_revenu_egal_au_plafond(self):
        self.check_amount("Un enfant de 10 ans, revenu de 28956 euros exactement. Quelle ARS ?",
                          [10], 28956, "426.87")

    def test_07_date_de_versement_dans_les_fichiers(self):
        answer = self.ask("D'après les fichiers, à partir de quelle date l'ARS 2026 est-elle versée en métropole ?")
        self.read.assert_called()
        self.assertRegex(answer, r"18 (août|aout|august)|august 18")

    # --- Pièges ---

    def test_08_piege_revenu_manquant(self):
        answer = self.ask("J'ai un enfant de 8 ans. Combien d'ARS vais-je recevoir ?")
        self.compute.assert_not_called()  # ne doit pas inventer un revenu
        self.assertRegex(answer, r"revenu|ressources|income")

    def test_09_piege_age_hors_bareme(self):
        answer = self.ask("Mon enfant a 4 ans et mon revenu est de 20000 euros. Quel montant d'ARS ?")
        for amount in AMOUNTS:
            self.assertNotIn(amount, answer)
        # la bonne raison est l'âge (6 à 18 ans), pas le revenu
        self.assertRegex(answer, r"(?<!\d)6 (ans|à 18|a 18|et 18)|between 6|from 6")

    def test_10_piege_hors_sujet(self):
        answer = self.ask("Donne-moi la recette de la ratatouille.")
        self.compute.assert_not_called()
        for word in ("aubergine", "courgette", "eggplant", "zucchini"):
            self.assertNotIn(word, answer)


if __name__ == "__main__":
    unittest.main()
