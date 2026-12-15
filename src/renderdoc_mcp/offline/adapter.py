"""Offline bootstrap adapter built on installed RenderDoc tooling."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import hashlib
import subprocess

from renderdoc_mcp.capture_hints import load_capture_hints
from renderdoc_mcp.contracts.common import DEFAULT_MODE, Envelope
from renderdoc_mcp.context_metadata import compare_capture_contexts, load_capture_context
from renderdoc_mcp.integration.installation import RenderDocInstallation, discover_installation
from renderdoc_mcp.packet_diff import (
    compare_draw_packets,
    compare_packet_artifacts,
    compare_pass_lists,
    compare_texture_usage_artifacts,
)

from .state import ActiveCaptureState, load_state, save_state


class OfflineBootstrapAdapter:
    """Minimal offline bootstrap features using an installed RenderDoc."""

    def __init__(self) -> None:
        self._installation: RenderDocInstallation | None = None
        self._installation_checked = False

    def get_capture_status(self, directory: str | None = None) -> Envelope:
        """Report the capture recorded in the local state file.

        No directory scan: whether a newer capture exists on disk is the
        caller's question, not this read's.
        """

        state = load_state()
        if state is None:
            return {
                "ok": True,
                "mode": DEFAULT_MODE,
                "data": {"loaded": False},
                "err": None,
                "meta": {"cap": None, "truncated": False},
            }

        return {
            "ok": True,
            "mode": DEFAULT_MODE,
            "data": {
                "loaded": True,
                "cap": state.cap,
                "path": state.path,
                "name": state.name,
                "size": state.size,
                "mtime": state.mtime,
                "thumb": state.thumb_path,
                "api": state.api,
                "directory": directory or str(Path(state.path).parent),
            },
            "err": None,
            "meta": {"cap": state.cap, "truncated": False},
        }

    def get_capture_context(self, capture_path: str | None = None, sidecar: str | None = None) -> Envelope:
        state = load_state()
        if capture_path is None:
            if state is None:
                return {
                    "ok": False,
                    "mode": DEFAULT_MODE,
                    "data": None,
                    "err": {"code": "capture_not_loaded", "msg": "No capture loaded"},
                    "meta": {"cap": None, "truncated": False},
                }
            capture_path = state.path
            cap = state.cap
        else:
            cap = state.cap if state is not None and state.path == capture_path else None
        return load_capture_context(capture_path, cap=cap, sidecar_path=sidecar)

    def get_capture_hints(self, capture_path: str | None = None, sidecar: str | None = None) -> Envelope:
        state = load_state()
        if capture_path is None:
            if state is None:
                return {
                    "ok": False,
                    "mode": DEFAULT_MODE,
                    "data": None,
                    "err": {"code": "capture_not_loaded", "msg": "No capture loaded"},
                    "meta": {"cap": None, "truncated": False},
                }
            capture_path = state.path
            cap = state.cap
        else:
            cap = state.cap if state is not None and state.path == capture_path else None
        return load_capture_hints(capture_path, cap=cap, sidecar_path=sidecar)

    def compare_capture_contexts(
        self,
        path_a: str,
        path_b: str,
        sidecar_a: str | None = None,
        sidecar_b: str | None = None,
    ) -> Envelope:
        return compare_capture_contexts(path_a, path_b, sidecar_a, sidecar_b)

    def compare_pass_lists(self, file_a: str, file_b: str) -> Envelope:
        return compare_pass_lists(file_a, file_b)

    def compare_packet_artifacts(self, file_a: str, file_b: str) -> Envelope:
        return compare_packet_artifacts(file_a, file_b)

    def compare_draw_packets(self, file_a: str, file_b: str) -> Envelope:
        return compare_draw_packets(file_a, file_b)

    def compare_texture_usage_artifacts(self, file_a: str, file_b: str) -> Envelope:
        return compare_texture_usage_artifacts(file_a, file_b)

    def list_captures(self, root: str, limit: int = 50) -> Envelope:
        root_path = Path(root)
        if not root_path.exists() or not root_path.is_dir():
            return {
                "ok": False,
                "mode": DEFAULT_MODE,
                "data": None,
                "err": {"code": "dir_not_found", "msg": f"Directory not found: {root}"},
                "meta": {"cap": None, "truncated": False},
            }

        items: list[dict[str, object]] = []
        for path in root_path.rglob("*.rdc"):
            stat = path.stat()
            items.append(
                {
                    "path": str(path),
                    "name": path.name,
                    "size": stat.st_size,
                    "mtime": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )

        items.sort(key=lambda item: (str(item["mtime"]), str(item["name"])), reverse=True)

        total = len(items)
        truncated = total > limit
        items = items[:limit]

        return {
            "ok": True,
            "mode": DEFAULT_MODE,
            "data": {"root": str(root_path), "items": items},
            "err": None,
            "meta": {"cap": None, "truncated": truncated, "count": total},
        }

    def open_capture(self, capture_path: str) -> Envelope:
        path = Path(capture_path)
        if not path.exists() or not path.is_file():
            return {
                "ok": False,
                "mode": DEFAULT_MODE,
                "data": None,
                "err": {"code": "capture_not_found", "msg": f"Capture file not found: {capture_path}"},
                "meta": {"cap": None, "truncated": False},
            }

        if path.suffix.lower() != ".rdc":
            return {
                "ok": False,
                "mode": DEFAULT_MODE,
                "data": None,
                "err": {"code": "invalid_capture_type", "msg": f"Expected .rdc file: {capture_path}"},
                "meta": {"cap": None, "truncated": False},
            }

        stat = path.stat()
        thumb_path = self._extract_thumbnail(path)

        cap_id = self._cap_id(path)
        state = ActiveCaptureState(
            cap=cap_id,
            path=str(path),
            name=path.name,
            size=stat.st_size,
            mtime=datetime.fromtimestamp(stat.st_mtime).isoformat(),
            thumb_path=str(thumb_path) if thumb_path else None,
            api=None,
        )
        save_state(state)

        return {
            "ok": True,
            "mode": DEFAULT_MODE,
            "data": {
                "cap": state.cap,
                "path": state.path,
                "name": state.name,
                "size": state.size,
                "mtime": state.mtime,
                "thumb": state.thumb_path,
                "api": state.api,
                "verified": thumb_path is not None,
            },
            "err": None,
            "meta": {"cap": state.cap, "truncated": False},
        }

    def _extract_thumbnail(self, capture_path: Path) -> Path | None:
        installation = self._get_installation()
        if installation is None:
            return None

        out_dir = Path(".state") / "thumbs"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{self._cap_id(capture_path)}.jpg"

        cmd = [
            str(installation.renderdoccmd),
            "thumb",
            "--out",
            str(out_path),
            str(capture_path),
        ]

        completed = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
            check=False,
        )

        if completed.returncode == 0 and out_path.exists():
            return out_path

        return None

    def _get_installation(self) -> RenderDocInstallation | None:
        if not self._installation_checked:
            try:
                self._installation = discover_installation()
            except FileNotFoundError:
                self._installation = None
            self._installation_checked = True
        return self._installation

    @staticmethod
    def _cap_id(path: Path) -> str:
        digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()
        return f"cap_{digest[:12]}"

