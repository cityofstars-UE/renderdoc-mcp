"""`find_events` must place events in the action tree and compose filters by AND.

Marker detection used to test ``flags == 0``, which is never true for markers,
so every marker path came back empty and marker filtering silently matched
nothing. The tests below pin that structural rule, pin the type classifier, and
pin how the filters combine: every parameter is checked independently and any
one rejection drops the node. They also cover an asymmetry that is easy to miss
- ``exclude_names`` drops only the node itself while ``exclude_markers`` drops
the whole subtree - because both read different fields of the same string.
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


def _run(tree, **params):
    service = EventSearchMixin()
    service.ctx = _Ctx(tree)
    params.setdefault("limit", 200)
    return service.run(params)


def _eids(result):
    return [item["eid"] for item in result["data"]["items"]]


class MarkerPathTests(unittest.TestCase):
    def test_marker_path_is_populated_for_nested_events(self):
        result = _run(_d3d_tree())
        leaf = next(item for item in result["data"]["items"] if item["eid"] == 151)
        self.assertEqual(leaf["marker"], "Frame 4820 / Nanite::VisBuffer")
        self.assertEqual(leaf["type"], "Dispatch")

    def test_marker_filter_matches_a_subtree(self):
        result = _run(_d3d_tree(), marker="nanite")
        self.assertEqual(_eids(result), [150, 151])

    def test_marker_keyword_matches_every_descendant(self):
        result = _run(_d3d_tree(), marker="Frame 4820")
        self.assertIn(121, _eids(result))
        self.assertIn(151, _eids(result))

    def test_marker_nodes_are_classified_as_markers(self):
        result = _run(_d3d_tree())
        kinds = {item["eid"]: item["type"] for item in result["data"]["items"]}
        self.assertEqual(kinds[120], "Marker")
        self.assertEqual(kinds[150], "Marker")
        self.assertEqual(kinds[112], "Action")

    def test_text_query_matches_marker_path(self):
        result = _run(_d3d_tree(), q="nanite")
        self.assertEqual(_eids(result), [150, 151])


class FilterTests(unittest.TestCase):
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
        result = _run(_d3d_tree(), q="nanite", types=["dispatch"])
        self.assertEqual(_eids(result), [151], "both conditions must hold at once")

    def test_exclude_names_drops_only_the_node_not_its_subtree(self):
        """Measured on a live capture: q=Nanite + exclude_names=[Nanite] keeps the children."""

        result = _run(_d3d_tree(), q="nanite", exclude_names=["nanite"])
        self.assertEqual(_eids(result), [151], "the child survives because its path still matches")

    def test_exclude_markers_drops_the_whole_subtree(self):
        """The mirror of the test above, and the reason the two are not interchangeable."""

        result = _run(_d3d_tree(), q="nanite", exclude_markers=["nanite"])
        self.assertEqual(
            _eids(result),
            [150],
            "path-based exclusion prunes descendants but leaves the node whose own name matched",
        )

    def test_vulkan_shape_filters_the_same_way(self):
        result = _run(_vk_tree(), q="depth", types=["draw"])
        self.assertEqual(_eids(result), [221])

    def test_type_filter_never_hides_children_of_rejected_parents(self):
        result = _run(_d3d_tree(), types=["copy"])
        eids = _eids(result)
        self.assertIn(141, eids, "a rejected parent must not take its child with it")
        self.assertNotIn(140, eids)
        self.assertNotIn(151, eids)


if __name__ == "__main__":
    unittest.main()
