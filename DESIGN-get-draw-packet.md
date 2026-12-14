# inspect_pass 设计稿

工具名：`inspect_pass`（bridge 方法与 MCP 工具同名；旧名 `get_draw_packet`，文件名仍沿用 `DESIGN-get-draw-packet.md`）。

状态：已实现 v1.0 · 2026-12-14 · **改名 `inspect_pass`，只接受 draw/dispatch；单一形态，无 `detail`；`hs`/`ds`/`gs` 永不出现；`counts` 并入 `args`；stage 行内只有 `sid` + `bind`；`bind` 的空类不出现；`om` 带 `type/format/dims` + `blend` 三态；`rs` 带 `rast`/`viewport`/`scissor`；`rid`/`sid` 用数字；`cbv` 只给 `slot/rid/name`** · MVP 已在本机 `Nanite.rdc`（D3D12，UE 编辑器视口）实测

> v1.0：按本稿实现完成，真机复核后补了三处实现事实（§4.13 末）。实测：UE base pass draw 3.1 KB、半透明 draw 1.8 KB、dispatch 0.7 KB。
>
> v0.17 变更（撤回 v0.12）：`bind` 里**空的一类不再写成 `[]`**，直接不出现——`"srv": [], "uav": [], "smp": []` 这种占位全删，跟 stage 行“不出现=未启用”统一。
>
> v0.16 变更：工具改名 `inspect_pass`（对齐 `inspect_shader`/`inspect_texture_usage` 家族），并在入口先判 `eid` 的 `type`——不是 `draw`/`dispatch` 就 `not_draw_or_dispatch` 直接返回，不跑 replay、不给空壳（§4.0）。
>
> v0.15 变更：`rs` 从无 payload 变成 `rast` + `viewport` + `scissor`（§4.8）。`viewport` 是本工具唯一的“渲染面积”来源（截图 `1411×713` 不是 RT 分辨率）。`rs` 不套 `blend` 的 `"default"` 省略——rasterizer 没有语义默认，要省就得维护 API 默认表。
>
> v0.14 变更：`om` 新增 `blend`，三态——`"default"`（读到且全默认）/ 偏离 slot 的数组 / `null`（读不到）。常态 +20 B，且**禁止用“值全 0”当作默认的判据**。
>
> v0.13 变更：`om` 不再是 `rt: ["名字"]` —— 每条 RT 与 `ds` 都是 `{slot, rid, name, type, format, dims}`（§4.6），与 `srv`/`uav` 同形制，这样 GBuffer 的格式与深度格式不用再跑 `inspect_texture_usage` 才知道。体积 2.0 → 约 2.6 KB。
>
> v0.12 变更（修订 v0.8 的误读）：**`bind` 的四类键 `srv`/`uav`/`smp`/`cbv` 恒在**，没绑就是空数组 `[]`。v0.8 把这句话套到 `dims` 的四个位置上，是错的；`dims` 只是定长四元组，缺维照旧写 `0`。
>
> v0.11 变更：stage 行里的 `shader: {sid, source, entry}` 拍平成单个 `sid`——`source`（源文件名）与 `entry`（入口名）只在 dump shader 时才有意义，归 `inspect_shader` / `get_shader_code`，不进每个 draw 的返回值。
>
> v0.10 变更：`cbv` 裁到 `{slot, rid, name}`——`offset`/`size`/`vars`/`need`/`dims` 全删（签名与范围归 `inspect_shader`，变量值归 `inspect_cbuffer_values`）。`dims` 随之只属于 `srv`/`uav`，`smp` 也不再有空的 `dims: []`。
>
> v0.9 变更：`rid` 与 `shader.sid` 从 `"ResourceId::72290"` 改成数字 `72290`——`ResourceId` 就是个 uint64 计数器，那 12 个字符零信息，ps 的 7 条省 84 B。**代价是输入侧必须归一化**（见 §4.5）：现在的 `read_buffer`/`debug_save_texture`/`inspect_texture_usage` 按 `str(rid)` 认参数，数字传进去会 `resource_not_found`。
>
> v0.8 变更：`srv`/`uav` 的 `dims` 定形为定长四元组（缺维写 `0`）。
>
> v0.7 变更：`srv`/`uav` 每条新增 `dims: [width, height, depth, array_size]`——面板那四列合成一个有序数组（四个键名比一个数组贵三倍字节）。
>
> v0.6 变更：`vs`/`ps`/`cs` 行内新增 `bind`——把 Pipeline State 面板的 Resources / UAVs / Samplers / Constant Buffers 四张表搬进 stage 行，每项带 `slot` 与 `rid`（§4.5）。顶层 `bind: {srv,uav,cbv,smp}` 的四个计数随之删除（`sum(len())` 即可得）。体积代价：~870 B → 约 2.3 KB。
>
> v0.5 变更：新增 `args`——事件浏览器展开行里那组调用参数（`IndexCountPerInstance`/`InstanceCount`/`StartIndexLocation`/`BaseVertexLocation`/`StartInstanceLocation`）。`counts` 的两个数就是其中两项，故合并，不并存。见 §4.4。
>
> v0.4 变更：`hs`/`ds`/`gs` 从 `pipeline_state` 的键集合里彻底移出——不占位、不因绑定而出现，连示意里的空壳行都不画。顺序表固化为 `ia, vs, rs, ps, om, cs`。
>
> v0.3 变更：取消 `detail="full"`，本工具只有一种返回形状。两档模型作废，原来 `full` 的内容按各自的归属分散到其它工具或直接删掉。**代码尚未改动。**

## 4. 字段

字段名对齐编辑器面板：**`pipeline_state`**，子项统一叫 **`stage`**（`stages` 只应作为复数英文词出现在散文里，不作为键）。

### 4.0 入口检查：只接受 `draw` / `dispatch`

`inspect_pass(eid)` 第一件事是 `ctx.GetAction(eid)` 判 `type`，不进 replay：

| 情况 | 返回 |
|---|---|
| `eid` 缺失 | `err.code = "missing_event_id"` |
| `eid` 找不到 action | `err.code = "bad_event"` |
| `type` 不是 `draw`/`dispatch`（`copy`/`clear`/`resolve`/`marker`/`action`） | `err.code = "not_draw_or_dispatch"`，`err.msg` 带上实际 type，`data = null` |
| `draw` / `dispatch` | 往下走 §4.1 起 |

