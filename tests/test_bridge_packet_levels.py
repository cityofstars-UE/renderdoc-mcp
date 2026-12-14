"""`inspect_pass` is one probe with one shape, not a depth switch.

The row set is the stages the event runs, in flow order; `hs`/`ds`/`gs` are not
part of the key set at all, and a graphics event never lists `cs`. The tests
below pin that, the entry guard that refuses anything that is not a draw or a
dispatch, the `bind` rule that omits empty categories rather than emitting
`[]`, the sparse MRT slot numbering, and the three-state `blend` that keeps
"read it and it is default" apart from "could not read it".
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


def _load_base():
    """`packets` composes with the shared base, so the test must too.

    `_live_rid` and `_warn_swallow` live in `BridgeService`; a bare mixin has no
    `_live_rid`, and bolting a stub on would test something other than the
    class the bridge actually builds.
    """

    spec = importlib.util.spec_from_file_location(
        "bridge_base_under_test", PACKETS_PATH.parent / "base.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BridgeService


BridgeService = _load_base()


class _Service(BridgeService, PacketServiceMixin):
    """Production order: the base first, then the domain mixin."""




class _Action:
    def __init__(self, eid, name="", flags="NoFlags", children=None, outputs=None, depth=None):
        self.eventId = eid
        self.customName = name
        self.flags = flags
        self.children = list(children or [])
        self.outputs = list(outputs or [])
        self.depthOut = depth
        self.events = []

    def GetName(self, structured):
        return self.customName


class _Ctx:
    def __init__(self, actions):
        self.actions = {action.eventId: action for action in actions}
        self.roots = [action for action in actions if action.eventId == 1]

    def IsCaptureLoaded(self):
        return True

    def GetAction(self, eid):
        return self.actions.get(int(eid))

    def CurRootActions(self):
        return self.roots

    def GetStructuredFile(self):
        return None

    def GetResourceName(self, rid):
        return "name-of-{}".format(rid)


def _service(actions, pipeline=None, kind="draw"):
    service = _Service(_Ctx(actions))
    service._action_type = lambda action: kind
    service._pass_pipeline = lambda eid, kind_arg, action: dict(pipeline or {})
    return service


DRAW_PIPELINE = {
    "topo": "TriangleList",
    "stages": {
        "vs": {"sid": 72264, "bind": {"cbv": [{"slot": 0, "rid": 877, "name": "chuffer0"}]}},
        "ps": {
            "sid": 72265,
            "bind": {
                "srv": [
                    {
                        "slot": 0,
                        "rid": 72290,
                        "name": "gSceneTextures",
                        "type": "Texture2DArray",
                        "format": "R10G10B10A2_UNORM",
                        "dims": [2048, 2048, 1, 1],
                    }
                ]
            },
        },
    },
    "rast": {"fill": "Solid", "cull": "Back", "front_ccw": True},
    "viewport": [[0, 0, 1411, 713, 0, 1]],
    "scissor": [[0, 0, 1411, 713]],
    "rt": [{"slot": 0, "rid": 71001, "name": "SceneColor", "type": "Texture2D"}],
    "ds": {"rid": 71100, "name": "SceneDepthZ"},
    "blend": "default",
    "blend_extra": {},
}


class ShapeTests(unittest.TestCase):
    def setUp(self):
        self.draw = _Action(12, "DrawIndexedInstanced", outputs=[71001], depth=71100)
        self.service = _service([self.draw], DRAW_PIPELINE)

    def test_rows_are_the_stages_the_event_runs_in_flow_order(self):
        rows = self.service.inspect_pass({"eid": 12})["data"]["pipeline_state"]
        self.assertEqual([row["stage"] for row in rows], ["ia", "vs", "rs", "ps", "om"])

    def test_dispatch_has_only_the_compute_stage(self):
        service = _service([_Action(12)], {"stages": {"cs": {"sid": 73002, "bind": {}}}}, kind="dispatch")
        data = service.inspect_pass({"eid": 12})["data"]
        self.assertEqual(data["pipeline"], "compute")
        self.assertEqual([row["stage"] for row in data["pipeline_state"]], ["cs"])

    def test_hull_domain_geometry_never_appear(self):
        pipeline = dict(DRAW_PIPELINE)
        pipeline["stages"] = dict(DRAW_PIPELINE["stages"])
        pipeline["stages"]["hs"] = {"sid": 1, "bind": {}}
        service = _service([self.draw], pipeline)
        stages = [row["stage"] for row in service.inspect_pass({"eid": 12})["data"]["pipeline_state"]]
        self.assertEqual([stage for stage in stages if stage in ("hs", "ds", "gs")], [])

    def test_stage_rows_carry_no_active_flag(self):
        for row in self.service.inspect_pass({"eid": 12})["data"]["pipeline_state"]:
            self.assertNotIn("active", row)

    def test_shader_is_a_plain_sid_not_a_source_block(self):
        rows = {row["stage"]: row for row in self.service.inspect_pass({"eid": 12})["data"]["pipeline_state"]}
        self.assertEqual(rows["ps"]["sid"], 72265)
        for gone in ("source", "entry", "shader"):
            self.assertNotIn(gone, rows["ps"])

    def test_the_pass_label_is_the_parent_marker(self):
        marker = _Action(1, "MI_ProcGrid SM_Template_Map_Floor (1 instances)", children=[self.draw])
        service = _service([marker, self.draw], DRAW_PIPELINE)
        self.assertEqual(
            service.inspect_pass({"eid": 12})["data"]["pass"],
            "MI_ProcGrid SM_Template_Map_Floor (1 instances)",
        )

    def test_a_root_event_has_no_pass(self):
        self.assertIsNone(self.service.inspect_pass({"eid": 12})["data"]["pass"])

    def test_the_old_heavy_fields_are_gone(self):
        data = self.service.inspect_pass({"eid": 12})["data"]
        for gone in ("context", "io", "state", "shader", "pipe", "counts", "stages", "name", "detail"):
            self.assertNotIn(gone, data)
        self.assertNotIn("hint", self.service.inspect_pass({"eid": 12})["meta"])


class BindingTests(unittest.TestCase):
    def test_an_empty_category_is_absent_not_an_empty_list(self):
        service = _service([_Action(12)], DRAW_PIPELINE)
        rows = {row["stage"]: row for row in service.inspect_pass({"eid": 12})["data"]["pipeline_state"]}
        self.assertIn("srv", rows["ps"]["bind"])
        self.assertNotIn("uav", rows["ps"]["bind"], "a graphics event normally binds no UAV")
        self.assertNotIn("smp", rows["ps"]["bind"], "samplers belong to the shader dump")

    def test_a_stage_that_bound_nothing_has_no_bind_key(self):
        pipeline = {"stages": {"vs": {"sid": 1, "bind": {}}}}
        service = _service([_Action(12)], pipeline)
        rows = {row["stage"]: row for row in service.inspect_pass({"eid": 12})["data"]["pipeline_state"]}
        self.assertNotIn("bind", rows["vs"], "absent says it in one way, not two")


class OutputTests(unittest.TestCase):
    def test_render_target_slots_follow_the_action_not_the_array(self):
        pipeline = dict(DRAW_PIPELINE)
        pipeline["rt"] = [
            {"slot": 0, "rid": 71001, "name": "SceneColor"},
            {"slot": 3, "rid": 71004, "name": "GBufferC"},
        ]
        service = _service([_Action(12)], pipeline)
        row = next(
            row for row in service.inspect_pass({"eid": 12})["data"]["pipeline_state"] if row["stage"] == "om"
        )
        self.assertEqual([entry["slot"] for entry in row["rt"]], [0, 3], "a null target leaves a hole")

    def test_blend_distinguishes_default_from_unreadable(self):
        for blend, expected in (("default", "default"), (None, None), ([{"slot": 0, "enabled": True}], [{"slot": 0, "enabled": True}])):
            pipeline = dict(DRAW_PIPELINE)
            pipeline["blend"] = blend
            service = _service([_Action(12)], pipeline)
            row = next(
                row for row in service.inspect_pass({"eid": 12})["data"]["pipeline_state"] if row["stage"] == "om"
            )
            self.assertEqual(row["blend"], expected)

    def test_blend_flags_ride_on_the_output_row(self):
        pipeline = dict(DRAW_PIPELINE)
        pipeline["blend_extra"] = {"alpha_to_coverage": True}
        service = _service([_Action(12)], pipeline)
        row = next(
            row for row in service.inspect_pass({"eid": 12})["data"]["pipeline_state"] if row["stage"] == "om"
        )
        self.assertTrue(row["alpha_to_coverage"])


class EntryGuardTests(unittest.TestCase):
    def test_a_marker_is_refused_rather_than_answered_with_empty_rows(self):
        service = _service([_Action(12, "Pass A")], DRAW_PIPELINE, kind="marker")
        result = service.inspect_pass({"eid": 12})
        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "not_draw_or_dispatch")
        self.assertIn("marker", result["err"]["msg"])
        self.assertIsNone(result["data"])

    def test_a_copy_is_refused_too(self):
        service = _service([_Action(12)], DRAW_PIPELINE, kind="copy")
        self.assertEqual(service.inspect_pass({"eid": 12})["err"]["code"], "not_draw_or_dispatch")

    def test_missing_and_unknown_ids_are_named(self):
        service = _service([_Action(12)], DRAW_PIPELINE)
        self.assertEqual(service.inspect_pass({})["err"]["code"], "missing_event_id")
        self.assertEqual(service.inspect_pass({"eid": 99})["err"]["code"], "bad_event")


class ArgsTests(unittest.TestCase):
    def test_call_is_the_short_method_name(self):
        action = _Action(12, "ID3D12GraphicsCommandList::DrawIndexedInstanced(288, 1)")
        service = _service([action], DRAW_PIPELINE)
        self.assertEqual(service.inspect_pass({"eid": 12})["data"]["args"], {"call": "DrawIndexedInstanced"})

    def test_chunk_parameters_are_renamed_and_ordered(self):
        action = _Action(12, "DrawIndexedInstanced(288, 1)")
        service = _service([action], DRAW_PIPELINE)
        service._chunk_params = lambda _action: {
            "IndexCountPerInstance": 288,
            "InstanceCount": 1,
            "StartIndexLocation": 0,
            "BaseVertexLocation": 0,
            "StartInstanceLocation": 0,
        }
        args = service.inspect_pass({"eid": 12})["data"]["args"]
        self.assertEqual(
            list(args),
            ["call", "index_count", "instance_count", "start_index", "base_vertex", "start_instance"],
        )
        self.assertEqual(args["index_count"], 288)
        self.assertEqual(args["base_vertex"], 0, "a zero offset is a fact, not a field to omit")

    def test_dispatch_reports_thread_groups_and_indirectness(self):
        action = _Action(12, "Dispatch(8, 8, 1)")
        service = _service([action], {"stages": {"cs": {"sid": 1, "bind": {}}}}, kind="dispatch")
        service._chunk_params = lambda _action: {"ThreadGroupCountX": 8, "ThreadGroupCountY": 8, "ThreadGroupCountZ": 1}
        args = service.inspect_pass({"eid": 12})["data"]["args"]
        self.assertEqual(args["thread_groups"], [8, 8, 1])

        service._chunk_params = lambda _action: {}
        args = service.inspect_pass({"eid": 12})["data"]["args"]
        self.assertIsNone(args["thread_groups"])
        self.assertTrue(args["indirect"])


class PassOutputTests(unittest.TestCase):
    def test_outputs_are_unioned_across_the_subtree_in_discovery_order(self):
        leaf_a = _Action(20, outputs=[101, 102], depth=900)
        leaf_b = _Action(30, outputs=[102, 103])
        marker = _Action(10, children=[leaf_a, leaf_b])
        service = _service([marker, leaf_a, leaf_b])
        service._max_descendant_eid = lambda action: 30
        service._output_entry = lambda rid, terminal: {"rid": rid}

        packet = service._pass_outputs(10)
        self.assertEqual([item["rid"] for item in packet["out_rt"]], [101, 102, 103], "one entry per resource")
        self.assertEqual(packet["out_ds"]["rid"], 900, "the marker itself writes nothing")

    def test_the_provenance_chain_is_no_longer_carried(self):
        marker = _Action(10, children=[_Action(20, outputs=[101])])
        service = _service([marker])
        service._max_descendant_eid = lambda action: 20
        service._resource_meta = lambda rid: {"kind": "tex"}
        service._first_consumers = lambda rid, after, limit: []
        packet = service._pass_outputs(10)
        entry = packet["out_rt"][0]
        for gone in ("producer", "last_write", "first_read", "first_ps_read"):
            self.assertNotIn(gone, entry)


if __name__ == "__main__":
    unittest.main()
