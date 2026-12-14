"""`list_marker_tree` writes the pass hierarchy to a markdown file.

The point of the file is nesting: a flat list cannot show which phase sits
inside which, and repeating full paths per event costs more than the tree is
worth. Each line therefore carries the label, the event id range of its subtree (what a
follow-up `eid_min`/`eid_max` query needs) and that subtree's draw/dispatch
counts, so the file also answers which pass is doing the work.
"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEARCH_PATH = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / "domains" / "search.py"
MODULE_NAME = "bridge_marker_tree_under_test"


def _load_mixin():
    spec = importlib.util.spec_from_file_location(MODULE_NAME, SEARCH_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.EventSearchMixin


EventSearchMixin = _load_mixin()


class _Action:
    def __init__(self, eid, name="", flags="NoFlags", children=None):
        self.eventId = eid
        self.customName = name
        self.flags = flags
        self.children = list(children or [])

    def GetName(self, structured):
        return self.customName


def _marker(eid, name, children):
    return _Action(eid, name, "PushMarker", children)


def _leaf(eid, name="", flags="NoFlags"):
    return _Action(eid, name, flags)


def _tree():
    return [
        _marker(
            100,
            "Frame 4820",
            [
                _marker(110, "Scene", [_leaf(111, "DrawIndexedInstanced()", "Drawcall")]),
                _marker(120, "Nanite::Streaming", [_marker(121, "Sub", [_leaf(122, "Dispatch()", "Dispatch")])]),
                _leaf(130, "EndEvent()", "PopMarker"),
            ],
        )
    ]


class _Ctx:
    def __init__(self, roots, capture_path):
        self._roots = roots
        self._capture_path = capture_path

    def IsCaptureLoaded(self):
        return True

    def GetStructuredFile(self):
        return None

    def CurRootActions(self):
        return self._roots

    def GetCaptureFilename(self):
        return self._capture_path


class MarkerTreeTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.folder = Path(self._temp.name) / "caps"
        self.folder.mkdir()
        self.capture = self.folder / "Nanite.rdc"
        self.service = EventSearchMixin()
        self.service.ctx = _Ctx(_tree(), str(self.capture))

    def _run(self, **params):
        return self.service.list_marker_tree(params)

    def _text(self, path):
        return Path(path).read_text(encoding="utf-8").splitlines()

    def test_writes_the_tree_as_nested_bullets_with_eid_ranges(self):
        result = self._run()
        self.assertTrue(result["ok"])
        lines = self._text(result["data"]["path"])
        tree = [line for line in lines if line.startswith(("-", " "))]
        self.assertEqual(
            tree,
            [
                "- Frame 4820 (100-130) [draw 1, dispatch 1]",
                "  - Scene (110-111) [draw 1, dispatch 0]",
                "  - Nanite::Streaming (120-122) [draw 0, dispatch 1]",
                "    - Sub (121-122) [draw 0, dispatch 1]",
            ],
        )

    def test_default_destination_sits_beside_the_capture(self):
        result = self._run()
        self.assertEqual(Path(result["data"]["path"]), self.folder / "Nanite.marker-tree.md")
        self.assertEqual(result["data"]["marker_count"], 4)
        self.assertEqual(result["data"]["max_depth"], 3)
        self.assertGreater(result["data"]["bytes"], 0)

    def test_existing_file_needs_overwrite(self):
        first = self._run()
        self.assertTrue(first["ok"])
        second = self._run()
        self.assertFalse(second["ok"])
        self.assertEqual(second["err"]["code"], "destination_exists")
        third = self._run(overwrite=True)
        self.assertTrue(third["ok"])

    def test_limit_truncates_and_says_so(self):
        result = self._run(limit=2)
        self.assertTrue(result["data"]["truncated"])
        lines = self._text(result["data"]["path"])
        self.assertTrue(any("Truncated at the `limit` of 2" in line for line in lines))

    def test_max_depth_omits_deeper_levels(self):
        result = self._run(max_depth=1)
        tree = [line for line in self._text(result["data"]["path"]) if line.startswith(("-", " "))]
        self.assertEqual(tree, ["- Frame 4820 (100-130) [draw 1, dispatch 1]"])
        self.assertEqual(result["data"]["max_depth"], 1)

    def test_leaf_events_are_not_listed(self):
        result = self._run()
        text = "\n".join(self._text(result["data"]["path"]))
        self.assertNotIn("DrawIndexedInstanced", text, "draws are rows, not tree nodes")
        self.assertNotIn("EndEvent", text)


if __name__ == "__main__":
    unittest.main()