为什么先挡：这个形状里的 `pipeline_state`/`bind`/`rast`/`om.blend` 只在 draw/dispatch 上有意义。对 marker 或 copy 硬跑一遍，会返回 `{"pipeline_state": [], "bind": {...全 []}}` 这种空壳——它和“这个事件确实什么都没绑”在 JSON 里长得一样，正属于“看起来查了其实没查”。明确报错更便宜，也更诚实。

连带效果：`type = marker` 的节点只能走 `list_marker_tree`（树与区间）和 `get_pass_packet`（子树聚合），那本来就是它们该走的入口；`inspect_pass` 不再兼职“marker 也能查”。

### 4.1 字段形状（示意）

这里画的是**可能出现的全部 6 个键**（`ia, vs, rs, ps, om, cs`）；真实响应只列激活项（§4.2），所以没有 `active` 字段。`hs`/`ds`/`gs` 不在这个集合里——它们**永不出现**，连占位都没有（§4.3）。

```json
{
  "eid": 3120,
  "type": "draw",
  "pipeline": "graphics",
  "pass": "MI_ProcGrid SM_Template_Map_Floor (1 instances)",
  "args": {
    "call": "DrawIndexedInstanced",
    "index_count": 288,
    "instance_count": 1,
    "start_index": 0,
    "base_vertex": 0,
    "start_instance": 0
  },
  "pipeline_state": [
    { "stage": "ia" },
    { "stage": "vs",
      "sid": 72264,
      "bind": {
        "cbv": [ { "slot": 0, "rid": 877, "name": "chuffer0" } ]
      } },
    { "stage": "rs",
      "rast": { "fill": "Solid", "cull": "Back", "front_ccw": true, "depth_clip": true, "sample_mask": "FFFFFFFF", "line_aa": "Quadrilateral" },
      "viewport": [ [0, 0, 1411, 713, 0, 1] ],
      "scissor":  [ [0, 0, 1411, 713] ] },
    { "stage": "ps",
      "sid": 72265,
      "bind": {
        "srv": [
          { "slot": 0, "rid": 72290, "name": "gSceneTextures", "type": "Texture2DArray", "format": "R10G10B10A2_UNORM", "dims": [2048, 2048, 1, 1] },
          { "slot": 1, "rid": 72291, "name": "tSceneColor",   "type": "Texture2D",      "format": "R11G11B10_UNORM",   "dims": [2048, 2048, 1, 1] }
        ],
        "cbv": [ { "slot": 0, "rid": 880, "name": "chuffer0" } ]
      } },
    { "stage": "om",
      "rt": [
        { "slot": 0, "rid": 71001, "name": "SceneColor", "type": "Texture2D", "format": "R11G11B10_FLOAT",          "dims": [1704, 864, 1, 1] },
        { "slot": 1, "rid": 71002, "name": "GBufferA",   "type": "Texture2D", "format": "B10G11R11_UFLOAT_PACK32", "dims": [1704, 864, 1, 1] },
        { "slot": 2, "rid": 71003, "name": "GBufferB",   "type": "Texture2D", "format": "RGB10A2_UNORM",           "dims": [1704, 864, 1, 1] },
        { "slot": 3, "rid": 71004, "name": "GBufferC",   "type": "Texture2D", "format": "R8G8B8A8_SRGB",           "dims": [1704, 864, 1, 1] },
        { "slot": 4, "rid": 71005, "name": "GBufferD",   "type": "Texture2D", "format": "R8G8B8A8_SRGB",           "dims": [1704, 864, 1, 1] }
      ],
      "ds": { "rid": 71100, "name": "SceneDepthZ", "type": "Texture2D", "format": "D32S8", "dims": [1704, 864, 1, 1] },
      "blend": "default" },
    { "stage": "cs" }
  ]
}
```

### 4.2 实际返回（同一 eid）

只保留激活项——`ia`、`vs`、`rs`、`ps`、`om`；`cs` 在图形事件里没启用，所以**不出现**：

```json
{
  "eid": 3120,
  "type": "draw",
  "pipeline": "graphics",
  "pass": "MI_ProcGrid SM_Template_Map_Floor (1 instances)",
  "args": {
    "call": "DrawIndexedInstanced",
    "index_count": 288,
    "instance_count": 1,
    "start_index": 0,
    "base_vertex": 0,
    "start_instance": 0
  },
  "pipeline_state": [
    { "stage": "ia" },
    { "stage": "vs",
      "sid": 72264,
      "bind": {
        "cbv": [ { "slot": 0, "rid": 877, "name": "chuffer0" } ]
      } },
    { "stage": "rs",
      "rast": { "fill": "Solid", "cull": "Back", "front_ccw": true, "depth_clip": true, "sample_mask": "FFFFFFFF", "line_aa": "Quadrilateral" },
      "viewport": [ [0, 0, 1411, 713, 0, 1] ],
      "scissor":  [ [0, 0, 1411, 713] ] },
    { "stage": "ps",
      "sid": 72265,
      "bind": {
        "srv": [
          { "slot": 0, "rid": 72290, "name": "gSceneTextures", "type": "Texture2DArray", "format": "R10G10B10A2_UNORM", "dims": [2048, 2048, 1, 1] },
          { "slot": 1, "rid": 72291, "name": "tSceneColor",   "type": "Texture2D",      "format": "R11G11B10_UNORM",   "dims": [2048, 2048, 1, 1] }
        ],
        "cbv": [ { "slot": 0, "rid": 880, "name": "chuffer0" } ]
      } },
    { "stage": "om",
      "rt": [
        { "slot": 0, "rid": 71001, "name": "SceneColor", "type": "Texture2D", "format": "R11G11B10_FLOAT",          "dims": [1704, 864, 1, 1] },
        { "slot": 1, "rid": 71002, "name": "GBufferA",   "type": "Texture2D", "format": "B10G11R11_UFLOAT_PACK32", "dims": [1704, 864, 1, 1] },
        { "slot": 2, "rid": 71003, "name": "GBufferB",   "type": "Texture2D", "format": "RGB10A2_UNORM",           "dims": [1704, 864, 1, 1] },
        { "slot": 3, "rid": 71004, "name": "GBufferC",   "type": "Texture2D", "format": "R8G8B8A8_SRGB",           "dims": [1704, 864, 1, 1] },
        { "slot": 4, "rid": 71005, "name": "GBufferD",   "type": "Texture2D", "format": "R8G8B8A8_SRGB",           "dims": [1704, 864, 1, 1] }
      ],
      "ds": { "rid": 71100, "name": "SceneDepthZ", "type": "Texture2D", "format": "D32S8", "dims": [1704, 864, 1, 1] } }
  ]
}
```

