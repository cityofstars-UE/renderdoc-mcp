# TODO - event / pass 检索效率改进

来源：2026-12-13 用 `Nanite.rdc`（D3D12，UE 编辑器视口，窗口最小化）做「查 Nanite 相关 drawcall」全流程的实测。
目标是让「按 marker 找事件 → 拿 pass 里的 draw/dispatch」这条链路从 **40 秒 / 60 个文件** 降到 **2~3 次调用**。

> 历史注记：2026-12-13 的实测用的是当时的 `q`（= name∪path 并集），之后 `q` → `name` + `marker`，再之后 `marker` → `marker_path` 且删除 `exclude_markers`。下文带 `q` / `marker` 的行只作历史对照，现行参数看本节表格。

## find_events 最终设计（已落地）

```python
def find_events(
    types: list[str],          # 必需，白名单：空 = 一个都不返回
    name: str | None = None,
    exclude_names: list[str] | None = None,
    eid_min: int | None = None,
    eid_max: int | None = None,
    limit: int = 50,
    window_id: str | None = None,
)
```

**参数**

只要四个维度：标签（`name`）、类型（`types`）、位置（`eid` 区间）、名字排除（`exclude_names`）。位置只用 id 表达，**既没有路径参数，返回里也没有路径字段**；`q` / `marker` / `marker_path` / `exclude_markers` 全部删除（传了返回 `unknown_param`）。`types` 没有隐式默认：不写就是空集合，结果为空。

| 参数 | 类型 | 默认 | 语义 | 例 |
|---|---|---|---|---|
| `types` | `list[str]` | **无（必填）** | 白名单，只保留这些 `type`；**空 = 一个都不返回**（`count: 0` + `meta.hint`），未知取值同样不返回 | `["draw","dispatch"]` |
| `name` | `str` | `None` | 只匹配**自身标签**；含 `*`/`?` 按 glob，否则子串（不区分大小写） | `"*EndEvent*"` |
| `exclude_names` | `list[str]` | `[]` | 自身名字排除；含 `*`/`?` 按 glob，否则按子串 | `["*<0, 1, 1>*", "*DiscardResource*"]` |
| `eid_min` / `eid_max` | `int` | `None` | eid 闭区间；阶段范围从 `list_marker_tree` 的行里抄 | `1331, 2020` |
| `limit` | `int` | `50` | 最多返回条数；触顶置 `meta.truncated=true` | `400` |
| `window_id` | `str` | `None` | 指定桥接实例（多开 qrenderdoc 时用） | — |

**`types` 取值（7 种，全部来自 RenderDoc `ActionFlags`，与图形 API 无关）**

| type | 判据 | 本 capture 条数 |
|---|---|---|
| `draw` | flags 含 `Drawcall` / `Draw` | 160 |
| `dispatch` | flags 含 `Dispatch` | 123 |
| `copy` | flags 含 `Copy` | 60 |
| `clear` | flags 含 `Clear` | 170 |
| `resolve` | flags 含 `Resolve` | 61 |
| `marker` | 无操作位、且有子节点 | 430 |
| `action` | 兜底：其余叶子（含 `EndEvent` 等收尾事件） | 589 |

> 传未知取值**不报错**，只是匹配不到任何事件（实测 `types=["nonsense"]` -> `count: 0`）；有效值就是上表 7 个。
>
> 空集合同理：`find_events(name="Nanite")` 不带 `types` 返回 `count: 0` + `meta.hint`，**不是**「全部类型」。这是刻意的白名单设计——「整帧所有事件」不是任何真实问题的答案，忘记写类型应该表现为空结果，而不是 1593 行的全量转储。

**`exclude_names` 的真实用途**（实测；`types` 做不到的两件事，因为 type 相同、名字不同）

| 场景 | 查询 | 条数 |
|---|---|---|
| 去掉“一个组都没跑”的 indirect dispatch（`IndirectDispatch(<0, 1, 1>)` 共 43 条） | `types=["dispatch"]` + `exclude_names=["*<0, 1, 1>*"]` | 123 -> **80** |
| 同上，限定 Nanite 子树（当时用 `marker_path="Nanite"`，现已改为 eid 区间） | `eid_min/eid_max` + `types=["dispatch"]` + 同一排除 | 83 -> **41** |
| 只看真正的清屏，去掉 `DiscardResource`（type 是 `clear`，语义却是“作废”） | `types=["clear"]` + `exclude_names=["*DiscardResource*"]` | 170 -> **36** |

