"""`find_events` and the packet layer must agree on where an event sits.

``get_draw_packet.context`` already reports ``marker_path`` and the enclosing
marker. ``find_events`` returns the same two facts inline so a caller does not
need one packet call per event just to learn its parent (the N+1 pattern). That
only helps if both sides compute them the same way - otherwise callers get two
answers for one question.

Everything else (depth, sequence numbers, the parent's name) is deliberately
absent: ``marker`` already ends with the parent's name and its segment count is
the depth, so the numbers would be duplicates of a field the caller already has.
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
        self.items = {item["eid"]: item for item in self.service.run({"limit": 200})["data"]["items"]}

    def test_parent_points_at_the_enclosing_node(self):
        self.assertIsNone(self.items[1]["parent_eid"])
        self.assertEqual(self.items[4]["parent_eid"], 3)
        self.assertEqual(self.items[9]["parent_eid"], 8, "Pass B is its own parent")

    def test_parent_eid_matches_the_packet_layer(self):
        for eid, item in self.items.items():
            context = self.service._pass_context_for_eid(eid)
            self.assertEqual(item["parent_eid"], (context["parent_pass"] or {}).get("eid"), f"eid {eid}")

    def test_marker_path_matches_the_packet_layer(self):
        for eid, item in self.items.items():
            self.assertEqual(item["marker"], self.service._pass_context_for_eid(eid)["marker_path"], f"eid {eid}")

    def test_marker_ends_with_the_parent_name(self):
        for eid, item in self.items.items():
            if item["parent_eid"] is None:
                self.assertEqual(item["marker"], "")
                continue
            parent = self.items[item["parent_eid"]]
            self.assertEqual(item["marker"].split(" / ")[-1], parent["name"], f"eid {eid}")

    def test_no_derived_fields_are_returned(self):
        """Depth and sequence numbers are duplicates or noise; keep the payload lean."""

        for item in self.items.values():
            for gone in ("depth", "parent_name", "scope_eid", "draw_dispatch_index",
                         "draw_dispatch_count", "index", "count"):
                self.assertNotIn(gone, item)


if __name__ == "__main__":
    unittest.main()
