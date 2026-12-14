---
name: renderdoc-find-events
description: Find render events (draws, dispatches, copies, clears, resolves) in a live RenderDoc capture and place each one in its pass hierarchy. Use when asked what a frame does, which draws belong to a pass, feature or shader, or where a single event sits.
---

# Finding events in a capture

## Terms

- **Event / action node** — one row of the action tree. `eid` is its `eventId`, the number the event browser shows and every other tool here takes.
- **Marker** — a named group in the command stream (`BeginEvent`/`EndEvent`, `PushMarker`/`PopMarker`, debug labels), stored as one node owning every event between the two calls. Engines emit them per phase and pass, so markers *are* the hierarchy.
- **Name** — the row's own label: the marker's label, or the call text for an operation (`ID3D12GraphicsCommandList::DrawIndexedInstanced()`, `ClearRenderTargetView(...)`).
- **Type** — exactly one per row, from `ActionFlags` with structure as the fallback. A row that owns children and also draws is still `draw`; children with no operation flag make a `marker`. It names the mechanism, not the intent: `DiscardResource` is `clear` yet writes nothing, `IndirectDispatchMesh` is `dispatch` yet rasterizes.
  - `draw` — feeds the raster pipeline
  - `dispatch` — issues compute or ray work
  - `copy` — moves bytes (`CopyResource`, `CopyBufferRegion`)
  - `clear` — bulk-writes a resource (`ClearRenderTargetView`, `DiscardResource`)
  - `resolve` — resolves MSAA
  - `marker` — a group node that owns children
  - `action` — bookkeeping with no GPU work
- **Marker path** — the ancestor labels joined by `" / "`. It is not a filter and `find_events` does not return it: the tree file expresses the same thing as indentation. Once you have an eid, `inspect_pass` gives back only the nearest enclosing marker as `pass`; the full chain stays in the tree file.

## Practical use

Two steps: the tree says where, `find_events` says what. A path string cannot do the first job — a frame nests many levels deep and every row would repeat its ancestors — so position is expressed as an eid range instead. Ids below are illustrative; the shape of each call is what matters.

**1. Write the tree.** `list_marker_tree` with no arguments writes `<capture>.marker-tree.md` beside the capture and returns the path; `dest` moves it, `max_depth` trims it, `overwrite` replaces an earlier file. Every line is `- <label> (<first_eid>-<last_eid>) [draw N, dispatch N]`, two spaces of indent per level. The range covers that node's whole subtree, and the counts are subtree totals too, so a parent already includes its children; `copy`/`clear`/`resolve` appear only when non-zero.

```
- Frame 1200 (1-900) [draw 84, dispatch 12]
  - Scene (12-880) [draw 80, dispatch 12]
    - SomePhase (120-260) [draw 6, dispatch 2]
```

**2. Find the line, keep the range.** Search the file for the phrase you care about and copy the bounds from the line you land on — that one line already answers "where is it", "how big is it" and "how busy is it". Do not assume a single root: work that runs before the frame proper (uploads, culling, skinning) sits at the top level beside it. The range is numeric, not structural, so it also catches a sibling that starts inside it; copy bounds verbatim. You also learn the capture's exact spelling, which matters because every filter below is a substring test.

**3. Ask for the rows in that range.** `types` is required, so every call names the kinds it wants; the range comes from a tree line, and the label filters are optional:

- `find_events(eid_min=120, eid_max=260, types=["draw","dispatch"])`: that phase's draws and dispatches, and nothing outside its range.
- `find_events(types=["marker"], name="*MI_Foo*")`: the material's marker, if the capture labels materials that way. Zero rows is a legal answer meaning no label matches — information, not a failure.
- `find_events(types=["draw"], name="*IndirectDraw*")`: the indirect indexed draw among all draws.
- `find_events(types=["dispatch"], exclude_names=["*<0, 1, 1>*"])`: drops dispatches whose group counts are all zero, the indirect calls that do no work.

`name` and `exclude_names` read the row's own label — substring, or glob with `*`/`?` — never ancestors, so in UE an object name can only match a marker.

**4. Read the rows.** `parent_eid` is the only positional fact a flat list cannot express: group by it for sibling sets, walk it up for ancestry. Drop the bounds to cover the frame, set one to get a single event; counts come from the tree line, so fetch only the pass that matters.

## When to leave this tool

- **The whole hierarchy, with per-pass counts**: `list_marker_tree` — one file instead of one path per row.
- **One event's resources, shaders, pipeline state**: `/Skills/inspect-event`, which starts at `inspect_pass` and keys everything by the eid this tool gave you.
- **Whole-capture inventories**: `export_capture_inventory`, not repeated pages.

When a query returns nothing, check in order: `types` (empty, or a typo), then `limit`/`truncated`, then whether the word sits on a marker rather than the row, then `exclude_names` fighting a positive filter.
