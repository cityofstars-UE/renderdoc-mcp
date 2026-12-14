"""Event and pass discovery services."""

import os
from fnmatch import fnmatchcase


class EventSearchMixin:
    """Find events in the action tree with filters that read one walk.

    Selection is deliberately narrow: ``name`` reads the node's own label,
    ``types`` reads its kind, and an eid range bounds a region that
    ``list_marker_tree`` already located. There is no path filter and no path
    output: a path is a rendering of the tree, and the tree has its own tool.

    A row is four fields - ``eid``, ``name``, ``type``, ``parent_eid``. Siblings
    come from ``parent_eid``, and ancestry (the thing a path used to spell out
    on every row) comes from ``list_marker_tree``, which writes it once.
    """

    # Flag tokens come from RenderDoc's own ActionFlags enum, which is
    # identical for every graphics API. Matching on them keeps classification
    # backend-agnostic: no API function names are referenced anywhere here.
    _KIND_TOKENS = (
        ("dispatch", "dispatch"),
        ("drawcall", "draw"),
        ("draw", "draw"),
        ("copy", "copy"),
        ("clear", "clear"),
        ("resolve", "resolve"),
    )

    def run(self, params):
        removed = [
            key
            for key in ("q", "marker", "marker_path", "exclude_markers")
            if params.get(key) not in (None, "", [], {})
        ]
        if removed:
            # Path scoping moved to list_marker_tree + an eid range; a text
            # filter here would be a second, weaker way to say the same thing.
            return {
                "ok": False,
                "mode": "summary",
                "data": None,
                "err": {
                    "code": "unknown_param",
                    "msg": (
                        f"removed: {', '.join(removed)}. Filter by `name` (own label) and "
                        "`eid_min`/`eid_max`; take the range from list_marker_tree."
                    ),
                },
                "meta": {"cap": "active", "truncated": False},
            }
        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        name_filter = (params.get("name") or "").strip().lower()
        exclude_names = [n.lower() for n in (params.get("exclude_names") or []) if n]
        wanted = {str(item).strip().lower() for item in (params.get("types") or []) if str(item).strip()}
        eid_min = int(params.get("eid_min", 0) or 0)
        eid_max = int(params.get("eid_max", 0) or 0)
        limit = int(params.get("limit", 50) or 50)

        if not wanted:
            # Types are a whitelist with no implicit default: silence here is
            # deliberate, so the caller has to say what kind of row it wants.
            return {
                "ok": True,
                "mode": "summary",
                "data": {"count": 0, "items": []},
                "err": None,
                "meta": {
                    "cap": "active",
                    "truncated": False,
                    "count": 0,
                    "hint": (
                        "types is empty, so nothing matches: pass at least one of "
                        "draw, dispatch, copy, clear, resolve, marker, action."
                    ),
                },
            }

        structured = self.ctx.GetStructuredFile()
        items = []
        truncated = False

        def display_name(node):
            return node.customName or node.GetName(structured)

        def visit(nodes, stack):
            nonlocal truncated

            parent = stack[-1] if stack else None

            for action in nodes:
                name = display_name(action)
                kind = self._action_type(action)
                if not self._accepts(
                    action.eventId,
                    name,
                    kind,
                    name_filter,
                    exclude_names,
                    wanted,
                    eid_min,
                    eid_max,
                ):
                    # Propagate the stop signal: ignoring it here lets every
                    # sibling branch collect its own full page, so `limit` is
                    # honoured per subtree instead of per call.
                    if visit(action.children, stack + [action]):
                        return True
                    continue

                item = {
                    "eid": int(action.eventId),
                    "name": name,
                    "type": kind,
                    "parent_eid": int(parent.eventId) if parent is not None else None,
                }
                items.append(item)

                if len(items) >= limit:
                    truncated = True
                    return True

                if visit(action.children, stack + [action]):
                    return True

            return False

        visit(self.ctx.CurRootActions(), [])

        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "count": len(items),
                "items": items,
            },
            "err": None,
            "meta": {
                "cap": "active",
                "truncated": truncated,
                "count": len(items),
            },
        }

    def _list_passes(self, params):
        """Flat marker rows with subtree counts. Internal: the tree carries this now."""

        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        marker_filter = (params.get("marker") or params.get("pass") or "").lower()
        limit = int(params.get("limit", 50) or 50)
        markers = []

        def visit(actions, marker_stack):
            for action in actions:
                if len(action.children) > 0:
                    name = action.customName or action.GetName(self.ctx.GetStructuredFile())
                    marker_path = marker_stack + ([name] if name else [])
                    marker_l = " / ".join([m for m in marker_path if m]).lower()
                    if name and (not marker_filter or marker_filter in marker_l):
                        markers.append((name, action.eventId, action.children))
                        if len(markers) >= limit:
                            return True

                    if visit(action.children, marker_path):
                        return True

            return False

        visit(self.ctx.CurRootActions(), [])
        items = [self._summarize_marker(name, eid, children) for name, eid, children in markers]

        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "count": len(items),
                "items": items,
            },
            "err": None,
            "meta": {
                "cap": "active",
                "truncated": len(items) >= limit,
                "count": len(items),
            },
        }

    def list_marker_tree(self, params):
        """Write the marker hierarchy as a nested markdown list, one file per call.

        Each entry carries three things a flat list cannot: its nesting, its
        event id range, and the draw/dispatch counts of its subtree. The range
        turns a line back into an ``eid_min``/``eid_max`` query; the counts
        answer "which pass is doing the work" without fetching any rows.
        """

        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        limit = int(params.get("limit", 5000) or 5000)
        raw_depth = params.get("max_depth")
        max_depth = int(raw_depth) if raw_depth not in (None, "", 0) else 0
        overwrite = bool(params.get("overwrite", False))

        capture_path = self.ctx.GetCaptureFilename() or "capture"
        dest = params.get("dest")
        if not dest:
            folder = os.path.dirname(os.path.abspath(capture_path))
            stem = os.path.splitext(os.path.basename(capture_path))[0] or "capture"
            dest = os.path.join(folder, stem + ".marker-tree.md")
        path = os.path.abspath(str(dest))
        if os.path.exists(path) and not overwrite:
            return {
                "ok": False,
                "mode": "summary",
                "data": {"path": path},
                "err": {
                    "code": "destination_exists",
                    "msg": "Pass overwrite=true to replace " + path,
                },
                "meta": {"cap": "active", "truncated": False},
            }

        structured = self.ctx.GetStructuredFile()
        ends = {}

        def display_name(node):
            return node.customName or node.GetName(structured)

        def end_of(node):
            """Last event id in this subtree; memoised so the walk stays linear."""
            eid = int(node.eventId)
            if eid in ends:
                return ends[eid]
            if not node.children:
                ends[eid] = eid
            else:
                ends[eid] = max(end_of(child) for child in node.children)
            return ends[eid]

        tallies = {}

        def counts_of(node):
            """Operation counts for this subtree; memoised, bottom-up, linear."""

            eid = int(node.eventId)
            if eid in tallies:
                return tallies[eid]
            counts = {"draw": 0, "dispatch": 0, "copy": 0, "clear": 0, "resolve": 0}
            for child in node.children:
                child_counts = counts_of(child)
                for key in counts:
                    counts[key] += child_counts[key]
            kind = self._action_type(node)
            if kind in counts:
                counts[kind] += 1
            tallies[eid] = counts
            return counts

        lines = []
        state = {"markers": 0, "depth": 0, "truncated": False}

        def walk(nodes, depth):
            for action in nodes:
                if not action.children:
                    continue
                if max_depth and depth >= max_depth:
                    continue
                if len(lines) >= limit:
                    state["truncated"] = True
                    return True
                label = display_name(action) or "<unnamed>"
                counts = counts_of(action)
                parts = ["draw {}".format(counts["draw"]), "dispatch {}".format(counts["dispatch"])]
                parts.extend(
                    "{} {}".format(key, counts[key])
                    for key in ("copy", "clear", "resolve")
                    if counts[key]
                )
                lines.append(
                    "{}- {} ({}-{}) [{}]".format(
                        "  " * depth, label, int(action.eventId), end_of(action), ", ".join(parts)
                    )
                )
                state["markers"] += 1
                state["depth"] = max(state["depth"], depth + 1)
                if walk(action.children, depth + 1):
                    return True
            return False

        walk(self.ctx.CurRootActions(), 0)

        body = ["# Marker tree: " + os.path.basename(capture_path), ""]
        body.append("{} markers, {} level(s).".format(state["markers"], state["depth"]))
        body.append("")
        body.extend(lines)
        if state["truncated"]:
            body.append("")
            body.append("> Truncated at the `limit` of {} markers.".format(limit))

        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        temporary = path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as stream:
            stream.write("\n".join(body) + "\n")
        os.replace(temporary, path)

        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "path": path,
                "marker_count": state["markers"],
                "max_depth": state["depth"],
                "bytes": os.path.getsize(path),
                "truncated": state["truncated"],
            },
            "err": None,
            "meta": {"cap": "active", "truncated": state["truncated"], "count": state["markers"]},
        }

    @classmethod
    def _accepts(
        cls,
        event_id,
        name,
        kind,
        name_filter,
        exclude_names,
        wanted,
        eid_min,
        eid_max,
    ):
        if kind.lower() not in wanted:
            return False
        if cls._name_excluded(name, exclude_names):
            return False
        if name_filter and not cls._name_matches(name, [name_filter]):
            # Own label only. A row's position is not a filter here: take the
            # eid range from list_marker_tree and bound it instead.
            return False
        if eid_min and event_id < eid_min:
            return False
        if eid_max and event_id > eid_max:
            return False
        return True

    @staticmethod
    def _name_matches(name, patterns):
        """True when the name matches a pattern: glob when it has a wildcard, else substring."""

        lowered = (name or "").lower()
        for pattern in patterns:
            if "*" in pattern or "?" in pattern:
                if fnmatchcase(lowered, pattern):
                    return True
            elif pattern in lowered:
                return True
        return False

    @staticmethod
    def _name_excluded(name, patterns):
        """Match name filters as substring, or glob when the pattern has a wildcard."""

        if not patterns:
            return False
        return EventSearchMixin._name_matches(name, patterns)

    @classmethod
    def _flag_kind(cls, flags):
        text = str(flags).lower()
        for token, kind in cls._KIND_TOKENS:
            if token in text:
                return kind
        return None

    @classmethod
    def _action_type(cls, action):
        """Classify one action from its flags and children only.

        Marker detection must not look at ``flags``: marker actions carry the
        marker bits, so they are never zero, and a ``flags == 0`` test silently
        classifies every marker as a plain action. Children are the structural
        signal (same rule as ``PacketServiceMixin._is_marker_action``).
        """

        kind = cls._flag_kind(action.flags)
        if kind:
            return kind
        if len(action.children) > 0:
            return "marker"
        return "action"

    def _summarize_marker(self, name, eid, children):
        stats = {
            "draw": 0,
            "dispatch": 0,
            "copy": 0,
            "clear": 0,
            "resolve": 0,
            "action": 0,
            "child": 0,
        }

        def count(actions):
            for action in actions:
                stats["child"] += 1
                kind = self._action_type(action)
                if kind == "draw":
                    stats["draw"] += 1
                elif kind == "dispatch":
                    stats["dispatch"] += 1
                elif kind == "copy":
                    stats["copy"] += 1
                elif kind == "clear":
                    stats["clear"] += 1
                elif kind == "resolve":
                    stats["resolve"] += 1
                else:
                    stats["action"] += 1

                if len(action.children) > 0:
                    count(action.children)

        count(children)

        return {
            "eid": eid,
            "pass": name,
            "stats": stats,
        }
