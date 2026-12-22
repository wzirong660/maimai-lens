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
| `b50_credentials.json` | 可选：`api_server.py` 存二维码登录凭证，**别提交** |

环境变量：`MAIMAI_LENS_DATA` 指向本目录（默认 `./data`）。