名字是**后端词汇**，所以只能由调用方传进来，工具不内置名单。注意它排除的是“节点自身名字”：叶子节点（dispatch/clear/action 都是叶子）没有子树，因此等价于排除整条事件；只有当目标是 marker 时才会出现“只删自己、不删子孙”的效果（见「过滤如何组合」）。

**返回**：每条 4 个字段，`meta` 给 `cap` / `count` / `truncated`。

| 字段 | 含义 |
|---|---|
| `eid` | 事件 id |
| `name` | 节点名（marker 是自定义名，其余是后端 API 调用名） |
| `type` | 上表 7 值之一 |
| `parent_eid` | 最近的父节点 eid；根层为 `null` |

**语义（四条不变式）**

1. **不折叠、不隐藏**：返回树里所有命中过滤的节点，`len(items)` 就是真实条数。要少看什么，靠 `types` / `exclude_names` 由调用方决定。
2. **不提供序号**：不返回 `index` / `draw_dispatch_index`。draw 的先后就是 `eid` 先后，过滤后仍保序。
3. **不逐行重复位置**：不给 `marker_path`、`depth`、`parent_name`。路径是「把树按行摊开」，本身就该由 `list_marker_tree` 写一次；行里只留 `parent_eid`，它才是列表结构表达不了的那一个事实。
4. **不给原始 `flags`**：`type` 已经是分类结果，`flags` 只在调试分类器本身时有用，不该进每一条记录。

**过滤如何组合（合取）**

所有参数是 **AND**：每个参数独立判定，任何一个不通过就排除该节点。没有 OR、没有优先级、没有“排除优先于包含”。各参数读的字段不同，这点是关键：

| 参数 | 自身 `name` | `type` | `eid` |
|---|---|---|---|
| `name` | ✓ | | |
| `exclude_names` | ✓ | | |
| `types` | | ✓ | |
| `eid_min` / `eid_max` | | | ✓ |

**参数收敛的三步**

1. `q` 与 `marker` 是同一个谓词（都读 name∪path），先拆成 `name`（自身标签）与 `marker_path`（祖先路径）。
2. `exclude_markers` 是「路径的 AND 排除」，和同名字段的 AND 包含互相纠缠，删除；要少看一段范围就收窄 eid。
3. `marker_path` 最终也删除：位置本来就该用 id 表达，而阶段范围由 `list_marker_tree` 的每一行直接给出（`- label (first-last)`）。于是 `find_events` 只剩「标签 + 类型 + 位置」三个维度。最后连返回字段也去掉：行里只留 `parent_eid`，路径由 `list_marker_tree` 的文件承担，不再逐行重复。

由此产生的结构后果：

| 查询 | 行为 |
|---|---|
| `name="Nanite"` | 只返回自身标签含 Nanite 的行（marker 节点），它的后代不返回——后代的标签是 `DrawIndexedInstanced(...)` |
| `marker_path="Nanite"`（已删） | 现在等价于：`list_marker_tree` 里读 Nanite 那行的 eid 区间，再 `eid_min/eid_max` |
| `marker_path="..."` 传进来 | `unknown_param`，提示改用 name + eid 范围 |
| `eid_min=926, eid_max=972` | 该区间内的所有事件（含恰好落在区间里的兄弟节点，区间不知道树的边界） |

旧记录里 `q="Nanite"` 622 / `+exclude_names` 593 / `+exclude_markers` 10 是**旧并集语义**下的数字；`name="Nanite"` 实测 29 条、路径过滤 612 条、交集 19（29 + 612 − 19 = 622，与旧并集一致），这组数字现在只用于说明拆分无损。

由此得到两条实用规则：

- 想**只看某个阶段的内容** → `list_marker_tree` 读该行的 eid 区间，再 `find_events(eid_min, eid_max, types=...)`。
- 想**只排除这些名字本身、保留其内容** → 用 `exclude_names`（只删节点，不剪子树）。

**真实返回**（live，`eid_min=1707, eid_max=1707, types=["dispatch"]`）

```json
{
  "eid": 1707,
  "name": "[0] arg0: IndirectDispatchMesh(<22, 1, 1>)",
  "type": "Dispatch",
  "parent_eid": 1706
}
```

**相对最初版的全部差异**

