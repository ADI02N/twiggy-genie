import tempfile
import unittest
from pathlib import Path
from starlette.testclient import TestClient

from app.agent import parse
from app.commerce import Profile
from app.group_genie import parse_group_request
from app.main import create_app


class TestAllergenAliases(unittest.TestCase):
    def test_groundnut_and_regional_aliases_map_to_peanut(self):
        p = Profile(city="Pune", diet="veg", allergens=["groundnut"])
        self.assertEqual(p.allergens, ["peanut"])

        for phrase in (
            "veg food no groundnuts",
            "groundnut free dosa",
            "bina moongfali",
            "mujhe moongfali se allergy hai",
            "moongfali ki allergy",
            "moongphali nahi chahiye",
            "मूंगफली से एलर्जी है",
            "I am allergic to groundnuts",
            "peanut allergy",
        ):
            intent = parse(phrase, ["Masala Dosa", "Vada Pav"])
            self.assertIn("peanut", intent.excluded, f"Expected peanut in {phrase!r}")

    def test_unqualified_nut_allergy_excludes_both_peanut_and_tree_nut(self):
        p = Profile(city="Pune", diet="veg", allergens=["nut"])
        self.assertEqual(p.allergens, ["peanut", "tree_nut"])

        for phrase in ("I have a nut allergy", "no nuts", "allergic to nuts", "nut-free meal"):
            intent = parse(phrase, ["Masala Dosa"])
            self.assertEqual(set(intent.excluded), {"peanut", "tree_nut"}, f"Failed on {phrase!r}")

        # Explicit "tree nut(s)" stays strictly tree_nut
        tn = parse("allergic to tree nuts or soy", [])
        self.assertEqual(set(tn.excluded), {"tree_nut", "soy"})

        # Group Genie also expands unqualified "nut"
        spec = parse_group_request("Dinner for 4 under 1200, one nut allergy")
        self.assertEqual(spec["seats"][0]["allergens"], ["peanut", "tree_nut"])
        spec_global = parse_group_request("Dinner for 4 under 1200 without nuts")
        self.assertEqual(set(spec_global["global_excluded"]), {"peanut", "tree_nut"})

    def test_allergy_only_statements_never_add_dishes_and_block_followups(self):
        with tempfile.TemporaryDirectory() as tmp:
            with TestClient(create_app(Path(tmp) / "allergy.db", use_llm=False)) as client:
                for phrase, expected in (
                    ("mujhe moongfali se allergy hai", {"peanut"}),
                    ("I have a nut allergy", {"peanut", "tree_nut"}),
                    ("I am allergic to groundnuts", {"peanut"}),
                ):
                    token = client.post(
                        "/api/eval/token", json={"city": "Pune", "diet": "veg", "budget": 500}
                    ).json()["token"]
                    headers = {"Authorization": "Bearer " + token}

                    declared = client.post("/api/chat", headers=headers, json={"message": phrase}).json()
                    self.assertEqual(declared["action"], "clarify", f"Expected clarify for {phrase!r}")
                    self.assertEqual(declared["cart"]["items"], [], f"{phrase!r} silently added a dish!")
                    self.assertTrue(
                        expected.issubset(set(declared["constraints"]["current"]["excluded"])),
                        f"Missing {expected} after {phrase!r}: {declared['constraints']['current']}",
                    )

                    followup = client.post("/api/chat", headers=headers, json={"message": "veg food under 500"}).json()
                    for item in followup["cart"]["items"]:
                        self.assertFalse(
                            set(item["dish"]["allergens"]) & expected,
                            f"Unsafe dish {item['dish']} added after {phrase!r}",
                        )


if __name__ == "__main__":
    unittest.main()
