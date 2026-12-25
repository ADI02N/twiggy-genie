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

    def test_cant_eat_cant_have_without_ground_nuts_and_unidentified_avoidance(self):
        p = Profile(city="Pune", diet="veg", allergens=["ground nut", "ground nuts"])
        self.assertEqual(p.allergens, ["peanut"])

        for phrase in (
            "I can't eat peanuts",
            "I can’t eat peanuts",
            "cannot eat peanuts",
            "can't have peanuts",
            "without ground nuts",
            "without groundnut",
            "veg dosa without ground nuts",
        ):
            intent = parse(phrase, ["Masala Dosa", "Vada Pav"])
            self.assertIn("peanut", intent.excluded, f"Expected peanut in {phrase!r}")
            self.assertFalse(intent.unidentified_avoidance, f"Unexpected unidentified flag on {phrase!r}")

        for unknown in (
            "I have a sesame allergy",
            "I can't eat mushrooms",
            "cannot eat garlic",
            "can't have mustard",
            "without sesame",
            "veg dosa without sesame",
            "mujhe til se allergy hai",
        ):
            intent = parse(unknown, ["Masala Dosa"])
            self.assertTrue(intent.unidentified_avoidance, f"Expected unidentified_avoidance for {unknown!r}")

        with tempfile.TemporaryDirectory() as tmp:
            with TestClient(create_app(Path(tmp) / "avoidance.db", use_llm=False)) as client:
                for phrase in (
                    "I can't eat peanuts",
                    "cannot eat peanuts",
                    "can't have peanuts",
                    "without ground nuts",
                ):
                    token = client.post(
                        "/api/eval/token", json={"city": "Pune", "diet": "veg", "budget": 500}
                    ).json()["token"]
                    headers = {"Authorization": "Bearer " + token}
                    declared = client.post("/api/chat", headers=headers, json={"message": phrase}).json()
                    self.assertEqual(declared["action"], "clarify", f"Expected clarify for {phrase!r}")
                    self.assertEqual(declared["cart"]["items"], [], f"{phrase!r} added food!")
                    self.assertIn("peanut", declared["constraints"]["current"]["excluded"])
                    followup = client.post("/api/chat", headers=headers, json={"message": "veg food under 500"}).json()
                    for item in followup["cart"]["items"]:
                        self.assertNotIn("peanut", item["dish"]["allergens"])

                for unknown in (
                    "I have a sesame allergy",
                    "I can't eat mushrooms",
                    "without sesame",
                    "veg dosa without sesame",
                ):
                    token = client.post(
                        "/api/eval/token", json={"city": "Pune", "diet": "veg", "budget": 500}
                    ).json()["token"]
                    headers = {"Authorization": "Bearer " + token}
                    res = client.post("/api/chat", headers=headers, json={"message": unknown}).json()
                    self.assertEqual(res["action"], "clarify", f"Expected clarify for {unknown!r}")
                    self.assertEqual(res["cart"]["items"], [], f"{unknown!r} silently added food!")


if __name__ == "__main__":
    unittest.main()