| 项 | 最初版（HEAD `e93e005`） | 现在 |
|---|---|---|
| 参数 | 7 个 | 7 个，但组成不同（`q`/`marker`/`exclude_markers` → `types` 必填 + `exclude_names`；位置只用 `eid` 区间） |
| 返回字段 | 4 个（`eid/name/type/marker`） | 4 个（`eid/name/type/parent_eid`；`marker`/`flags` 都去掉，位置只留 `parent_eid`） |
| `marker` | 恒为空（判据写错，见 EV-01） | 完整祖先路径 |
| `type` | 4 种（`draw/dispatch/marker/action`） | 7 种（+`copy/clear/resolve`） |

## list_marker_tree（新增，2026-12-14）

逐行返回 `marker_path` 的代价是每条事件重复几百字符（D3D12 UE 帧里单条路径可达 14 段）。树的形状本该只写一次，因此新增一个把层级落盘的工具，而不是继续在 JSON 里重复：

```python
def list_marker_tree(
    dest: str | None = None,     # 默认 <capture>.marker-tree.md，与 capture 同目录
    max_depth: int | None = None,# 只保留前 N 层
    limit: int = 5000,           # 节点数上限
    overwrite: bool = False,
    window_id: str | None = None,
)
```

文件内容（两级缩进为一层，括号内是该节点子树的 eid 闭区间）：

```markdown
# Marker tree: Nanite.rdc

430 markers, 15 level(s).

- Frame 4820 (663-5530)
  - SceneRender - ViewFamilies (681-4848)
    - Scene (…)
      - Nanite::Streaming (926-972)
```

- 只有「拥有子节点」的节点出一行，draw/dispatch 不出现在树里——它们是行，不是层级。
- `dest` 缺省写在 capture 旁边，已存在则返回 `destination_exists`，需 `overwrite=true`。
- 返回 `path` / `marker_count` / `max_depth` / `bytes` / `truncated`；被 `limit` 截断时文件末尾有一行说明。
- 与 `list_passes` 的分工：`list_passes` 给每个 pass 的计数（要数字）；本工具给嵌套形状（要结构），且不占上下文。

**实测（2026-12-14，`Nanite.rdc`，D3D12，1593 events）**

- 树：430 markers / 15 层；`Frame 4820 (663-5530)` → `SceneRender - ViewFamilies (681-4848)` → `Scene (818-3504)` → `Nanite::Streaming (926-972)`；顶层 12 行（帧前有 upload / skinning，不是单根）。
- `find_events`：全帧 1593；`draw+dispatch` 283；`dispatch` 123，去掉 `*<0, 1, 1>*` 后 80；`clear` 170，去掉 `*DiscardResource*` 后 36；`Scene (818-3504)` 内 dispatch 106 → 64。
- 标签：`name="*Nanite*"` 29 条且全为 Marker；`name="*DrawIndexed*"` 146 条同文本；`name="*MI_*"` 2 条（`MI_ProcGrid SM_Template_Map_Floor (1 instances)` eid 3095、`MI_Pillar` eid 3456），其中 `MI_ProcGrid` 区间 `3095-3122` 内 1 个 draw（eid 3120）；`*MI_Toon*` 为 0。
- 单事件：`eid=1707` → `[0] arg0: IndirectDispatchMesh(<22, 1, 1>)`，`parent_eid=1706`。

## 实施状态

| 项 | 状态 | 落地位置 / 与提案的差异 |
|---|---|---|
| EV-01 | 已实现 | `domains/search.py`：marker 栈按 `len(children) > 0` 累积；`_action_type` 同步去掉 `flags == 0`。附带：`marker=` 现在也匹配 marker 节点自身。 |
| EV-02 | 只保留两个过滤参数 | 保留 `types` 与 `exclude_names`（glob），**折叠逻辑已全部删除**（`collapse_native` / `include_teardown` / `native_eids` / `teardown_eids` / `meta.collapsed` / 按 API 的名字前缀表都不在了）。理由见下节。 |
| EV-03 | 已实现（缩到只剩 `parent_eid`） | 曾加过 `parent_name`、`depth`、`scope_eid`、`draw_dispatch_index`、`draw_dispatch_count`、`index`、`count`，实测发现全部可由 `marker` 推导或纯重复，已删除。理由与数据见下节。 |
| EV-04…EV-11 | 未开始 | 见下文。 |

## 0. 通用性约束（先读这条）

本文件的提案保持后端/引擎无关，不得引入 Nanite、UE、UE RDG 之类的引擎特化逻辑：

