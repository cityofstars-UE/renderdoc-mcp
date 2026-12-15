import importlib.util
import math
import struct
import sys
import types
import unittest
from pathlib import Path


_MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "bridge_extension"
    / "renderdoc_mcp_bridge"
    / "domains"
    / "texture.py"
)
_PACKAGE = "texture_read_test_domains"
_NAMES = ("renderdoc", _PACKAGE)
_SAVED = {name: sys.modules.get(name) for name in _NAMES}


class _Subresource:
    def __init__(self):
        self.mip = 0
        self.slice = 0
        self.sample = 0


sys.modules["renderdoc"] = types.SimpleNamespace(Subresource=_Subresource)
sys.modules[_PACKAGE] = types.ModuleType(_PACKAGE)
sys.modules[_PACKAGE].__path__ = [str(_MODULE_PATH.parent)]


class _NoCapture:
    @staticmethod
    def _no_capture():
        return {"ok": False, "err": {"code": "capture_not_loaded"}}

    @staticmethod
    def _warn_swallow(context, exc):
        pass

    @staticmethod
    def _rid_number(value):
        return int(str(value).split("::")[-1]) if value is not None else None


try:
    _SPEC = importlib.util.spec_from_file_location(_PACKAGE + ".texture", _MODULE_PATH)
    assert _SPEC is not None and _SPEC.loader is not None
    _MODULE = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(_MODULE)
    _DECODE_SPEC = importlib.util.spec_from_file_location(
        _PACKAGE + ".texel_decode", _MODULE_PATH.parent / "texel_decode.py"
    )
    assert _DECODE_SPEC is not None and _DECODE_SPEC.loader is not None
    _DECODE = importlib.util.module_from_spec(_DECODE_SPEC)
    _DECODE_SPEC.loader.exec_module(_DECODE)
finally:
    for name, previous in _SAVED.items():
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous

TextureServiceMixin = _MODULE.TextureServiceMixin
read_region = _DECODE.read_region
UnsupportedFormat = _DECODE.UnsupportedFormat

# rd.CompType / rd.ResourceFormatType numbers
TYPELESS, FLOAT, UNORM, SNORM, UINT, SINT = 0, 1, 2, 3, 4, 5


def _fmt(name, ftype, comp_count, comp_width, comp_type):
    return types.SimpleNamespace(
        Name=lambda: name,
        type=ftype,
        compCount=comp_count,
        compByteWidth=comp_width,
        compType=comp_type,
    )


RGBA8_UNORM = _fmt("R8G8B8A8_UNORM", 0, 4, 1, UNORM)
RGBA8_TYPELESS = _fmt("R8G8B8A8_TYPELESS", 0, 4, 1, TYPELESS)
RGBA32_FLOAT = _fmt("R32G32B32A32_FLOAT", 0, 4, 4, FLOAT)
RG16_FLOAT = _fmt("R16G16_FLOAT", 0, 2, 2, FLOAT)
R32_UINT = _fmt("R32_UINT", 0, 1, 4, UINT)
R11G11B10 = _fmt("R11G11B10_FLOAT", 13, 3, 0, FLOAT)
R10G10B10A2 = _fmt("R10G10B10A2_UNORM", 12, 4, 0, UNORM)
D24S8 = _fmt("D24_UNORM_S8_UINT", 20, 2, 0, TYPELESS)
D32S8 = _fmt("D32_FLOAT_S8_UINT", 21, 2, 0, TYPELESS)
BC1 = _fmt("BC1_UNORM", 2, 4, 0, TYPELESS)
BC3 = _fmt("BC3_UNORM", 4, 4, 0, TYPELESS)
BC5_UNORM = _fmt("BC5_UNORM", 6, 2, 0, UNORM)
BC7 = _fmt("BC7_UNORM", 8, 4, 0, TYPELESS)