一处与线上响应不同，写在这里以免当成规格：线上 `data` 还带 `name`（`ID3D12GraphicsCommandList::DrawIndexedInstanced()` 全名），你的样例里没有——它现在和 `args.call` 完全重复，建议删（§4.4）。信封层 `meta` 只有 `cap`/`truncated`，不再有 `hint`（§4.12）。体积（实测）：UE base pass 的 draw（5 RT + 深度 + vs/ps 各 5 SRV + 6 cbv）**3.1 KB**；同一 capture 的半透明 draw **1.8 KB**；dispatch **0.7 KB**。整个 packet 仍在旧 `full`（15.8 KB）的 1/5，`res` 去重杠杆没有启用。

| 字段                 | 内容                             | 说明                                                           |
| ------------------ | ------------------------------ | ------------------------------------------------------------ |
| `eid` / `type`     | 标识与分类                          | 只有 `draw`/`dispatch` 能走到这里，其余在 §4.0 挡掉 |
| `pipeline`         | `graphics` / `compute`            | 管线类型，与 `pipeline_state` 不是一回事、也不冲突（不同键）；graphics 不会有 `cs`，compute 只有 `cs` |
| `pass`             | **父 eid 的 marker 的 label**（字符串；无父 marker 时 `null`） | 与 `find_events` 行的 `parent_eid` 是同一个节点，取值同 `name`。**不升级成对象**：eid 就在 `find_events` 行上（`parent_eid`），区间用 `list_marker_tree`，没有为了省一次往返再包一层 |
| `args`             | 这次调用自己的参数（§4.4）               | 取代旧 `counts`；来源是事件 chunk，不是 action 元数据                        |
| `pipeline_state[]` | **只含激活项**，flow 顺序，每项一个 `stage` | 见 §4.3                                                       |
| `bind`             | **每个 shader stage 行内**：`srv`/`uav`/`cbv` 清单（§4.5） | 取代旧的顶层四项计数；sampler 归 shader dump（§4.10） |

### 4.3 规则

- **只列激活的 stage，没有 `active` 字段。** 不出现 = 这个事件没用它。此前顾虑的“缺失会被读成没查”不成立：本工具只做一次检查，凡是能查到的都已列出，缺失只可能是未启用。
- **`hs`/`ds`/`gs` 不是要项。** 不在 `pipeline_state` 的键集合里，不占位、不因绑定而出现。这个字段表达的是 UE5 主路径那 6 个 stage，不是 RenderDoc 的全部 shader stage。
- **顺序恒为** `ia, vs, rs, ps, om, cs`，与实际 flow 一致（引擎里没有 hull/domain/geometry 这三跳）。
- **`pass` 是父 eid 的 marker**：`find_events` 每行都带 `parent_eid`，它必定指向包住这个 draw 的那个 marker 节点（有 children、无操作 flag）；`pass` 就是这个节点的 **label**，取值规则与 `find_events` 的 `name` 完全一致（`customName` 优先，否则 `GetName()`）。只取**最近一层**，不拼路径、不带区间、不带 `stats`——全路径是 `list_marker_tree` 的活，区间用 `parent_eid` 去查。**原文照抄，不做加工**：`(1 instances)` 这类括号是 UE 自己起名时就在里面，不是我们统计出来的。根层事件没有父 marker，`pass` 为 `null`。label 会重名（同一 pass 名可在不同帧段出现多次），所以定位始终用 eid，不要用字符串匹配。
- 各项 payload：`ia` → 可选 `topo`；`vs`/`ps`/`cs` → `sid`（shader 资源 id）+ `bind`（§4.5，`srv`/`uav`/`cbv`）；`rs` → `rast`/`viewport`/`scissor`（§4.8）；`om` → `rt[]` 与 `ds`，每条都是 `{slot, rid, name, type, format, dims}`（§4.6），外加 `blend`（§4.7）。
- **stage 只给 shader 的 `sid`，不给 `source`/`entry`/代码**：`source`（`debugInfo.entrySourceName`，UE 里是 `Main` / `MainPS` 这种）和 `entry`（HLSL 入口名，UE 里恒 `main`）只有 dump shader 时才有意义——`inspect_shader(eid, stage)` 与 `get_shader_code` 会带上。放在每个 draw 的 stage 行里就是两段几乎恒定的字符串，纯占字节且会被读成“这里有源码信息”。签名、反汇编、cbuffer 变量值同样点名那两个工具与 `inspect_cbuffer_values`。
- **`om.rt` / `om.ds` 与 `srv`/`uav` 同一形制**：带 `rid`、`type`、`format`、`dims`（§4.6）。有 `rid` 就能直接 `debug_save_texture(rid=…)` 或 `inspect_texture_usage(rid=…)`，不用绕 `save_event_output_texture` 的槽位。
- `rs`/`om` 是否被旁路无法从本工具判断（受限 API 下没有固定功能状态），只要事件是 `draw` 就给；这是已知的表达力上限。
- **代价要说清**：真遇到绑了 hull/domain/geometry 的 capture（UE5 里罕见，但不是不可能），`pipeline_state` 会静默少一行。识别方式：`bind` 里某条 srv 的名字像细分/几何输入，或直接 `inspect_shader(eid, "hs")` 探一下。这是“不表达这三项”的必付成本，不是实现遗漏。

### 4.4 `args`：这次调用自己的参数

就是事件浏览器里展开 `3120 DrawIndexedInstanced(288, 1)` 后那几行。旧 `counts: {idx, inst}` 只是其中两项，所以合并成一个 `args`，同一事实不写两遍。

```json
"args": {
  "call": "DrawIndexedInstanced",
  "index_count": 288,
  "instance_count": 1,
  "start_index": 0,
  "base_vertex": 0,
  "start_instance": 0
}
```

