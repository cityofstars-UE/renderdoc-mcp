"""Regenerate marker-delimited documentation blocks from source code.

Usage:
    python scripts/generate_docs.py [write|check]

Pages register the block names they own in ``GENERATED_PAGES``. A block is the text
between ``<!-- BEGIN GENERATED: name -->`` and ``<!-- END GENERATED: name -->``; the
surrounding prose is never touched. ``check`` exits non-zero when a block is stale,
so documentation drift is visible in CI or a pre-commit hook.

Data comes from ``app.py`` (descriptions), ``runtime.py`` (tools, registries, routes),
``request_handler.py`` (dispatch table), the bridge domain modules (mixin ownership),
and ``offline/adapter.py`` (adapter methods).
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
RUNTIME_PATH = SRC_ROOT / "renderdoc_mcp" / "server" / "runtime.py"
APP_PATH = SRC_ROOT / "renderdoc_mcp" / "server" / "app.py"
ADAPTER_PATH = SRC_ROOT / "renderdoc_mcp" / "offline" / "adapter.py"
BRIDGE_CLIENT_PATH = SRC_ROOT / "renderdoc_mcp" / "integration" / "bridge_client.py"
BRIDGE_ROOT = REPO_ROOT / "bridge_extension" / "renderdoc_mcp_bridge"
BRIDGE_HANDLER_PATH = BRIDGE_ROOT / "request_handler.py"

REGENERATION_COMMAND = "uv run python scripts/generate_docs.py write"
MARKER_PATTERN = re.compile(r"^<!--\s*(BEGIN|END)\s+GENERATED:\s*([a-z0-9-]+)\s*-->$")

# Page path (POSIX, relative to the repository root) -> generated block names.
GENERATED_PAGES: dict[str, tuple[str, ...]] = {
    "docs/mcp-bridge-map.md": ("map-counts", "map-live", "map-offline", "map-internal"),
    "docs/tools.md": ("tools-counts", "tools-body"),
}

BRIDGE_INTERNAL_NOTES: dict[str, str] = {
    "ping": "Liveness probe used by scripts",
    "debug_resource_ctx": "Internal resource-context probe",
    "debug_resource_info": "Internal resource-metadata probe",
    "export_texture_raw": "Exports native subresource bytes; MCP uses the texture/buffer tools instead",
}

# Hand-written per-tool prose. Wiring, params and descriptions are derived from code;
# only the evidence contract and the caveats live here.
TOOL_RETURNS: dict[str, str] = {
    "apply_replay_camera_recipe": "Apply result for the last scan plus the queued replay state; poll `get_replay_camera_state`.",
    "apply_shader_edit": "`shader` (original), `replacement_shader`, `source_encoding`, `entry`, `api`, compiler `errors`.",
    "attach_qrenderdoc": "`attached`, `window_id`, `window_count`, `windows`, `status`.",
    "close_capture": "Capture state of that window after the close.",
    "compare_capture_contexts": "`a`, `b`, `summary.changed`, `changes[]` with `path`/`type`/`a`/`b`.",
    "compare_draw_packets": "`a`, `b`, `summary.shader_changed`/`bindings_changed`/`args_changed`.",
    "compare_packet_artifacts": "`a`, `b`, `summary.changed`, field-level `changes[]`.",
    "compare_pass_lists": "`a`, `b`, `summary`, plus `added`/`removed`/`changed` per pass occurrence.",
    "compare_texture_usage_artifacts": "`summary.uses_changed`/`producer_changed`/`first_read_changed`/`last_write_changed`.",
    "configure_replay_camera": "Queued configuration; poll `get_replay_camera_state` for completion.",
    "configure_replay_camera_recipe": "Scan start plus queue state; poll until `scanning` is false.",
    "connect_live_bridge": "Same payload as `attach_qrenderdoc`.",
    "export_overlay_texture": "`path`, `target_rid`, `overlay_rid`.",
    "export_texture": "`path`, `type_cast`, `schema_version`, `error`.",
    "export_buffer": "`path`, `rid`, `bytes`, `resource_bytes`, `sha256`, `complete`.",
    "export_capture_inventory": "`path`, `mode`, per-kind counts, `next_after_eid`, `has_more`, `complete`.",
    "export_mesh": "OBJ `path`, `topology`, `indexed`, `vertices`/`indices`/`triangles`, `instances`, `attributes`, `warnings`.",
    "export_pixel_history": "`path`, `modification_count`, `complete`; the JSON holds modifications and rejection reasons.",
    "export_postvs": "`manifest` path, `instances_exported`, `buffers`.",
    "export_shader_debug_trace": "`path`, `steps`, `complete`; the JSON holds per-step PS state with exact bits.",
    "export_shader_raw_bytes": "`dest`, `encoding`, `byte_count`, `sha256`.",
    "find_events": "`count`, `items[]` of `eid`, `name`, `type`, `parent_eid`; an empty `types` answers with `count: 0` and `meta.hint`.",
    "get_capture_context": "`capture`, `sidecar` (path plus top-level keys), `ctx`.",
    "get_capture_hints": "`engine`, `scene`, `capture`, `selection`, `rdg`, `matches`.",
    "list_skills": "Call this before working in an unfamiliar area. Keys are `/Skills/<folder>`; loading is cheap, following the instructions is what costs context. Works with no capture loaded.",
    "get_skill": "One skill per call. The response starts with `Skill file: <absolute path>`; relative links in the body are already rewritten against that folder, so referenced files can be opened directly. Unknown keys return `unknown_skill`.",
    "get_capture_status": "`loaded`, `cap`, `path`, `name`, `size`, `mtime`, `api`, `directory`, `source_type`; offline returns the persisted state.",
    "inspect_pass": "`eid`, `type`, `pipeline`, `pass`, `args`, `pipeline_state[]` - one row per running stage (`ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` for a dispatch).",
    "inspect_pass_io": "`pass` (eid, name, subtree stats) and `io.out_rt`/`io.out_ds` (written targets, each with its type/format/size and next reader).",
    "get_replay_camera_state": "Capabilities, pose, `busy`, `pending_update`, `scanning`, `last_error`, `scan_report`, counts, `unresolved`.",
    "get_shader_code": "`kind` (`source`/`disasm`), `shader`, `dest`, `line_count`, `byte_count`, `sha256`.",
    "get_shader_disasm": "`shader`, `target`, `dest`, `line_count`, `byte_count`, `sha256`.",
    "get_shader_source": "`debug` block, `files[]`, the dumped `file`, `dest`, `line_count`, `byte_count`, `sha256`.",
    "get_target_shader_encodings": "`api`, `encodings[]`.",
    "read_cbuffer": "`cbufs[]` with `slot`, `block_index`, `name`, `bound`, decoded `variables[]`.",
    "inspect_mesh": "`topo`, `idx`, `inst`, `attrs[]`, `vbs[]`, `ib`, `postvs`.",
    "inspect_pipeline_state": "`eid`, `api`, `ia.topo`, `sh`, `res` counts.",
    "inspect_shader": "`shader: {sid, source, entry}`, `bind`, `bindings`, `sig`, `cbufs[]`; `ia: {topo, attrs[]}` for a vertex shader only.",
    "inspect_texture_usage": "Texture metadata, `uses`, `items[]`, plus producer/first-read/last-write when resolvable.",
    "list_live_windows": "`count`, `windows[]` with `window_id`, `pid`, `loaded`, `capture_path`, `api`, `heartbeat_age_seconds`.",
    "list_marker_tree": "`path` of the written markdown, plus `marker_count`, `max_depth`, `bytes`, `truncated`.",
    "list_skills": "`count`, `skills[]` of `key`, `name`, `description`.",
    "get_skill": "`key`, `name`, `description`, `instructions` (the SKILL.md body with relative links resolved).",
    "open_capture": "Capture facts; `verified` offline, `requested_path` on a load timeout.",
    "read_buffer": "Decoded rows plus the byte range read.",
    "read_texture": "`rid`, `name`, `format`, `sub`, `size` (mip dims), `rect`, `rows[]` of `y` plus per-texel `values[]`, `row_count`, `truncated`.",
    "reset_replay_camera": "Queued reset; poll `get_replay_camera_state` for completion.",
    "revert_shader_edit": "`shader_id` (original), `freed_replacement`, `eid`, `stage`.",
    "export_event_textures": "`path`, `format`, `rid`, `name`, `eid`, `output_index`, `depth`.",
}

TOOL_NOTES: dict[str, str] = {
    "attach_qrenderdoc": "With several live windows, omitting `window_id` fails with `window_id_required`. `connect_live_bridge` is an alias.",
    "compare_pass_lists": "Passes match by name plus occurrence index, so duplicated pass names diff as separate entries.",
    "compare_packet_artifacts": "Reads JSON saved by earlier tool calls; no RenderDoc process needed.",
    "compare_draw_packets": "Reads JSON saved by earlier tool calls; no RenderDoc process needed.",
    "compare_texture_usage_artifacts": "Reads JSON saved by earlier tool calls; no RenderDoc process needed.",
    "compare_capture_contexts": "Walks both sidecars by JSON path; compare contexts before packet diffs.",
    "connect_live_bridge": "Alias of `attach_qrenderdoc`; identical payload and failure modes.",
    "configure_replay_camera": "Matrices are 16 row-ordered values for column vectors; `world_up` defaults to `+Y`; `expected_capture` refuses a window that switched captures.",
    "configure_replay_camera_recipe": "An empty recipe runs no scanner. Partial scans need an explicit `apply_replay_camera_recipe`; no arbitrary Python runs inside RenderDoc.",
    "apply_replay_camera_recipe": "Inspect `scan_report` first: a queued response does not prove GPU replay succeeded.",
    "get_replay_camera_state": "Poll until `busy` and `pending_update` are false, then read `last_error`.",
    "reset_replay_camera": "Keeps the visible field configuration; poll until the queue clears.",
    "export_texture": "`type_cast`: `Typeless` (default), `Float`, `UNorm`, `SNorm`, `UInt`, `SInt`, `Depth`, `Double`, `UScaled`, `SScaled`. A D16 texture viewed as R16_UNorm must be exported as `UNorm`.",
    "export_overlay_texture": "Overlays: `drawcall` (alias `highlight_drawcall`), `wireframe`, `depth`, `stencil`, `backface_cull`, `viewport_scissor`, `clear_before_draw`, `clear_before_pass`, `triangle_size_draw`, `triangle_size_pass`, `quad_overdraw_draw`, `quad_overdraw_pass`.",
    "apply_shader_edit": "`source_encoding`: `hlsl` (default), `dxbc`, `dxil`, `glsl`, `spirv`/`spv`, `slang`. Replacement is per event/stage, so revert before judging later events, and prove the change by re-rendering.",
    "revert_shader_edit": "Targets one replacement by `shader_id`, or by `eid` plus `stage`.",
    "export_buffer": "`length=0` exports the remainder. Reads are chunked, never shortened, and a partial result is never published.",
    "export_capture_inventory": "`resources` writes the whole tree; `pipelines` is paged by `after_eid` + `limit`. Per-event errors return `partial_inventory` and still write the file.",
    "export_mesh": "`TriangleList` only (`unsupported_topology` otherwise). Instanced draws export base geometry once; position/normal/texcoord appear when the layout provides them.",
    "export_postvs": "Requires a fresh directory. Raw words are preserved and never converted to OBJ; an incomplete run still writes a manifest.",
    "export_pixel_history": "mip0 only, top-left origin; `eid_min`/`eid_max` bound the history.",
    "export_shader_debug_trace": "PS only, mip0, top-left origin. The trace is the debugger's simulation of the pixel - compare it with the rendered output.",
    "export_shader_raw_bytes": "Write `.dxbc` for DXBC and `.dxil` for DXIL; the file lands on the machine running RenderDoc.",
    "find_events": "Filters compose: name, name exclusion, type, and EID range - four fields, no overlap. `name` reads the row's own label; position is expressed by ids, so the way to scope a phase is `list_marker_tree` -> `eid_min`/`eid_max`, not a path substring. A row is `eid`/`name`/`type`/`parent_eid`: no path and no flags, because a path is the tree rendered once per row - `list_marker_tree` holds the ancestry. `types` is a required whitelist: pass it empty and nothing matches, which is reported as `meta.hint`. Every node that passes is returned: `len(items)` is the real count.",
    "list_marker_tree": "The file is the tree: two spaces per level, `- <label> (<first_eid>-<last_eid>) [draw N, dispatch N]`, one line per node that owns children. The range turns a line into an `eid_min`/`eid_max` query; the counts are subtree totals, so a parent includes its children. `copy`/`clear`/`resolve` are shown only when non-zero; markers and bookkeeping rows are not counted. `dest` defaults to `<capture>.marker-tree.md` beside the capture and refuses to replace an existing file without `overwrite=true`. `max_depth` drops deeper levels, `limit` caps the marker count and appends a truncation note to the file.",
    "get_capture_status": "Pure in-memory read: no directory scan, so it stays fast even when the capture sits in a huge tree.",
    "inspect_pass": "Rows are the stages the event actually runs, in flow order: `ia`/`vs`/`rs`/`ps`/`om` for a draw, `cs` alone for a dispatch. `hs`/`ds`/`gs` are not in the key set at all - UE's main path never enters them, so a capture that does simply shows one row fewer. A stage's `bind` omits empty categories (`uav` on a graphics event is normally absent) and an event that bound nothing has no `bind` key. `rid`/`sid` are numbers, not `\"ResourceId::72290\"` strings; `args` comes from the event chunk, not from action metadata, so the offsets are real. Samplers are not here - see `inspect_shader`, where a sampler sits beside the texture it modulates. `draw`/`dispatch` only: anything else is refused with `not_draw_or_dispatch` instead of returning empty rows that read like an answer.",
    "inspect_pass_io": "`io` lists a resource once no matter how many draws in the subtree write it, so a five-target GBuffer pass stays five entries. Direct children are `find_events` on the pass range and one event's diagram is `inspect_pass`; neither is repeated here. A `marker` is matched by substring like `find_events.name`; `eid` reads that node directly.",
    "get_shader_disasm": "File only - never inline text. Read or grep the returned `dest`; `sha256` makes a dump reproducible across runs.",
    "get_shader_source": "Needs captured source/debug info; otherwise use `get_shader_code`. With several files, `file`/`file_index` picks one, and `files[]` says which exist.",
    "get_shader_code": "Source first, disassembly fallback, so callers do not need to know which is available; `kind` says which was written.",
    "read_cbuffer": "`slot` matches the fixed bind number or falls back to the block index; `raw=true` adds 16-byte `float4`/`int4`/`uint4` rows.",
    "inspect_mesh": "`attrs` is the input layout and `vbs`/`ib` are bindings - not a substitute for exported geometry.",
    "inspect_shader": "`bind` is stage-local, `cbufs.variables` is a preview, and `sig` maps the stage interface before disassembly work. `shader.source` is `debugInfo.entrySourceName` and is `null` when the capture has no debug info - it is not a copy of `entry`. For `vs`, `ia.attrs` is the same layout `inspect_mesh.attrs` reports (slots are sparse and authoritative); join it with `sig.inputs` by name to catch a declared `float4` fed by `Float3`.",
    "inspect_texture_usage": "Pass `rid` or `name`; the fallback selection can pick an unhelpful resource.",
    "list_live_windows": "Use whenever more than one frontend window may be open.",
    "open_capture": "Live loads into qrenderdoc and waits for that path to become active; offline registers state and extracts a thumbnail with `renderdoccmd`.",
    "read_buffer": "Formats: `raw`, `float4`, `uint4`, `int4`, `matrix`/`float4x4`/`floatMxN`, and `structured` (with `stride`, or `structured:48`). Interactive reads are capped.",
    "read_texture": "Values decode in the texture's storage format: floats for Float/Depth, 0..1 for UNorm/UNormSRGB, -1..1 for SNorm, ints for UInt/SInt/Typeless, 0..1 floats for BC1-BC5. Default rect is the top-left 64x32 of the mip; `width`/`height` are clipped to the mip and to 512x256 (`truncated=true`). `slice` is the array slice, cubemap face or 3D z plane; `sample` picks the MSAA sample. BC6/BC7, ETC, ASTC, YUV, PVRTC and D16S8 fail with `unsupported_format`. No file is written; `export_texture` is the image path.",
}


# Live tool layout, mirroring mcp-design.md's sections and resource sub-groups.
# Every live tool (direct or composite) must appear in exactly one group; a
# stale name or an unplaced tool fails generation instead of silently drifting.
TOOL_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Skill", ("get_skill", "list_skills")),
    (
        "Capture",
        (
            "open_capture",
            "close_capture",
            "get_capture_status",
            "get_capture_context",
            "get_capture_hints",
            "compare_capture_contexts",
            "list_live_windows",
            "attach_qrenderdoc",
            "connect_live_bridge",
        ),
    ),
    ("Search", ("list_marker_tree", "find_events")),
    ("Inspect", ("inspect_pass", "inspect_pass_io", "export_capture_inventory")),
    ("Inspect / resource / mesh", ("inspect_mesh", "export_mesh", "export_postvs")),
    (
        "Inspect / resource / texture",
        (
            "inspect_texture_usage",
            "read_texture",
            "export_event_textures",
            "export_texture",
            "export_overlay_texture",
        ),
    ),
    ("Inspect / resource / buffer", ("read_buffer", "read_cbuffer", "export_buffer")),
    (
        "Inspect / resource / shader",
        (
            "inspect_shader",
            "get_shader_code",
            "get_shader_source",
            "get_shader_disasm",
            "export_shader_raw_bytes",
            "export_shader_debug_trace",
            "get_target_shader_encodings",
        ),
    ),
    ("Inspect / resource", ("inspect_pipeline_state",)),
    ("Debug", ("export_pixel_history", "apply_shader_edit", "revert_shader_edit")),
    (
        "Replay camera",
        (
            "configure_replay_camera",
            "configure_replay_camera_recipe",
            "apply_replay_camera_recipe",
            "get_replay_camera_state",
            "reset_replay_camera",
        ),
    ),
)


class DocsGenerationError(RuntimeError):
    """Raised when sources or markers cannot be turned into documentation."""


@dataclass(frozen=True)
class CodeRef:
    path: str  # repository-relative, POSIX separators
    line: int
    label: str


@dataclass(frozen=True)
class ToolRoute:
    live: tuple[str, ...]
    offline: tuple[str, ...]


@dataclass(frozen=True)
class ToolInfo:
    name: str
    ref: CodeRef
    params: tuple[str, ...]
    description: str | None
    route: ToolRoute


@dataclass(frozen=True)
class HandlerInfo:
    key: str
    method: str
    ref: CodeRef
    bridge_calls: tuple[str, ...]
    client_side: bool


@dataclass(frozen=True)
class OfflineInfo:
    key: str
    method: str
    ref: CodeRef
    adapter_method: str
    adapter_ref: CodeRef | None


@dataclass(frozen=True)
class BridgeMethod:
    name: str
    dispatch: str
    dispatch_ref: CodeRef
    impl_ref: CodeRef | None
    owner: str | None


@dataclass(frozen=True)
class ClassInfo:
    name: str
    path: str
    line: int
    methods: dict[str, int]
    bases: tuple[str, ...]


@dataclass(frozen=True)
class Snapshot:
    tools: tuple[ToolInfo, ...]
    handlers: dict[str, HandlerInfo]
    offline: dict[str, OfflineInfo]
    bridge: dict[str, BridgeMethod]
    owners: dict[str, CodeRef]
    list_windows_ref: CodeRef | None


@dataclass(frozen=True)
class Categories:
    direct: tuple[str, ...]
    composite: tuple[str, ...]
    offline_only: tuple[str, ...]
    bridge_only: tuple[str, ...]


# --------------------------------------------------------------------------- parsing


def _parse(path: Path) -> ast.Module:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except FileNotFoundError as exc:
        raise DocsGenerationError(f"missing source file: {path}") from exc


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError as exc:
        raise DocsGenerationError(f"path outside the repository: {path}") from exc


def _ref(path: Path, line: int, label: str) -> CodeRef:
    return CodeRef(path=_rel(path), line=line, label=label)


def _class(tree: ast.Module, name: str) -> ast.ClassDef:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise DocsGenerationError(f"class {name} not found")


def _method(cls: ast.ClassDef, name: str) -> ast.FunctionDef | None:
    for node in cls.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def _dict_entries(cls: ast.ClassDef, attribute: str) -> list[tuple[str, int, ast.expr]]:
    """Return (key, key_line, value) for `self.<attribute> = {...}`."""

    for node in ast.walk(cls):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        if not isinstance(value, ast.Dict):
            continue
        for target in targets:
            if (
                isinstance(target, ast.Attribute)
                and target.attr == attribute
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
            ):
                entries: list[tuple[str, int, ast.expr]] = []
                for key, item in zip(value.keys, value.values):
                    if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                        raise DocsGenerationError(f"non-literal key in self.{attribute}")
                    entries.append((key.value, key.lineno, item))
                return entries
    raise DocsGenerationError(f"self.{attribute} assignment not found in {cls.name}")


def _decorator_is_app_tool(node: ast.FunctionDef) -> bool:
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        func = decorator.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "tool"
            and isinstance(func.value, ast.Name)
            and func.value.id == "app"
        ):
            return True
    return False


def _tool_descriptions(tree: ast.Module) -> dict[str, str]:
    descriptions: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Name) and func.id == "ToolSpec"):
            continue
        args = node.args
        if len(args) < 3:
            continue
        name, description = args[0], args[2]
        if (
            isinstance(name, ast.Constant)
            and isinstance(name.value, str)
            and isinstance(description, ast.Constant)
            and isinstance(description.value, str)
        ):
            descriptions[name.value] = description.value
    return descriptions


def _param_texts(fn: ast.FunctionDef) -> tuple[str, ...]:
    args = fn.args
    positional = [arg for arg in args.posonlyargs + args.args if arg.arg != "self"]
    defaults = list(args.defaults)
    padded: list[ast.expr | None] = [None] * (len(positional) - len(defaults)) + defaults
    texts: list[str] = []
    for arg, default in zip(positional, padded):
        text = ast.unparse(arg)
        if default is not None:
            text += " = " + ast.unparse(default)
        texts.append(text)
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        text = ast.unparse(arg)
        if default is not None:
            text += " = " + ast.unparse(default)
        texts.append(text)
    return tuple(texts)


def _client_calls(fn: ast.FunctionDef) -> tuple[tuple[str, ...], bool]:
    calls: list[str] = []
    client_side = False
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or not isinstance(func.value, ast.Attribute):
            continue
        owner = func.value
        if not isinstance(owner.value, ast.Name) or owner.value.id != "self":
            continue
        if owner.attr != "client":
            continue
        if func.attr == "call":
            if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(
                node.args[0].value, str
            ):
                raise DocsGenerationError(f"non-literal client.call in {fn.name}")
            calls.append(node.args[0].value)
        elif func.attr == "list_windows":
            client_side = True
    return tuple(dict.fromkeys(calls)), client_side


def _adapter_calls(fn: ast.FunctionDef) -> tuple[str, ...]:
    names: list[str] = []
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Attribute)
            and func.value.attr == "tools"
            and isinstance(func.value.value, ast.Name)
            and func.value.value.id == "self"
        ):
            names.append(func.attr)
    return tuple(dict.fromkeys(names))


def _tool_route(fn: ast.FunctionDef) -> ToolRoute:
    live: list[str] = []
    offline: list[str] = []
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or not isinstance(func.value, ast.Name):
            continue
        if func.value.id not in {"live", "offline"} or func.attr not in {"invoke", "require"}:
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(
            node.args[0].value, str
        ):
            raise DocsGenerationError(f"non-literal route in tool {fn.name}")
        (live if func.value.id == "live" else offline).append(node.args[0].value)
    return ToolRoute(live=tuple(dict.fromkeys(live)), offline=tuple(dict.fromkeys(offline)))


def _bridge_classes() -> dict[str, ClassInfo]:
    classes: dict[str, ClassInfo] = {}
    for path in sorted(BRIDGE_ROOT.rglob("*.py")):
        for node in ast.walk(_parse(path)):
            if not isinstance(node, ast.ClassDef):
                continue
            methods = {
                item.name: item.lineno
                for item in node.body
                if isinstance(item, ast.FunctionDef)
            }
            # Composition classes (ObserveService) define no methods themselves; their
            # value is the base list, so they must stay in the registry for MRO lookup.
            classes[node.name] = ClassInfo(
                name=node.name,
                path=_rel(path),
                line=node.lineno,
                methods=methods,
                bases=tuple(base.id for base in node.bases if isinstance(base, ast.Name)),
            )
    return classes


def _resolve_method(
    classes: dict[str, ClassInfo],
    class_name: str,
    method: str,
    seen: frozenset[str] = frozenset(),
) -> tuple[ClassInfo, int] | None:
    info = classes.get(class_name)
    if info is None or class_name in seen:
        return None
    if method in info.methods:
        return info, info.methods[method]
    for base in info.bases:
        found = _resolve_method(classes, base, method, seen | {class_name})
        if found is not None:
            return found
    return None


def _receiver_classes(handler_cls: ast.ClassDef) -> dict[str, str]:
    mapping: dict[str, str] = {}
    init = _method(handler_cls, "__init__")
    if init is None:
        return mapping
    for node in ast.walk(init):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
            continue
        func = node.value.func
        if not isinstance(func, ast.Name):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                mapping[target.id] = func.id
    return mapping


def _short_bridge_path(path: str) -> str:
    prefix = _rel(BRIDGE_ROOT) + "/"
    return path[len(prefix) :] if path.startswith(prefix) else path.split("/")[-1]


def _bridge_methods(tree: ast.Module, classes: dict[str, ClassInfo]) -> dict[str, BridgeMethod]:
    handler_cls = _class(tree, "RequestHandler")
    receivers = _receiver_classes(handler_cls)
    methods: dict[str, BridgeMethod] = {}
    for name, key_line, value in _dict_entries(handler_cls, "_handlers"):
        dispatch = "inline lambda" if isinstance(value, ast.Lambda) else ast.unparse(value)
        owner: str | None = None
        impl_ref: CodeRef | None = None
        if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
            owner = receivers.get(value.value.id)
            if owner is not None:
                found = _resolve_method(classes, owner, value.attr)
                if found is not None:
                    info, line = found
                    owner = info.name
                    impl_ref = _ref(
                        REPO_ROOT / info.path,
                        line,
                        f"{_short_bridge_path(info.path)}:{line}",
                    )
        methods[name] = BridgeMethod(
            name=name,
            dispatch=dispatch,
            dispatch_ref=_ref(BRIDGE_HANDLER_PATH, key_line, f"request_handler.py:{key_line}"),
            impl_ref=impl_ref,
            owner=owner,
        )
    return methods


def _list_windows_ref() -> CodeRef | None:
    tree = _parse(BRIDGE_CLIENT_PATH)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "list_windows":
            return _ref(BRIDGE_CLIENT_PATH, node.lineno, f"bridge_client.py:{node.lineno}")
    return None


def load_snapshot() -> Snapshot:
    runtime_tree = _parse(RUNTIME_PATH)
    app_tree = _parse(APP_PATH)
    bridge_tree = _parse(BRIDGE_HANDLER_PATH)
    adapter_tree = _parse(ADAPTER_PATH)

    descriptions = _tool_descriptions(app_tree)
    classes = _bridge_classes()

    tools: list[ToolInfo] = []
    for node in ast.walk(runtime_tree):
        if not isinstance(node, ast.FunctionDef) or not _decorator_is_app_tool(node):
            continue
        tools.append(
            ToolInfo(
                name=node.name,
                ref=_ref(RUNTIME_PATH, node.lineno, f"runtime.py:{node.lineno}"),
                params=_param_texts(node),
                description=descriptions.get(node.name),
                route=_tool_route(node),
            )
        )
    if not tools:
        raise DocsGenerationError("no @app.tool functions found")
    tools.sort(key=lambda item: item.name)

    live_cls = _class(runtime_tree, "LiveToolRegistry")
    offline_cls = _class(runtime_tree, "OfflineToolRegistry")

    handlers: dict[str, HandlerInfo] = {}
    for key, _key_line, value in _dict_entries(live_cls, "handlers"):
        if not isinstance(value, ast.Attribute):
            raise DocsGenerationError(f"unexpected live handler value for {key}")
        method = value.attr
        fn = _method(live_cls, method)
        if fn is None:
            raise DocsGenerationError(f"handler method {method} not found")
        calls, client_side = _client_calls(fn)
        handlers[key] = HandlerInfo(
            key=key,
            method=method,
            ref=_ref(RUNTIME_PATH, fn.lineno, method),
            bridge_calls=calls,
            client_side=client_side,
        )

    adapter_cls = _class(adapter_tree, "OfflineBootstrapAdapter")
    offline: dict[str, OfflineInfo] = {}
    for key, _key_line, value in _dict_entries(offline_cls, "handlers"):
        if not isinstance(value, ast.Attribute):
            raise DocsGenerationError(f"unexpected offline handler value for {key}")
        method = value.attr
        fn = _method(offline_cls, method)
        if fn is None:
            raise DocsGenerationError(f"offline handler method {method} not found")
        adapter_methods = _adapter_calls(fn)
        adapter_method = adapter_methods[0] if adapter_methods else method.lstrip("_")
        adapter_fn = _method(adapter_cls, adapter_method)
        offline[key] = OfflineInfo(
            key=key,
            method=method,
            ref=_ref(RUNTIME_PATH, fn.lineno, method),
            adapter_method=adapter_method,
            adapter_ref=(
                _ref(ADAPTER_PATH, adapter_fn.lineno, f"adapter.py:{adapter_fn.lineno}")
                if adapter_fn is not None
                else None
            ),
        )

    bridge = _bridge_methods(bridge_tree, classes)
    owners = {
        method.owner: _ref(
            REPO_ROOT / classes[method.owner].path,
            classes[method.owner].line,
            f"{_short_bridge_path(classes[method.owner].path)}:{classes[method.owner].line}",
        )
        for method in bridge.values()
        if method.owner is not None and method.owner in classes
    }

    return Snapshot(
        tools=tuple(tools),
        handlers=handlers,
        offline=offline,
        bridge=bridge,
        owners=owners,
        list_windows_ref=_list_windows_ref(),
    )


# ---------------------------------------------------------------------- classifying


def classify(snapshot: Snapshot) -> Categories:
    direct: list[str] = []
    composite: list[str] = []
    offline_only: list[str] = []
    reached: set[str] = set()

    for tool in snapshot.tools:
        route = tool.route
        if not route.live:
            if not route.offline:
                raise DocsGenerationError(f"{tool.name} has neither a live nor an offline route")
            offline_only.append(tool.name)
            continue
        if len(route.live) != 1:
            raise DocsGenerationError(
                f"{tool.name} targets several live handlers: {', '.join(route.live)}"
            )
        key = route.live[0]
        handler = snapshot.handlers.get(key)
        if handler is None:
            raise DocsGenerationError(f"{tool.name} routes to unknown live handler {key}")
        reached.update(handler.bridge_calls)
        if key in handler.bridge_calls and key in snapshot.bridge:
            direct.append(tool.name)
        else:
            composite.append(tool.name)

    covered = set(direct) | set(composite) | set(offline_only)
    missing = [tool.name for tool in snapshot.tools if tool.name not in covered]
    if missing:
        raise DocsGenerationError(f"tools missing from every category: {', '.join(missing)}")

    return Categories(
        direct=tuple(direct),
        composite=tuple(composite),
        offline_only=tuple(offline_only),
        bridge_only=tuple(sorted(set(snapshot.bridge) - reached)),
    )


# ------------------------------------------------------------------------ rendering


def _cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _link(ref: CodeRef | None) -> str:
    if ref is None:
        return "-"
    return f"[{ref.label}](../{ref.path}#L{ref.line})"


def _table(header: Iterable[str], rows: Iterable[Iterable[str]]) -> str:
    header_cells = list(header)
    lines = [
        "| " + " | ".join(header_cells) + " |",
        "| " + " | ".join("---" for _ in header_cells) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(cell) for cell in row) + " |")
    return "\n".join(lines)


def _server_cell(tool: ToolInfo, snapshot: Snapshot) -> str:
    if tool.route.live:
        handler = snapshot.handlers[tool.route.live[0]]
        return f"{_link(tool.ref)}<br>{_link(handler.ref)}"
    info = snapshot.offline[tool.route.offline[0]]
    parts = [_link(tool.ref), _link(info.ref)]
    if info.adapter_ref is not None:
        parts.append(_link(info.adapter_ref))
    return "<br>".join(parts)


def _bridge_cell(tool: ToolInfo, snapshot: Snapshot, categories: Categories) -> str:
    if not tool.route.live:
        return "-"
    handler = snapshot.handlers[tool.route.live[0]]
    if tool.name in categories.direct:
        method = snapshot.bridge[handler.key]
        links = [_link(method.dispatch_ref)]
        if method.impl_ref is not None:
            links.append(_link(method.impl_ref))
        return "<br>".join(links)

    parts: list[str] = []
    for call in handler.bridge_calls:
        method = snapshot.bridge.get(call)
        if method is None:
            raise DocsGenerationError(f"{tool.name} calls unknown bridge method {call}")
        parts.append(_link(method.dispatch_ref))
    if handler.client_side:
        parts.append(_link(snapshot.list_windows_ref))
    return "<br>".join(parts) or "-"


def _mixin_cell(tool: ToolInfo, snapshot: Snapshot, categories: Categories) -> str:
    if not tool.route.live or tool.name not in categories.direct:
        return "-"
    method = snapshot.bridge[snapshot.handlers[tool.route.live[0]].key]
    return f"`{method.owner}`" if method.owner else "-"


def _params_cell(tool: ToolInfo) -> str:
    return "<br>".join(f"`{param}`" for param in tool.params) or "-"


def _anchor(name: str) -> str:
    slug = name.lower().replace(" ", "-")
    return re.sub(r"[^a-z0-9_-]", "", slug)


def _tools_link(name: str) -> str:
    return f"[{name}](tools.md#{_anchor(name)})"


def _bullet(label: str, value: str) -> str:
    return f"- **{label}**: {value}"


def _server_line(tool: ToolInfo, snapshot: Snapshot) -> str:
    if tool.route.live:
        handler = snapshot.handlers[tool.route.live[0]]
        return f"{_link(tool.ref)} -> {_link(handler.ref)}"
    info = snapshot.offline[tool.route.offline[0]]
    parts = [_link(tool.ref), _link(info.ref)]
    if info.adapter_ref is not None:
        parts.append(_link(info.adapter_ref))
    return " -> ".join(parts)


def _bridge_line(tool: ToolInfo, snapshot: Snapshot, categories: Categories) -> str:
    if not tool.route.live:
        return "-"
    handler = snapshot.handlers[tool.route.live[0]]
    if tool.name in categories.direct:
        method = snapshot.bridge[handler.key]
        links = [_link(method.dispatch_ref)]
        if method.impl_ref is not None:
            links.append(_link(method.impl_ref))
        return " -> ".join(links)

    parts: list[str] = []
    for call in handler.bridge_calls:
        method = snapshot.bridge.get(call)
        if method is None:
            raise DocsGenerationError(f"{tool.name} calls unknown bridge method {call}")
        parts.append(f"`{call}` {_link(method.dispatch_ref)}")
    if handler.client_side:
        parts.append(f"`list_windows()` {_link(snapshot.list_windows_ref)}")
    return "; ".join(parts) or "none"


def _owner(tool: ToolInfo, snapshot: Snapshot, categories: Categories) -> str | None:
    if not tool.route.live or tool.name not in categories.direct:
        return None
    return snapshot.bridge[snapshot.handlers[tool.route.live[0]].key].owner


def _params_line(tool: ToolInfo) -> str:
    return ", ".join(f"`{param}`" for param in tool.params) or "none"


def _tool_section(
    tool: ToolInfo, snapshot: Snapshot, categories: Categories, indent: str = "###"
) -> list[str]:
    if tool.name in categories.direct:
        shape = "direct"
    elif tool.route.live:
        shape = "composite"
    else:
        shape = "offline"

    lines = [f"{indent} {tool.name}", "", _bullet("Shape", f"`{shape}`")]
    lines.append(_bullet("Server", _server_line(tool, snapshot)))
    if tool.route.live:
        lines.append(_bullet("Bridge", _bridge_line(tool, snapshot, categories)))
        owner = _owner(tool, snapshot, categories)
        if owner is not None:
            lines.append(_bullet("Mixin", f"`{owner}`"))
    lines.append(_bullet("Params", _params_line(tool)))

    returns = TOOL_RETURNS.get(tool.name)
    if returns:
        lines.append(_bullet("Returns", returns))
    note = TOOL_NOTES.get(tool.name)
    if note:
        lines.append(_bullet("Notes", note))
    lines.append("")
    return lines


def _internal_section(method: BridgeMethod, snapshot: Snapshot) -> list[str]:
    bridge = _link(method.dispatch_ref)
    if method.impl_ref is not None:
        bridge += " -> " + _link(method.impl_ref)
    lines = [
        f"### {method.name}",
        "",
        _bullet("Shape", "`bridge-internal`"),
        _bullet("Bridge", bridge),
    ]
    if method.owner is not None:
        lines.append(_bullet("Mixin", f"`{method.owner}`"))
    lines.append(_bullet("Note", BRIDGE_INTERNAL_NOTES.get(method.name, "-")))
    lines.append("")
    return lines


def _tool_groups(
    snapshot: Snapshot, categories: Categories
) -> list[tuple[str, list[ToolInfo]]]:
    """Live tools laid out by design section; every live tool placed once."""

    live = {
        tool.name: tool
        for tool in snapshot.tools
        if tool.name in set(categories.direct) | set(categories.composite)
    }
    groups: list[tuple[str, list[ToolInfo]]] = []
    seen: set[str] = set()
    for label, names in TOOL_GROUPS:
        tools: list[ToolInfo] = []
        for name in names:
            if name in seen:
                raise DocsGenerationError(f"{name} appears in more than one TOOL_GROUPS entry")
            tool = live.get(name)
            if tool is None:
                raise DocsGenerationError(f"TOOL_GROUPS lists unknown live tool: {name}")
            seen.add(name)
            tools.append(tool)
        if tools:
            groups.append((label, tools))
    missing = sorted(set(live) - seen)
    if missing:
        raise DocsGenerationError(f"live tools missing from TOOL_GROUPS: {', '.join(missing)}")
    return groups


def _summary(snapshot: Snapshot, categories: Categories) -> str:
    owners = {
        _owner(tool, snapshot, categories)
        for tool in snapshot.tools
        if tool.name in categories.direct
    }
    owners.discard(None)
    return (
        f"**{len(snapshot.tools)} tools** - {len(snapshot.tools) - len(categories.offline_only)} live "
        f"({len(categories.direct)} direct across {len(owners)} classes, "
        f"{len(categories.composite)} composite), {len(categories.offline_only)} offline, "
        f"{len(categories.bridge_only)} bridge-internal."
    )


def render_tools_counts(snapshot: Snapshot, categories: Categories) -> str:
    rows: list[tuple[str, str, str]] = []
    for label, tools in _tool_groups(snapshot, categories):
        owners = []
        for tool in tools:
            owner = _owner(tool, snapshot, categories)
            if owner is not None and owner not in owners:
                owners.append(owner)
        source = (
            ", ".join(_link(snapshot.owners.get(owner)) for owner in sorted(owners))
            if owners
            else "server-side orchestration"
        )
        rows.append((f"`{label}`", str(len(tools)), source))
    rows.append(("Offline", str(len(categories.offline_only)), "`OfflineBootstrapAdapter`"))
    rows.append(
        ("Bridge-internal", str(len(categories.bridge_only)), "dispatch only, not MCP")
    )
    return "\n".join([_summary(snapshot, categories), "", _table(("Group", "Tools", "Source"), rows)])


def render_map_counts(snapshot: Snapshot, categories: Categories) -> str:
    live = len(snapshot.tools) - len(categories.offline_only)
    rows = [
        ("Live", str(live), f"{len(categories.direct)} direct, {len(categories.composite)} composite"),
        ("Offline", str(len(categories.offline_only)), "disk and saved state only"),
        ("Bridge-internal", str(len(categories.bridge_only)), "dispatchable, not exposed"),
    ]
    return _table(("Section", "Count", "Scope"), rows)


def render_tools_body(snapshot: Snapshot, categories: Categories) -> str:
    lines = ["## Live tools", ""]
    for label, tools in _tool_groups(snapshot, categories):
        lines += [f"### {label}", ""]
        for tool in tools:
            lines += _tool_section(tool, snapshot, categories, indent="####")

    offline = [tool for tool in snapshot.tools if tool.name in categories.offline_only]
    if offline:
        lines += ["## Offline tools", "", "Handled by `OfflineBootstrapAdapter`; no bridge contact, no RenderDoc process.", ""]
        for tool in offline:
            lines += _tool_section(tool, snapshot, categories)

    if categories.bridge_only:
        lines += [
            "## Bridge-internal methods",
            "",
            "Dispatchable in `request_handler.py` but not exposed through MCP.",
            "",
        ]
        for name in categories.bridge_only:
            lines += _internal_section(snapshot.bridge[name], snapshot)

    return "\n".join(lines).strip()


def _map_table(snapshot: Snapshot, names: Iterable[str]) -> str:
    rows = []
    for name in names:
        tool = next(item for item in snapshot.tools if item.name == name)
        rows.append((_tools_link(name), tool.description or "-"))
    return _table(("Tool", "Description"), rows)


def render_map_live(snapshot: Snapshot, categories: Categories) -> str:
    blocks: list[str] = []
    for label, tools in _tool_groups(snapshot, categories):
        blocks.append(f"### {label}\n\n" + _map_table(snapshot, [tool.name for tool in tools]))
    return "\n\n".join(blocks)


def render_map_offline(snapshot: Snapshot, categories: Categories) -> str:
    return _map_table(snapshot, categories.offline_only)


def render_map_internal(snapshot: Snapshot, categories: Categories) -> str:
    rows = [
        (_tools_link(name), BRIDGE_INTERNAL_NOTES.get(name, "-"))
        for name in categories.bridge_only
    ]
    return _table(("Method", "Description"), rows)


def render_blocks(snapshot: Snapshot) -> dict[str, str]:
    categories = classify(snapshot)
    return {
        "map-counts": render_map_counts(snapshot, categories),
        "map-live": render_map_live(snapshot, categories),
        "map-offline": render_map_offline(snapshot, categories),
        "map-internal": render_map_internal(snapshot, categories),
        "tools-counts": render_tools_counts(snapshot, categories),
        "tools-body": render_tools_body(snapshot, categories),
    }


# ------------------------------------------------------------------- block plumbing


def _detect_eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def find_blocks(page: str, text: str, expected: Iterable[str]) -> list[tuple[str, int, int, str]]:
    """Return (name, body_start, body_end, eol) for every marker pair."""

    expected_names = set(expected)
    blocks: list[tuple[str, int, int, str]] = []
    seen: set[str] = set()
    open_block: tuple[str, int, str] | None = None
    offset = 0

    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if not stripped.startswith("<!--") or "GENERATED" not in stripped:
            offset += len(line)
            continue
        match = MARKER_PATTERN.match(stripped)
        if match is None:
            raise DocsGenerationError(f"{page}: malformed generated marker: {stripped.strip()}")
        kind, name = match.group(1), match.group(2)
        if name not in expected_names:
            raise DocsGenerationError(f"{page}: unexpected generated block '{name}'")

        if kind == "BEGIN":
            if open_block is not None:
                raise DocsGenerationError(f"{page}: nested BEGIN GENERATED for '{name}'")
            if name in seen:
                raise DocsGenerationError(f"{page}: duplicate generated block '{name}'")
            if not line.endswith("\n"):
                raise DocsGenerationError(
                    f"{page}: BEGIN GENERATED '{name}' must end with a newline"
                )
            seen.add(name)
            open_block = (name, offset + len(line), _detect_eol(line))
        else:
            if open_block is None or open_block[0] != name:
                raise DocsGenerationError(
                    f"{page}: END GENERATED '{name}' does not match an open block"
                )
            blocks.append((name, open_block[1], offset, open_block[2]))
            open_block = None
        offset += len(line)

    if open_block is not None:
        raise DocsGenerationError(f"{page}: missing END GENERATED for '{open_block[0]}'")
    missing = sorted(expected_names - seen)
    if missing:
        raise DocsGenerationError(f"{page}: missing BEGIN GENERATED for {', '.join(missing)}")
    return blocks


def apply_blocks(page: str, text: str, bodies: dict[str, str]) -> str:
    blocks = find_blocks(page, text, bodies)
    rendered = text
    for name, start, end, eol in reversed(blocks):
        body = bodies[name].strip("\n").replace("\r\n", "\n")
        if eol == "\r\n":
            body = body.replace("\n", "\r\n")
        rendered = rendered[:start] + eol + body + eol * 2 + rendered[end:]
    return rendered


def render_page(relative_path: str, text: str, snapshot: Snapshot) -> str:
    blocks = GENERATED_PAGES.get(relative_path)
    if blocks is None:
        raise DocsGenerationError(f"page is not registered: {relative_path}")
    all_bodies = render_blocks(snapshot)
    missing = [name for name in blocks if name not in all_bodies]
    if missing:
        raise DocsGenerationError(f"{relative_path}: no renderer for {', '.join(missing)}")
    return apply_blocks(relative_path, text, {name: all_bodies[name] for name in blocks})


def read_text(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def write_text(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def sync(snapshot: Snapshot, mode: str, root: Path = REPO_ROOT) -> list[str]:
    if mode not in {"write", "check"}:
        raise DocsGenerationError(f"unsupported mode: {mode}")

    stale: list[str] = []
    for relative_path in GENERATED_PAGES:
        path = root / relative_path
        if not path.exists():
            raise DocsGenerationError(f"documented page is missing: {relative_path}")
        original = read_text(path)
        rendered = render_page(relative_path, original, snapshot)
        if rendered == original:
            continue
        stale.append(relative_path)
        if mode == "write":
            write_text(path, rendered)
    return stale


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        nargs="?",
        default="write",
        choices=("write", "check"),
        help="write generated blocks (default) or fail when they are stale",
    )
    args = parser.parse_args(argv)

    try:
        snapshot = load_snapshot()
        categories = classify(snapshot)
        stale = sync(snapshot, args.mode)
    except DocsGenerationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        "tools={tools} live={live} direct={direct} composite={composite} "
        "offline={offline} bridge_internal={internal} bridge_methods={bridge}".format(
            tools=len(snapshot.tools),
            live=len(snapshot.tools) - len(categories.offline_only),
            direct=len(categories.direct),
            composite=len(categories.composite),
            offline=len(categories.offline_only),
            internal=len(categories.bridge_only),
            bridge=len(snapshot.bridge),
        )
    )
    if not stale:
        print("generated blocks are current")
        return 0
    if args.mode == "write":
        print("updated: " + ", ".join(stale))
        return 0

    print("stale generated blocks: " + ", ".join(stale), file=sys.stderr)
    print(f"run: {REGENERATION_COMMAND}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
