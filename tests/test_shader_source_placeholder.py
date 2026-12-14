import hashlib
import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace


class _FakeShaderCompileFlag:
    def __init__(self):
        self.name = ""
        self.value = ""


class _FakeShaderCompileFlags:
    def __init__(self):
        self.flags = []


def _install_fake_renderdoc():
    sys.modules.setdefault(
        "renderdoc",
        types.SimpleNamespace(
            ShaderStage=SimpleNamespace(
                Vertex="vs",
                Hull="hs",
                Domain="ds",
                Geometry="gs",
                Pixel="ps",
                Compute="cs",
            ),
            ShaderCompileFlag=_FakeShaderCompileFlag,
            ShaderCompileFlags=_FakeShaderCompileFlags,
            ShaderEncoding=SimpleNamespace(HLSL=5, DXBC=1, DXIL=6, GLSL=2, SPIRV=3, Slang=9),
        ),
    )


_install_fake_renderdoc()

shader_module = importlib.import_module("bridge_extension.renderdoc_mcp_bridge.domains.shader")
base_module = importlib.import_module("bridge_extension.renderdoc_mcp_bridge.domains.base")

ShaderServiceMixin = shader_module.ShaderServiceMixin
BridgeService = base_module.BridgeService


class _FakeFormat:
    compType = "CompType.Float"
    compCount = 4


class _FakeAttribute:
    def __init__(self, name, slot, offset, per_instance=False, rate=0):
        self.name = name
        self.format = _FakeFormat()
        self.vertexBuffer = slot
        self.byteOffset = offset
        self.perInstance = per_instance
        self.instanceRate = rate


class _FakePipe:
    def __init__(self, reflection):
        self._reflection = reflection

    def GetShader(self, _stage):
        return "ResourceId::1"

    def GetShaderEntryPoint(self, _stage):
        return "main"

    def GetShaderReflection(self, _stage):
        return self._reflection

    def GetPrimitiveTopology(self):
        return "Topology.TriangleList"

    def GetReadOnlyResources(self, *_args):
        return []

    def GetReadWriteResources(self, *_args):
        return []

    def GetConstantBlocks(self, *_args):
        return []

    def GetSamplers(self, *_args):
        return []

    def GetVertexInputs(self):
        # Slots are sparse on purpose: 0 and 5, with nothing bound at 1-4.
        return [
            _FakeAttribute("ATTRIBUTE0", 0, 0),
            _FakeAttribute("ATTRIBUTE13", 5, 0, per_instance=True, rate=1),
        ]


class _FakeController:
    def __init__(self, reflection):
        self._pipe = _FakePipe(reflection)

    def SetFrameEvent(self, _eid, _force):
        return None

    def GetPipelineState(self):
        return self._pipe


class _FakeReplay:
    def __init__(self, reflection):
        self._controller = _FakeController(reflection)

    def BlockInvoke(self, fn):
        fn(self._controller)


class _FakeCtx:
    def __init__(self, reflection):
        self._reflection = reflection

    def IsCaptureLoaded(self):
        return True

    def Replay(self):
        return _FakeReplay(self._reflection)

    def GetResourceNameUnsuffixed(self, _rid):
        return ""

    def GetResourceName(self, _rid):
        return ""


class _TestShaderService(ShaderServiceMixin, BridgeService):
    def _shader_disasm(self, controller, pipe, stage_enum, reflection):
        return {
            "target": "DXBC",
            "text": "ps_5_0\nret",
            "line_count": 2,
            "error": None,
        }


def _placeholder_reflection(**overrides):
    debug = dict(
        files=[SimpleNamespace(filename=-1, contents=False)],
        sourceDebugInformation=False,
        editBaseFile=-1,
        debuggable=True,
        debugStatus="",
        compiler="KnownShaderTool.fxc",
        encoding="Unknown",
    )
    debug.update(overrides.pop("debug", {}))
    return SimpleNamespace(debugInfo=SimpleNamespace(**debug), entryPoint="main", **overrides)


class ShaderDumpTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dest = str(Path(self._tmp.name) / "dump" / "shader.txt")

    def test_get_shader_source_rejects_false_placeholder(self):
        service = _TestShaderService(_FakeCtx(_placeholder_reflection()))

        result = service.get_shader_source({"eid": 14487, "stage": "ps", "dest": self.dest})

        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "shader_source_unavailable")

    def test_every_dump_requires_dest(self):
        service = _TestShaderService(_FakeCtx(_placeholder_reflection()))

        for method in ("get_shader_disasm", "get_shader_source", "get_shader_code"):
            result = getattr(service, method)({"eid": 14487, "stage": "ps"})
            self.assertFalse(result["ok"], method)
            self.assertEqual(result["err"]["code"], "missing_args", method)

    def test_get_shader_code_falls_back_to_disasm_for_false_placeholder(self):
        service = _TestShaderService(_FakeCtx(_placeholder_reflection()))

        result = service.get_shader_code({"eid": 14487, "stage": "ps", "dest": self.dest})

        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["kind"], "disasm")
        self.assertEqual(result["data"]["debug"]["has_source"], False)
        # The text went to the file, not into the response.
        self.assertNotIn("text", result["data"])
        self.assertEqual(Path(self.dest).read_text(encoding="utf-8"), "ps_5_0\nret")
        self.assertEqual(result["data"]["line_count"], 2)
        self.assertEqual(result["data"]["byte_count"], len("ps_5_0\nret"))
        self.assertEqual(result["data"]["sha256"], hashlib.sha256(b"ps_5_0\nret").hexdigest())

    def test_source_debug_information_still_works_when_file_entry_is_invalid(self):
        reflection = _placeholder_reflection(
            debug={
                "sourceDebugInformation": "float4 main() : SV_Target { return 0; }\n",
                "editBaseFile": "DeferredLighting.ps.hlsl",
                "encoding": "HLSL",
            }
        )
        service = _TestShaderService(_FakeCtx(reflection))

        result = service.get_shader_code({"eid": 14487, "stage": "ps", "dest": self.dest})

        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["kind"], "source")
        self.assertEqual(result["data"]["file"]["filename"], "DeferredLighting.ps.hlsl")
        self.assertIn("float4 main()", Path(self.dest).read_text(encoding="utf-8"))

    def test_identity_is_id_source_entry_without_hash_names(self):
        reflection = _placeholder_reflection(
            debug={"entrySourceName": "MainPS", "sourceDebugInformation": "x"}
        )
        service = _TestShaderService(_FakeCtx(reflection))

        result = service.get_shader_code({"eid": 14487, "stage": "ps", "dest": self.dest})

        shader = result["data"]["shader"]
        self.assertEqual(shader, {"sid": 1, "source": "MainPS", "entry": "main"})
        for gone in ("name", "resource_name", "source_name"):
            self.assertNotIn(gone, shader)

    def test_missing_entry_source_stays_null_instead_of_copying_entry(self):
        # `entryPoint` is "main" but there is no debug source name: `source`
        # must be null, not a second copy of the entry point.
        service = _TestShaderService(_FakeCtx(_placeholder_reflection()))

        result = service.get_shader_code({"eid": 14487, "stage": "ps", "dest": self.dest})

        self.assertIsNone(result["data"]["shader"]["source"])
        self.assertEqual(result["data"]["shader"]["entry"], "main")

    def test_inspect_shader_adds_input_layout_only_for_vs(self):
        service = _TestShaderService(_FakeCtx(_placeholder_reflection()))

        vs = service.inspect_shader({"eid": 3120, "stage": "vs"})["data"]
        ps = service.inspect_shader({"eid": 3120, "stage": "ps"})["data"]

        self.assertEqual(vs["ia"]["topo"], "TriangleList")
        self.assertEqual(
            vs["ia"]["attrs"],
            [
                {"name": "ATTRIBUTE0", "fmt": "Float4", "vb_slot": 0, "offset": 0, "per_instance": False, "instance_rate": 0},
                {"name": "ATTRIBUTE13", "fmt": "Float4", "vb_slot": 5, "offset": 0, "per_instance": True, "instance_rate": 1},
            ],
        )
        self.assertNotIn("ia", ps)

    def test_inspect_shader_carries_no_shader_text(self):
        service = _TestShaderService(_FakeCtx(_placeholder_reflection()))

        data = service.inspect_shader({"eid": 3120, "stage": "ps"})["data"]

        self.assertNotIn("code", data)
        self.assertNotIn("shader_id", data)
        self.assertIn("sig", data)
        self.assertIn("cbufs", data)