- **来源**：事件所在 chunk 的参数子项——`SetFrameEvent(eid)` 之后从结构化文件里取 eventId 匹配的那条，读它的 children。**不是** `ActionDescription.numIndices`/`numInstances`（那只是 `index_count`/`instance_count` 两个数，拿不到偏移）。
- **去掉 `pCommandList`**：同一命令列表里每个 draw 都一样，且是 ResourceId 字符串，纯噪声。截图里 6 行，我们只留下面 5 行。
- **零值照留**：`start_index`/`base_vertex`/`start_instance` 全 0 也写出来。偏移是调试参数（`base_vertex != 0` 往往意味着 merged mesh 或 instance 复用），省略就得让调用方去猜“是 0 还是没查”。
- **名字归一**：`IndexCountPerInstance` → `index_count`，`StartIndexLocation` → `start_index`……用引擎中立名，D3D11/GL/Vulkan 同一概念落到同一键，换 API 不换字段名。`call` 用短方法名（`action.GetName()` 既带接口前缀又带 `(288, 1)`，两截都剪掉），与 `args` 配对后线上那个全名 `name` 纯属重复，该删。
- **dispatch 同形状**：`{"call": "Dispatch", "thread_groups": [8, 8, 1]}`。间接 dispatch 没有固定组数，`"thread_groups": null` + `"indirect": true`，真实组数去 `read_buffer` 读参数缓冲。
- **其它 type**：`copy`/`clear`/`resolve`/`action` 没有计数型参数，`args` 只含 `{call}`——此时它退化成一个类型标签，但仍保留：调用方靠它区分 `CopyBufferRegion` 与 `ResolveSubresource`，比宽泛的 `type` 细一档。
- **体积**：一次 draw 的 `args` 约 120 B（比旧 `counts` 多约 90 B）。连同 §4.5 的 `bind`、§4.6 的 `om` 明细与 §4.8 的 `rs`，单次 draw packet 预计 **约 2.6 KB**，见 §4.5 最后一条。

### 4.5 `bind`：每个 shader stage 绑了什么

对应 Pipeline State 面板下半截的 **Resources / UAVs / Constant Buffers** 三张表。第四张 **Samplers** 不放这里——见 §4.10 末段：sampler 是“修饰符”，离开 shader 代码就不知道它盖的是哪张贴图。花圈那几列里，我们只搬 Name（含 rid）/ Type / Format / Binding（Byte Range 与 Size 归 `inspect_shader`，Addressing/Filter 随 sampler 归 shader dump）；其中 **`rid` 必须带上**——面板里的 Name 会重名也可能被截断，没有 rid 就调不动 `read_buffer` / `debug_save_texture`。

```json
{ "stage": "ps",
  "sid": 72265,
  "bind": {
    "srv": [
      { "slot": 0, "rid": 72290, "name": "gSceneTextures", "type": "Texture2DArray", "format": "R10G10B10A2_UNORM", "dims": [2048, 2048, 1, 1] },
      { "slot": 1, "rid": 72301, "name": "tPrimitiveData", "type": "StructuredBuffer[1200]", "format": "SF_VFloat_PrimitiveData", "dims": [0, 0, 0, 1200] }
    ],
    "uav": [ { "slot": 0, "rid": 73310, "name": "rwDepth", "type": "Texture2D", "format": "R32_FLOAT", "dims": [1024, 1024, 1, 1] } ],
    "cbv": [
      { "slot": 0, "rid": 880, "name": "chuffer0" }
    ]
  } }
```

- **空的一类不出现**：`bind` 里只写非空的那几类，顺序固定 `srv, uav, cbv`。图形事件的 `bind` 通常只有 `srv`/`cbv` 两个键、`uav` 干脆没有——这是“没绑”，和 stage 行“不出现=未启用”同一条规则，不额外造一套空数组来占位。
- **但没有 `bind` 和 `bind` 为空是两回事**：`bind` 键整体缺失 = 这个 stage 没有任何绑定（`cs` 在图形事件里不出现时更简单，整个 stage 行都没有）；不要写 `"bind": {}`。
- **`slot` 就是面板 Binding 列**：`srv`/`uav` 取 `GetReadOnlyResources`/`GetReadWriteResources` 的下标，`cbv` 取 constant block 下标。`slot` 是“绑在哪”，`rid` 是“绑的谁”，两者都不省。
- **`rid`/`sid` 用数字 `72290`，不用 `"ResourceId::72290"`**：`ResourceId` 本身就是个 uint64 计数器，`ResourceId::` 这 12 个字符零信息。17 字符 → 5 字符，ps 那 7 条就省 84 B；stage 行的 `sid` 同理。代价在**输入侧**：`read_buffer` / `debug_save_texture` / `inspect_texture_usage` 现在都按 `str(rid) == rid_str` 认参数，必须在一处把入参归一成 `rd.ResourceId(int(v))` 并继续接受旧的 `"ResourceId::N"` 写法——这一个 helper 不做，数字方案就只是好看，拿去调下一个工具会 `resource_not_found`。精度不用担心：capture 里的 id 是百万级，远低于 2^53。
- **未绑的槽位不出现**，所以不需要 `0` / `null` 哨兵；`ResourceId::0` 那套判空在新形状里没有落点。
- **`srv`/`uav` 的 `name`/`type`/`format` 是资源属性**，不是绑定属性：同一资源绑到 vs 和 ps 会写两遍（约 +50 B/处）。若总量压不住，把它们提到顶层 `res: {<rid>: {name, type, format}}` 按 rid 去重，行内只留 `{slot, rid}`——这是备用杠杆（预计省 30%，回到 ~1.6 KB），不是默认。
- **`cbv` 只有 `{slot, rid, name}` 三项**：`name` 是**绑定名**（`chuffer0`），不是 buffer 名（截图里 buffer 叫 `Resources Allocator Underlying Buffer`）。Byte Range / Size / “15 Variables, 6000 bytes needed, 6400 provided” 全部不给——签名与字节范围在 `inspect_shader`，变量值在 `inspect_cbuffer_values`；要原始字节就拿 `rid` 直接读整块 buffer。省下的是每条 cbv 约 55 B，换来的是“一个共享大 buffer 被切成多段”的信息不在本工具——那本来就该在 `inspect_shader` 的 cbuffer 列表里看。
- **`cbv` 不带 `dims`**：它没有那四列。
- **`dims` 只属于有尺寸的资源**（`srv`/`uav`）：定长四元组 `[width, height, depth, array_size]`，顺序与面板四列一致；该资源没有这一维就写 `0`（面板那格也是 0），buffer 即 `[0, 0, 0, 1200]`（`array_size` 是元素数），2D 贴图 `depth` 恒 `1`，单层贴图 `array_size` 也是 `1`（不是“层数 − 1”）。`cbv` 没有这四列，不带 `dims`。
- 不拆成四个带引号的键：四个键名比一个数组贵约三倍字节，而顺序固定、含义由位置决定，不会误读。
- **不搬**：最右的 Visible 勾选列（纯 view 状态，不是 capture 数据）、资源的内存标志（`SysMem`/`Dedicated`）、mip 数。要更细的尺寸/格式细节去 `inspect_shader` 或 `inspect_texture_usage`。
- **实现口径**：`inspect_pipeline_state` 现在已经在遍历这几类 API 并只取 `len()`；这里只是把同一个循环改成取清单，不需要新的 replay 逻辑。
- **体积**：本 capture 的 ps（5 SRV + 2 cbv）约 0.85 KB，vs 再加约 0.2 KB。叠加 §4.4 的 `args` 后单次 draw packet 从 ~870 B 涨到约 2.15 KB，`dims` 再加 ~110 B、cbv 裁掉 `offset/size/vars/need/dims` 省 ~110 B、`smp` 移出省 ~110 B、`rid` 数字形制省 ~84 B、`shader` 块拍平成 `sid` 省 ~100 B，再加 §4.6 的 `om` 明细 ~0.6 KB、§4.8 的 `rs` ~0.2 KB。**旧的 1.5 KB 目标作废**，现基准 **约 2.6 KB**，仍是旧 `full`（15.8 KB）的 1/6.1；再压就用上面的 `res` 去重杠杆（预计省 30%，回到 ~1.85 KB）。

