"""Event and pass discovery services."""

from fnmatch import fnmatchcase


class EventSearchMixin:
    """Find events in the action tree using filters that stay cheap.

    Because the tree is walked once, ``marker`` is already the full ancestor
    path, so it also answers "which pass/stage is this" and how deep the node
    sits. ``parent_eid`` is the one thing the path cannot express, since paths
    carry names only; it costs nothing extra to attach and lets a caller jump to
    the parent without a packet fetch. Nothing else is derived: no depth, no
    sequence numbers, no duplicated parent name.
    """

    # Flag tokens come from RenderDoc's own ActionFlags enum, which is
    # identical for every graphics API. Matching on them keeps classification
    # backend-agnostic: no API function names are referenced anywhere here.
    _KIND_TOKENS = (
        ("dispatch", "Dispatch"),
        ("drawcall", "Draw"),
        ("draw", "Draw"),
        ("copy", "Copy"),
        ("clear", "Clear"),
        ("resolve", "Resolve"),
    )

    def run(self, params):
        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        query = (params.get("q") or "").lower()
        marker_filter = (params.get("marker") or "").lower()
        exclude_markers = [m.lower() for m in params.get("exclude_markers", [])]
        exclude_names = [n.lower() for n in (params.get("exclude_names") or []) if n]
        wanted = {str(item).strip().lower() for item in (params.get("types") or []) if str(item).strip()}
        eid_min = int(params.get("eid_min", 0) or 0)
        eid_max = int(params.get("eid_max", 0) or 0)
        limit = int(params.get("limit", 50) or 50)

        structured = self.ctx.GetStructuredFile()
        items = []
        truncated = False

        def display_name(node):
            return node.customName or node.GetName(structured)

        def visit(nodes, stack):
            nonlocal truncated

            parent = stack[-1] if stack else None
            path_parts = []
            for node in stack:
                label = display_name(node)
                if label:
                    path_parts.append(label)
            marker_path = " / ".join(path_parts)

            for action in nodes:
                name = display_name(action)
                kind = self._action_type(action)
                if not self._accepts(
                    action.eventId,
                    name,
                    marker_path,
                    kind,
                    query,
                    marker_filter,
                    exclude_markers,
                    exclude_names,
                    wanted,
                    eid_min,
                    eid_max,
                ):
                    visit(action.children, stack + [action])
                    continue

                item = {
                    "eid": int(action.eventId),
                    "name": name,
                    "type": kind,
                    "flags": str(action.flags),
                    "marker": marker_path,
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

    def list_passes(self, params):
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

    @classmethod
    def _accepts(
        cls,
        event_id,
        name,
        marker_path,
        kind,
        query,
        marker_filter,
        exclude_markers,
        exclude_names,
        wanted,
        eid_min,
        eid_max,
    ):
        if wanted and kind.lower() not in wanted:
            return False
        if cls._name_excluded(name, exclude_names):
            return False
        if marker_filter and marker_filter not in marker_path.lower() and marker_filter not in (name or "").lower():
            # A marker matches its own subtree, including itself: asking for
            # marker="VisBuffer" must not silently drop the VisBuffer node.
            return False
        return cls._matches(event_id, name, marker_path, query, exclude_markers, eid_min, eid_max)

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

    @staticmethod
    def _matches(event_id, name, marker_path, query, exclude_markers, eid_min, eid_max):
        """Range, text, and path unsubscribe checks; the marker filter lives in `_accepts`."""

        if eid_min and event_id < eid_min:
            return False
        if eid_max and event_id > eid_max:
            return False

        marker_l = marker_path.lower()
        name_l = (name or "").lower()

        if query and query not in name_l and query not in marker_l:
            return False
        for text in exclude_markers:
            if text and text in marker_l:
                return False
        return True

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
            return "Marker"
        return "Action"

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
                if kind == "Draw":
                    stats["draw"] += 1
                elif kind == "Dispatch":
                    stats["dispatch"] += 1
                elif kind == "Copy":
                    stats["copy"] += 1
                elif kind == "Clear":
                    stats["clear"] += 1
                elif kind == "Resolve":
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
