"""`get_capture_status` must describe the open capture and nothing else.

It used to walk the capture directory to answer "is this the newest .rdc?",
which cost seconds whenever a capture sat in a large tree. That question now
belongs to find_latest_capture / wait_for_new_capture, which walk only because
the caller asked for it.
"""

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "bridge_scan_tests_package"
_SAVED = {}


class _Service:
    """Stand-in for the bridge services: any handler name resolves to a stub."""

    def __init__(self, ctx):
        self.ctx = ctx

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def _install_stubs():
    package = types.ModuleType(PACKAGE)
    package.__path__ = [str(ROOT / "bridge_extension" / "renderdoc_mcp_bridge")]
    observe = types.ModuleType(PACKAGE + ".observe")
    observe.CaptureStatusService = _Service
    observe.ObserveService = _Service
    domains = types.ModuleType(PACKAGE + ".domains")
    domains.__path__ = []
    camera = types.ModuleType(PACKAGE + ".domains.camera")
    camera.ReplayCameraService = _Service
    base = types.ModuleType(PACKAGE + ".base")
    base.BridgeService = _Service
    domains_base = types.ModuleType(PACKAGE + ".domains.base")
    domains_base.BridgeService = _Service
    stubs = {
        "renderdoc": types.SimpleNamespace(),
        PACKAGE: package,
        PACKAGE + ".observe": observe,
        PACKAGE + ".domains": domains,
        PACKAGE + ".domains.camera": camera,
        PACKAGE + ".base": base,
        PACKAGE + ".domains.base": domains_base,
    }
    for name, module in stubs.items():
        _SAVED[name] = sys.modules.get(name)
        sys.modules[name] = module


def _restore_stubs():
    """Drop the stand-ins so other tests see the real modules."""

    for name, previous in _SAVED.items():
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous


def _load(module_name, relative_path):
    path = ROOT / "bridge_extension" / "renderdoc_mcp_bridge" / relative_path
    spec = importlib.util.spec_from_file_location(PACKAGE + "." + module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules[PACKAGE + "." + module_name] = module
    return module


_install_stubs()
try:
    _request_handler = _load("request_handler", "request_handler.py")
    _capture = _load("domains.capture", "domains/capture.py")
finally:
    _restore_stubs()


class _Ctx:
    def __init__(self, path, loaded=True):
        self._path = path
        self._loaded = loaded

    def IsCaptureLoaded(self):
        return self._loaded

    def GetCaptureFilename(self):
        return self._path

    def APIProps(self):
        return types.SimpleNamespace(pipelineType="D3D12")

    def CurRootActions(self):
        return []


def _forbid_filesystem(*args, **kwargs):
    raise AssertionError("this path must not touch the capture directory")


class CaptureStatusTests(unittest.TestCase):
    def test_status_is_a_pure_read_of_the_open_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "frame.rdc"
            capture.write_bytes(b"x")
            service = _capture.CaptureStatusService(_Ctx(str(capture)))

            original_walk, original_listdir = os.walk, os.listdir
            os.walk = _forbid_filesystem
            os.listdir = _forbid_filesystem
            try:
                data = service.run({})["data"]
            finally:
                os.walk, os.listdir = original_walk, original_listdir

        self.assertTrue(data["loaded"])
        self.assertEqual(data["path"], str(capture))
        self.assertEqual(data["name"], "frame.rdc")
        self.assertEqual(data["api"], "D3D12")
        for legacy in (
            "latest",
            "latest_capture_path",
            "latest_capture_mtime",
            "is_latest",
            "stale",
        ):
            self.assertNotIn(legacy, data, "newest-on-disk logic belongs to find_latest_capture")

    def test_status_without_a_capture_does_not_scan(self):
        service = _capture.CaptureStatusService(_Ctx(None, loaded=False))
        original_walk, original_listdir = os.walk, os.listdir
        os.walk = _forbid_filesystem
        os.listdir = _forbid_filesystem
        try:
            data = service.run({})["data"]
        finally:
            os.walk, os.listdir = original_walk, original_listdir
        self.assertEqual(data, {"loaded": False})


class DescribeInstanceTests(unittest.TestCase):
    def test_describe_instance_does_not_walk_the_filesystem(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "frame.rdc"
            capture.write_bytes(b"x")
            handler = _request_handler.RequestHandler(_Ctx(str(capture)))

            original_walk = os.walk
            os.walk = _forbid_filesystem
            try:
                data = handler.describe_instance()
            finally:
                os.walk = original_walk

        self.assertTrue(data["loaded"])
        self.assertEqual(data["capture_path"], str(capture))
        self.assertEqual(data["api"], "D3D12")

    def test_describe_instance_without_capture(self):
        handler = _request_handler.RequestHandler(_Ctx(None, loaded=False))
        self.assertEqual(handler.describe_instance(), {"loaded": False})


class FindLatestCaptureTests(unittest.TestCase):
    def setUp(self):
        self.service = _capture.CaptureStatusService(_Ctx(None, loaded=False))

    def test_latest_capture_picks_the_newest_file(self):
        with tempfile.TemporaryDirectory() as directory:
            older = Path(directory) / "older.rdc"
            newer = Path(directory) / "newer.rdc"
            older.write_bytes(b"a")
            newer.write_bytes(b"b")
            os.utime(older, (1000, 1000))
            os.utime(newer, (2000, 2000))

            latest = self.service._latest_capture(directory)

        self.assertEqual(Path(latest["path"]).name, "newer.rdc")

    def test_latest_capture_searches_subdirectories_when_asked(self):
        with tempfile.TemporaryDirectory() as directory:
            nested = Path(directory) / "frames"
            nested.mkdir()
            root_file = Path(directory) / "root.rdc"
            deep_file = nested / "deep.rdc"
            root_file.write_bytes(b"a")
            deep_file.write_bytes(b"b")
            os.utime(root_file, (1000, 1000))
            os.utime(deep_file, (2000, 2000))

            recursive = self.service._latest_capture(directory, recursive=True)
            shallow = self.service._latest_capture(directory, recursive=False)

        self.assertEqual(Path(recursive["path"]).name, "deep.rdc")
        self.assertEqual(Path(shallow["path"]).name, "root.rdc")

    def test_find_latest_capture_returns_an_envelope(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "a.rdc").write_bytes(b"a")
            result = self.service.find_latest_capture({"directory": directory})

        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["latest"]["name"], "a.rdc")


if __name__ == "__main__":
    unittest.main()