### 4.6 `om`：Render Targets 与 Depth

对应面板上半截那张 **Render Targets** 表（Slot / Resource / Type / Width / Height / Depth / Array Size / Format），深度那行就是 `ds`。既然 `srv`/`uav` 给了 `type`/`format`/`dims`，输出目标不能只留个名字——否则“这个 GBuffer 是 UNORM 还是 SRGB、深度是 D32S8 还是 D24S8”就得再跑一趟 `inspect_texture_usage`。

```json
{ "stage": "om",
  "rt": [
    { "slot": 0, "rid": 71001, "name": "SceneColor", "type": "Texture2D", "format": "R11G11B10_FLOAT",          "dims": [1704, 864, 1, 1] },
    { "slot": 1, "rid": 71002, "name": "GBufferA",   "type": "Texture2D", "format": "B10G11R11_UFLOAT_PACK32", "dims": [1704, 864, 1, 1] },
    { "slot": 3, "rid": 71004, "name": "GBufferC",   "type": "Texture2D", "format": "R8G8B8A8_SRGB",           "dims": [1704, 864, 1, 1] }
  ],
  "ds": { "rid": 71100, "name": "SceneDepthZ", "type": "Texture2D", "format": "D32S8", "dims": [1704, 864, 1, 1] },
  "blend": "default" }
```

- **`dims` 与 `srv`/`uav` 完全同一形制**：`[width, height, depth, array_size]`，同一个取值函数，不要为 RT 另发明一套。`width/height` 是**资源尺寸**（`1704×864`），不是视口尺寸；`array_size` 是层数。
- **`format` 必须是面板 Format 列那个**（`SceneColor` = `R11G11B10_FLOAT`、`GBufferA` = `B10G11R11_UFLOAT_PACK32`、深度 = `D32S8`）。这决定读像素时怎么解释字节；用资源的存储格式替代会在 SRGB/UNORM 上差一个 gamma，属于会把调试结论带偏的错误。
- **`slot` 是 `action.outputs` 的下标，空槽跳过但 slot 保留原值**：上面例子里 slot 2 没写（那槽是 `ResourceId::Null`），slot 3 仍写 `3`。**不要按数组位置推槽位**——这点和 `srv` 不同，`srv` 的 slot 是 `GetReadOnlyResources` 的稠密下标，`om.rt` 是稀疏的。
- **`ds` 没有 `slot`**（面板里那行叫 `Depth`），其余字段与 `rt` 一致。
- **`type` 取 texture 的 `rd.TextureType`**，是资源本身的类型，不是 shader 里的声明类型（声明成 `Texture2D` 却绑 `Texture2DArray` 是常态，两处不要对比着读）。
- **`rt` 恒在**（可以是 `[]`——深度专用 pass 就是）；`ds` 缺失即这个事件没写深度。
- **体积**：om 从一行名字（~75 B）涨到 ~600 B（5 RT + ds），整个 packet 从 2.0 起算到此约 2.4 KB，再加 §4.8 的 `rs` 约 0.2 KB，合计 **约 2.6 KB**。同一 MRT 的尺寸几乎总相同，真要压就把 `dims` 提到 `om` 级共享（省 ~125 B），默认不启用。
- **实现**：`_output_names()` 现在只调 `GetResourceName(rid)`，需要再加 `ctx.GetTexture(rid)` 取 `width/height/depth/arraysize/format/type`；slot 与 rid 来自 `action.outputs`，`ds` 来自 `action.depthOut`。

### 4.7 `blend`：Target Blends（已真机验证）

三态，不要第四态：`"default"` / 偏离 slot 的数组 / `null`（读不到）。

**验证结果（D3D12，本机 `Nanite.rdc`）**：通用 `pipe.GetColorBlends()` 直接可用，返回 **8** 项；opaque（eid 3120）全 `One/Zero/Add` + `mask 0xF`，透明（eid 3677）slot 0 = `enabled / One/One/Add`、slot 1 也 enabled，与 D3D12-specific 的 `outputMerger.blendState.blends` 逐项一致。**不需要 API-specific 路径**，D3D12 那份只用作交叉验证。

**1. 全默认**（opaque pass 的常态）：

```json
"blend": "default"
```

**2. 有 RT 偏离**——只列偏离的槽：

```json
"blend": [
  { "slot": 0, "enabled": true, "col": ["One", "One", "Add"], "alpha": ["One", "One", "Add"] }
]
```

**3. 读不到**：

```json
"blend": null
```

