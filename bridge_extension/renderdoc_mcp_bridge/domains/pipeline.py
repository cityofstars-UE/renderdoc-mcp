"""Pipeline-state services and shader helpers."""

import renderdoc as rd

from .inventory import binding_location


class ShaderSupportMixin:
    @staticmethod
    def _stage_enum_from_name(stage_name):
        stage_map = {
            "vs": rd.ShaderStage.Vertex,
            "hs": rd.ShaderStage.Hull,
            "ds": rd.ShaderStage.Domain,
            "gs": rd.ShaderStage.Geometry,
            "ps": rd.ShaderStage.Pixel,
            "cs": rd.ShaderStage.Compute,
        }
        return stage_map.get(str(stage_name).lower())

    @staticmethod
    def _binding_stages():
        return [
            ("VS", rd.ShaderStage.Vertex),
            ("HS", rd.ShaderStage.Hull),
            ("DS", rd.ShaderStage.Domain),
            ("GS", rd.ShaderStage.Geometry),
            ("PS", rd.ShaderStage.Pixel),
            ("CS", rd.ShaderStage.Compute),
        ]

    def _resource_display_name(self, rid):
        try:
            if rid is None:
                return None
            text = self.ctx.GetResourceNameUnsuffixed(rid)
            if text:
                return str(text)
        except Exception:
            pass
        try:
            if rid is None:
                return None
            text = self.ctx.GetResourceName(rid)
            if text:
                return str(text)
        except Exception:
            pass
        return None

    @staticmethod
    def _entry_source_name(reflection):
        """The entry source file name from debug info, or `None`.

        Strictly `debugInfo.entrySourceName`. The looser reader below falls back
        to `reflection.entryPoint`, which is the entry *function* - on a shader
        without debug info that makes `source` a copy of `entry`, two keys with
        one value and no way to tell "no source name" from "the name is main".
        A dump has to keep those apart, so it uses this one.
        """

        try:
            if reflection and reflection.debugInfo.entrySourceName:
                return str(reflection.debugInfo.entrySourceName)
        except Exception:
            pass
        return None

    def _shader_identity(self, reflection, shader_id, entry=None):
        """What identifies a shader for a dump: id, source name, entry point.

        `name`/`resource_name` are deliberately absent. Both held
        ``Shader {ea5593be}`` - the same unreadable hash twice - while the debug
        source name, the only human-meaningful label, was folded into `name`
        with a fallback chain. The id is already unique, so the hash adds
        nothing; `source` is `null` when the capture carries no debug info
        rather than being papered over.
        """

        return {
            "sid": self._rid_number(shader_id),
            "source": self._entry_source_name(reflection),
            "entry": entry,
        }

    @staticmethod
    def _shader_source_name(reflection):
        try:
            if reflection:
                if reflection.debugInfo.entrySourceName:
                    return str(reflection.debugInfo.entrySourceName)
                if reflection.entryPoint:
                    return str(reflection.entryPoint)
        except Exception:
            pass
        return None

    def _shader_name(self, reflection, fallback, shader_id=None):
        return self._resource_display_name(shader_id) or self._shader_source_name(reflection) or fallback

    def _shader_info(self, reflection, shader_id, entry=None):
        sid = str(shader_id)
        resource_name = self._resource_display_name(shader_id)
        source_name = self._shader_source_name(reflection)

        info = {
            "sid": sid,
            "name": resource_name or source_name or sid,
        }
        if resource_name:
            info["resource_name"] = resource_name
        if source_name:
            info["source_name"] = source_name
        if entry is not None:
            info["entry"] = entry
        return info

    @staticmethod
    def _safe_len(fn):
        try:
            return len(fn())
        except Exception:
            return 0

    def _shader_disasm(self, controller, pipe, stage_enum, reflection):
        try:
            targets = controller.GetDisassemblyTargets(True)
            if not targets:
                return {
                    "target": None,
                    "text": None,
                    "line_count": 0,
                    "error": "No disassembly targets available",
                }

            target = targets[0]
            try:
                pipe_obj = pipe.GetGraphicsPipelineObject()
            except Exception:
                pipe_obj = None
            try:
                if stage_enum == rd.ShaderStage.Compute:
                    pipe_obj = pipe.GetComputePipelineObject()
            except Exception:
                pass

            refl_obj = None
            try:
                refl_obj = reflection.reflection
            except Exception:
                refl_obj = reflection

            disasm = controller.DisassembleShader(pipe_obj, refl_obj, target)
            lines = [line for line in disasm.splitlines() if line.strip()]
            return {
                "target": target,
                "text": "\n".join(lines),
                "line_count": len(lines),
                "error": None,
            }
        except Exception as exc:
            return {
                "target": None,
                "text": None,
                "line_count": 0,
                "error": str(exc),
            }