class DecodeRegionTests(unittest.TestCase):
    def test_rgba8_unorm_scales_each_channel(self):
        data = bytes([255, 128, 0, 255, 10, 20, 30, 40])
        rows = read_region(RGBA8_UNORM, data, 2, 1, 1, 0, 0, 2, 1)
        self.assertEqual(rows, [[[1.0, 0.501961, 0.0, 1.0], [0.039216, 0.078431, 0.117647, 0.156863]]])

    def test_typeless_stays_raw_unsigned(self):
        rows = read_region(RGBA8_TYPELESS, bytes([255, 128, 0, 255]), 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[255, 128, 0, 255]]])

    def test_float32_and_float16(self):
        data = struct.pack("<4f", 1.5, -2.25, 0.0, 100.0)
        rows = read_region(RGBA32_FLOAT, data, 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[1.5, -2.25, 0.0, 100.0]]])
        half = struct.pack("<2e", 0.5, 2.0) + b"\0\0"
        rows = read_region(RG16_FLOAT, half, 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[0.5, 2.0]]])

    def test_uint_is_not_normalised(self):
        rows = read_region(R32_UINT, struct.pack("<I", 123456), 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[123456]]])

    def test_r11g11b10_unsigned_float(self):
        packed = 0x781E03C0  # (1.0, 1.0, 1.0), verified against a live capture
        rows = read_region(R11G11B10, struct.pack("<I", packed), 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[1.0, 1.0, 1.0]]])
        rows = read_region(R11G11B10, b"\0\0\0\0", 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[0.0, 0.0, 0.0]]])

    def test_r10g10b10a2_unorm(self):
        packed = 1023 | (0 << 10) | (512 << 20) | (3 << 30)
        rows = read_region(R10G10B10A2, struct.pack("<I", packed), 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[1.0, 0.0, 0.500489, 1.0]]])

    def test_depth_stencil_formats(self):
        packed = (0x400000) | (7 << 24)
        rows = read_region(D24S8, struct.pack("<I", packed), 1, 1, 1, 0, 0, 1, 1)
        self.assertAlmostEqual(rows[0][0][0], 0x400000 / 16777215.0, places=5)
        self.assertEqual(rows[0][0][1], 7)
        raw = struct.pack("<f", 0.25) + bytes([9, 0, 0, 0])
        rows = read_region(D32S8, raw, 1, 1, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[0.25, 9]]])

    def test_bc1_solid_blocks_and_transparent_mode(self):
        white = struct.pack("<HH", 0xFFFF, 0xF800) + b"\0\0\0\0"  # c0 white, c1 red, all index 0
        rows = read_region(BC1, white, 4, 4, 1, 0, 0, 4, 4)
        self.assertEqual(rows[0][0], [1.0, 1.0, 1.0, 1.0])
        # c0 <= c1: index 3 is transparent black.
        transparent = struct.pack("<HH", 0, 0) + bytes([0x03, 0, 0, 0])
        rows = read_region(BC1, transparent, 4, 4, 1, 0, 0, 1, 1)
        self.assertEqual(rows, [[[0.0, 0.0, 0.0, 0.0]]])

    def test_bc3_alpha_block(self):
        block = bytes([255, 255]) + bytes([0, 0, 0, 0, 0, 0])
        block += struct.pack("<HH", 0xFFFF, 0xF800) + b"\0\0\0\0"
        rows = read_region(BC3, block, 4, 4, 1, 0, 0, 4, 4)
        self.assertEqual(rows[0][0], [1.0, 1.0, 1.0, 1.0])

    def test_bc5_two_channels(self):
        r = bytes([255, 255]) + b"\0" * 6
        g = bytes([0, 0]) + b"\0" * 6
        rows = read_region(BC5_UNORM, r + g, 4, 4, 1, 0, 0, 4, 4)
        self.assertEqual(rows[0][0], [1.0, 0.0])

    def test_bc7_is_refused_by_name(self):
        with self.assertRaises(UnsupportedFormat) as caught:
            read_region(BC7, b"\0" * 16, 4, 4, 1, 0, 0, 4, 4)
        self.assertIn("BC7", str(caught.exception))


class _FakeTexture:
    def __init__(self, **kwargs):
        self.resourceId = kwargs.get("resourceId", "ResourceId::10")
        self.format = kwargs["format"]
        self.width = kwargs.get("width", 4)
        self.height = kwargs.get("height", 2)
        self.depth = kwargs.get("depth", 1)
        self.arraysize = kwargs.get("arraysize", 1)
        self.mips = kwargs.get("mips", 1)
        self.msSamp = kwargs.get("msSamp", 1)


class _FakeReplay:
    def __init__(self, controller):
        self.controller = controller

    def BlockInvoke(self, callback):
        callback(self.controller)


class _FakeController:
    def __init__(self, textures, data):
        self.textures = textures
        self.data = data
        self.subresources = []
        self.events = []

    def SetFrameEvent(self, eid, force):
        self.events.append(eid)

    def GetTextures(self):
        return self.textures

    def GetTextureData(self, rid, sub):
        self.subresources.append((sub.mip, sub.slice, sub.sample))
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class _Ctx:
    def __init__(self, controller):
        self.controller = controller

    def IsCaptureLoaded(self):
        return True

    def GetResourceName(self, rid):
        return "SceneColor"

    def Replay(self):
        return _FakeReplay(self.controller)


class _Service(TextureServiceMixin, _NoCapture):
    def __init__(self, controller):
        self.ctx = _Ctx(controller)


