import tempfile
import unittest
from collections import Counter
from pathlib import Path

from showcase.capture_3dael import PROMPT, SCENES, VIEWS, cases
from showcase.core import save
from showcase.vision_eval import read_manifest


class ThreeDAELCaptureTests(unittest.TestCase):
    def test_case_design_has_ten_scenes_and_two_defect_magnitudes(self):
        plan = list(cases())
        self.assertEqual(plan, list(cases()))
        self.assertEqual({scene for scene, _, _ in plan}, set(SCENES))
        self.assertEqual(len({row["id"] for _, _, row in plan}), 30)
        self.assertEqual(Counter(magnitude for _, magnitude, _ in plan), {0.0: 10, 0.4: 10, 0.8: 10})
        for _, magnitude, row in plan:
            self.assertEqual(row["prompt"], PROMPT)
            self.assertEqual(set(row["images"]), set(VIEWS))
            self.assertEqual(row["label"], "defect_present" if magnitude else "defect_absent")

    def test_manifest_loads_all_cases_from_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [row for _, _, row in cases()]
            for row in rows:
                for relative in row["images"].values():
                    path = root / relative
                    path.parent.mkdir(exist_ok=True)
                    path.touch()
            manifest = root / "manifest.json"
            save(manifest, rows)
            self.assertEqual(len(read_manifest(manifest)), 30)
            rows[0]["images"]["front"] = "../escape.png"
            save(manifest, rows)
            with self.assertRaises(ValueError):
                read_manifest(manifest)