- 检索、过滤、字段补全、分页、批量取数，全部只依赖 action 树的通用结构（`eventId` / `children` / `customName` / `flags`）。
- 不做工具侧折叠：工具只负责「按调用方给的过滤条件返回节点」，不判断哪条该删。名字知识（如 `ID3D12GraphicsCommandList::*`）只出现在调用方传入的 `exclude_names` 里，不进默认逻辑。
- 不新增任何"识别 Nanite / 识别某某引擎阶段"的能力；语义层的判断（哪个 dispatch 是光栅化）属于调用方，工具只负责把结构信息给全。
- 文中出现的 `Nanite.rdc`、`Nanite::DrawGeometry`、eid 1707 等只是**实测样本**，用来量化成本和标注边界，不是设计目标。通用性体现在检索/字段/分页/批量取数都只依赖 action 树结构上。
- 验证方式同样通用：判据只看 `customName` / `children` / `flags`（RenderDoc 的 `ActionFlags`，与图形 API 无关），单测用**合成 action 树**覆盖 D3D 形状与 Vulkan 形状，不依赖任何真实 capture。

## 1. 实测基线（改动前）

| 调用 | 耗时 | 备注 |
|---|---|---|
| `find_events` q=Nanite limit=300 | 0.22 s | 与全帧扫描几乎同价 -> 过滤不剪枝 |
| `find_events` eid_min=1 limit=3000 | 0.24 s | 整棵树遍历，返回 229 KB |
| `list_passes` limit=50 | 0.33 s | 前 50 全是 editor/RDG upload，Nanite 被截掉 |
| `get_pass_packet` eid=1331 | 0.94 s | 内部再调一次 `get_draw_packet` |
| `get_draw_packet` eid=1707 | 0.79 s | |
| `get_draw_packet` eid=3404（帧尾） | 1.07 s | 随 eid 位置增长 -> replay 成本 |
| `inspect_pipeline_state` eid=1707 | 0.33 s | 明显比 draw packet 便宜 |

噪音占比（同一批区间扫描）：

| 区间 | 事件数 | `EndEvent` / `ExecuteCommandLists Close/Reset` / `ClearUnorderedAccessViewUint` / `CopyBufferRegion` |
|---|---|---|
| 1298-1360 | 20 | 9 (45%) |
| 2739-2760 | 9 | 5 (55%) |
| 3137-3200 | 24 | 15 (62%) |
| 3200-3420 | 65 | 42 (64%) |
| 1331-2020 | 229 | 83 (36%) |

本次任务共调用 43 次 `get_draw_packet`（约 34 s），全部只是为了拿到 `marker_path` / `shader` 这两个本来就在 action 树上的字段。
`find_events` 三次结果（q=Nanite 29 条、q=DrawIndexed 20 条、区间扫描 229 条）的 `marker` 字段 **100% 为空**。

---

## P0 - 让一次查询就能拿到结论

### EV-01 修复 `find_events` 的 `marker_path` 恒为空

**现象**
- `_nanite_01_find_events.json`（29 条）、`_nanite_05_find_drawindexed.json`（20 条）、`_nanite_10_range_1331_2020.json`（229 条）里 `"marker": ""`。
- `marker="Nanite"`、`marker="Nanite::DrawGeometry"` 都是 0 条命中（`_nanite_08` / `_nanite_09`，已删除）。
- 连带：`Nanite::VisBuffer`、`NaniteBasePass` 被 `_action_type` 标成 `Action` 而不是 `Marker`。

**根因**
`bridge_extension/renderdoc_mcp_bridge/domains/search.py` 的 `EventSearchMixin.run()` 用

```python
if action.flags == 0 and len(action.children) > 0:
    current_markers = marker_stack + [action.customName]
```

而同一 capture 里 marker 节点的 `flags != 0`（D3D12 + RDG 的 marker 带额外位），所以栈永远不累积。
同包 `domains/packets.py:11` 的 `_is_marker_action()` 用的是 `len(action.children) > 0`，才是正确判据。

**改动**
1. `search.py` `run()`：累积条件改为 `len(action.children) > 0`。
2. `search.py:140` `_action_type()`：`if len(action.children) > 0 and action.flags == 0` -> `if len(action.children) > 0`。
3. `list_passes()` 与 `find_events()` 共用同一 marker 判定，避免再次分叉。

**示例**
before（`_nanite_01_find_events.json`）：

```json
{ "eid": 1298, "name": "Nanite::VisBuffer", "type": "Action", "marker": "" }
```

after：