class ReadTextureTests(unittest.TestCase):
    def _call(self, tex, data, **params):
        controller = _FakeController([tex], data)
        return _Service(controller).read_texture({"rid": "ResourceId::10", **params}), controller

    def test_default_rect_is_the_top_left_block(self):
        width, height = 100, 50
        data = bytes([255, 0, 0, 255] * width * height)
        tex = _FakeTexture(format=RGBA8_UNORM, width=width, height=height)
        result, controller = self._call(tex, data)
        self.assertTrue(result["ok"])
        rows = result["data"]["rows"]
        self.assertEqual(len(rows), 32)
        self.assertEqual(len(rows[0]["values"]), 64)
        self.assertEqual(rows[0]["values"][0], [1.0, 0.0, 0.0, 1.0])
        self.assertEqual(result["data"]["rect"], [0, 0, 64, 32])
        self.assertFalse(result["data"]["truncated"])
        self.assertEqual(result["data"]["size"], [100, 50, 1])
        self.assertEqual(controller.subresources, [(0, 0, 0)])

    def test_rect_selects_rows_and_columns(self):
        width = 4
        pixels = []
        for y in range(2):
            for x in range(width):
                pixels.append(bytes([x * 10, y * 10, 0, 255]))
        tex = _FakeTexture(format=RGBA8_UNORM, width=width, height=2)
        result, _controller = self._call(tex, b"".join(pixels), x=1, y=1, width=2, height=1)
        self.assertEqual(result["data"]["rect"], [1, 1, 2, 1])
        self.assertEqual(result["data"]["rows"], [
            {"y": 1, "values": [[0.039216, 0.039216, 0.0, 1.0], [0.078431, 0.039216, 0.0, 1.0]]}
        ])
        self.assertFalse(result["data"]["truncated"])

    def test_larger_request_is_clipped_to_mip_and_flagged(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=3, height=2)
        result, _controller = self._call(tex, bytes([0, 0, 0, 255] * 6), width=10, height=10)
        self.assertEqual(result["data"]["rect"], [0, 0, 3, 2])
        self.assertTrue(result["data"]["truncated"])

    def test_mip_selects_scaled_dims_and_subresource(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=8, height=8, mips=4)
        data = bytes([0, 255, 0, 255] * 4)  # mip 2 is 2x2
        result, controller = self._call(tex, data, mip=2, width=1, height=1)
        self.assertEqual(result["data"]["size"], [2, 2, 1])
        self.assertEqual(result["data"]["rows"][0]["values"], [[0.0, 1.0, 0.0, 1.0]])
        self.assertEqual(controller.subresources, [(2, 0, 0)])

    def test_array_slice_and_msaa_sample_reach_the_subresource(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=1, height=1, arraysize=6, msSamp=4)
        result, controller = self._call(tex, bytes([1, 2, 3, 4] * 6), slice=3, sample=2, width=1, height=1)
        self.assertTrue(result["ok"])
        self.assertEqual(controller.subresources, [(0, 3, 2)])
        self.assertEqual(result["data"]["sub"], {"mip": 0, "slice": 3, "sample": 2})

    def test_3d_slice_picks_the_z_plane_and_sends_slice_zero(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=1, height=1, depth=2)
        data = bytes([255, 0, 0, 255, 0, 255, 0, 255])  # plane 0 red, plane 1 green
        result, controller = self._call(tex, data, slice=1, width=1, height=1)
        self.assertEqual(controller.subresources, [(0, 0, 0)])
        self.assertEqual(result["data"]["rows"][0]["values"], [[0.0, 1.0, 0.0, 1.0]])

    def test_eid_replays_to_that_event_before_reading(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=1, height=1)
        _result, controller = self._call(tex, bytes([0, 0, 0, 255]), eid=1331, width=1, height=1)
        self.assertEqual(controller.events, [1331])

    def test_error_codes(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=4, height=2)
        cases = [
            ({"mip": 1}, "subresource_out_of_range"),
            ({"slice": 1}, "subresource_out_of_range"),
            ({"sample": 1}, "subresource_out_of_range"),
            ({"x": 4}, "bad_rect"),
            ({"y": -1}, "bad_rect"),
            ({"width": 0}, "bad_rect"),
        ]
        for params, code in cases:
            if "slice" in params:
                tex.arraysize = 1
            result, _controller = self._call(tex, bytes(32), **params)
            self.assertFalse(result["ok"], params)
            self.assertEqual(result["err"]["code"], code, params)

    def test_errors_before_replay(self):
        controller = _FakeController([], b"")
        service = _Service(controller)
        self.assertEqual(service.read_texture({})["err"]["code"], "missing_args")
        missing = service.read_texture({"rid": "ResourceId::999"})
        self.assertEqual(missing["err"]["code"], "texture_not_found")

    def test_unsupported_format_is_named(self):
        tex = _FakeTexture(format=BC7, width=4, height=4)
        result, _controller = self._call(tex, b"\0" * 16, width=1, height=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["err"]["code"], "unsupported_format")
        self.assertIn("BC7", result["err"]["msg"])

    def test_empty_replay_bytes_is_read_failed(self):
        tex = _FakeTexture(format=RGBA8_UNORM, width=2, height=2)
        result, _controller = self._call(tex, b"", width=1, height=1)
        self.assertEqual(result["err"]["code"], "read_failed")


if __name__ == "__main__":
    unittest.main()
