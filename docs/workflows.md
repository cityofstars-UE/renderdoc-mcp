# Workflows

## Observe vs. analyze

Two layers, one direction:

- **MCP (this repo)** collects facts: packets, usage, shader text, exports. It never classifies a
  pass or names a material.
- **The skill** (`.claude/skills/renderdoc-analysis`) turns facts into a judgment: pass family,
  RT semantics, material usage, shader restoration, reports.

Keeping the split sharp is what makes packets reusable: an agent can change its conclusion without
re-capturing, and a packet stays valid evidence for any report.

## Standard collection order

Cheapest sufficient evidence first:

1. `get_capture_status` — which capture and which API (a pure read of the open capture).
2. `get_frame_packet` — pass inventory with counts.
3. `list_marker_tree` / `find_events` — narrow to the region of interest.
4. `get_pass_packet` — pass IO and one representative draw (its `rep_draw` already embeds a draw
   packet, so do not immediately re-query it).
5. `inspect_pass` / `inspect_pipeline_state` / `inspect_shader` — only for events that matter.
6. `inspect_texture_usage` — producer, first reader, last write for one RT or input.
7. `get_shader_code` — source first, disassembly fallback; page with `offset`.
8. Exports only when an image, binary, or mesh is the actual evidence.

Rules of thumb:

- One `inspect_texture_usage` per pass is usually enough; a second only when the pass is multi-RT
  and RT meaning is genuinely ambiguous.
- Read `*_summary.json` from skill scripts first; open `*_full.json` only when the summary is
  low-confidence or asks for detail.
- Save packet JSON you intend to diff; `compare_*` tools work on files, not live captures.
- Close the qrenderdoc window/capture you opened for a task instead of leaving extra windows
  around. Extra windows make `window_id` selection mandatory for everyone afterwards.

## Window selection

With more than one frontend window:

1. `list_live_windows`
2. pick the `window_id` whose `capture_path` matches the task
3. pass `window_id` to every live call; set `RENDERDOC_MCP_WINDOW_ID` for bundled scripts

## Capture-to-capture diff

1. `compare_capture_contexts` — map, CVars, RHI, selection.
2. `compare_pass_lists` — passes added/removed, per-pass draw/dispatch deltas.
3. `compare_draw_packets` — shader, bindings and call-argument changes for the same draw.
4. `compare_texture_usage_artifacts` — producer/first-read/last-write shifts.
5. `compare_packet_artifacts` — anything else, field by field.

Diffing sidecars first avoids chasing packet differences that a CVar or map change already
explains.

## Pass pipeline bundle

For frame-level reconstruction, the skill writes an ordered bundle rather than a pile of per-event
notes:

```text
pipeline_bundle/
  index.json
  flow.md
  passes/
    01_21110_compute_pass_1/
      pass.json            get_pass_packet output
      analysis.json        classification + evidence citations
      rep_draw.json        representative draw packet
      outputs/             exported RT images for this pass
    ...
  resources/
    785830/
      usage.json           inspect_texture_usage output
      exports/
```

Principles:

- collect complete evidence per pass, then write the explanation
- keep pass order; downstream dependence is the point of the bundle
- key resources by `rid` so a resource can be followed across passes
- every claim in `flow.md` names the packet field or export it came from

## Shader experiments

`apply_shader_edit` is a controlled experiment, not an evidence shortcut:

1. establish the current behavior with `inspect_shader`, `get_shader_code`, and an exported
   output texture
2. `get_target_shader_encodings` to see what the capture accepts
3. `apply_shader_edit` with a minimal change
4. `save_event_output_texture` to compare before/after
5. `revert_shader_edit` when done

Report the hypothesis, the exact edit, and the observed difference — never just "the shader now
looks correct".

## Where outputs go

- Analysis write-ups: `reports/`
- Temporary evidence, exports, thumbnails, state: `.state/` (gitignored)
- Request fixtures for manual validation: `fixtures/requests`, `fixtures/responses`
