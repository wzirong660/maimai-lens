# 机厅数据（Arcadegent 中国子集）

本目录是 `#/arcades` 机厅/工具页的数据源，来源于 [Arcadegent 合并机厅数据集](https://github.com/Vorest3679/Arcadegent)（`datasets/arcades`，快照 2026-11-29，7,543 家）。本目录只保留 `country_code=CN` 的 **4,152** 家门店，并做字段裁剪；这是 MPL-2.0 的衍生数据文件。

## 来源与署名

- BEMANICN 全国音游地图：<https://map.bemanicn.com>
- nearcade：<https://nearcade.cn>（<https://github.com/Naptie/nearcade>）
- Zenius -I- vanisher.com：<https://zenius-i-vanisher.com/v5.2/arcades.php>（海外来源，经由 nearcade）
- 合并发布：Arcadegent <https://github.com/Vorest3679/Arcadegent>

## 许可

数据文件（`arcades-cn.jsonl.gz`、`manifest.json`）以 **MPL-2.0** 提供，全文见同目录 `LICENSE`。仓库其余代码仍按根目录 MIT。保留 `LICENSE`、`manifest.json`、`SOURCE_README.md` 与 `arcadegent-manifest.json`；再分发或修改时继续以 MPL-2.0 提供数据文件。

## 文件

| 文件 | 内容 |
|---|---|
| `arcades-cn.jsonl.gz` | 中国 4,152 家；字段裁剪 + gzip |
| `manifest.json` | 行数、机种/坐标统计、来源、快照、SHA、裁剪字段 |
| `arcadegent-manifest.json` | Arcadegent 上游 manifest |
| `LICENSE` | MPL-2.0 全文 |
| `SOURCE_README.md` | Arcadegent 数据目录说明 |

## 裁剪/脱敏

保留：名称/拼音/地址/交通、省市区、坐标与 `coord_system`、营业时间、价格、来源、更新日期、机台 `title_id/title_name/machine_group/quantity/version/coin`。

丢弃：门店级评论、机器级评论、原始抓取载荷、图片、认领者/所有者、收藏、内部标记、创建时间、原始地区链。原始数据集已做脱敏；本页不展示任何个人识别信息。

## 坐标

- `coord_system=gcj02`：中国大陆/港澳，4,004 家（舞萌 3,410 家），进入高德 GCJ-02 地图。
- `coord_system=wgs84`：台湾/海外，3,479 家中全球数据；本中国子集 88 家（舞萌 75 家），只在列表/详情显示，不直接叠加到高德瓦片。
- 无坐标：中国子集 60 家（舞萌 46 家），列表/详情保留，地图不可见。
- 默认舞萌 3,531 家可搜/筛/点详情；地图可叠加 3,410 家。

## 更新

```bash
.venv311/bin/python scripts/update_arcades.py
# 或离线使用已下载的 jsonl：
.venv311/bin/python scripts/update_arcades.py --source /path/to/arcades.jsonl
```

脚本下载 Arcadegent 的 `arcades.jsonl`、`manifest.json`、`LICENSE`、数据 README，校验上游 manifest 的 SHA-256，再构建中国子集和 gzip。更新数据后重启 `com.maimai-lens.server`；页面默认显示当前快照日期。数据源是静态快照，不自动回写上游。

## 来源状态接口

服务器状态卡片调用 [isMaiDown](https://mai.chongxi.us) 的公开 `/api/bot`（来源：isMaiDown by Chongxi），30 秒内存缓存；失败显示“暂不可用”，不伪造状态。可用 `MAIMAI_LENS_ISMaiDOWN_URL` 覆盖源地址。
