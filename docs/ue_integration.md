# UE-Side Integration

`renderdoc-mcp` owns frame evidence. UE-side tooling owns capture triggering, engine context, and
the mapping from engine concepts to renderer concepts. This document is the contract between them.

## Division of labor

| UE side | renderdoc-mcp |
| --- | --- |
| Trigger captures (editor, PIE, standalone) | Open and inspect captures |
| Write the JSON sidecar next to each `.rdc` | Read sidecars, expose hints, diff contexts |
| Know actor/component/material semantics | Resolve those names against action names |
| Record repro notes, CVars, viewport | Preserve them unchanged in `ctx` |
| Decide what "wrong" looks like | Provide the packets that show it |

UE-side MCP does not need to call `renderdoc-mcp`; the handoff is the filesystem.

Reference: [capture_context.md](capture_context.md) for the sidecar format.

## Capture control

| Requirement | Status |
| --- | --- |
| Trigger from editor | verified |
| Trigger from PIE | verified |
| Trigger from standalone (`renderdoccmd` + `UnrealEditor.exe -game`) | verified |
| Trigger from packaged build | not verified — the project's cook fails before a packaged executable exists; unrelated to MCP |
| Capture next frame / after N frames | implemented |
| Named capture requests for scripted flows | implemented |
| Report capture success and saved path | implemented |

## Sidecar fields

Minimum set that `renderdoc-mcp` expects for useful hints:

- `engine.project`, `engine.build`, `engine.rhi`, `engine.shader_platform`, `engine.feature_level`
- `scene.map`, `scene.world`
- `camera.name`, `camera.loc`, `camera.rot`
- `view.size`, `view.screen_pct`
- `cvars`

Strongly recommended:

- `capture.reason`, `capture.frame_hint`, `capture.user_note`
- `selection.actor`, `selection.component`, `selection.material`, `selection.asset`
- `rdg.focus_pass`, `rdg.pass_filters`
- `scalability`

Rules: one JSON object per capture, next to the `.rdc`, stable key names, facts only, compact and
deterministic arrays, `cvars` limited to reproduction-relevant values.

## Semantic mapping

| Requirement | Status |
| --- | --- |
| Map selected actor/component to likely draw or pass markers | implemented as names in `selection.*`; matching is name-based via `search_draw_events_by_ue_hint` |
| Map material / material instance names into queryable form | implemented (name strings) |
| Normalize RDG pass names / debug labels into stable output | label normalization implemented |
| Harvest RDG pass names automatically from UE debug tooling | not implemented — labels must be supplied explicitly |
| Expose object selection for mesh/debug-selection workflows | implemented |

Name-based matching has a hard limit: if UE never puts the actor, material, or RDG label into a
RenderDoc marker or action name, no query can find it. When a match fails, report the missing
label rather than inventing a mapping.

## Handoff quality

- Save the sidecar path alongside every capture result.
- Keep capture filenames stable and human-readable.
- Record the exact viewport, camera, and view size used for the capture.
- Record CVars that differ from project defaults, not the full CVar dump.
- Record the current selection when the capture targets a specific object.
- Record any RDG/marker hint UE already has.
- Write one short `capture.reason`; it makes later diffs and reports self-explanatory.

## Diff and regression inputs

- Capture the same scene under two configurations, both with sidecars.
- Expose structured diff inputs: CVars, material switches, scalability, RHI, view size.
- `compare_capture_contexts` turns those into `changes[]` paths for the diff workflow.

## Notes

- Do not re-implement RenderDoc inspection in UE tooling.
- Do not let a UE integration write into `renderdoc-mcp` state (`.state/`) or bridge IPC.
- Packaged-build validation stays an open item in [status.md](status.md#known-gaps).
