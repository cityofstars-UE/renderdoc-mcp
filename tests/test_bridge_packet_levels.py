"""`get_draw_packet(detail=...)` must stay a two-step disclosure, not one dump.

The default is the editor's pipeline diagram - every stage in flow order with
`active`, the bound shader per stage, the targets `om` writes, and binding
counts - and only `detail="full"` returns the packet with `context`, `io`,
`state` and a whole `inspect_shader` block. The tests below pin that split, the
stage order a bypassed stage has to keep, and the de-duplication that keeps a
pass's `io` at one entry per written resource no matter how many draws in its
subtree touch it.
"""

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKETS_PATH = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / "domains" / "packets.py"

def _load_mixin():
    """Load packets.py against a throwaway ``renderdoc`` module.

    The pyd only exists inside qrenderdoc, so the import needs a stand-in - but
    the stand-in is removed again, because leaving it in ``sys.modules`` makes
    every later test import the stub instead of its own fake.
    """

    previous = sys.modules.get("renderdoc")
    sys.modules["renderdoc"] = types.ModuleType("renderdoc")
    try:
        spec = importlib.util.spec_from_file_location("bridge_packets_under_test", PACKETS_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            sys.modules.pop("renderdoc", None)
        else:
            sys.modules["renderdoc"] = previous
    return module.PacketServiceMixin


PacketServiceMixin = _load_mixin()

CORE_STAGES = ["ia", "vs", "rs", "ps", "om", "cs"]


class _Action:
    def __init__(self, eid, name="", flags="NoFlags", children=None, outputs=None, depth=None):
        self.eventId = eid
        self.customName = name
        self.flags = flags
        self.children = list(children or [])
        self.outputs = list(outputs or [])
        self.depthOut = depth
        self.numIndices = 6
        self.numInstances = 1

    def GetName(self, structured):
        return self.customName


class _Ctx:
    def __init__(self, actions):
        self.actions = {action.eventId: action for action in actions}

    def IsCaptureLoaded(self):
        return True

    def GetAction(self, eid):
        return self.actions.get(int(eid))

    def GetStructuredFile(self):
        return None

    def GetResourceName(self, rid):
        return "name-of-{}".format(rid)


def _service(actions, pipe_state=None):
    service = PacketServiceMixin()
    service.ctx = _Ctx(actions)
    service._action_type = lambda action: "draw"
    service._pass_context_for_eid = lambda eid: {"parent_pass": {"pass": "SomeMaterial"}}
    service.inspect_pipeline_state = lambda params: {"ok": True, "data": pipe_state or {}}
    return service


class OverviewTests(unittest.TestCase):
    def setUp(self):
        draw = _Action(12, "DrawIndexedInstanced", outputs=["RT_A"], depth="DEPTH")
        self.draw = draw
        self.service = _service(
            [draw],
            {
                "ia": {"topo": "TriangleList"},
                "sh": {
                    "vs": {"sid": "VS1", "source_name": "Main", "entry": "main"},
                    "ps": {"sid": "PS1", "source_name": "MainPS", "entry": "main"},
                },
                "res": {"srv": 10, "uav": 0, "cbv": 6, "smp": 2, "rt": 1, "ds": 1},
            },
        )

    def test_overview_lists_the_core_stages_in_flow_order(self):
        data = self.service.get_draw_packet({"eid": 12})["data"]
        self.assertEqual([stage["stage"] for stage in data["stages"]], CORE_STAGES)
        self.assertEqual(data["pipeline"], "graphics")
        self.assertEqual(data["pass"], "SomeMaterial")
        self.assertEqual(data["counts"], {"idx": 6, "inst": 1})
        self.assertEqual(data["bind"], {"srv": 10, "uav": 0, "cbv": 6, "smp": 2})

    def test_bypassed_core_stages_stay_listed_and_marked_inactive(self):
        stages = {stage["stage"]: stage for stage in self.service.get_draw_packet({"eid": 12})["data"]["stages"]}
        self.assertTrue(stages["vs"]["active"])
        self.assertEqual(stages["vs"]["shader"], {"sid": "VS1", "source": "Main", "entry": "main"})
        self.assertFalse(stages["cs"]["active"], "a graphics event still shows the compute stage, inert")
        self.assertNotIn("shader", stages["cs"])

    def test_rare_stages_are_omitted_until_bound(self):
        stages = {stage["stage"] for stage in self.service.get_draw_packet({"eid": 12})["data"]["stages"]}
        for rare in ("hs", "ds", "gs"):
            self.assertNotIn(rare, stages, "hull/domain/geometry are noise on a UE frame")

    def test_a_bound_rare_stage_appears_in_flow_position(self):
        self.service.inspect_pipeline_state = lambda params: {
            "ok": True,
            "data": {
                "ia": {},
                "sh": {
                    "vs": {"sid": "VS1", "source_name": "Main", "entry": "main"},
                    "hs": {"sid": "HS1", "source_name": "Tess", "entry": "main"},
                    "ps": {"sid": "PS1", "source_name": "MainPS", "entry": "main"},
                },
                "res": {},
            },
        }
        order = [stage["stage"] for stage in self.service.get_draw_packet({"eid": 12})["data"]["stages"]]
        self.assertEqual(order, ["ia", "vs", "hs", "rs", "ps", "om", "cs"])
        hs = next(stage for stage in self.service.get_draw_packet({"eid": 12})["data"]["stages"] if stage["stage"] == "hs")
        self.assertTrue(hs["active"])
        self.assertEqual(hs["shader"]["sid"], "HS1")

    def test_stage_row_names_the_written_targets(self):
        stages = {stage["stage"]: stage for stage in self.service.get_draw_packet({"eid": 12})["data"]["stages"]}
        self.assertEqual(stages["ia"]["topo"], "TriangleList")
        self.assertEqual(stages["om"]["rt"], ["name-of-RT_A"])
        self.assertEqual(stages["om"]["ds"], "name-of-DEPTH")

    def test_default_depth_carries_no_heavy_fields(self):
        data = self.service.get_draw_packet({"eid": 12})["data"]
        for heavy in ("context", "io", "state", "shader", "pipe"):
            self.assertNotIn(heavy, data, heavy)


class DetailSwitchTests(unittest.TestCase):
    def test_full_depth_is_delegated_not_faked(self):
        service = _service([_Action(12)])
        service._full_draw_packet = lambda eid, action: {"ok": True, "data": {"context": {}}}
        self.assertEqual(service.get_draw_packet({"eid": 12, "detail": "full"})["data"], {"context": {}})

    def test_unknown_depth_is_rejected(self):
        result = _service([_Action(12)]).get_draw_packet({"eid": 12, "detail": "everything"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "bad_detail")


class PassOutputTests(unittest.TestCase):
    def test_outputs_are_unioned_across_the_subtree_in_discovery_order(self):
        leaf_a = _Action(20, outputs=["A", "B"], depth="D")
        leaf_b = _Action(30, outputs=["B", "C"])
        marker = _Action(10, children=[leaf_a, leaf_b])
        service = _service([marker, leaf_a, leaf_b])
        service._max_descendant_eid = lambda action: 30
        service._output_entry = lambda rid, raw, terminal, detail="summary": {"rid": rid, "detail": detail}

        packet = service._pass_outputs(10)
        self.assertEqual([item["rid"] for item in packet["out_rt"]], ["A", "B", "C"], "one entry per resource")
        self.assertEqual(packet["out_ds"]["rid"], "D", "the subtree's second node has no output of its own")

    def test_full_depth_asks_for_the_provenance_chain(self):
        seen = []
        marker = _Action(10, children=[_Action(20, outputs=["A"])])
        service = _service([marker])
        service._max_descendant_eid = lambda action: 20
        service._output_entry = lambda rid, raw, terminal, detail="summary": seen.append(detail) or {"rid": rid}

        service._pass_outputs(10, "full")
        self.assertEqual(seen, ["full"])


if __name__ == "__main__":
    unittest.main()
