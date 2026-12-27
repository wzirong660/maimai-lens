# data/

本地数据目录，**不进入 Git**。需要自己准备或由数据包/脚本生成：

| 文件 | 说明 |
|---|---|
| `features.jsonl`、`normalization.json`、`parse_report.json` | `python3 -m maimai_lens build-features` 从谱面生成 |
| `aliases.json` | 曲目别名：`{song_id: [别名, ...]}` |
| `chart_stats.json` | 可选：全服平均 / 拟合定数 |
| `players/<uid>/raw.json` | 本人扫码绑定后的成绩原始数据；只存本地 |
| `players/<uid>/history.jsonl` | 个人历史快照；只存本地 |
| `players/<uid>/arcade_credential.json` | 可选自动更新凭据（600；只存本地） |
| `backups/` | 本地备份（600；不要提交或外传） |
| `segments.jsonl.gz` | 分段多链索引（不含玩家数据） |
| `regions.json` | 谱面区域数据（不进 Git，按 `REGIONS.md` 生成） |

环境变量：`MAIMAI_LENS_DATA` 指向本目录（默认 `./data`）。数据与隐私约定见根目录 README。
