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
| `players/<uid>/arcade_credential.json` | 自动更新用的长期只读加密 userId（已有凭据可继续用；当前新绑定暂不自动生成；不要提交） |
| `national_ranks.json` | 可选：B50/能力页与完整画像显示的手工维护“全国前 X%”；格式例如 `{"11753521":{"top_percent":15.2}}`，不是官方实时排名源 |
| `segments.jsonl.gz` | 分段多链索引（每张谱 8 段的 fine-tag 向量）；由 `scripts/build_segments.py` 从谱面文件生成，不含玩家数据 |

环境变量：`MAIMAI_LENS_DATA` 指向本目录（默认 `./data`）。
