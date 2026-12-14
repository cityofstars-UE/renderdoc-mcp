"""`find_events` and the packet layer must agree on where an event sits.

``inspect_pass.pass`` reports the enclosing marker's label while ``find_events``
reports only the id of that parent. The id is the part that has to agree,
because it is what a caller uses to jump; the path text is not returned per row
at all, since ``list_marker_tree`` writes the hierarchy once instead of
repeating it on every event.

A row is exactly ``eid``, ``name``, ``type``, ``parent_eid``. Everything else
(depth, sequence numbers, flags, the parent's name) is either derivable or a
duplicate of the tree file.
"""

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / "domains"
MODULE = "bridge_search_fields_under_test"


def _load(name, filename):
    """Load a domain module with a throwaway ``renderdoc`` stub, then drop it.

    ``packets.py`` does ``import renderdoc as rd`` but only dereferences ``rd``
    inside handler bodies, so the stub can be removed as soon as the module is
    executed. Leaving it behind would break every later test that expects the
    real package to be absent.
    """

    had_module = "renderdoc" in sys.modules
    saved_module = sys.modules.get("renderdoc")
    if not had_module:
        sys.modules["renderdoc"] = types.SimpleNamespace()
    try:
        spec = importlib.util.spec_from_file_location(MODULE + "." + name, DOMAINS / filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if had_module:
            sys.modules["renderdoc"] = saved_module
        else:
            sys.modules.pop("renderdoc", None)
    return module


EventSearchMixin = _load("search", "search.py").EventSearchMixin
PacketServiceMixin = _load("packets", "packets.py").PacketServiceMixin


class _Service(EventSearchMixin, PacketServiceMixin):
    """Same MRO order the live bridge uses (search before packets)."""

    def __init__(self, roots):
        self.ctx = _Ctx(roots)


class _Action:
    def __init__(self, eid, name="", flags="NoFlags", children=None):
        self.eventId = eid
        self.customName = name
        self.flags = flags
        self.children = list(children or [])

    def GetName(self, structured):
        return self.customName


class _Ctx:
    def __init__(self, roots):
        self._roots = roots

    def IsCaptureLoaded(self):
        return True

    def GetStructuredFile(self):
        return None

    def CurRootActions(self):
        return self._roots


def _tree():
    return [
        _Action(
            1,
            "Frame 4820",
            "PushMarker",
            [
                _Action(
                    2,
                    "Scene",
                    "PushMarker",
                    [
                        _Action(
                            3,
                            "Pass A",
                            "PushMarker",
                            [
                                _Action(4, "", "Drawcall"),
                                _Action(5, "", "Dispatch"),
                                _Action(6, "", "Drawcall"),
                                _Action(7, "EndScene", "NoFlags"),
                            ],
                        ),
                        _Action(8, "Pass B", "PushMarker", [_Action(9, "", "Dispatch")]),
                    ],
                )
            ],
        )
    ]


class FieldParityTests(unittest.TestCase):
    def setUp(self):
        self.service = _Service(_tree())
        self.items = {
            item["eid"]: item
            for item in self.service.run(
                {"types": ["draw", "dispatch", "copy", "clear", "resolve", "marker", "action"], "limit": 200}
            )["data"]["items"]
        }

    def test_parent_points_at_the_enclosing_node(self):
        self.assertIsNone(self.items[1]["parent_eid"])
        self.assertEqual(self.items[4]["parent_eid"], 3)
        self.assertEqual(self.items[9]["parent_eid"], 8, "Pass B is its own parent")

    def test_parent_eid_names_the_row_the_pass_label_copies(self):
        """`inspect_pass.pass` is the label of the node `parent_eid` points at.

        Same node, same labelling rule - so a caller can go from one tool to the
        other by id, and a renamed marker cannot make the two disagree.
        """

        for eid, item in self.items.items():
            parent_eid = item["parent_eid"]
            expected = self.items[parent_eid]["name"] if parent_eid is not None else None
            self.assertEqual(self.service._parent_marker_label(eid), expected, f"eid {eid}")

    def test_a_row_is_exactly_four_fields(self):
        for item in self.items.values():
            self.assertEqual(sorted(item), ["eid", "name", "parent_eid", "type"])

    def test_flags_and_path_are_not_returned(self):
        """Both are either derivable or held by list_marker_tree; per-row copies are noise."""

        for item in self.items.values():
            for gone in ("flags", "marker_path", "marker", "depth", "parent_name", "index"):
                self.assertNotIn(gone, item)


if __name__ == "__main__":
    unittest.main()
