# 谱面区域（CN / JP / INTL / US）数据与过滤

本文件说明链条、拆歌、焦点链、能力页练习顺序和分享/树图使用的区域数据来源、匹配规则、统计口径与局限。当前默认区域是 **国服 CN**；服务端在候选池/目标端过滤，前端只负责显示和切换，不能绕过服务端。

## 数据来源

| 来源 | URL | 本次版本/日期 | 规模 |
|---|---|---|---|
| `realtvop/maimai_music_metadata` | `https://meta.salt.realtvop.top/meta.compacted.json` | 最新版本 `MAGiCAL`（2026-09-17） | 1646 首歌 / 6743 个谱面 |
| `CrazyKidCN/maimaiDX-CN-songs-database` | `https://raw.githubusercontent.com/CrazyKidCN/maimaiDX-CN-songs-database/main/maidata.json` | `Ver.CN1.60` / 2026-12-17 | 1324 首歌 |

本地快照在 `data/region_sources/`（不进 Git），由：

```bash
python3 scripts/build_regions.py --download
python3 scripts/build_regions.py
```

生成 `data/regions.json`。`web/build.py` 会把每张谱面的 `regions` 写进 `web/data/charts.json`；API 读取同一份 `data/regions.json`。源文件 SHA-256、版本、日期和统计都记在生成的 `regions.json` 的 `sources`/`stats` 里。

## 元数据匹配（ID / 类型 / 难度，不用标题模糊匹配）

- features 的 `[DX]` 谱：metadata `music id = song_id - 10000`，类型 `type=1`。
- `[SD]` 谱：metadata `music id = song_id`，类型 `type=0`。
- `[宴]` 谱：metadata `music id = song_id`，类型 `type=2`；metadata 的宴谱没有普通难度索引。
- 普通难度：features `Basic/Advanced/Expert/Master/Re:MASTER` 对应 metadata chart 的 difficulty index `0/1/2/3/4`（features 的 difficulty 数值是 1–5；chart_id 后缀是 2–6）。
- 元数据谱面的可用区域取 compacted chart 的第 8 项 `availableRegions`（`jp/intl/us/cn`）。没有找到元数据谱面的记为未知/旧谱。

## 国服交叉校验

CN 数据库没有歌曲/谱面 ID，只有标题、作曲/艺术家和 SD/DX 各级 `lev_*` / `dx_lev_*` 字段。

- 用**精确归一化标题**匹配；唯一重复标题 `Link` 用艺术家区分。不使用标题模糊匹配来补歌。
- SD 谱要求 CN 库有 `lev_bas/adv/exp/mas/remas` 对应字段；DX 谱要求 `dx_lev_*` 对应字段。
- SD/DX 的 CN 以 CN 数据库为准：元数据说有 CN、但 CN 库没有该类型/难度的，`cn` 会被移除；元数据没有 CN、但 CN 库有的，会补上 `cn`（本次为 0）。CN 库没有 ID，不能反推其他区域。
- **宴不进入 CN**：CN 数据库没有宴谱难度字段，无法独立验证 CN；即使元数据标了 `cn` 也不采信。因此本次所有 128 张宴谱都不在 CN 白名单；其中 99 张在元数据中有记录（84 张元数据曾标 CN，被保守移除），29 张在元数据/CN 库都找不到。JP / INTL / US 按元数据可用性保留；JP/全部模式仍可用（例如 `100018-7`）。

## 统计（按 features 7095 行；区域可重叠）

| 项目 | 数量 |
|---|---:|
| 全部谱面 | 7095 |
| 有 `cn` | 5653（唯一 chart_id 5645；8 个重复 chart_id 都是 CN） |
| 有 `jp` | 6238 |
| 有 `intl` | 6050 |
| 有 `us` | 5824 |
| unknown/old（无任何区域记录） | 758 |
| 元数据匹配成功 / 找不到 | 6337 / 758 |
| CN 元数据初值（非宴，未复核） | 5708 |
| CN 数据库否决的元数据 CN | 55 |
| 元数据无 CN、CN 库也无该谱 | 530 |
| CN 元数据被宴策略移除 | 84 |
| 宴谱总览 | 128（99 元数据有记录，29 未知） |
| 歌曲（metadata music id 合并 SD/DX；缺失用 feature song_id） | 1732 |
| 有 CN 的歌 / 没有 CN 的歌 | 1322 / 410 |

