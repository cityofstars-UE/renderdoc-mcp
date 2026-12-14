"""Request routing for the qrenderdoc bridge extension."""

from .observe import CaptureStatusService, ObserveService
from .domains.base import BridgeService
from .domains.camera import ReplayCameraService


def _normalize_params(params, ctx):
    """Resolve a numeric ``rid`` before dispatch.

    ``inspect_pass`` reports ids as numbers (a ``ResourceId`` is a uint64
    counter, so ``"ResourceId::72290"`` spends 12 characters saying nothing),
    and the readers below compare ``str(rid)``. Converting at this one boundary
    keeps a number from coming back as ``resource_not_found`` without teaching
    nine separate resolvers a second spelling.
    """

    if not isinstance(params, dict) or "rid" not in params:
        return params
    rid = params.get("rid")
    if not isinstance(rid, (int, str)):
        return params
    normalized = BridgeService._normalize_rid(rid, ctx)
    if normalized is rid:
        return params
    updated = dict(params)
    updated["rid"] = normalized
    return updated


class RequestHandler:
    """Routes bridge requests to compact extension services."""

    def __init__(self, ctx):
        self.ctx = ctx
        capture_service = CaptureStatusService(ctx)
        observe_service = ObserveService(ctx)
        camera_service = ReplayCameraService(ctx)
        self._handlers = {
            "ping": lambda _params: {"status": "ok", "message": "pong"},
            "get_capture_status": capture_service.run,
            "get_replay_camera_state": camera_service.get_replay_camera_state,
            "configure_replay_camera": camera_service.configure_replay_camera,
            "reset_replay_camera": camera_service.reset_replay_camera,
            "configure_replay_camera_recipe": camera_service.configure_replay_camera_recipe,
            "apply_replay_camera_recipe": camera_service.apply_replay_camera_recipe,
            "open_capture": capture_service.open_capture,
            "close_capture": capture_service.close_capture,
            "find_latest_capture": capture_service.find_latest_capture,
            "load_latest_capture": capture_service.load_latest_capture,
            "wait_for_new_capture": capture_service.wait_for_new_capture,
            "find_events": observe_service.run,
            "list_marker_tree": observe_service.list_marker_tree,
            "get_frame_packet": observe_service.get_frame_packet,
            "get_pass_packet": observe_service.get_pass_packet,
            "inspect_pass": observe_service.inspect_pass,
            "debug_resource_ctx": observe_service.debug_resource_ctx,
            "debug_resource_info": observe_service.debug_resource_info,
            "debug_save_texture": observe_service.debug_save_texture,
            "export_buffer": observe_service.export_buffer,
            "export_texture_raw": observe_service.export_texture_raw,
            "save_event_output_texture": observe_service.save_event_output_texture,
            "debug_save_overlay": observe_service.debug_save_overlay,
            "inspect_pipeline_state": observe_service.inspect_pipeline_state,
            "inspect_shader": observe_service.inspect_shader,
            "get_target_shader_encodings": observe_service.get_target_shader_encodings,
            "apply_shader_edit": observe_service.apply_shader_edit,
            "revert_shader_edit": observe_service.revert_shader_edit,
            "export_shader_raw_bytes": observe_service.export_shader_raw_bytes,
            "inspect_cbuffer_values": observe_service.inspect_cbuffer_values,
            "read_buffer": observe_service.read_buffer,
            "get_shader_disasm": observe_service.get_shader_disasm,
            "get_shader_source": observe_service.get_shader_source,
            "get_shader_code": observe_service.get_shader_code,
            "inspect_texture_usage": observe_service.inspect_texture_usage,
            "inspect_mesh": observe_service.inspect_mesh,
            "export_mesh": observe_service.export_mesh,
            "export_postvs": observe_service.export_postvs,
            "export_capture_inventory": observe_service.export_capture_inventory,
            "export_pixel_history": observe_service.export_pixel_history,
            "export_shader_debug_trace": observe_service.export_shader_debug_trace,
            "list_skills": observe_service.list_skills,
            "get_skill": observe_service.get_skill,
        }

    def describe_instance(self):
        """Return lightweight metadata for bridge discovery.

        This runs on every liveness refresh, so it must not walk the capture
        directory: a capture stored in a source root can sit above hundreds of
        thousands of files. Only the fields the client consumes are read here.
        """
        try:
            loaded = bool(self.ctx.IsCaptureLoaded())
            data = {"loaded": loaded}
            if loaded:
                data["capture_path"] = self.ctx.GetCaptureFilename()
                try:
                    data["api"] = str(self.ctx.APIProps().pipelineType)
                except Exception:
                    pass
            return data
        except Exception as exc:
            return {
                "loaded": False,
                "status_error": str(exc),
            }

    def handle(self, request):
        request_id = request.get("id")
        method = request.get("method")
        params = _normalize_params(request.get("params", {}), self.ctx)

        if method not in self._handlers:
            return {
                "id": request_id,
                "error": {
                    "code": "method_not_found",
                    "message": "Unknown method: {}".format(method),
                },
            }

        try:
            result = self._handlers[method](params)
            return {"id": request_id, "result": result}
        except Exception as exc:
            return {
                "id": request_id,
                "error": {
                    "code": "request_failed",
                    "message": str(exc),
                },
            }