- **`"default"` 是有定义的常量**：所有 RT `enabled=false`、`col`/`alpha` 都是 `One/Zero/Add`、`mask=0xF`、logic 关闭、`alpha_to_coverage=false`。
- **只看有 RT 的槽**：`GetColorBlends()` 恒 8 项（D3D12 固定 8 个 RT 槽），事件只有 5 个 RT 时后 3 项是无效默认值——按 `len(om.rt)` 截断，别把 8 个都当候选。
- **`mask` 是位掩码整数**：`0xF` = RGBA、`0x7` = RGB、`0x1` = R。不写 `"RGBA"` 字符串——省字节且无歧义，`0x7` 这类（只写 RGB、不碰 alpha）本来就是真信号。
- **`logic` 只在 `logicOperationEnabled` 为真时写**。实测禁用时 `logicOperation` 的值仍报 `Clear`（D3D12 默认），拿它当默认值比较会误判。
- **`alpha_to_coverage` / `independent` 非默认才写**：实测 `independentBlend = true`（UE 配了 per-RT 状态），为 `false` 时才写 `"independent": false`，否则省略。
- **`null` 与 `"default"` 必须分开**：两者混同就是把“查不到”写成“没有”——`hs/ds/gs` 那个毛病的反面。判据不能是“值全是 0”。
- **体积**：opaque +20 B；两个偏离槽的透明 pass 约 +240 B。

### 4.8 `rs`：Rasterizer State 与视口（已真机验证）

**验证结果**：`rast` 的可读性是**分层的**，这点和设计初稿不同——

| 来源 | 字段 | 本机结果 |
|---|---|---|
| 通用 `pipe.GetRasterState()` | `fillMode` / `cullMode` / `frontCCW` | 有值（`Solid` / `Back` / `true`） |
| 通用 `pipe.GetRasterState()` | `depthBias` / `depthClip` / `lineRasterMode` / `conservativeRasterization` / `forcedSampleCount` | **全为空**（`depth_clip=null`、`line="None"`、`conservative="None"`） |
| D3D12 `rasterizer.state` | 上面那些 + VRS 三项 | 有值（`depth_clip=true`、`line=RectangularD3D`、`shading_rate=[1,1]`） |
| D3D12 `rasterizer.sampleMask` / `.viewports` / `.scissors` | 采样掩码、视口、剪刀 | 有值（`0xFFFFFFFF`、1 个 `1411×713` 视口） |

所以形状分两块：

```json
{ "stage": "rs",
  "rast": {
    "fill": "Solid", "cull": "Back", "front_ccw": true,
    "depth_clip": true, "sample_mask": "0xFFFFFFFF"
  },
  "viewport": [ [0, 0, 1411, 713, 0, 1] ],
  "scissor":  [ [0, 0, 1411, 713] ] }
```

- **恒写**：`fill`、`cull`、`front_ccw`（通用三项，几乎总能读到）+ `depth_clip`、`sample_mask`（API-specific，读到就写）+ `viewport`/`scissor`。前几项直接回答“为什么这个材质正面被剔、为什么绕序反了”；`sample_mask != 0xFFFFFFFF` 是模板/杀像素类 trick 的信号。
- **只在非中性值时写**：`bias: [depth, clamp, slope]`（任一非 0——**shadow pass 的 slope-scaled bias 靠它露出来**）、`line`（中性值是实测的 `RectangularD3D`，即面板上的 Quadrilateral；其他值才写）、`conservative`（中性 `Disabled`）、`forced_samples`（中性 `0`）、`shading: {rate, combiner, image}`（中性 `1x1` / `Passthrough` / `ResourceId::0`）。
- **读不到就缺键，不写 `null`**：`rast` 里只有通用三项读不到时才整体 `rast: null`；API-specific 的追加项在某 API 上不存在（GL 没有 depth clip 状态）就**不出现**——不要用 `null` 顶替 `false`，也不要按 D3D 默认值补一个。
- **不套 `blend` 的 `"default"` 省略**：那一套成立是因为“不混合”是语义常量；rasterizer 要省就得按 D3D11/D3D12/Vulkan 各维护一张默认表，那是又一个“读不到被写成默认”的坑。
- **`viewport` / `scissor` 恒在，数组的数组，下标即 slot**：viewport 每项 `[x, y, width, height, minDepth, maxDepth]`，scissor 每项 `[x, y, width, height]`（没有 z）。
- **必须裁掉零面积项**：通用 `GetViewport(i)` / `GetScissor(i)` **永远返回 4 个**（不抛异常，尾部是 `0×0`）；实测 3120 只有 index 0 是 `1411×713`，3677 只有 index 0 是 `24×24`，其余三项全 `0×0`。优先取 API-specific 列表（D3D12 正好给 1 个），退化到通用接口时丢掉 `width<=0 || height<=0`。
- **这是本工具唯一的“渲染面积”来源**：3677 的视口是 `24×24`——一个 24×24 的 pass，光看 `om.rt` 的 `dims` 或 `args` 都看不出来。半分辨率 / 动态分辨率 / 带黑边的 pass 全靠它。
- **数值按原样、整数不补 `.0`**：`1411` 而不是 `1411.0`（viewport 字段是 float，落 JSON 时整数值就写整数），每个数省 2 B；`minDepth/maxDepth` 的 `0`/`1` 照写。
- **体积**：每 draw 约 +180 B（`rast` 五项 ~120 B + 视口/剪刀 ~60 B）。`rs` 只在 `draw` 出现，dispatch 没有这一行。

### 4.9 `ia`：只有 `topo`，不搬 Input Layouts / Buffers

**结论：不加。** 截图这两栏（Input Layouts：Slot/Semantic/Index/Format/Input Slot/Offset/Class/Step Rate；Buffers：Slot/Buffer/Stride/Offset/Byte Length）在 `inspect_mesh(eid)` 里已经原样存在，连命名都是对着面板来的：

| 面板 | `inspect_mesh` |
|---|---|
| Input Layouts 每一行 | `attrs[]`：`name`、`fmt`、`vb_slot`、`offset`、`per_instance`、`instance_rate` |
| Buffers（Index 那行） | `ib`：`rid`/`name`/`offset`/`byte_stride`/`format` |
| Buffers（顶点那几行） | `vbs[]`：`slot`/`rid`/`name`/`meta`/`stride`/`offset` |

三条理由：

1. **同一事实只写一处。** 本设计一路在砍的正是这个——`pipe`/`shader` 两个重复块、`counts` 与 `args` 合并、`cbv` 的 `offset/size` 交给 `inspect_shader`。IA 布局是最后一块同类的东西，搬进来就是又开一张副本，而且两处一定会漂移（改一边忘一边）。
2. **成本不低。** 两条 layout + 三条 buffer 约 350 B，packet 从 2.6 涨到约 2.95 KB，而它换来的信息在 `inspect_mesh` 里更全（那里还有 `postvs` 与 `meta`）。
3. **`ia` 在流程图里的职责是“有没有这一级、什么拓扑”。** `topo = "Triangle List"` 回答的是“这是个三角形列表还是线/点”，这就够判断几何阶段是否参与、以及后面为什么是 `idx/3` 个三角。顶点怎么拼、stride 对不对、是不是 per-instance 步长错——那是 `inspect_mesh` 的问题域。