口径差异说明：`5708 + 530 + 857 = 7095` 是初核口径，其中 857 = 非宴 metadata 缺失 729 + 宴 128。本脚本把宴单列为国服不可用（99 有元数据但 CN 未验证 + 29 未知），因此最终是 **CN 5653（复核后）**、**明确非 CN 684（530 + 55 + 99）**、**unknown/old 758（729 + 29）**；5653+684+758=7095。metadata 有记录但 CN 被否决的 55 张仍保留其他区域标签，不当作“未知”。

歌曲统计按 metadata music id 合并 SD/DX（缺失时用 feature song_id）；如果用“feature song_id + 类型”计数，则是 1803 个变体、1382 个带 CN、421 个没有 CN。页面/接口按**谱面**过滤，不用歌名或歌曲并集的一刀切。

## 默认与切换

- 默认 `region=cn`；可传 `jp` / `intl` / `us` / `all`。UI 提供国服/日服/全部。
- 过滤条件：`region_mode in chart.regions`；`all` 不筛（包括 unknown）。区域只按谱面判断。
- 目标本身不在区域时，API 返回中文 `region_unavailable`；UI 在目标详情/练法页显示“这首歌国服没有（日服可用）”并允许切日服/全部，不生成国服链。
- 目标在区域内但候选不足时，`/api/chains` 仍走自动放宽；返回 `reason` 会带“当前仅使用国服谱面...”，前端提供切区域和放宽按钮；不会静默少歌。
- 国服模式下所有链节点（多链、整谱 fallback、焦点链、能力页紫谱链）都来自 CN 过滤后的 rows；拆歌目标也先过目标区域检查。客户端离线备用链也用 `regionFilteredCharts()`，不会绕过区域。
- B50 / 能力页自己的成绩不按区域过滤；B50 分数、全成绩、B50 评价保留。能力页的吃分推荐与紫谱练习顺序按当前区域筛选（默认 CN），以免推荐国服打不了的歌。B50/能力页关联谱面显示区域标签。
- CLI `chain` / `segment` / `greedy` / `weak_chain` 都有 `--region`，默认 `cn`；目标/候选池同样过滤。

## 已知局限

- 元数据只包含当前版本曲库；旧谱/未收录会落入 unknown，国服模式下不出链，全部模式下可见。
- CN 数据库没有唯一 ID，且不覆盖宴；标题/艺术家匹配只做精确归一化，无法解决未来标题完全相同且艺术家也相同的叠曲。
- 元数据与 CN 数据库日期不同（2026-09-17 vs 2026-12-17），新歌可能元数据缺、CN 库有；当前这类新增为 0。
- metadata 的 `regionVersionOverride` 未用于可用性判断；这里只用 `availableRegions` 的并集。
- 宴的国服可用性未验证，采用保守策略；若以后拿到可验证的 CN 宴谱数据，需要重新跑构建脚本并更新此策略。
- 区域是“谱面在某区域可用”，不表达上下架时间；国服已下架但元数据/CN 库仍记录的旧谱可能仍被视为 CN。此限制需要在数据源提供下架信息时再处理。

## 构建与测试

```bash
python3 scripts/build_regions.py --print-stats
python3 -m unittest tests.test_regions
```

`tests/test_regions.py` 覆盖统计/来源、每张谱面的区域记录、全部 5645 个 CN chart_id 的 CN 目标解析、六难度链节点 CN 校验、随机 20 条链抽检、整谱 fallback、焦点链、JP-only/unknown/宴拦截与切 JP、CN Master 不生成非 CN Re:MASTER、能力紫谱链、B50 自有成绩不被区域筛选、国服不足原因与切区域、区域拆歌。
