"""File-based local bridge server for qrenderdoc extension mode."""

import json
import os
import shutil
import tempfile
import threading
import time
import traceback
import uuid

try:
    from PySide2.QtCore import QObject, QTimer
except ImportError:  # pragma: no cover - exercised in RenderDuck without PySide2
    QObject = object
    QTimer = None

IPC_DIR = os.path.join(tempfile.gettempdir(), "renderdoc_mcp_bridge")
INSTANCES_DIR = os.path.join(IPC_DIR, "instances")
STALE_INSTANCE_SECONDS = 60.0
# The liveness heartbeat is written from its own thread so a busy or blocked UI
# event loop cannot make a healthy instance look dead to the client (which
# treats a heartbeat older than 2s as gone).
HEARTBEAT_INTERVAL_SECONDS = 1.0
# info.json calls handler.describe_instance(), which touches the RenderDoc API
# and therefore has to stay on the UI thread.
INFO_REFRESH_SECONDS = 2.0
# Long exports legitimately keep the UI thread busy; give them room before the
# poll thread gives up on the marshalled call.
UI_INVOKE_TIMEOUT_SECONDS = 900.0
# Request pickup latency is bounded by this interval; 50 ms keeps calls
# perceptually instant without measurable CPU cost on an empty directory.
POLL_INTERVAL_SECONDS = 0.05

DEBUG_LOG = os.path.join(IPC_DIR, "debug.log")
DEBUG_FLAG = os.path.join(IPC_DIR, "debug.on")
_DEBUG_LOCK = threading.Lock()


def _debug_enabled():
    return bool(os.environ.get("RENDERDOC_MCP_BRIDGE_DEBUG")) or os.path.exists(DEBUG_FLAG)