**另外发现一处要小心的地方**（属于 `inspect_mesh` 的待查项，不影响本设计）：截图里 attr 13 的 `Input Slot = 6`，但 Buffers 表只有 `Index`、`Vertex`、`5` 三个槽——**两表在这个 capture 上 join 不上**。`mesh.py` 现在把 `enumerate(GetVBuffers())` 的下标当 `slot`，与 `attr.vertexBuffer` 是否同号需要实测对一次；如果不同号，`vbs[].slot` 就会骗人（而 `attrs[].vb_slot` 用的是真值）。这也正是不在 `inspect_pass` 里做这个 join 的理由：join 本身就有歧义，应该在一个地方做对，而不是两处各猜一次。

### 4.10 与 `inspect_shader.bindings` 的边界；`smp` 归 shader dump

先说事实（查过代码）：`inspect_shader(eid, stage)` 返回的 `bindings` 里

- `srv`/`uav`/`cbv`：`slot`、`name`、`rid`、`meta`（`kind`/`fmt`/`dims`/`arr`/`size`）、`byteOffset`、`byteSize`、`descriptorType`、`elementByteSize`、`bufferStructCount`、`accessIndex`、`arrayElement`；
- `smp`：只有 `slot` + `name`，没读描述符。

所以 packet 的 `bind` 与它有重叠，定位必须写死，否则两边互相长：

| | `inspect_pass.bind` | `inspect_shader.bindings` |
|---|---|---|
| 视角 | 一个事件的**全量一屏**：各 stage 绑了什么 + RT + 状态 + 调用参数 | **单 stage 深井**：descriptor / access / signature / code |
| 字段 | 只写 `slot`/`rid`/`name`/`type`/`format`/`dims` | 拥有其余：`byteOffset`/`byteSize`/`descriptorType`/`accessIndex`/`arrayElement`/`meta` 原样 |

**规矩：任何一边都不许再长对方已有的字段。** 别在 packet 里加 `byteOffset`，也别在 `inspect_shader` 里加 `type`；真要加，先决定“迁移”还是“新增”。

**`smp` 不在这里，归 shader dump。** 理由不是省字节，是**放这儿没有匹配关系**：sampler 的 slot 和 srv 的 slot 是两套独立编号，pipeline state 给不出“slot 0 的 sampler 盖的是哪张贴图”。`srv: [ {slot:0, Texture2D greenNoise} ]` + `smp: [ {slot:0, addr:Wrap} ]` 并排放着，读者会自然地以为它们配对——这正是错的来源。

配对只存在于 shader 一侧：UE 里是 `Texture2DSample(Tex, TexSampler, UV)`，GLSL 是 `texture(sampler2D(tex, smp), uv)`，D3D 是 `Texture2D.Sample(smp, uv)`——**同一行代码里两个东西一起出现**。所以 sampler 状态应当和 `get_shader_code` / `inspect_shader` 的 `code` 一起给：

- `inspect_shader.bindings.smp` 补 `addr`（UVW）与 `filter`（MinMagMip）。**实现要点来自实测**：
  - 取 `UsedDescriptor.sampler`（不是 `.descriptor`），得到 `SamplerDescriptor`；
  - `addressU/V/W` 直接可用：实测 `Wrap/Wrap/Wrap` 与 `ClampEdge/ClampEdge/ClampEdge`；
  - `filter` 是 **`TextureFilter` 结构体**（`minify` / `magnify` / `mip`，各为 `FilterMode`：`NoFilter`/`Point`/`Linear`/`Cubic`/`Anisotropic`），**不是枚举**——`str()` 只会给出 SWIG 对象，必须读子字段；三项相同就压成一个字符串（`"filter": "Linear"`），不同才给数组；
  - `minLOD` / `maxLOD` / `mipBias` 实测**可非 0**（3120 的 `mipBias = -0.5625`），所以“bias 默认 0”不能假定，按值判断；
  - `compareFunction`、`maxAnisotropy` 同源，非中性才写；
- 返回里 `code` 与 `bindings` 同在一份，`Texture2DSample` 那几个参数名直接指到 `srv`/`smp` 的 slot，配对不用猜。
- 这也是“dump shader 时才需要”的一类信息：和 `source`/`entry` 同一个归属（v0.11 已把 `source`/`entry` 挪到那边）。

**§4.9 与本节是同一判据的两个方向**：`ia` 的 `attrs`/`vbs`/`ib` 在 `inspect_mesh` 有全套正主 → packet 不加；`smp` 的正主是“shader 代码 + 绑定表”这一组 → 挪到 `inspect_shader`，packet 也不加。判据是**“事实的配对关系在哪里成立”**，不是“面板上有没有这一栏”，也不是“别处能不能查到”。

`type`（`Texture2DArray`、`StructuredBuffer[1200]`）仍留在 packet：`meta.kind` 只到 `tex`/`buf` 这一级，`meta.dims` 是 `[w,h,d]` 加单独的 `arr`，拼不出资源类型，而“这张是 `Texture2DArray` 还是 `Texture2D`”会影响 `srv` 怎么解释。

### 4.11 dispatch 的形状（同一工具的另一半）

§4.0 放行了 `dispatch`，返回形状与 draw 同构，只是 stage 那一列天然只有 `cs`：

```json
{
  "eid": 2901,
  "type": "dispatch",
  "pipeline": "compute",
  "pass": "Nanite::CullRasterize (8x8)",
  "args": { "call": "Dispatch", "thread_groups": [8, 8, 1] },
  "pipeline_state": [
    { "stage": "cs",
      "sid": 73002,
      "bind": {
        "srv": [ { "slot": 0, "rid": 73010, "name": "ClusterPageData", "type": "StructuredBuffer[4096]", "format": "SF_UInt4", "dims": [0, 0, 0, 4096] } ],
        "uav": [ { "slot": 0, "rid": 73011, "name": "RWDrawArgs",     "type": "StructuredBuffer[8]",    "format": "SF_VFloat4", "dims": [0, 0, 0, 8] } ]
      } }
  ]
}
```