```json
{
  "eid": 1298,
  "name": "Nanite::VisBuffer",
  "type": "Marker",
  "marker": "Frame 4820 / SceneRender - ViewFamilies / RenderGraphExecute - /ViewFamilies / Scene / FXSystemPreRender / AccessModePass[AsyncCompute] / Scene / FXSystemPreRender / NaniteBasePass",
  "parent_eid": "<父 marker 的 eid，实测值是真实 eid>"
}
```

修好后 `marker="Nanite"` 应直接命中 Nanite 子树内全部事件（本 capture 约 250 条），不再需要手工切 5 段 eid 区间。

**验收**
- `tests/test_bridge_search_markers.py`（新增）：构造 `flags=rd.ActionFlags.PushMarker` 的假 action，断言 marker_path 非空、`marker` 过滤能命中。
- 用 live capture 跑一次：`find_events(marker="Nanite")` 条数 > 0，且每条 `marker` 非空。

---

### EV-02 `find_events` 增加类型过滤与噪音屏蔽（已缩水为只做过滤）

最初设计是三件事：`types` 类型过滤、`exclude_names` 名字排除、以及把“父项已经重复描述的子调用”折叠掉。前两件保留；折叠在实现并实测后整段删除，原因写在上面的「EV-02 最终状态」。

历史结论（避免以后重走）：折叠靠结构判据不可行 —— 后端生成的包装 marker（`ClearBuffer(Res Size=..)`）与普通容器 marker（`RenderGraphExecute - ...`）在 `flags`、子节点数量、是否有收尾事件上完全一致；改用“按 API 的名字前缀表”虽然能work，但为 22 条记录引入了一张后端词汇表，性价比不成立。

### EV-03 最终状态：只留 `parent_eid`

**问题**：一次任务里 43 个 dispatch 各自 `get_draw_packet`，合计 34 s；其中绝大部分是 replay 到该事件，只为读"它在哪一层"。这些信息遍历时本来就在手里，只是没返回。

**最终只加一个字段**：`parent_eid`。理由是把候选字段放到真实 capture 上逐个验证后，其余全部冗余：

| 候选字段 | 实测冗余度（`Nanite.rdc`，1593 条） | 结论 |
|---|---|---|
| `parent_name` | 1555/1555 等于 `marker` 的最后一段 | 删除 |
| `scope_eid` | 1555/1555 等于 `parent_eid`（同一表达式） | 删除 |
| `depth` | 1555/1555 等于 `marker` 段数 + 1 | 删除 |
| `index` / `count` | 过滤后 18% 的行与行内序号不同，但不过滤时完全一致 | 删除（需要时去掉 `types` 再查一次即可） |
| `draw_dispatch_index` / `count` | 同上 | 删除 |
| `parent_eid` | 名字路径无法表达 eid，唯一不可推导的一项 | **保留** |

关键结论：**`marker` 已经是完整祖先路径**，所以"父项叫什么"= 最后一段，"多深"= 段数，"整条链"= 全部段。再返回 `depth` / `parent_name` 是把同一串字符串拆成两份存；`scope_eid` 更是和 `parent_eid` 用了同一个表达式。

**实测收益（同一 capture，窗口最小化）**

| 指标 | 7 个附加字段 | 只留 `parent_eid` |
|---|---|---|
| 全量 payload | 984 KB | **672 KB**（-32%） |
| 全量耗时 | 0.46 s | **0.26 s** |
| `types=["draw","dispatch"]` | 146.6 KB | **120.8 KB** |
| `marker="Nanite"` draw/dispatch | 54.2 KB | **46.0 KB** |

耗时下降不只是少序列化：`_child_positions()` 原本对**每个被访问的父节点**都跑一次 `_flatten_leaves`（总代价 = Σ 叶子数 × 深度），删掉后整段逻辑随之消失。

**返回形态**：见开头「find_events 最终设计」。定位一个事件要读的四件事全在 6 个字段里：**谁**（`name`/`eid`）、**什么类型**（`type`/`flags`）、**在哪一层**（`marker` 段数）、**父项是哪个**（`parent_eid` + `marker` 最后一段）。draw 的先后顺序就是 eid 顺序，无需额外序号。

**验收（已实现）**
- `tests/test_bridge_search_fields.py`：`parent_eid` 与 `get_draw_packet.context.parent_pass.eid` 逐条相等；`marker` 与 `context.marker_path` 逐条相等；`marker` 最后一段必须等于父项的 `name`；并断言那 7 个已删字段不再出现。
- live 抽查：eid 1707→1706、2781→2762、1356→1331、3137→3076，`marker` 全部与 packet 层一致。

