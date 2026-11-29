import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import poc


class PoCTest(unittest.TestCase):
    def setUp(self):
        self.model = json.loads((poc.ROOT / "ontology/model.json").read_text())

    def test_readback_rejects_lost_relationship_and_changed_meaning(self):
        for mutation in ("foreign_key", "meaning", "binding"):
            changed = copy.deepcopy(self.model)
            if mutation == "foreign_key":
                changed["semantic_layer"]["semantic_fks"].pop()
            elif mutation == "meaning":
                changed["semantic_layer"]["terms"][0]["description"] = "changed population"
            else:
                changed["semantic_layer"]["sql_attributes"]["manual"][0]["sql_column_is"].pop()
            with self.subTest(mutation=mutation), self.assertRaises(AssertionError):
                poc.compare_models(self.model, changed)

    def test_ids_can_change_without_rewriting_names(self):
        mapping = {value: f"live-{i}" for i, value in enumerate(poc.bindings(self.model).values())}
        exported = poc.canonical(self.model, mapping)
        self.assertEqual(poc.compare_models(self.model, exported), mapping)
        self.assertEqual(exported["data_layer"]["databases"][0]["schemas"][0]["database_name"], "gom_demo")

    def test_ambiguous_entities_fail_closed(self):
        self.model["semantic_layer"]["terms"].append(self.model["semantic_layer"]["terms"][0])
        with self.assertRaises(ValueError):
            poc.bindings(self.model)

    def test_credentials_are_private_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(poc, "ROOT", Path(tmp)):
            (poc.ROOT / ".env.example").write_text("PASSWORD=GENERATE_LOCALLY\n")
            poc.init()
            path = poc.ROOT / ".env"
            original = path.read_bytes()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b"GENERATE_LOCALLY", original)
            poc.init()
            self.assertEqual(path.read_bytes(), original)

    def test_api_template_requires_real_values(self):
        content = (poc.ROOT / "config/openai.env.example").read_text()
        with tempfile.TemporaryDirectory() as tmp, patch.object(poc, "ROOT", Path(tmp)):
            path = poc.ROOT / ".env.api"
            path.write_text(content)
            with self.assertRaises(ValueError):
                poc.api_check()
            path.write_text(content.replace("REPLACE_WITH_OPENAI_KEY", "fake-offline-test-key"))
            poc.api_check()


if __name__ == "__main__":
    unittest.main()