- **`pipeline_state` 恒为单项 `cs`**：`ia`/`vs`/`rs`/`ps`/`om` 不出现。注意这不是“灰掉未启用”，而是**这一级根本不存在**——dispatch 没有几何与光栅。6 个键的集合不变，只是 compute 事件里只会出现 `cs`。
- **`bind.uav` 在这里是常态**，不是异常：compute 的产物都走 UAV；图形事件里 `uav` 缺失才是常态。
- **`rs`/`om`/`viewport` 全无**：没有光栅就没有视口，“这个 dispatch 覆盖多大”要看 `args.thread_groups`（间接 dispatch 则是 `thread_groups: null` + `indirect: true`，真实组数去 `read_buffer`）。
- **`pass` 与 `args` 规则不变**：父 marker 的 label 照抄；`call` 用短名。
- **体积**：典型 compute 事件远小于 draw（无 `rs`/`om`/`vs`），约 0.6~1.0 KB。
- **测试**：`pipeline_state` 长度恒为 1 且 `stage == "cs"`；`uav` 出现时其条目与 `srv` 同形制（`slot`/`rid`/`name`/`type`/`format`/`dims`）。

### 4.12 信封层不再有 `meta.hint`

`meta.hint` 是旧实现放在 `meta`（信封层，不在 `data` 里）的一句话，原文是 `Stage row only. detail="full" adds context, io, state and one stage's shader block.` —— 它的作用就是告诉调用方“这里还有更深一层，用 `detail="full"` 去拿”。

`detail` 取消了（v0.3），这句话的三个问题就都露出来了：

1. **它描述的是一个不存在的开关。** 现在再留着，只会让 agent 去找 `detail`。
2. **它是散文，重复 SKILL 已经写过的动线。** “看完这个去 `inspect_shader`”属于 `/Skills/inspect-event` 的职责，放进每个响应里等于每次多付 60~100 B，且无法校验、必然腐烂（这条注释就是活证据：它至今还写着 `detail="full"`）。
3. **它和“读不到”那类信息混在一起**：真正需要 hint 的场景是“参数有问题所以返回空”（例如 `find_events(types=[])` 返回 `count: 0`），那是**错误/边界**的说明，应该走 `err.msg`，不是常态字段。

所以：`inspect_pass` 的信封只保留 `ok`/`mode`/`data`/`err`/`meta.{cap,truncated}`。要看下一跳，读 SKILL；参数错了，读 `err`。

### 4.13 真机验证结果（2026-12-14，`Nanite.rdc`，D3D12）

| 问题 | 结论 | 证据 |
|---|---|---|
| 通用 `pipe.GetOutputMerger()` | **不存在** | `AttributeError`；blend 走 `pipe.GetColorBlends()` |
| `pipe.GetRasterizerState()` | **方法名不对，且只有三项** | 通用是 `GetRasterState()`，只给 `fillMode`/`cullMode`/`frontCCW`；其余在 API-specific 里 |
| `pipe.GetNumViewports()` / `GetNumScissors()` | **不存在** | 通用 `GetViewport(i)`/`GetScissor(i)` 恒返回 **4** 项、尾部 `0×0`，不抛异常 |
| blend 在 D3D12 上可读吗 | **可读，通用路径就够** | 3120 全默认；3677 `slot0 = enabled / One/One/Add`；与 `d3d12.outputMerger.blendState` 逐项一致 |
| VRS 三项 | 可读，但只在 D3D12-specific | `shading_rate=[1,1]`、`shading_combiners=[0,0]`、`shading_image=ResourceId::0` |
| sampler 描述符 | 可读，取 `UsedDescriptor.sampler` | `address=[Wrap,Wrap,Wrap]` / `[ClampEdge,ClampEdge,ClampEdge]`；3120 的 `mipBias=-0.5625` |
| 透明 pass 是否存在 | 存在 | 全 capture：160 draw / 111 dispatch；带 blend 的：3571, 3588, 3640, 3677, 3689, 3833, 3855, 3880, 3897, 3912 |
| `blend` 槽数 | `GetColorBlends()` 恒 **8** 项 | 事件只有 5 个 RT，后 3 项恒为无效默认值，必须按 `len(om.rt)` 截断 |

四条“别想当然”（初稿里我写错了三条）：

1. **`PipeState` 没有 `GetOutputMerger` / `GetRasterizerState` / `GetNumViewports` / `GetNumScissors`**——照初稿写会直接 `AttributeError`。
2. **`GetColorBlends()` 恒 8 项、`GetViewport/GetScissor` 恒 4 项**，尾部是填充值，两处都必须截断（零面积 / 超出 RT 数）。
3. **`logicOperation` 在禁用时仍报 `Clear`**，不能拿去和默认值比较。
4. **`TextureFilter` 是结构体不是枚举**，`str()` 只给 SWIG 对象；`mipBias` 实测可非 0。

未验的部分：D3D11 / GL / Vulkan capture 上的同一套读数（本机只有 D3D12；设计上已按“读不到就缺键”处理，但没有实测覆盖）。

### 4.14 实现补记（v1.0 落地时发现的三件事）

1. **`args` 不能读 `action.events[0]`**：一个 action 会跨多个 chunk（D3D12 先发状态再发 draw），取第一个拿到的是别的调用（本机拿到的是 `pQueryHeap` / `Type` / `Index`）。实现改为**从后往前找**第一个带调用参数的 chunk。另外只输出映射过名字的键，未知子项一律不进 `args`——否则 `pQueryHeap` 这类原始 chunk 字段会漏进契约。
2. **`topo` 要走 `pipe.GetPrimitiveTopology()`**：`GetIAState().topology` 在 D3D12 上是空的（`inspect_pipeline_state` 现在也因此恒返回 `ia: {}`，属该工具既有缺陷，未在本轮改动）。VRS 的 `shadingRateCombiners` 在 D3D12 上按数字返回（`"0"` = Passthrough/Keep），中性判定必须同时认 `"0"`，否则每个事件都会被写成"开了 VRS"。
3. **`rd.ResourceId(int)` 在本机构造不出来**：数字 rid 的入口归一化因此先试构造，失败则回退为**按数字在 `ctx.GetResources()` 里查到那个 ResourceId 对象**。这样 `read_buffer(rid=199905)` 与 `read_buffer(rid="ResourceId::199905")` 等价（已实测），不需要改写九个 resolver 的字符串比较。