---

## P1 - 少调用、单次 replay

### EV-04 批量取事件数据：`get_event_table(eids=[...])`

**现象**
`get_draw_packet` 0.79 s @eid 1707 -> 1.07 s @eid 3404，成本是「replay 到该事件」，与帧内位置正相关；43 次串行 = 34 s，其中进程/桥固定开销约 8 s。

**改动**
新增 MCP 工具 `get_event_table(eids: list[int], fields: list[str] | None = None, window_id=None)`：
- bridge 端一次 `SetEventID` 单调前进（RenderDoc 前行比回退便宜），循环内只取结构化字段，不构建完整 packet。
- 默认字段：`eid,name,type,marker,parent_pass,shader_names,idx,inst`。
- 与 EV-03 的分工：EV-03 只回答"它在哪、父项是谁"（`marker` + `parent_eid`，零 replay）；EV-04 才去取"内容级"数据（bindings / io / state，需要 replay）。两者不重复，EV-03 已能覆盖"筛选 + 排序 + 定位"这类分析需求的绝大部分。

**示例**
before：43 次调用，34 s，60 个 JSON 文件。
after：

```json
{"ok": true, "data": {"count": 43, "items": [
  {"eid": 1707, "name": "...", "type": "Dispatch", "shader_names": ["RasterizeMeshPS"], "idx": 0, "inst": 0},
  {"eid": 2781, "name": "...", "type": "Draw", "shader_names": ["MainVS", "EmitSceneDepthPS"], "idx": 3, "inst": 1}
]}}
```

**验收**：43 个 eid 批量 vs 逐个 `get_draw_packet`，`eid/type/idx/inst` 必须一致；耗时 < 3 s。

---

### EV-05 `get_pass_packet(include="draws")`

**现象**
`get_pass_packet(1331)` 里 `rep` 只列直接子 marker（`Nanite::InitContext` 等），`rep_draw` 只给 1 个代表 draw。想知道"这个 pass 有哪些 draw/dispatch"仍然要 N 次调用 —— 这次就是对 `Nanite::DrawGeometry` 的 36 个 dispatch 逐个抓。

**改动**
`params.include` 支持 `"draws"`：一次 replay 内枚举该 pass 子树全部 draw/dispatch，返回精简数组（不含 bindings）：`eid,name,type,shader_names,idx,inst,marker`。
`limit` 只作用于这个数组，`rep`/`rep_draw` 行为保持不变（向后兼容）。

**示例**
`get_pass_packet(eid=1331, include="draws")`：

```json
{"pass": {"eid": 1331, "pass": "Nanite::DrawGeometry", "stats": {"draw": 0, "dispatch": 74}},
 "draws_count": 36,
 "draws": [
   {"eid": 1431, "type": "Dispatch", "name": "InstanceCull", "groups": [7,1,1]},
   {"eid": 1707, "type": "Dispatch", "name": "HW Rasterize / Fixed Function", "groups": [22,1,1]},
   {"eid": 1795, "type": "Dispatch", "name": "SW Rasterize / MicropolyRasterize", "groups": [0,1,1]}
 ]}
```

**验收**：`draws_count` 与子树实际 draw+dispatch 数一致；同一 pass 的 `draws[].eid` 与逐个 `get_draw_packet` 结果对齐。

---

### EV-06 `inspect_pipeline_state` 暴露 mesh shader 阶段

**现象**
`eid=1707`（事件名 `IndirectDispatchMesh(<22,1,1>)`，marker `HW Rasterize (Triangles)`）：
- `inspect_pipeline_state` 返回 `{"sh": {"cs": {"source_name": "FeedbackStatus"}}}` —— 是上一个绑定的 CS。
- `get_draw_packet.shader.source_name` 返回 `RasterBinFinalize`。
两个都不对，会让分析把**硬件光栅化**误判成 compute。

**改动**
`domains/pipeline.py` 的 `sh` 表补 `ms`（mesh）与 `as`（amplification）阶段；`get_draw_packet` 的 `shader` 优先取 `ms/as`，取不到时再回退 `cs/ps`，并在 `meta.shader_note` 标注来源。
同时检查 bridge 侧是否屏蔽了 `ShaderStage.Mesh`（`rd.ShaderStage` 枚举遍历时可能漏掉）。

**示例**
before：

```json
{"eid": 1707, "sh": {"cs": {"source_name": "FeedbackStatus"}}}
```

