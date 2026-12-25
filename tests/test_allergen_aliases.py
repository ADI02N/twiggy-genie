import unittest
from app.agent import parse
from app.commerce import Profile


class TestAllergenAliases(unittest.TestCase):
    def test_groundnut_and_regional_aliases_map_to_peanut(self):
        p = Profile(city="Pune", diet="veg", allergens=["groundnut"])
        self.assertEqual(p.allergens, ["peanut"])

        for phrase in ("veg food no groundnuts", "groundnut free dosa", "bina moongfali"):
            intent = parse(phrase, ["Masala Dosa", "Vada Pav"])
            self.assertIn("peanut", intent.excluded, f"Expected peanut in {phrase!r}")


if __name__ == "__main__":
    unittest.main()
