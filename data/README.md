# data/

这个目录**不进 Git**。你需要自己放：

| 文件 | 说明 |
|---|---|
| `features.jsonl` | `python3 -m maimai_lens build-features` 生成 |
| `normalization.json` | 同上 |
| `parse_report.json` | 同上 |
| `aliases.json` | 曲目别名：`{song_id: [别名, ...]}`（落雪/社区别名库） |
| `pc_records.json` | 成绩列表，字段 `musicId/level/achievement/playCount` 或 `id/level_index/achievements/play_count` |
| `chart_stats.json` | 可选：水鱼 `chart_stats`（`{"charts": {...}}`） |
| `players/<uid>/arcade_credential.json` | 自动更新用的长期只读加密 userId（只有在 B50 页用第二张新码「启用自动更新」并完成成绩指纹校验后保存；chmod 600；不要提交） |
| `players/<uid>/auto_refresh_state.json` | 最近一次自动更新失败状态；成功后删除；不修改 raw；不要提交 |
| `players/<uid>/history.jsonl` | 回顾页历史快照（追加式；完整绑定/自动或手动刷新各写一条；600；从 2026-12-24 上线后开始；不回填过去） |
| `backups/` | 手动备份归档（600，未加密）；由 `scripts/backup_data.py` 生成；不要提交/外传 |
| `national_ranks.json` | 可选：B50/能力页与完整画像显示的手工维护“全国前 X%”；格式例如 `{"11753521":{"top_percent":15.2}}`，不是官方实时排名源 |
| `segments.jsonl.gz` | 分段多链索引（每张谱 8 段的 fine-tag 向量）；由 `scripts/build_segments.py` 从谱面文件生成，不含玩家数据 |
| `regions.json` | 谱面级 CN/JP/INTL/US 区域与统计；由 `python3 scripts/build_regions.py` 从 `region_sources/` 的元数据与国服库生成；不进 Git |
| `region_sources/meta.compacted.json` | `realtvop/maimai_music_metadata` 快照（1646 首，MAGiCAL 2026-09-17）；`--download` 可更新 |
| `region_sources/maidata.json` / `cn_README.md` | `CrazyKidCN/maimaiDX-CN-songs-database` 快照（1324 首，Ver.CN1.60，2026-12-17）与版本说明；`--download` 可更新 |

环境变量：`MAIMAI_LENS_DATA` 指向本目录（默认 `./data`）。API 限流、邀请码错误尝试限制和手动备份/恢复见根 [README](../README.md) 与 [体验版限制](../docs/EXPERIENCE_LIMITS.md)；备份/恢复：

```bash
.venv311/bin/python scripts/backup_data.py
.venv311/bin/python scripts/restore_data.py data/backups/maimai-lens-backup-*.tar.gz --dry-run
# 停服务后确认:
.venv311/bin/python scripts/restore_data.py data/backups/maimai-lens-backup-*.tar.gz --yes
```


## 区域数据（2026-12-23）

`regions.json` 的构建与匹配规则见仓库根 [REGIONS.md](../REGIONS.md)。要点：

- 元数据按 **ID/type/difficulty** 匹配：DX `song_id-10000`、SD 原 ID、宴原 ID+type 2；不靠标题匹配。
- CN 用国服库精确标题 + Link 艺术家消歧 + SD/DX 各级字段复核；元数据 CN 无国服库证据会被否决。
- 宴没有国服难度字段，全部不进入 CN；JP/INTL/US 按元数据保留。
- 本次 7095 张谱：CN 5653（唯一 chart_id 5645）、JP 6238、INTL 6050、US 5824、unknown/old 758；歌曲 1732（有 CN 1322 / 无 CN 410）。
- `MAIMAI_LENS_DATA` 指向本目录时，`web/build.py` 会把 `regions` 合并进 `web/data/charts.json`；API/CLI 运行时直接读 `regions.json`。没有该文件时区域标签为空且默认 CN 会拦掉所有目标，因此部署前必须先生成它。
- 重新构建：`python3 scripts/build_regions.py --download` 后 `python3 scripts/build_regions.py`，必要时 `python3 web/build.py` 重建静态数据。
- 区域/版本元数据会陈旧：CN/JP 版本更新后需重跑 `scripts/build_regions.py`；B15 规则变化需按 [docs/METHOD.md](../docs/METHOD.md) 复核。体验版不自动更新这些元数据。