def _debug(stage, **fields):
    """Append one timing line to debug.log when diagnostics are enabled."""

    if not _debug_enabled():
        return
    try:
        payload = " ".join("{}={}".format(k, v) for k, v in fields.items())
        line = "{:.3f} [{}] {} {}\n".format(
            time.time(), threading.current_thread().name, stage, payload
        )
        with _DEBUG_LOCK:
            if os.path.exists(DEBUG_LOG) and os.path.getsize(DEBUG_LOG) > 4 * 1024 * 1024:
                return
            with open(DEBUG_LOG, "a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
    except OSError:
        pass


class BridgeServer(QObject):
    """Simple polling bridge server for qrenderdoc extension mode."""

    def __init__(self, handler, parent=None, bridge_id=None):
        if QTimer is not None:
            super().__init__(parent)
        self.handler = handler
        self.bridge_id = bridge_id or "{}-{}".format(os.getpid(), uuid.uuid4().hex[:8])
        self.started_at = time.time()
        self.instance_dir = os.path.join(INSTANCES_DIR, self.bridge_id)
        self.requests_dir = os.path.join(self.instance_dir, "requests")
        self.responses_dir = os.path.join(self.instance_dir, "responses")
        self.heartbeat_file = os.path.join(self.instance_dir, "heartbeat")
        self.info_file = os.path.join(self.instance_dir, "info.json")
        self._thread = None
        self._liveness_thread = None
        self._heartbeat_lock = threading.Lock()
        self._ui_helper_obj = None
        self._last_info_write = 0.0
        self._stop_event = threading.Event()
        self._liveness_stop = threading.Event()
        self._running = False
        os.makedirs(IPC_DIR, exist_ok=True)
        os.makedirs(INSTANCES_DIR, exist_ok=True)
        os.makedirs(self.requests_dir, exist_ok=True)
        os.makedirs(self.responses_dir, exist_ok=True)

    def start(self):
        self._running = True
        self._stop_event.clear()
        self._liveness_stop.clear()
        self._cleanup_instance_files()
        self._cleanup_stale_instances()
        # Publish the first snapshot synchronously: describe_instance() must run
        # on the UI thread, which is the thread start() is called from.
        self._write_info()
        # Resolve the helper here, on the UI thread, and reuse the reference from
        # the poll thread.
        self._ui_helper_obj = self._ui_helper()
        self._liveness_thread = threading.Thread(
            target=self._liveness_main, name="renderdoc_mcp_bridge_liveness", daemon=True
        )
        self._liveness_thread.start()
        # Requests are consumed by a thread, not a QTimer: Windows throttles the
        # timers of a background window to roughly 10 s, which made every call
        # wait for the next tick. Handlers still execute on the UI thread.
        self._thread = threading.Thread(target=self._thread_main, name="renderdoc_mcp_bridge", daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._running = False
        self._stop_event.set()
        self._liveness_stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._liveness_thread is not None:
            self._liveness_thread.join(timeout=1.0)
            self._liveness_thread = None
        self._cleanup_instance_dir()

    def _liveness_main(self):
        while not self._liveness_stop.is_set():
            self._write_heartbeat()
            self._liveness_stop.wait(HEARTBEAT_INTERVAL_SECONDS)

    def _thread_main(self):
        while not self._stop_event.is_set():
            self._poll()
            self._stop_event.wait(POLL_INTERVAL_SECONDS)

    def _cleanup_instance_files(self):
        for path in (self.heartbeat_file, self.info_file):
            self._safe_remove(path)
        for directory in (self.requests_dir, self.responses_dir):
            try:
                for name in os.listdir(directory):
                    path = os.path.join(directory, name)
                    if os.path.isfile(path):
                        os.remove(path)
            except OSError:
                pass

    def _cleanup_instance_dir(self):
        try:
            shutil.rmtree(self.instance_dir)
        except OSError:
            self._cleanup_instance_files()

    def _cleanup_stale_instances(self):
        try:
            names = os.listdir(INSTANCES_DIR)
        except OSError:
            return
        now = time.time()
        for name in names:
            if name == self.bridge_id:
                continue
            instance_dir = os.path.join(INSTANCES_DIR, name)
            heartbeat_file = os.path.join(instance_dir, "heartbeat")
            try:
                with open(heartbeat_file, "r", encoding="utf-8") as handle:
                    heartbeat = float(handle.read().strip())
            except (OSError, ValueError):
                try:
                    heartbeat = os.path.getmtime(instance_dir)
                except OSError:
                    continue
            if now - heartbeat > STALE_INSTANCE_SECONDS:
                try:
                    shutil.rmtree(instance_dir)
                except OSError:
                    pass

    @staticmethod
    def _safe_remove(path):
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    @staticmethod
    def _write_json_atomic(path, payload):
        temp_path = "{}.{}.tmp".format(path, uuid.uuid4().hex)
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)

    def _next_request_file(self):
        try:
            items = [
                os.path.join(self.requests_dir, name)
                for name in os.listdir(self.requests_dir)
                if name.endswith(".json")
            ]
        except OSError:
            return None
        if not items:
            return None
        items.sort(key=lambda path: os.path.getmtime(path))
        return items[0]

    def _instance_info(self):
        info = {
            "window_id": self.bridge_id,
            "bridge_id": self.bridge_id,
            "pid": os.getpid(),
            "started_at": self.started_at,
            "updated_at": time.time(),
        }
        describe = getattr(self.handler, "describe_instance", None)
        if callable(describe):
            details = describe() or {}
            info.update(details)
        return info

    def _write_heartbeat(self):
        """Thread-safe liveness write; never touches the handler or the UI."""

        with self._heartbeat_lock:
            try:
                temporary = self.heartbeat_file + ".tmp"
                with open(temporary, "w", encoding="utf-8") as handle:
                    handle.write(str(time.time()))
                os.replace(temporary, self.heartbeat_file)
            except OSError:
                pass

    def _write_info(self):
        """Refresh info.json; calls describe_instance(), so UI thread only."""

        try:
            self._write_json_atomic(self.info_file, self._instance_info())
        except OSError:
            pass
        self._last_info_write = time.time()

    def _ui_helper(self):
        """Return the MiniQtHelper that can run a callable on the UI thread."""

        ctx = getattr(self.handler, "ctx", None)
        if ctx is None:
            return None
        try:
            return ctx.Extensions().GetMiniQtHelper()
        except Exception:  # pragma: no cover - depends on the host build
            return None

    def _invoke_handler(self, callback, label="call"):
        """Run a handler callable on the UI thread, or inline when headless."""

        tag = uuid.uuid4().hex[:8]
        helper = self._ui_helper_obj or self._ui_helper()
        if helper is None:
            return callback()
        self._ui_helper_obj = helper

        completed = threading.Event()
        outcome = {}
        posted_at = time.time()

        def invoke():
            run_at = time.time()
            _debug("invoke.run", label=label, tag=tag, queue_lag=round(run_at - posted_at, 3))
            try:
                outcome["value"] = callback()
            except Exception as exc:  # pragma: no cover - re-raised below
                outcome["error"] = exc
            finally:
                _debug(
                    "invoke.done",
                    label=label,
                    tag=tag,
                    body=round(time.time() - run_at, 3),
                )
                completed.set()

        try:
            helper.InvokeOntoUIThread(invoke)
        except Exception as exc:  # pragma: no cover - host API failure
            _debug("invoke.post_failed", label=label, tag=tag, error=str(exc))
            raise
        if not completed.wait(UI_INVOKE_TIMEOUT_SECONDS):
            raise RuntimeError("Timed out waiting for the UI thread to run a bridge request")
        _debug(
            "invoke.wake",
            label=label,
            tag=tag,
            total=round(time.time() - posted_at, 3),
        )
        if "error" in outcome:
            raise outcome["error"]
        return outcome.get("value")

    def _poll(self):
        if not self._running:
            return
        if time.time() - self._last_info_write >= INFO_REFRESH_SECONDS:
            try:
                self._invoke_handler(self._write_info, label="info")
            except Exception:  # pragma: no cover - liveness thread covers this
                pass
        request_file = self._next_request_file()
        if request_file is None:
            return
        _debug("poll.pickup", request=os.path.basename(request_file))

        try:
            with open(request_file, "r", encoding="utf-8") as handle:
                request = json.load(handle)
            os.remove(request_file)

            try:
                response = self._invoke_handler(
                    lambda: self.handler.handle(request), label=str(request.get("method"))
                )
            except Exception as exc:  # pragma: no cover - runtime safety
                traceback.print_exc()
                response = {
                    "id": request.get("id"),
                    "error": {
                        "code": "internal_error",
                        "message": str(exc),
                    },
                }

            response_id = request.get("id")
            if response_id:
                response_file = os.path.join(self.responses_dir, "{}.json".format(response_id))
            else:
                response_file = os.path.join(self.responses_dir, "unknown.json")

            # Replay/export can outlive the client's heartbeat freshness window.
            # Publish fresh liveness before making the response observable, so a
            # following request does not mistake this working instance for dead.
            self._write_heartbeat()
            self._write_json_atomic(response_file, response)
            _debug("poll.responded", request=os.path.basename(request_file))
        except Exception:  # pragma: no cover - runtime safety
            traceback.print_exc()