after：

```json
{"eid": 1707, "sh": {"ms": {"source_name": "RasterizeMeshPS", "entry": "main"}}, "is_graphics": true}
```

---

## P2 - 结构性问题

### EV-07 `find_events` 分页（`after_eid`）

**现象**：只有 `limit` + `truncated`，没有游标。全帧 1497 个 child 时只能 limit 硬拉或按 eid 切段（本次手工切 5 段，多付 5 次进程开销 + 5 次全树遍历）。

**改动**：新增 `after_eid: int | None`（严格大于），返回 `meta.next_after_eid`（最后一页为 `null`）。

**示例**：`find_events(marker="Nanite", limit=100)` -> `meta.next_after_eid=<最后一条 eid>`；下一页传 `after_eid=<该值>` 接着取。等价于现在手工切 5 段，但只需 1 个进程。

---

### EV-08 `list_passes` 补层级与子树过滤

**现象**：递归到全深度混平，`RenderGraphExecute - /ViewFamilies` 在同一次结果里重复出现，无法判断父子关系；`marker` 过滤又因为 EV-01 失效。

**改动**：`items[]` 增 `depth`、`parent_eid`、`full_path`；新增 `max_depth: int | None`（默认不限）、`under_eid: int | None`（只看某子树，配合 EV-01 的 marker 前缀匹配用）。

**示例**

```json
{"eid": 1298, "pass": "Nanite::VisBuffer", "depth": "<示意>",
 "parent_eid": "<示意>", "full_path": "Frame 4820 / ... / Nanite::VisBuffer"}
```

---

### EV-09 `list_passes` 的 limit 语义

**现象**：limit 按访问顺序截断。本 capture `limit=5` 只看到 `GPUSkinCache_UpdateSkinningBatches`、`RenderGraphExecute - UpdateAllPrimitiveSceneInfos`、`FRDGBuilder::SubmitBufferUploads`；`limit=50` 时 Nanite 仍在 1300+ 被截。

**改动**：`limit` 语义改为「每层前 N」；或提供 `limit=0` 表示不截断但只回 `eid/name/depth`（瘦结果，几十 KB 级）。默认保持现有语义以免破坏调用方。

**示例**：`list_passes(limit=0)` -> 全量 `[{eid, pass, depth, parent_eid}]`，再用 `under_eid`/`marker` 精确下钻。

---

### EV-10 统一 stats 与事件枚举的口径

**现象**：同一 pass 两套数字对不上——
- `get_pass_packet(2742)` 报 `child=16`（`action 11 + draw 2 + clear 3`），而 2742-2815 区间实际枚举到 18 个事件（多出的是 `=> ExecuteCommandLists(11)[10]: Close(...)`、`=> ExecuteCommandLists(2)[0]: Reset(...)`）。
- `get_pass_packet(1331)` 报 `child=470`，而 1331-2010 区间只枚举到 226 个事件。

**影响**：`stats.draw` 现在既不能当 drawcall 数，也不能当分页依据。

**改动**：`_summarize_marker()` 与 `find_events` 走同一套 `_action_type` 分类；stats 增 `events`（该子树内的 eid 数）；文档里写明「`child` 是子树节点计数，不是 eid 区间事件数」。

**验收**：`stats.events` 必须等于 `find_events(eid_min=eid, eid_max=子树末 eid)` 的条数。

---

### EV-11 `eid_min/eid_max` 剪枝

**现象**：`find_events` 全帧 3000 事件 0.24 s，`q=Nanite` 也是 0.22 s —— 说明 eid 范围只是**遍历后过滤**，没有剪枝。action 树按 eid 有序，可以整段跳过。

**改动**：`visit()` 入口先比较子树 eid 区间（`action.eventId` 与最后一个后代，或直接 `action.children[-1].eventId`）与 `[eid_min, eid_max]`，不相交直接 return。

**示例**：`find_events(eid_min=3137, eid_max=3200)` 从 0.22 s -> 约 0.05 s（跳过前 3136 个节点）。

---

## 落地顺序与影响面

| 顺序 | 项 | 改动文件 | 是否需要生成文档同步 |
|---|---|---|---|
| 1 | EV-01 | `domains/search.py` | 否（行为修复） |
| 2 | EV-02 + EV-03 | `domains/search.py`、`server/runtime.py` | 是：`docs/tools.md`、`docs/mcp-bridge-map.md` 需重跑 `scripts/generate_docs.py` |
| 3 | EV-05 + EV-06 | `domains/packets.py`、`domains/pipeline.py` | 是 |
| 4 | EV-04 | 新工具（`domains/packets.py` + `runtime.py` + `descriptions`） | 是：`TOOL_RETURNS` / `TOOL_NOTES` 要补 |
| 5 | EV-07..EV-11 | `domains/search.py` | 部分 |

