"""Capture-scoped live bridge services."""

import os
import time
import threading

import renderdoc as rd

from .base import BridgeService

# Status reports only the capture that is already open; it never walks the
# capture directory. Finding a newer .rdc on disk is the caller's job.


class CaptureStatusService(BridgeService):
    # source_type is derived from the action tree, which never changes while the
    # same capture stays open; remember it per capture file.
    _source_type_cache = {}

    def _invoke_on_ui_thread(self, callback, timeout):
        # LoadCapture/CloseCapture manage Qt widgets and must not run on the
        # fallback Python bridge worker when PySide2 is unavailable.
        completed = threading.Event()
        outcome = {}

        def invoke():
            try:
                outcome["value"] = callback()
            except Exception as exc:
                outcome["error"] = exc
            finally:
                completed.set()

        self.ctx.Extensions().GetMiniQtHelper().InvokeOntoUIThread(invoke)
        if not completed.wait(timeout):
            raise RuntimeError("Timed out waiting for capture lifecycle on the UI thread")
        if "error" in outcome:
            raise outcome["error"]
        return outcome.get("value")

    def run(self, params):
        params = params or {}
        directory = params.get("directory") or params.get("root")

        if not self.ctx.IsCaptureLoaded():
            return {
                "ok": True,
                "mode": "summary",
                "data": {"loaded": False},
                "err": None,
                "meta": {"cap": "active", "truncated": False},
            }

        path = self.ctx.GetCaptureFilename()
        stat = self._capture_stat(path)

        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "loaded": True,
                "cap": "active",
                "path": path,
                "name": os.path.basename(path),
                "size": stat.get("size"),
                "mtime": stat.get("mtime"),
                "mtime_ts": stat.get("mtime_ts"),
                "api": str(self.ctx.APIProps().pipelineType),
                "directory": directory or os.path.dirname(path),
                "source_type": self._infer_capture_source_type((path, stat.get("mtime_ts"))),
            },
            "err": None,
            "meta": {"cap": "active", "truncated": False},
        }

    def open_capture(self, params):
        capture_path = params.get("path")
        if not capture_path:
            return self._error("missing_args", "path is required")

        path = os.path.abspath(str(capture_path))
        if not os.path.isfile(path):
            return self._error("capture_not_found", "Capture file not found: {}".format(path))
        if os.path.splitext(path)[1].lower() != ".rdc":
            return self._error("invalid_capture_type", "Expected .rdc file: {}".format(path))

        def load():
            try:
                return self.ctx.LoadCapture(path, rd.ReplayOptions(), path, False, True)
            except TypeError:
                try:
                    return self.ctx.LoadCapture(path, rd.ReplayOptions(), path, False)
                except TypeError:
                    return self.ctx.LoadCapture(path)

        try:
            loaded = self._invoke_on_ui_thread(load, float(params.get("wait", 180.0) or 180.0))
        except Exception as exc:
            return self._error("load_failed", str(exc))

        deadline = time.time() + float(params.get("wait", 10.0) or 10.0)
        while time.time() < deadline:
            try:
                if self.ctx.IsCaptureLoaded() and self._same_path(self.ctx.GetCaptureFilename(), path):
                    return self.run({"directory": os.path.dirname(path)})
            except Exception as exc:
                self._warn_swallow("capture.open.wait_status", exc)
            time.sleep(0.05)

        if self.ctx.IsCaptureLoaded():
            result = self.run({"directory": os.path.dirname(path)})
            result["data"]["requested_path"] = path
            result["data"]["load_result"] = str(loaded)
            if not self._same_path(result["data"].get("path"), path):
                result["data"]["warning"] = "Loaded capture path did not match requested path"
            return result

        return self._error("load_failed", "Capture did not become active: {}".format(path))

    def close_capture(self, params):
        if not self.ctx.IsCaptureLoaded():
            return {
                "ok": True,
                "mode": "summary",
                "data": {"closed": False, "loaded": False},
                "err": None,
                "meta": {"cap": "active", "truncated": False},
            }

        path = self.ctx.GetCaptureFilename()
        try:
            self._invoke_on_ui_thread(self.ctx.CloseCapture, float(params.get("wait", 60.0) or 60.0))
        except Exception as exc:
            return self._error("close_failed", str(exc))

        return {
            "ok": True,
            "mode": "summary",
            "data": {"closed": True, "path": path, "loaded": bool(self.ctx.IsCaptureLoaded())},
            "err": None,
            "meta": {"cap": "active", "truncated": False},
        }

    @staticmethod
    def _capture_stat(path):
        try:
            stat = os.stat(path)
        except OSError:
            return {"size": None, "mtime": None, "mtime_ts": None}
        return {
            "size": stat.st_size,
            "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stat.st_mtime)),
            "mtime_ts": stat.st_mtime,
        }

    def _infer_capture_source_type(self, cache_key=None):
        if cache_key:
            cached = self._source_type_cache.get(cache_key)
            if cached is not None:
                return cached

        names = []

        def visit(actions):
            for action in actions:
                if len(names) >= 2000:
                    return
                try:
                    name = action.customName or action.GetName(self.ctx.GetStructuredFile()) or ""
                except Exception:
                    name = action.customName or ""
                if name:
                    names.append(name)
                if len(action.children) > 0:
                    visit(action.children)

        try:
            visit(self.ctx.CurRootActions())
        except Exception as exc:
            self._warn_swallow("capture.source_type.actions", exc)

        haystack = "\n".join(names).lower()
        signals = []
        editor_tokens = [
            "editorselectionoutlines",
            "compositeeditorprimitives",
            "gizmomaterial",
            "selectionoutline",
            "editorprimitive",
        ]
        pie_tokens = ["pie", "playineditor", "play in editor"]
        standalone_tokens = ["standalone"]

        for token in editor_tokens + pie_tokens + standalone_tokens:
            if token in haystack:
                signals.append(token)

        if any(token in haystack for token in pie_tokens):
            source = "pie"
            confidence = "medium"
        elif any(token in haystack for token in editor_tokens):
            source = "editor_viewport"
            confidence = "high"
        elif any(token in haystack for token in standalone_tokens):
            source = "standalone"
            confidence = "medium"
        else:
            source = "game"
            confidence = "low"

        result = {"type": source, "confidence": confidence, "signals": signals[:16]}
        if cache_key:
            if len(self._source_type_cache) > 8:
                self._source_type_cache.clear()
            self._source_type_cache[cache_key] = result
        return result

    @staticmethod
    def _same_path(left, right):
        if not left or not right:
            return False
        return os.path.normcase(os.path.abspath(str(left))) == os.path.normcase(os.path.abspath(str(right)))

    @staticmethod
    def _error(code, msg):
        return {
            "ok": False,
            "mode": "summary",
            "data": None,
            "err": {"code": code, "msg": msg},
            "meta": {"cap": "active", "truncated": False},
        }
