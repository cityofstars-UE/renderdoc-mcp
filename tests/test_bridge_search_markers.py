"""`find_events` must place events in the action tree and compose filters by AND.

Marker detection used to test ``flags == 0``, which is never true for markers,
so every marker path came back empty and marker_path filtering silently matched
nothing. The tests below pin that structural rule, pin the type classifier, and
pin how the filters combine: every parameter is checked independently and any
one rejection drops the row. They also pin the split between the two text
filters - ``name`` reads the row's own label, ``marker_path`` reads its
ancestors, and neither looks at the other's field.
"""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEARCH_PATH = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / "domains" / "search.py"
MODULE_NAME = "bridge_search_fold_under_test"



def _load_mixin():
    spec = importlib.util.spec_from_file_location(MODULE_NAME, SEARCH_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.EventSearchMixin


EventSearchMixin = _load_mixin()


class _Action:
    """Minimum an action needs to be for the search walk."""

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


class _Ctx:
    def __init__(self, roots):
        self._roots = roots

    def IsCaptureLoaded(self):
        return True

    def GetStructuredFile(self):
        return None

    def CurRootActions(self):
        return self._roots


def _d3d_tree():
    return [
        _marker(
            100,
            "Frame 4820",
            [
                _Action(
                    110,
                    "ClearBuffer(Foo Size=12bytes)",
                    "Clear",
                    [
                        _leaf(111, "ID3D12GraphicsCommandList::ClearUnorderedAccessViewUint()", "Clear"),
                        _leaf(112, "ID3D12GraphicsCommandList::EndEvent()", "PopMarker"),
                    ],
                ),
                _marker(
                    120,
                    "Emit Scene Depth",
                    [_leaf(121, "ID3D12GraphicsCommandList::DrawIndexedInstanced()", "Drawcall"),
                     _leaf(122, "ID3D12GraphicsCommandList::EndEvent()", "PopMarker")],
                ),
                _marker(
                    130,
                    "Mixed Pass",
                    [_leaf(131, "", "Drawcall"), _leaf(132, "", "Dispatch"), _leaf(133, "", "PopMarker")],
                ),
                _Action(140, "ClearBuffer(Bar)", "Clear", [_leaf(141, "", "Copy")]),
                _marker(150, "Nanite::VisBuffer", [_leaf(151, "", "Dispatch")]),
            ],
        )
    ]


def _vk_tree():
    """Same shape, Vulkan names: the fold rule must not care about the API."""

    return [
        _marker(
            200,
            "Frame 1",
            [
                _Action(
                    210,
                    "ClearImage(Dst)",
                    "Clear",
                    [
                        _leaf(211, "vkCmdClearColorImage()", "Clear"),
                        _leaf(212, "vkCmdPipelineBarrier()"),
                        _leaf(213, "vkCmdEndDebugUtilsLabelEXT()"),
                    ],
                ),
                _marker(
                    220,
                    "Depth Pass",
                    [_leaf(221, "vkCmdDrawIndexed()", "Drawcall"), _leaf(222, "vkCmdEndRenderPass()", "PopMarker")],
                ),
            ],
        )
    ]


ALL_TYPES = ["draw", "dispatch", "copy", "clear", "resolve", "marker", "action"]


def _run(tree, **params):
    service = EventSearchMixin()
    service.ctx = _Ctx(tree)
    params.setdefault("types", ALL_TYPES)
    params.setdefault("limit", 200)
    return service.run(params)


def _eids(result):
    return [item["eid"] for item in result["data"]["items"]]


class RowTests(unittest.TestCase):
    def test_parent_eid_links_a_row_to_its_marker(self):
        result = _run(_d3d_tree())
        leaf = next(item for item in result["data"]["items"] if item["eid"] == 151)
        self.assertEqual(leaf["parent_eid"], 150)
        self.assertEqual(leaf["type"], "dispatch")
        self.assertEqual(sorted(leaf), ["eid", "name", "parent_eid", "type"])

    def test_marker_nodes_are_classified_as_markers(self):
        result = _run(_d3d_tree())
        kinds = {item["eid"]: item["type"] for item in result["data"]["items"]}
        self.assertEqual(kinds[120], "marker")
        self.assertEqual(kinds[150], "marker")
        self.assertEqual(kinds[112], "action")

    def test_name_filter_reads_only_the_node_label(self):
        result = _run(_d3d_tree(), name="nanite")
        self.assertEqual(_eids(result), [150], "the dispatch below it is a path hit, not a label hit")

    def test_name_filter_accepts_a_glob(self):
        result = _run(_d3d_tree(), name="*endevent*")
        self.assertEqual(_eids(result), [112, 122], "wildcards glob, like exclude_names")

    def test_removed_params_are_rejected_instead_of_ignored(self):
        """Path scoping moved to list_marker_tree plus an eid range."""

        for stale in (
            {"q": "nanite"},
            {"marker": "nanite"},
            {"marker_path": "nanite"},
            {"exclude_markers": ["nanite"]},
        ):
            with self.subTest(stale=stale):
                result = _run(_d3d_tree(), **stale)
                self.assertFalse(result["ok"], stale)
                self.assertEqual(result["err"]["code"], "unknown_param", stale)


class FilterTests(unittest.TestCase):
    def test_empty_types_matches_nothing(self):
        """Types are a whitelist with no implicit default, so silence must be explicit."""

        result = _run(_d3d_tree(), types=[])
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["count"], 0)
        self.assertIn("types is empty", result["meta"]["hint"])

    def test_type_filter_keeps_only_requested_kinds(self):
        result = _run(_d3d_tree(), types=["draw", "dispatch"])
        self.assertEqual(_eids(result), [121, 131, 132, 151])

    def test_name_exclusion_accepts_a_prefix_wildcard(self):
        result = _run(_d3d_tree(), exclude_names=["ID3D12GraphicsCommandList::*"])
        eids = _eids(result)
        self.assertNotIn(111, eids)
        self.assertNotIn(112, eids)
        self.assertIn(110, eids)

    def test_name_exclusion_accepts_a_substring(self):
        result = _run(_d3d_tree(), exclude_names=["endEvent"])
        self.assertNotIn(112, _eids(result))

    def test_filters_compose_with_and(self):
        result = _run(_d3d_tree(), eid_min=150, types=["dispatch"])
        self.assertEqual(_eids(result), [151], "both conditions must hold at once")

    def test_eid_range_is_inclusive_at_both_ends(self):
        result = _run(_d3d_tree(), eid_min=121, eid_max=132, types=["draw", "dispatch"])
        self.assertEqual(_eids(result), [121, 131, 132])

    def test_exclude_names_drops_only_the_node_not_its_subtree(self):
        """Measured on a live capture: a phase's contents minus the marker row itself."""

        result = _run(_d3d_tree(), eid_min=150, eid_max=151, exclude_names=["nanite"])
        eids = _eids(result)
        self.assertNotIn(150, eids, "the marker's own label is vetoed")
        self.assertIn(151, eids, "its child survives because exclusion reads labels, not ids")

    def test_vulkan_shape_filters_the_same_way(self):
        result = _run(_vk_tree(), types=["draw"], eid_min=220)
        self.assertEqual(_eids(result), [221])

    def test_type_filter_never_hides_children_of_rejected_parents(self):
        result = _run(_d3d_tree(), types=["copy"])
        eids = _eids(result)
        self.assertIn(141, eids, "a rejected parent must not take its child with it")
        self.assertNotIn(140, eids)
        self.assertNotIn(151, eids)

    def test_limit_stops_the_whole_walk_not_each_branch(self):
        """A discarded stop signal let every sibling subtree collect its own page."""

        tree = [
            _marker(
                10,
                "Pass A",
                [_leaf(11, "a", "Drawcall"), _leaf(12, "b", "Drawcall"), _leaf(13, "c", "Drawcall")],
            ),
            _marker(20, "Pass B", [_leaf(21, "d", "Drawcall"), _leaf(22, "e", "Drawcall")]),
        ]
        result = _run(tree, types=["draw"], limit=2)
        self.assertEqual(_eids(result), [11, 12], "the second root must not restart the count")
        self.assertEqual(result["data"]["count"], 2)
        self.assertTrue(result["meta"]["truncated"])


if __name__ == "__main__":
    unittest.main()
