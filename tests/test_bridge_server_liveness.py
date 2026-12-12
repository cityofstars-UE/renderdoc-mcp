import importlib.util
import json
from pathlib import Path
import tempfile
import time
import threading
import types
import unittest
from unittest.mock import patch

_path = Path(__file__).resolve().parents[1] / "bridge_extension/renderdoc_mcp_bridge/server.py"
_spec = importlib.util.spec_from_file_location("bridge_server_liveness_tests", _path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)


class BridgeLivenessTests(unittest.TestCase):
    def test_long_request_refreshes_heartbeat_before_response(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(_module, "IPC_DIR", directory), patch.object(_module, "INSTANCES_DIR", str(Path(directory) / "instances")):
                handler = types.SimpleNamespace()
                server = _module.BridgeServer(handler, bridge_id="test")
                server._running = True
                def handle(request):
                    # Reproduces a handler that consumed more than the 2-second
                    # client freshness interval, without sleeping in the test.
                    Path(server.heartbeat_file).write_text("0.0", encoding="utf-8")
                    return {"id": request["id"], "result": {"ok": True}}
                handler.handle = handle
                request = Path(server.requests_dir) / "request.json"
                request.write_text(json.dumps({"id": "request", "method": "long_export"}), encoding="utf-8")
                server._poll()
                response = Path(server.responses_dir) / "request.json"
                self.assertTrue(response.exists())
                self.assertGreater(float(Path(server.heartbeat_file).read_text()), time.time() - 2.0)


class LivenessThreadTests(unittest.TestCase):
    """The heartbeat must not depend on the UI-thread QTimer firing."""

    def _server(self, directory, handler=None):
        with patch.object(_module, "IPC_DIR", directory), patch.object(
            _module, "INSTANCES_DIR", str(Path(directory) / "instances")
        ):
            return _module.BridgeServer(handler or types.SimpleNamespace(), bridge_id="test")

    def test_heartbeat_advances_without_polling(self):
        with tempfile.TemporaryDirectory() as directory:
            server = self._server(directory)
            server._running = True
            thread = threading.Thread(target=server._liveness_main, daemon=True)
            thread.start()
            try:
                time.sleep(0.2)
                first = float(Path(server.heartbeat_file).read_text(encoding="utf-8"))
                time.sleep(_module.HEARTBEAT_INTERVAL_SECONDS * 1.5)
                second = float(Path(server.heartbeat_file).read_text(encoding="utf-8"))
            finally:
                server._liveness_stop.set()
                thread.join(timeout=2.0)
            self.assertGreater(second, first)
            # A blocked UI loop means no info refresh, but liveness still lands.
            self.assertFalse(Path(server.info_file).exists())

    def test_liveness_thread_never_calls_the_handler(self):
        calls = []

        def describe_instance():
            calls.append(threading.current_thread().name)
            return {"loaded": True}

        with tempfile.TemporaryDirectory() as directory:
            handler = types.SimpleNamespace(describe_instance=describe_instance)
            server = self._server(directory, handler)
            server._running = True
            thread = threading.Thread(target=server._liveness_main, daemon=True)
            thread.start()
            time.sleep(_module.HEARTBEAT_INTERVAL_SECONDS * 1.5)
            server._liveness_stop.set()
            thread.join(timeout=2.0)
        self.assertEqual(calls, [])

    def test_info_refresh_is_throttled_on_the_poll_thread(self):
        calls = []

        def describe_instance():
            calls.append(time.time())
            return {"loaded": True}

        with tempfile.TemporaryDirectory() as directory:
            handler = types.SimpleNamespace(describe_instance=describe_instance)
            server = self._server(directory, handler)
            server._running = True
            server._write_info()
            server._poll()
            server._poll()
            self.assertEqual(len(calls), 1)
            self.assertTrue(Path(server.info_file).exists())


class UiMarshallingTests(unittest.TestCase):
    """Requests are polled off the UI thread but handled on it."""

    def _server_with_ui_helper(self, directory, handler, seen):
        class Helper:
            def InvokeOntoUIThread(self, callback):
                seen.append(threading.current_thread().name)
                callback()

        ctx = types.SimpleNamespace(
            Extensions=lambda: types.SimpleNamespace(GetMiniQtHelper=lambda: Helper())
        )
        handler.ctx = ctx
        with patch.object(_module, "IPC_DIR", directory), patch.object(
            _module, "INSTANCES_DIR", str(Path(directory) / "instances")
        ):
            return _module.BridgeServer(handler, bridge_id="test")

    def test_handler_runs_through_the_ui_helper(self):
        calls = []
        handled = []

        def handle(request):
            handled.append(threading.current_thread().name)
            return {"id": request["id"], "result": {"ok": True}}

        handler = types.SimpleNamespace(handle=handle, describe_instance=lambda: {})
        with tempfile.TemporaryDirectory() as directory:
            server = self._server_with_ui_helper(directory, handler, calls)
            server._running = True
            server._last_info_write = time.time()
            request = Path(server.requests_dir) / "request.json"
            request.write_text(json.dumps({"id": "request", "method": "ping"}), encoding="utf-8")
            server._poll()
            response = Path(server.responses_dir) / "request.json"
            self.assertTrue(response.exists())
            self.assertEqual(json.loads(response.read_text(encoding="utf-8"))["result"], {"ok": True})
        self.assertTrue(calls, "handler was not marshalled through the UI helper")
        self.assertEqual(handled, calls, "the handler must be the only marshalled call")


if __name__ == "__main__":
    unittest.main()
