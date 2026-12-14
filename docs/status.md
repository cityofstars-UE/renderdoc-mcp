# Status

State of the implementation and the evidence behind it. Update this file when a gap closes or a
validation stops holding; do not add milestone logs.

## Implemented surface

- **51 MCP tools** registered in `src/renderdoc_mcp/server/runtime.py`; descriptions and groups in
  `server/app.py`. Reference: [tools.md](tools.md).
- **Skills**: markdown skills ship inside the bridge extension (`skills/<name>/SKILL.md`); `list_skills`
  and `get_skill` return keys, one-line descriptions, and instructions with relative links resolved.
  Works with no capture loaded.
- **Live bridge** over file IPC with per-window instances, heartbeat discovery, and explicit
  window selection. Reference: [bridge.md](bridge.md).
- **Offline bootstrap** for capture discovery/state, sidecars, and artifact diffs — no `.rdc`
  replay outside RenderDoc. Reference: [offline.md](offline.md).
- **Packet layer**: frame/pass/draw packets, pipeline state, shader bindings/signatures/cbuffers,
  texture usage, mesh summary.
- **Evidence exports**: OBJ mesh, per-instance VSOut, capture inventory, pixel history, shader
  debug trace, raw shader bytes, exact buffer ranges, textures/overlays with type casts.
- **Shader experiments**: per event/stage source or container replacement, revert, and
  before/after output capture.
- **Diff family**: pass lists, generic packets, draw packets, texture usage, capture contexts.
- **RenderDuck replay camera**: five tools over the frontend's public API, with recipe scanning.
- **Analysis skill**: `.claude/skills/renderdoc-analysis` (observe→analysis layer, script helpers).

## Validation baseline

| Area | Evidence |
| --- | --- |
| Unit tests | 147 pass: `uv run python -m unittest discover -s tests -p "test_*.py"` |
| Offline bootstrap | recursive listing, thumbnail-backed open, persisted status on real captures under `C:\Caps` |
| Live basics | `find_events`, `list_marker_tree`, `inspect_pipeline_state`, `inspect_shader`, `inspect_texture_usage` on real UE captures (D3D11, RenderDoc 1.43) |
| Parallel windows | two windows on 2026-05-04 returned their own capture by `window_id`; an unqualified call failed with `window_id_required` |
| RenderDuck camera | end-to-end check with `scripts/validate_replay_camera.py` (FastMCP client + image comparison); recipe path with `scripts/validate_replay_recipe.py` |
| UE capture control | editor, PIE, standalone verified; packaged unverified |

Unit tests are self-contained: they use fixtures and fakes, and require no RenderDoc session.

## Known gaps

| Gap | Impact | Workaround |
| --- | --- | --- |
| No `.rdc` replay outside RenderDoc | Offline mode cannot answer pass/event/shader questions | Use `export_capture_inventory` during a live session, then review the JSON |
| Extension is not hot-reloaded | Tool list and behavior can be stale after an update | Reinstall (`--incremental`) and restart the frontend |
| `method_not_found` from the bridge | Client newer than installed extension | Reinstall and restart |
| Fixed-function state is D3D11-only | `blend`/`depth`/`rast` incomplete on D3D12/Vulkan | Read `state.limited_to_source_api`; do not infer defaults |
| `mode` is always `summary` | No single-call expanded payload | Use the dedicated deep tools / exports |
| UE packaged-build capture unverified | Packaged-path regressions can go unnoticed | Validate in editor/standalone meanwhile |
| UE RDG labels must be supplied | Name-based event search misses unreachable labels | Record labels in the sidecar or markers |
| Overlay/full-frame exports are slow | Long bridge calls block the next request | One export at a time; poll status for camera work |

## Watch items

Historically observed, re-check on the capture in hand before relying on them:

- `inspect_pipeline_state.ia.topo` empty on some D3D11 captures
- `res.rt` / `res.ds` under-reporting on some captures
- texture-usage fallback selecting an unhelpful resource when neither `rid` nor `name` is given —
  pass one explicitly

## Commands

```powershell
uv sync                                                                  # create .venv with fastmcp
uv run python -m unittest discover -s tests -p "test_*.py"               # 147 tests
uv run renderdoc-mcp run-local-json get_capture_status                   # offline path
uv run renderdoc-mcp run-mcp --transport stdio                           # MCP client transport
uv run python scripts\install_ext.py --incremental                       # update the bridge extension
uv run python scripts\bridge_req.py list_live_windows                    # raw bridge probe
uv run python scripts\validate_replay_camera.py --window-id ID --dest NEW_DIRECTORY
uv run python scripts\generate_docs.py write                             # regenerate generated doc blocks
uv run python scripts\generate_docs.py check                             # fail when blocks are stale
```

Test modules of note: `test_runtime`, `test_bridge_client`, `test_bridge_server_liveness`,
`test_capture_inventory`, `test_shader_*`, `test_texture_export_cast`, `test_postvs_export`,
`test_replay_camera`, `test_docs_generation`, `test_bridge_capture_scan`.

## Auxiliary scripts

| Script | Purpose |
| --- | --- |
| `scripts/install_ext.py` | install the bridge extension (qrenderdoc / RenderDuck) |
| `scripts/bridge_req.py` | send a raw bridge request, for probing without MCP |
| `scripts/index_capture_files.py` | resumable, content-addressed `.rdc` inventory |
| `scripts/collect_capture_corpus.py` | walk a capture corpus through the bridge, one window at a time |
| `scripts/validate_replay_camera.py` | camera tools end-to-end against a RenderDuck fixture |
| `scripts/validate_replay_recipe.py` | v2 recipe path through real FastMCP tools |
| `scripts/generate_docs.py` | regenerate the generated blocks in `docs/tools.md` and `docs/mcp-bridge-map.md` from `runtime.py`, `request_handler.py` and the bridge domains |