新工具/新参数必须同步更新 `scripts/generate_docs.py` 的 `TOOL_RETURNS` / `TOOL_NOTES`，否则 `tests/test_docs_generation.py` 会检测到 stale 并失败。

## 回归测试清单

- `tests/test_docs_generation.py`（新工具后必须全绿）
- 新增 `tests/test_bridge_search_markers.py`（EV-01）
- 新增 `tests/test_bridge_search_fields.py`（EV-03）
- 新增 `tests/test_bridge_batch_packets.py`（EV-04）
- 已有 `tests/test_bridge_capture_scan.py` 不能回退（status 仍然零扫描）
- 手工验收：`Nanite.rdc` 上 `find_events(marker="Nanite")` -> `get_pass_packet(1331, include="draws")` 两步拿到本文开头那张 Nanite 流水线表。

## 备注

- 直接调 exe + `--params` 时，`--params` 必须整体加引号，未加引号的 `{"limit":5}` 会被 argparse 当成额外位置参数（本次踩过）。
- `run-local-json` 带显式 `window_id` 但 bridge 未就绪时会静默降级到 offline adapter，容易误判成"连上了"。建议后续在结果 `meta` 里加 `transport: "live" | "offline"`。

## inspect_pass 落地（2026-12-14，已完成）

`get_draw_packet` 按 `DESIGN-get-draw-packet.md` v1.0 重写为 `inspect_pass`：单一形态、只收 draw/dispatch、`opt` 全按设计裁掉。真机上补掉的三处实现事实写在设计稿 §4.14：

- `args` 要从**最后一个带调用参数的 chunk** 读（`events[0]` 在 D3D12 上是无关调用），且只输出映射过名字的键；
- `topo` 走 `pipe.GetPrimitiveTopology()`（`GetIAState().topology` 在 D3D12 为空）；VRS combiner 按数字返回，中性值含 `"0"`；
- `rd.ResourceId(int)` 本机构造失败，数字 rid 的入参归一化改为回退到 `ctx.GetResources()` 按数字查对象（`read_buffer(rid=199905)` 已验证可用）。

同一轮也修掉了 `inspect_pipeline_state` 在 D3D12 上恒返回 `ia: {}` 的老问题（同一个 `GetIAState()` 原因，改走 `GetPrimitiveTopology()`）；实测 eid 3120 现在给出 `{"topo": "TriangleList"}`，`inspect_pass` 的 `ia` 行同值。

**暂不处理（2026-12-14 决定）**：`.claude/skills/renderdoc-analysis/` 这套旧分析脚本仍按旧包形状读 `rep_draw["shader"]` / `["pipe"]`，读到的恒为 `{}`，因此 `bindings` 全 0、`cbufs` 为空、`scan_pass_visuals` 的 `translucent_signage_local` 分支永不命中、`build_pass_evidence_bundle` 会落一个空 `shader.json`，且 `SKILL.md:59` / `references/workflows.md:21` 还写着“rep_draw 已含 pipe 和 shader”。不抛异常、不影响 MCP 与 bridge 契约，**先不管**；要修时按“删兜底 + 需要时显式调 `inspect_shader` / `inspect_pipeline_state`”处理。

## shader dump 落地时发现的 inspect_mesh 缺陷（2026-12-15，未改）

`inspect_mesh.vbs[].slot` 是错的：`GetVBuffers()` 返回的是**压缩列表**（只含非空槽），现在的实现用 `enumerate()` 的下标当 slot，实测真实槽位 `0/4/5` 被写成 `0/1/2`。而同一返回里的 `attrs[].vb_slot` 取自 `GetVertexInputs()`，是权威值——所以 `attrs` 里引用 slot 1/2/3 的属性在 `vbs` 里找不到对应项。

`inspect_shader` 的 `ia.attrs` 用的是同一个 `vertex_inputs()`（已提到 `mesh.py` 模块级），因此不受影响。修 `vbs` 需要按真实槽位取 buffer（`GetVBuffers()` 本身不给 slot，得从 D3D12-specific 的 IA 状态或 `attr.vertexBuffer` 反查），应与 `attrs` 一起验。
