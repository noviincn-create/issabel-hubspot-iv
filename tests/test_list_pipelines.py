import importlib.util
import os
import unittest

_spec = importlib.util.spec_from_file_location(
    "list_pipelines",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "list_pipelines.py"))
list_pipelines = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(list_pipelines)


class FormatTests(unittest.TestCase):
    def test_stages_sorted_by_display_order(self):
        data = {"results": [{"id": "default", "label": "Sales Pipeline", "stages": [
            {"id": "closed", "label": "Closed", "displayOrder": 2},
            {"id": "new", "label": "New", "displayOrder": 0},
        ]}]}
        out = list_pipelines.format_pipelines(data)
        self.assertIn("pipeline = default    (Sales Pipeline)", out)
        self.assertLess(out.index("dealstage = new"), out.index("dealstage = closed"))

    def test_empty(self):
        self.assertEqual(list_pipelines.format_pipelines({}), "")


if __name__ == "__main__":
    unittest.main()