class PipelineStateServiceMixin(ShaderSupportMixin):
    # -- inspect_pass: one event's whole pipeline state ---------------------

    @staticmethod
    def _enum_name(value):
        if value is None:
            return None
        return str(value).split(".")[-1]

    @staticmethod
    def _number(value):
        """Keep integers as integers: `1411`, not `1411.0`, twice the bytes."""

        try:
            number = float(value)
        except Exception:
            return value
        return int(number) if number.is_integer() else round(number, 6)

    def _resource_shape(self, rid, descriptor=None):
        """Type, format and size of one resource, the way the panel shows them.

        `format` is the storage format for a texture and the descriptor's
        element format for a buffer. That is the number a caller would
        otherwise spend a whole `inspect_texture_usage` round trip to learn, and
        the one that decides whether reading those bytes needs a gamma step.
        """

        texture = self.ctx.GetTexture(rid)
        if texture is not None:
            return {
                "type": self._enum_name(getattr(texture, "type", None)),
                "format": str(texture.format.Name()),
                "dims": [
                    int(texture.width),
                    int(texture.height),
                    int(texture.depth),
                    int(texture.arraysize),
                ],
            }

        if self.ctx.GetBuffer(rid) is not None:
            count = int(getattr(descriptor, "bufferStructCount", 0) or 0)
            fmt = None
            try:
                fmt = str(descriptor.format.Name()) if descriptor is not None else None
            except Exception as exc:
                self._warn_swallow("pipeline.pass.buffer_format", exc)
            return {
                "type": "StructuredBuffer[{}]".format(count) if count > 0 else "Buffer",
                "format": fmt,
                "dims": [0, 0, 0, count],
            }

        return {"type": None, "format": None, "dims": [0, 0, 0, 0]}

    def _binding_lists(self, pipe, stage, reflection):
        """What one stage bound, one entry per live slot.

        Empty categories are left out instead of emitted as `[]`: on a graphics
        event `uav` is normally unbound, and an absent key says "nothing bound"
        under the same rule the stage rows use for "not enabled".
        """

        lists = {}
        declared = {
            "srv": list(getattr(reflection, "readOnlyResources", []) or []),
            "uav": list(getattr(reflection, "readWriteResources", []) or []),
            "cbv": list(getattr(reflection, "constantBlocks", []) or []),
        }
        getters = (
            ("srv", "GetReadOnlyResources"),
            ("uav", "GetReadWriteResources"),
            ("cbv", "GetConstantBlocks"),
        )

        for key, getter in getters:
            try:
                items = getattr(pipe, getter)(stage, False)
            except Exception as exc:
                self._warn_swallow("pipeline.pass.bindings.{}".format(key), exc)
                continue

            entries = []
            for index, item in enumerate(items):
                rid = self._binding_resource_id(item)
                if rid is None:
                    continue
                location = binding_location(item, declared[key])
                slot = location["slot"]
                entry = {
                    "slot": int(slot) if slot is not None else int(index),
                    "rid": self._rid_number(rid),
                    "name": self._resource_display_name(rid),
                }
                if key != "cbv":
                    entry.update(self._resource_shape(rid, getattr(item, "descriptor", None)))
                entries.append(entry)

            if entries:
                lists[key] = entries

        return lists

    def _shading_rate(self, state):
        """VRS, only when it is not the neutral 1x1 / Passthrough / no image."""

        rate = [int(value) for value in (getattr(state, "baseShadingRate", None) or (1, 1))]
        combiners = [self._enum_name(value) for value in (getattr(state, "shadingRateCombiners", None) or ())]
        image = getattr(state, "shadingRateImage", None)
        # D3D12 hands these back as bare numbers, so "Passthrough"/"Keep" (both
        # 0) also arrive as "0"; comparing only against the enum name would make
        # every event look like it enabled VRS.
        neutral = ("Passthrough", "Keep", "0", None)
        if rate == [1, 1] and all(name in neutral for name in combiners) and not self._live_rid(image):
            return None

        shading = {"rate": rate}
        if any(name not in neutral for name in combiners):
            shading["combiner"] = combiners
        if self._live_rid(image):
            shading["image"] = self._rid_number(image)
        return shading

    def _viewport_list(self, items):
        entries = []
        for viewport in items or []:
            width = self._number(getattr(viewport, "width", 0))
            height = self._number(getattr(viewport, "height", 0))
            if not width or not height or width <= 0 or height <= 0:
                continue
            entries.append(
                [
                    self._number(viewport.x),
                    self._number(viewport.y),
                    width,
                    height,
                    self._number(viewport.minDepth),
                    self._number(viewport.maxDepth),
                ]
            )
        return entries

    @staticmethod
    def _scissor_list(items):
        entries = []
        for scissor in items or []:
            width = int(getattr(scissor, "width", 0) or 0)
            height = int(getattr(scissor, "height", 0) or 0)
            if width <= 0 or height <= 0:
                continue
            entries.append([int(scissor.x), int(scissor.y), width, height])
        return entries

    def _generic_viewports(self, pipe):
        """`GetViewport(i)` always answers four, the tail being `0x0` fill."""

        items = []
        for index in range(4):
            try:
                items.append(pipe.GetViewport(index))
            except Exception:
                break
        return self._viewport_list(items)

    def _generic_scissors(self, pipe):
        items = []
        for index in range(4):
            try:
                items.append(pipe.GetScissor(index))
            except Exception:
                break
        return self._scissor_list(items)

    def _read_raster(self, controller, pipe, packet):
        """Rasterizer state, generic first and API-specific detail after.

        The generic `GetRasterState()` carries fill/cull/front-CCW and nothing
        else; depth clip, sample mask and VRS live in the API-specific block.
        Fields one API cannot express are simply absent - writing `null` there
        would claim "off" where the honest answer is "this API has no such
        switch", which is the mistake the `blend` three-state exists to avoid.
        """

        rast = {}
        try:
            state = pipe.GetRasterState()
            rast["fill"] = self._enum_name(getattr(state, "fillMode", None))
            rast["cull"] = self._enum_name(getattr(state, "cullMode", None))
            rast["front_ccw"] = bool(getattr(state, "frontCCW", False))
        except Exception as exc:
            self._warn_swallow("pipeline.pass.raster_state", exc)

        try:
            d3d12 = controller.GetD3D12PipelineState()
        except Exception as exc:
            self._warn_swallow("pipeline.pass.d3d12_state", exc)
            d3d12 = None

        viewports, scissors = [], []
        if d3d12 is not None:
            try:
                rasterizer = d3d12.rasterizer
                state = rasterizer.state
                rast.setdefault("fill", self._enum_name(getattr(state, "fillMode", None)))
                rast.setdefault("cull", self._enum_name(getattr(state, "cullMode", None)))
                rast.setdefault("front_ccw", bool(getattr(state, "frontCCW", False)))
                rast["depth_clip"] = bool(state.depthClip)
                rast["sample_mask"] = "0x{:X}".format(int(getattr(rasterizer, "sampleMask", 0) or 0))

                bias = [
                    self._number(getattr(state, "depthBias", 0)),
                    self._number(getattr(state, "depthBiasClamp", 0)),
                    self._number(getattr(state, "slopeScaledDepthBias", 0)),
                ]
                if any(bias):
                    rast["bias"] = bias

                line = self._enum_name(getattr(state, "lineRasterMode", None))
                if line and line not in ("Default", "Rectangular", "RectangularD3D"):
                    rast["line"] = line

                conservative = self._enum_name(getattr(state, "conservativeRasterization", None))
                if conservative and conservative not in ("None", "Disabled"):
                    rast["conservative"] = conservative

                forced = int(getattr(state, "forcedSampleCount", 0) or 0)
                if forced:
                    rast["forced_samples"] = forced

                shading = self._shading_rate(state)
                if shading is not None:
                    rast["shading"] = shading

                viewports = self._viewport_list(getattr(rasterizer, "viewports", None))
                scissors = self._scissor_list(getattr(rasterizer, "scissors", None))
            except Exception as exc:
                self._warn_swallow("pipeline.pass.d3d12_rasterizer", exc)

        packet["rast"] = rast or None
        packet["viewport"] = viewports or self._generic_viewports(pipe)
        packet["scissor"] = scissors or self._generic_scissors(pipe)

    def _read_outputs(self, pipe, action, packet):
        """Render targets and depth, keyed by their real MRT slot.

        `action.outputs` is sparse: a null target leaves its slot empty, so the
        index is the MRT number and must not be compacted. The fallback to
        `GetOutputTargets()` only runs when the action lists nothing, which is
        what a capture without output metadata looks like.
        """

        outputs = list(getattr(action, "outputs", []) or [])
        if not any(self._live_rid(rid) for rid in outputs):
            try:
                outputs = [getattr(target, "resource", None) for target in pipe.GetOutputTargets()]
            except Exception as exc:
                self._warn_swallow("pipeline.pass.output_targets", exc)
                outputs = []

        targets = []
        for slot, rid in enumerate(outputs):
            if not self._live_rid(rid):
                continue
            entry = {
                "slot": slot,
                "rid": self._rid_number(rid),
                "name": self._resource_display_name(rid),
            }
            entry.update(self._resource_shape(rid))
            targets.append(entry)
        packet["rt"] = targets

        depth = getattr(action, "depthOut", None)
        if not self._live_rid(depth):
            try:
                depth = getattr(pipe.GetDepthTarget(), "resource", None)
            except Exception as exc:
                self._warn_swallow("pipeline.pass.depth_target", exc)
                depth = None
        if self._live_rid(depth):
            entry = {"rid": self._rid_number(depth), "name": self._resource_display_name(depth)}
            entry.update(self._resource_shape(depth))
            packet["ds"] = entry

    def _read_blend(self, pipe, packet):
        """Per-target blend, compressed to the slots that deviate from default.

        `GetColorBlends()` always answers eight entries on D3D12 (the API has
        eight RT slots) whatever the event writes, and a five-target pass leaves
        the last three as filler defaults - so the list is cut to the targets
        this event actually has. Only deviating fields are written: a pass that
        merely turns blending on is `{"slot": 0, "enabled": true}` rather than
        Ten/One/Zero/Add restated five times.
        """

        try:
            blends = list(pipe.GetColorBlends())
        except Exception as exc:
            self._warn_swallow("pipeline.pass.color_blends", exc)
            return

        candidates = blends[: len(packet["rt"])] if packet["rt"] else []
        deviations = []
        for slot, blend in enumerate(candidates):
            entry = {"slot": slot}
            color = [
                self._enum_name(getattr(blend.colorBlend, "source", None)),
                self._enum_name(getattr(blend.colorBlend, "destination", None)),
                self._enum_name(getattr(blend.colorBlend, "operation", None)),
            ]
            alpha = [
                self._enum_name(getattr(blend.alphaBlend, "source", None)),
                self._enum_name(getattr(blend.alphaBlend, "destination", None)),
                self._enum_name(getattr(blend.alphaBlend, "operation", None)),
            ]
            if bool(getattr(blend, "enabled", False)):
                entry["enabled"] = True
            if color != ["One", "Zero", "Add"]:
                entry["col"] = color
            if alpha != ["One", "Zero", "Add"]:
                entry["alpha"] = alpha
            mask = int(getattr(blend, "writeMask", 0) or 0)
            if mask != 0xF:
                entry["mask"] = mask
            if bool(getattr(blend, "logicOperationEnabled", False)):
                entry["logic"] = self._enum_name(getattr(blend, "logicOperation", None))
            if len(entry) > 1:
                deviations.append(entry)

        packet["blend"] = deviations or "default"

    def _read_blend_flags(self, controller, packet):
        """Alpha-to-coverage and independent blend, which sit above per-target."""

        try:
            d3d12 = controller.GetD3D12PipelineState()
            blend_state = d3d12.outputMerger.blendState if d3d12 is not None else None
        except Exception as exc:
            self._warn_swallow("pipeline.pass.blend_state", exc)
            return
        if blend_state is None:
            return
        if bool(getattr(blend_state, "alphaToCoverage", False)):
            packet["blend_extra"]["alpha_to_coverage"] = True
        if not bool(getattr(blend_state, "independentBlend", True)):
            packet["blend_extra"]["independent"] = False

    def _pass_pipeline(self, eid, kind, action):
        """Everything `inspect_pass` needs, from one binding of one event.

        Samplers are deliberately absent: a sampler's slot is a separate
        numbering from a resource's, so two lists printed side by side invite
        the reader to believe they pair up. They pair up in the shader code,
        which is where `inspect_shader` reads the descriptors.
        """

        graphics = kind == "draw"
        packet = {
            "topo": None,
            "stages": {},
            "rast": None,
            "viewport": [],
            "scissor": [],
            "rt": [],
            "ds": None,
            "blend": None,
            "blend_extra": {},
        }

        def collect(controller):
            controller.SetFrameEvent(eid, True)
            pipe = controller.GetPipelineState()

            if graphics:
                # `GetIAState()` answers an empty topology on D3D12; the generic
                # `GetPrimitiveTopology()` is the one that carries it.
                try:
                    topo = self._enum_name(pipe.GetPrimitiveTopology())
                    if topo in (None, "Unknown", "None"):
                        topo = self._enum_name(getattr(pipe.GetIAState(), "topology", None))
                    packet["topo"] = None if topo in (None, "Unknown", "None") else topo
                except Exception as exc:
                    self._warn_swallow("pipeline.pass.ia_state", exc)

            stage_specs = (
                (("vs", rd.ShaderStage.Vertex), ("ps", rd.ShaderStage.Pixel))
                if graphics
                else (("cs", rd.ShaderStage.Compute),)
            )
            for short, stage in stage_specs:
                try:
                    shader = pipe.GetShader(stage)
                except Exception:
                    continue
                if not self._live_rid(shader):
                    continue
                try:
                    reflection = pipe.GetShaderReflection(stage)
                except Exception as exc:
                    self._warn_swallow("pipeline.pass.shader_reflection", exc)
                    reflection = None
                packet["stages"][short] = {
                    "sid": self._rid_number(shader),
                    "bind": self._binding_lists(pipe, stage, reflection),
                }

            if not graphics:
                return

            self._read_raster(controller, pipe, packet)
            self._read_outputs(pipe, action, packet)
            self._read_blend(pipe, packet)
            self._read_blend_flags(controller, packet)

        self.ctx.Replay().BlockInvoke(collect)
        return packet

    def inspect_pipeline_state(self, params):
        if not self.ctx.IsCaptureLoaded():
            return self._no_capture()

        eid = params.get("eid")
        if eid is None:
            return {
                "ok": False,
                "mode": "summary",
                "data": None,
                "err": {"code": "missing_event_id", "msg": "eid is required"},
                "meta": {"cap": "active", "truncated": False},
            }

        eid = int(eid)
        result = {
            "eid": eid,
            "api": str(self.ctx.APIProps().pipelineType),
            "ia": {},
            "sh": {},
            "res": {
                "srv": 0,
                "uav": 0,
                "cbv": 0,
                "smp": 0,
                "rt": 0,
                "ds": 0,
            },
        }
        action = self.ctx.GetAction(eid)
        action_type = self._action_type(action) if action is not None else "action"
        include_compute = action_type == "dispatch"
        include_graphics = action_type != "dispatch"

        def collect(controller):
            controller.SetFrameEvent(eid, True)
            pipe = controller.GetPipelineState()

            try:
                # `GetIAState().topology` is empty on D3D12 - the generic
                # accessor is the one that carries it.
                topo = self._enum_name(pipe.GetPrimitiveTopology())
                if topo in (None, "Unknown", "None"):
                    topo = self._enum_name(getattr(pipe.GetIAState(), "topology", None))
                if topo not in (None, "Unknown", "None"):
                    result["ia"] = {"topo": topo}
            except Exception as exc:
                self._warn_swallow("pipeline.inspect.ia_state", exc)

            stage_names = [
                ("vs", rd.ShaderStage.Vertex),
                ("hs", rd.ShaderStage.Hull),
                ("ds", rd.ShaderStage.Domain),
                ("gs", rd.ShaderStage.Geometry),
                ("ps", rd.ShaderStage.Pixel),
                ("cs", rd.ShaderStage.Compute),
            ]

            for short, stage_enum in stage_names:
                if short == "cs" and not include_compute:
                    continue
                if short != "cs" and not include_graphics:
                    continue
                try:
                    shader = pipe.GetShader(stage_enum)
                except Exception:
                    continue
                try:
                    shader_str = str(shader)
                    if shader_str and "Null" not in shader_str and shader_str != "ResourceId::0":
                        entry = pipe.GetShaderEntryPoint(stage_enum)
                        refl = pipe.GetShaderReflection(stage_enum)
                        result["sh"][short] = self._shader_info(refl, shader, entry)

                        try:
                            result["res"]["srv"] += len(pipe.GetReadOnlyResources(stage_enum, False))
                        except Exception as exc:
                            self._warn_swallow("pipeline.inspect.read_only_resources", exc)
                        try:
                            result["res"]["uav"] += len(pipe.GetReadWriteResources(stage_enum, False))
                        except Exception as exc:
                            self._warn_swallow("pipeline.inspect.read_write_resources", exc)
                        try:
                            result["res"]["cbv"] += len(pipe.GetConstantBlocks(stage_enum, False))
                        except Exception as exc:
                            self._warn_swallow("pipeline.inspect.constant_blocks", exc)
                        try:
                            result["res"]["smp"] += len(pipe.GetSamplers(stage_enum, False))
                        except Exception as exc:
                            self._warn_swallow("pipeline.inspect.samplers", exc)
                except Exception:
                    continue

            try:
                om = pipe.GetOutputMerger()
                if om:
                    try:
                        result["res"]["rt"] = len(
                            [rt for rt in om.renderTargets if str(rt.resourceId) != "ResourceId::Null"]
                        )
                    except Exception as exc:
                        self._warn_swallow("pipeline.inspect.output_merger.render_targets", exc)
                    try:
                        if str(om.depthTarget.resourceId) != "ResourceId::Null":
                            result["res"]["ds"] = 1
                    except Exception as exc:
                        self._warn_swallow("pipeline.inspect.output_merger.depth_target", exc)
            except Exception as exc:
                self._warn_swallow("pipeline.inspect.output_merger", exc)

        self.ctx.Replay().BlockInvoke(collect)

        return {
            "ok": True,
            "mode": "summary",
            "data": result,
            "err": None,
            "meta": {"cap": "active", "truncated": False},
        }
