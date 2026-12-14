"""Packet-building services."""

import renderdoc as rd


class PacketServiceMixin:
    def _action_name(self, action):
        return action.customName or action.GetName(self.ctx.GetStructuredFile())

    @staticmethod
    def _is_marker_action(action):
        return action is not None and len(action.children) > 0

    def _find_action_path(self, actions, eid, path=None):
        path = path or []
        for action in actions:
            current = path + [action]
            if int(action.eventId) == int(eid):
                return current
            if len(action.children) > 0:
                found = self._find_action_path(action.children, eid, current)
                if found:
                    return found
        return None

    def _parent_marker_label(self, eid):
        """The label of the marker that owns this event, nearest one only.

        This is the same node `find_events` reports as `parent_eid`, labelled by
        the same rule as its `name` rows (`customName` first, then `GetName()`).
        No path, no range: the tree is `list_marker_tree`'s job, and the range is
        one `find_events(eid_min, eid_max)` away once you have that eid. Copies
        are verbatim - `(1 instances)` in a UE pass name is part of the name the
        engine set, not a count this tool measured.
        """

        path = self._find_action_path(self.ctx.CurRootActions(), int(eid))
        if not path or len(path) < 2:
            return None
        return self._action_name(path[-2])

    def _flatten_non_marker_actions(self, actions):
        items = []
        for action in actions:
            if self._is_marker_action(action):
                items.extend(self._flatten_non_marker_actions(action.children))
            else:
                items.append(action)
        return items

    def get_frame_packet(self, params):
        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        limit = int(params.get("limit", 20) or 20)
        pass_summary = self._filtered_frame_passes(params, limit)
        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "api": str(self.ctx.APIProps().pipelineType),
                "path": self.ctx.GetCaptureFilename(),
                "passes": pass_summary["items"],
                "filters": pass_summary["filters"],
            },
            "err": None,
            "meta": {
                "cap": "active",
                "truncated": pass_summary["truncated"],
                "count": pass_summary["count"],
            },
        }

    def get_pass_packet(self, params):
        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        marker = params.get("marker") or params.get("pass")
        eid = params.get("eid")
        limit = int(params.get("limit", 8) or 8)

        pass_entry = None
        if marker:
            summary = self._list_passes({"marker": marker, "limit": 1})
            items = summary["data"]["items"]
            if items:
                pass_entry = items[0]
        elif eid is not None:
            action = self.ctx.GetAction(int(eid))
            if action is not None:
                name = action.customName or action.GetName(self.ctx.GetStructuredFile())
                pass_entry = self._summarize_marker(name, action.eventId, action.children)

        if pass_entry is None:
            return {
                "ok": False,
                "mode": "summary",
                "data": None,
                "err": {"code": "pass_not_found", "msg": "Pass not found"},
                "meta": {"cap": "active", "truncated": False},
            }

        reps = self._collect_children(pass_entry["eid"], limit)
        rep_packet = None
        rep_eid = self._find_representative_eid(pass_entry["eid"])
        if rep_eid is not None:
            rep_res = self.inspect_pass({"eid": rep_eid})
            if rep_res["ok"]:
                rep_packet = rep_res["data"]

        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "pass": pass_entry,
                "io": self._pass_outputs(pass_entry["eid"]),
                "rep": reps,
                "rep_draw": rep_packet,
            },
            "err": None,
            "meta": {"cap": "active", "truncated": len(reps) >= limit},
        }

    # The rows the editor's pipeline flowchart draws, in flow order: `ia`,
    # `vs`, `rs`, `ps`, `om` for a draw and `cs` alone for a dispatch. `hs`/
    # `ds`/`gs` are not part of the key set at all - UE's main path never
    # enters them, so a capture that does will simply show one row fewer.

    def inspect_pass(self, params):
        """One event's pipeline diagram: stages, their bindings, what it writes.

        Only `draw` and `dispatch` are accepted. The fields below - the stage
        rows, `bind`, `rast`, `om.blend` - mean nothing for a marker or a copy,
        and running them anyway returns `{"pipeline_state": [], "bind": {}}`,
        which reads exactly like "this event bound nothing". Refusing is
        cheaper than a shell that cannot be told apart from an answer.
        """

        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        eid = params.get("eid")
        if eid is None:
            return self._error("missing_event_id", "eid is required")

        action = self.ctx.GetAction(int(eid))
        if action is None:
            return self._error("bad_event", "Event not found")

        kind = self._action_type(action)
        if kind not in ("draw", "dispatch"):
            return self._error(
                "not_draw_or_dispatch",
                "eid {} is a {}; inspect_pass takes draw or dispatch".format(int(eid), kind),
            )
        return self._pass_diagram(int(eid), action, kind)

    def _error(self, code, msg):
        return {
            "ok": False,
            "mode": "summary",
            "data": None,
            "err": {"code": code, "msg": msg},
            "meta": {"cap": "active", "truncated": False},
        }

    def _pass_diagram(self, eid, action, kind):
        """Assemble the stage rows from one pipeline snapshot."""

        pipe = self._pass_pipeline(eid, kind, action)
        stages = pipe.get("stages") or {}
        graphics = kind == "draw"

        rows = []
        if graphics:
            row = {"stage": "ia"}
            if pipe.get("topo"):
                row["topo"] = pipe["topo"]
            rows.append(row)

        if "vs" in stages:
            rows.append({"stage": "vs", "sid": stages["vs"].get("sid"), "bind": stages["vs"].get("bind") or {}})

        if graphics:
            rows.append(
                {
                    "stage": "rs",
                    "rast": pipe.get("rast"),
                    "viewport": pipe.get("viewport") or [],
                    "scissor": pipe.get("scissor") or [],
                }
            )

        if "ps" in stages:
            rows.append({"stage": "ps", "sid": stages["ps"].get("sid"), "bind": stages["ps"].get("bind") or {}})

        if graphics:
            row = {"stage": "om", "rt": pipe.get("rt") or []}
            if pipe.get("ds"):
                row["ds"] = pipe["ds"]
            row["blend"] = pipe.get("blend")
            row.update(pipe.get("blend_extra") or {})
            rows.append(row)

        if "cs" in stages:
            rows.append({"stage": "cs", "sid": stages["cs"].get("sid"), "bind": stages["cs"].get("bind") or {}})

        # A stage that bound nothing has no `bind` key rather than an empty
        # object: absent means "this stage has no bindings", and an empty map
        # would be a second way to say it.
        for row in rows:
            if row.get("bind") == {}:
                row.pop("bind")

        return {
            "ok": True,
            "mode": "summary",
            "data": {
                "eid": eid,
                "type": kind,
                "pipeline": "graphics" if graphics else "compute",
                "pass": self._parent_marker_label(eid),
                "args": self._call_args(action, kind),
                "pipeline_state": rows,
            },
            "err": None,
            "meta": {"cap": "active", "truncated": False},
        }

    # Event-chunk parameter names, normalised to engine-neutral keys. D3D11,
    # D3D12, GL and Vulkan spell the same draw argument differently; the caller
    # should not have to know which API produced the capture to read it.
    _ARG_KEYS = {
        "vertexcountperinstance": "vertex_count",
        "vertexcount": "vertex_count",
        "indexcountperinstance": "index_count",
        "indexcount": "index_count",
        "instancecount": "instance_count",
        "startindexlocation": "start_index",
        "indexoffset": "start_index",
        "startvertexlocation": "start_vertex",
        "vertexoffset": "start_vertex",
        "basevertexlocation": "base_vertex",
        "startinstancelocation": "start_instance",
        "instanceoffset": "start_instance",
    }
    _ARG_ORDER = ("index_count", "vertex_count", "instance_count", "start_index", "start_vertex", "base_vertex", "start_instance")

    @staticmethod
    def _sd_scalar(node):
        """One structured-data leaf as a JSON scalar."""

        try:
            basic = str(node.type.basetype).split(".")[-1]
        except Exception:
            basic = ""
        pod = node.data.basic
        try:
            if basic == "Resource":
                return str(pod.id)
            if basic == "Float":
                return float(pod.d)
            if basic == "Boolean":
                return bool(pod.b)
            if basic == "String":
                return str(pod.c)
            if basic == "SignedInteger":
                return int(pod.i)
            if basic == "UnsignedInteger":
                return int(pod.u)
            return int(pod.i)
        except Exception:
            return None

    def _call_args(self, action, kind):
        """The parameters this call was made with, straight from the chunk.

        `counts` used to restate two of these five numbers; keeping both would
        write the same fact twice. `pCommandList` is dropped: it is identical
        for every draw in the list and is an unreadable id string. Zeroes stay -
        a non-zero `base_vertex` is how merged meshes and reused instances show
        up, and omitting it would leave the caller unable to tell "0" from
        "not read".
        """

        try:
            full_name = action.GetName(self.ctx.GetStructuredFile()) or ""
        except Exception:
            full_name = ""
        call = full_name.split("(")[0].split("::")[-1].strip() or self._action_name(action)
        args = {"call": call}

        params = self._chunk_params(action)
        groups = []
        for name, value in params.items():
            lowered = name.lower()
            if lowered in ("threadgroupcountx", "threadgroupcounty", "threadgroupcountz"):
                groups.append(value)
                continue
            key = self._ARG_KEYS.get(lowered)
            if key is not None and key not in args:
                args[key] = value

        if kind == "dispatch":
            if len(groups) == 3 and all(isinstance(value, int) for value in groups):
                args["thread_groups"] = groups
            else:
                args["thread_groups"] = None
                args["indirect"] = True

        return {
            key: args[key]
            for key in ("call", "thread_groups", "indirect") + self._ARG_ORDER
            if key in args
        }

    def _chunk_params(self, action):
        """The child values of the chunk that issued this call.

        One action can span several chunks - D3D12 emits state changes first and
        the draw last - so the candidates are tried from the end, and the one
        that actually carries a call parameter wins. Reading `events[0]` instead
        returns whichever chunk came first, which on this capture is an
        unrelated query-scope call.
        """

        structured = self.ctx.GetStructuredFile()
        if structured is None:
            return {}
        try:
            events = list(action.events)
        except Exception:
            return {}
        if not events:
            return {}
        chunks = list(getattr(structured, "chunks", []) or [])
        wanted = set(self._ARG_KEYS) | {"threadgroupcountx", "threadgroupcounty", "threadgroupcountz"}

        fallback = None
        for event in reversed(events):
            index = int(getattr(event, "chunkIndex", -1))
            if not 0 <= index < len(chunks):
                continue
            values = self._chunk_values(chunks[index])
            if fallback is None:
                fallback = values
            if any(name.lower() in wanted for name in values):
                return values
        return fallback or {}

    @staticmethod
    def _chunk_values(chunk):
        values = {}
        try:
            count = int(chunk.NumChildren())
        except Exception:
            return values
        for position in range(count):
            try:
                child = chunk.GetChild(position)
            except Exception:
                continue
            name = str(getattr(child, "name", "") or "")
            if not name or name == "pCommandList":
                continue
            try:
                if child.NumChildren() > 0:
                    continue
            except Exception:
                pass
            value = PacketServiceMixin._sd_scalar(child)
            if value is not None:
                values[name] = value
        return values

    def _collect_children(self, eid, limit):
        action = self.ctx.GetAction(eid)
        if action is None:
            return []
        items = []
        for child in action.children:
            if len(items) >= limit:
                break
            name = child.customName or child.GetName(self.ctx.GetStructuredFile())
            items.append(
                {
                    "eid": child.eventId,
                    "name": name,
                    "type": self._action_type(child),
                }
            )
        return items

    def _filtered_frame_passes(self, params, limit):
        filters = {
            "pass_contains": (
                params.get("pass_name_contains")
                or params.get("pass_contains")
                or params.get("marker")
                or params.get("pass")
                or ""
            ),
            "draw_contains": params.get("draw_name_contains") or params.get("draw_contains") or "",
            "only_writes_to_resource": params.get("only_writes_to_resource"),
            "only_reads_resource": params.get("only_reads_resource"),
            "exclude_editor_only": bool(params.get("exclude_editor_only")),
        }
        pass_filter = str(filters["pass_contains"] or "").lower()
        draw_filter = str(filters["draw_contains"] or "").lower()
        write_events = self._usage_events_for_resource(filters["only_writes_to_resource"], "write")
        read_events = self._usage_events_for_resource(filters["only_reads_resource"], "read")

        matched = []

        def visit(actions, marker_stack):
            for action in actions:
                if len(action.children) > 0:
                    name = self._action_name(action)
                    marker_path = marker_stack + ([name] if name else [])
                    marker_text = " / ".join([item for item in marker_path if item])
                    marker_l = marker_text.lower()
                    if self._frame_pass_matches(
                        action,
                        marker_l,
                        pass_filter,
                        draw_filter,
                        write_events,
                        read_events,
                        filters["exclude_editor_only"],
                    ):
                        item = self._summarize_marker(name, action.eventId, action.children)
                        if marker_text and marker_text != name:
                            item["marker_path"] = marker_text
                        matched.append(item)

                    if visit(action.children, marker_path):
                        return True
            return False

        visit(self.ctx.CurRootActions(), [])
        return {
            "items": matched[:limit],
            "count": len(matched),
            "truncated": len(matched) > limit,
            "filters": {key: value for key, value in filters.items() if value},
        }

    def _frame_pass_matches(
        self,
        action,
        marker_l,
        pass_filter,
        draw_filter,
        write_events,
        read_events,
        exclude_editor_only,
    ):
        if pass_filter and pass_filter not in marker_l:
            return False
        if exclude_editor_only and self._is_editor_only_pass(marker_l):
            return False
        if draw_filter and not self._pass_has_draw_name(action, draw_filter):
            return False
        start, end = self._event_range(action)
        if write_events is not None and not any(start <= eid <= end for eid in write_events):
            return False
        if read_events is not None and not any(start <= eid <= end for eid in read_events):
            return False
        return True

    def _pass_has_draw_name(self, action, draw_filter):
        for child in self._flatten_non_marker_actions(action.children):
            try:
                name = self._action_name(child).lower()
            except Exception:
                name = ""
            if draw_filter in name:
                return True
        return False

    def _usage_events_for_resource(self, rid, kind):
        if not rid:
            return None
        rid_str = str(rid)
        events = []

        def collect(controller):
            target = None
            for tex in controller.GetTextures():
                if str(tex.resourceId) == rid_str:
                    target = tex.resourceId
                    break
            if target is None:
                try:
                    buffers = controller.GetBuffers()
                except Exception as exc:
                    self._warn_swallow("packets.frame_filters.get_buffers", exc)
                    buffers = []
                for buf in buffers:
                    if str(buf.resourceId) == rid_str:
                        target = buf.resourceId
                        break
            if target is None:
                return
            for use in controller.GetUsage(target):
                if self._usage_kind(str(use.usage)) == kind:
                    events.append(int(use.eventId))

        self.ctx.Replay().BlockInvoke(collect)
        return set(events)

    @staticmethod
    def _is_editor_only_pass(marker_l):
        editor_tokens = [
            "editorselectionoutlines",
            "compositeeditorprimitives",
            "gizmomaterial",
            "selectionoutline",
            "editor primitive",
            "editorprimitive",
        ]
        return any(token in marker_l for token in editor_tokens)

    def _pass_outputs(self, eid):
        """What the pass writes: the subtree's outputs, de-duplicated by rid.

        A marker node owns no ``outputs`` of its own - only the draws and clears
        inside it do - so reading the node alone reports "writes nothing" for
        every real pass. Walking the subtree instead folds the many draws that
        share one render target into a single entry, which is the level this
        packet is for; per-slot detail belongs to one event, where the slot
        really is that event's MRT index.
        """

        action = self.ctx.GetAction(eid)
        packet = {"out_rt": [], "out_ds": None}
        if action is None:
            return packet

        terminal_eid = self._max_descendant_eid(action)
        written, seen = [], set()

        def depth_of(node):
            rid = getattr(node, "depthOut", None)
            return rid if self._live_rid(rid) else None

        def descend(node):
            found = depth_of(node)
            if found is not None and packet["out_ds"] is None:
                packet["out_ds"] = self._output_entry(found, terminal_eid)
            for rid in getattr(node, "outputs", None) or []:
                if not self._live_rid(rid):
                    continue
                text = str(rid)
                if text in seen:
                    continue
                seen.add(text)
                written.append(rid)
            for child in getattr(node, "children", None) or []:
                descend(child)

        descend(action)
        packet["out_rt"] = [self._output_entry(rid, terminal_eid) for rid in written]
        return packet

    def _output_entry(self, rid, terminal_eid):
        """One written resource: what it is, and who reads it next."""

        return {
            "rid": self._rid_number(rid),
            "name": self.ctx.GetResourceName(rid),
            "meta": self._resource_meta(rid),
            "next": self._first_consumers(rid, terminal_eid, 1),
        }

    def _find_representative_eid(self, eid):
        action = self.ctx.GetAction(eid)
        if action is None:
            return None

        def visit(node):
            for child in node.children:
                kind = self._action_type(child)
                if kind in ("draw", "dispatch"):
                    return child.eventId
                if len(child.children) > 0:
                    found = visit(child)
                    if found is not None:
                        return found
            return None

        return visit(action)

