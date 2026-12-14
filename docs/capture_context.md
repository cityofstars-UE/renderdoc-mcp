# Capture Context Sidecar

Engine context travels beside the capture, not through the RenderDoc packet path. UE-side
tooling writes one JSON object next to each `.rdc`; `renderdoc-mcp` only reads it.

## Discovery order

Given `C:/Caps/frame_0103.rdc`, these are tried in order:

1. `frame_0103.rdc.context.json`
2. `frame_0103.context.json`
3. `frame_0103.rdc.meta.json`
4. `frame_0103.meta.json`

An explicit `sidecar` parameter overrides discovery. A missing sidecar is `ok=false` with
`capture_context_not_found`, and a non-object or unparsable sidecar is `capture_context_invalid`;
neither is ever treated as an empty context.

## Shape

One compact JSON object. Values are facts, not interpretations.

```json
{
  "engine": {
    "project": "ExampleGame",
    "build": "Editor",
    "rhi": "D3D12",
    "shader_platform": "PCD3D_SM6",
    "feature_level": "SM6"
  },
  "scene": {"map": "L_Test", "world": "PersistentLevel"},
  "camera": {"name": "DebugCamera", "loc": [0.0, 100.0, 200.0], "rot": [0.0, 90.0, 0.0]},
  "view": {"size": [2560, 1440], "screen_pct": 100},
  "cvars": {"r.Nanite": 1, "r.Lumen": 0}
}
```

Optional blocks that drive hint matching:

```json
{
  "capture": {"reason": "Investigate BasePass material mismatch", "frame_hint": 103, "user_note": "Hero mesh selected"},
  "selection": {"actor": "BP_Hero", "component": "BodyMesh", "material": "MI_HeroBody", "asset": "/Game/Characters/Hero"},
  "rdg": {"focus_pass": "BasePass", "pass_filters": ["BasePass", "Lighting"]},
  "scalability": {"sg.ViewDistance": 2}
}
```

`scalability` and any other block are preserved and diffable even when no hint consumes them.

## What the hint layer reads

`get_capture_hints` reduces the sidecar to `engine`, `scene`, `capture`, `selection`, `rdg`, and
derives `matches`:

- `focus_pass` / `packet_pass` / `focus_pass_match` when `rdg.focus_pass` exists and the queried
  packet is a pass or draw packet (substring match against the pass name)
- `selection_present`, plus `selection_material` when a material is recorded

`get_pass_packet` / `get_draw_packet` with `include_hints=true` attach this block as `ue` inside
`data`. Hints are hints: they never change packet contents and never claim a draw belongs to the
selected actor. Use `find_events(name="*<token>*")` when you actually need to locate events by
name: the hint names are labels, and a glob over `name` searches exactly those labels.

## Diffing

`compare_capture_contexts(path_a, path_b)` walks both objects and reports `added`, `removed`, and
`changed` leaves as JSON paths (`scene.map`, `cvars.r.Lumen`), plus the capture file size/mtime.
Compare contexts first: a CVar or map difference explains many shader and pass differences before
any packet diff is needed.

## Rules

- One object per capture, stored next to the `.rdc`.
- Stable field names across captures; keep arrays compact and deterministic.
- `cvars` limited to values that affect render reproduction.
- Do not put paths to copyrighted assets, credentials, or machine-local usernames in the sidecar.
- The schema is intentionally loose: extra keys are allowed, and nothing outside `capture_context.md`
  requires a fixed UE schema.
