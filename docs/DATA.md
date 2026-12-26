# 数据与隐私

> **2026-12-24（方案 A）**：首次绑定只做登录/全量抓取，**不自动捕获凭据**。需要自动更新时，在已绑定 B50 页用一张全新的第二张二维码点击「启用自动更新」；只调用 `get_uid_encrypted` 并用新凭据拉一次成绩与当前 raw 做账号指纹校验，不标题登录、不等待 62 秒；校验通过才保存 `arcade_credential.json`（600）。失败/不同账号/过期码不写凭据、不改 raw。历史一码真机首测捕获失败（`AimeServerError`），因此停用一码主流程；方案 A 第二张码真机启用已于 2026-12-24 03:17 成功（uid 11753521；enable 1.53s；指纹 1613/1613/1613），随后不扫码刷新成功（0.42s）；错误/过期/不同账号码仍待验收。

这个项目的原则是：**代码公开，玩家数据只留在本机。**

## 仓库里有什么、没有什么

| 内容 | 是否进 Git | 说明 |
|---|---|---|
| 解析 / 分析 / 链路 / Web 代码 | ✅ | MIT |
| schema、示例配置、测试 fixture | ✅ | 合成或脱敏数据 |
| 玩家原始响应（二维码抓到的全部 JSON） | ❌ | `data/players/<uid>/`，已忽略 |
| 玩家头像 / 个人成绩 / PC / 段位 | ❌ | 同上 |
| 二维码字符串、登录 token、cookie | ❌ | 只在内存里用；抓取脚本不保存 token |
| 长期自动更新凭据（加密 userId） | ❌ | `data/players/<uid>/arcade_credential.json`；chmod 600；只能在 B50 页用第二张新码「启用自动更新」并完成成绩指纹校验后保存；之后读取简化成绩无需二维码 |
| 自动更新失败状态 | ❌ | `data/players/<uid>/auto_refresh_state.json`；chmod 600；只记录最近一次失败，不修改旧成绩；刷新成功后删除 |
| 回顾历史快照 | ❌ | `data/players/<uid>/history.jsonl`；chmod 600；完整绑定/自动或手动刷新追加；只从 2026-12-24 上线后开始，不能回填过去 |
| QQ 绑定关系 / 绑定码 / 内部桥 token | ❌ | `data/qq_bridge/`（目录 700）；`bridge.sqlite`、`secret`、`token` 600。6 位码和 QQ openid 都只存 HMAC-SHA256 摘要（openid 不存明文，仅可选昵称显示）；不写公开仓库、日志、页面源码；桥只监听 127.0.0.1 并用 token |
| QQ 图片卡缓存 | ⚠️ 运行产物 | 只写 `~/.dsh-qqbot/workspace/qq-outbox/`（可由 `MAIMAI_LENS_QQ_OUTBOX` 配置），目录 755、PNG 644，文件名为 `qq-<type>-<HMAC>.png`，不含 UID/openid；内容是当前玩家自己的成绩/B50 图卡。旧图 7 天清理；不进入 `data/`、不写入公开仓库，也不暴露整个 `data/` 目录 |
| 谱面 simai / 曲绘 / 歌曲数据库 | ❌ | 由使用者用自己合法拥有的来源生成（如 Maichart-Converts） |
| `features.jsonl`、`normalization.json`、`chart_stats.json`、`aliases.json` | ❌ | 本地构建或从社区来源导入 |
| `data/arcades/` 中国机厅子集 | ✅ | Arcadegent 公开数据集衍生，MPL-2.0；4,152 家、字段裁剪、无个人数据；保留 LICENSE/manifest/来源 |
| 账号密码、PAT、SSH key | ❌ | 从不写入仓库 |

`.gitignore` 会忽略 `data/*`、`web/data/`、`web/covers/`、`*.jsonl`、证书和 `.env`；`data/arcades/` 是例外（公开、脱敏、MPL-2.0，随包携带）。提交前可以跑：

```bash
python3 scripts/check_no_private_data.py   # 检查 tracked 文件里有没有玩家数据 / 二维码
```

## 本地目录

```
data/                     # 玩家/本地游戏数据被 .gitignore 忽略；data/arcades/ 为公开机厅数据例外
  players/<uid>/
    raw.json              # 二维码全量抓取（原始响应；勿分享）
    arcade_credential.json # 长期只读加密 userId（自动更新用；勿分享）
    auto_refresh_state.json # 最近一次自动更新失败状态；成功后删除
    history.jsonl         # 回顾历史快照（追加式；600；上线后开始）
    icon.png              # 游戏账号头像（iconId；公开游戏图标，不保存真人玩家肖像）
    profile.json          # 归一化后的玩家档案（后续生成）
    snapshots/            # 每周成绩快照（后续生成）
  features.jsonl          # 从 simai 生成的谱面特征
  normalization.json      # 特征缩放
  chart_stats.json        # 可选：全服平均 / 拟合定数
  aliases.json            # 可选：歌曲别名
  pc_records.json         # 可选：兼容旧数据的 PC/成绩
data.example/             # 提交到仓库的 schema 与合成示例（不含真人数据）
```

`MAIMAI_LENS_DATA`、`MAIMAI_LENS_CHARTS` 可以指向仓库外的目录；网页版 `build.py` 生成的 `web/data` 和 `web/covers` 也被忽略。

## 回顾与全成绩

- `/api/scores` 和 `/api/review` 只读当前会话玩家；不接受 `uid` 查询参数。数据由当前 `raw.json` 在本地匹配 `features.jsonl` 生成，不另存一份成绩；`12025` 只在显示层补已知标题，谱面档案仍缺失，不伪造定数/单曲 Rating。
- 回顾历史 `/api/review` 读取 `players/<uid>/history.jsonl`；每次完整绑定（`save_raw`）和每次自动/手动刷新成功后追加紧凑快照（时间、rating、b35/b15、总 PC、courseRank、scoreCount、highestRating、source）。失败刷新不写；enable 第二张码不写（不改变成绩）。**这个文件从本功能上线后开始，不补过去**。
- 最近活动只来自 `GetUserActivityApi.userActivity.playList`（最多 15 条），过滤 login/活动类非游玩事件；展示的是活动，不是每一局成绩。课程记录只来自 `GetUserCourseApi.userCourseList`；当前只映射可确认的 `004..010` 标准段位，其它保留 #ID。
- PC / FC / FS / 活动封面等来自最近完整扫码；自动更新只刷新达成率/DX/B50，因此回顾页 PC/FC/FS 可能陈旧，页面已标注。回顾不展示排名/百分位；总达成率取 `GetUserDataApi` 汇总（不含宴）。（实现见 `maimai_lens/review.py`、`scores.py`、`history.py`。）

## 曲库试听（LXNS 公开音源）

- 本项目不盈利；试听只在线流播；不生成/不保存音频文件：浏览器 `audio` 元素直接在线流播 `https://assets2.lxns.net/maimai/music/{cueId}.mp3`。`cueId = song.id % 10000`；构建时若 feature 行有显式 `cueId`/`cue_id` 则优先，生成 `cue_id` 写入 `web/data/charts.json`（被 gitignore 的构建产物）。
- 项目目录、数据包、Release 不含音频；服务端不代理/不下载/不缓存音频；不提供下载按钮。浏览器媒体缓冲是播放所需，不是项目存储。
- 详情固定标注“LXNS 落雪咖啡屋公开音源 · 非盈利社区工具，仅在线播放，不存储音频”；源失败只显示“试听暂不可用”和外链，不换源。
- 缺 features/缺 ID 的曲目没有 cueId，保持不可用；`web/test_audio.js`、`tests/test_audio_preview.py` 覆盖 cueId 映射和“无音频文件入库”。

## QQ 绑定与群全功能（图片卡优先）

- 网站 `#/b50` 的“绑定 QQ”只使用当前浏览器会话的 `ml_sid → uid`；`POST /api/qq/bind-code`、`GET /api/qq/status`、`POST /api/qq/unbind` 都不接受 uid/openid 参数。绑定状态只返回昵称和短 HMAC 标识，不返回完整 openid/UID。
- 6 位绑定码 600 秒有效、一次性；同一玩家重新生成会作废旧码；生成 5 次/10 分钟，绑定尝试 10 次/10 分钟（另有全局上限）。无效/过期/已使用统一中文文案，避免暴露码是否存在。
- 本地 CLI `scripts/qq_bridge.py` 直接读取 `data/qq_bridge/bridge.sqlite`，不经过网络；新群 agent 入口为 `command --openid ... --text ...`，返回 `caption/images/link/fallback_text`。`handle --text "B50"` / `"绑定 123456"` 保留纯文本兼容；`--json` 返回结构化。B50 摘要只返回绑定玩家自己的玩家名、Rating、B35/B15、最高达成率（非宴）、刷新时间、B35/B15 前 3 与网站链接；不返回 UID/openid。
- 图片卡由本地 Chromium headless + `web/qqcards.css` 生成（普通卡 1080 宽）；B50/能力默认同一张 `b50poster.js` renderFull 1200×3458 完整玩家能力画像，数据来自当前玩家 raw/解析，不写死旧海报名字/旧值；不再发单独紧凑 B50/能力卡。HTML 只含当前玩家显示数据，不含 openid/UID/内部路径。图片写到 `~/.dsh-qqbot/workspace/qq-outbox/`（白名单目录）；缓存按玩家+数据 mtime+模板（画像 `portrait-v1`，其他 `qqcards-v6`），文件名 HMAC，不含 UID/openid；旧图 7 天清理。
- “最近游玩”接口最多 15 条；117/106 过滤非游玩并按时间/曲目/难度去重后均为 9 条，卡片注明不是逐局历史。缺 features 的 12025 在查成绩中显示定数未知/不参与 Rating，不伪造数值。
- 内部 HTTP 桥只在主服务进程内的 `127.0.0.1:8766`，要求 `X-QQ-Bridge-Token`（token 文件 600），提供 `/api/qq/command` 等。公网网站 8765 没有 `/api/qq/bind`、`/api/qq/command` 路由；公网 8766 不可达。桥接请求日志只记方法与路径，不记 query/body；网站 API 日志也不记 query。
- 绑定关系数据库、secret、token 都不进 Git；`data/` 已被 `.gitignore` 忽略。`pipeline/qq_group.json` 测试群标识保持本地 600，未写入仓库/报告。排卡默认店由本地 `queue-admin --group-file` 一次性读取该文件，只把群标识 HMAC 存入 `data/queue/`，不输出、不改文件。

## 排卡数据

- 站内/QQ 共用的自助排卡在 `data/queue/queue.sqlite`（600，目录 700）；只存队列条目、通知 outbox、群默认店（群标识 HMAC）、限流事件；不写成绩/凭据。
- 通知表为了美咕噜能实际发送，包含目标 `openid` / `group_openid` 原文；CLI `notifications --list` 只显示内部 id、脱敏目标和文本，完整映射只允许通过 `--export-targets PATH` 写入本地 600 文件；公开 API、报告、日志不输出这些值。`data/queue/secret` 600，用于目标脱敏。
- 当前测试群默认店由本地配置写入为 `猫窝（大石店）`（10014418，广州，5 台舞萌）；当前数据快照没有“广州 AKIBAGO 6 台”，AKIBAGO 上海为 7 台。默认店允许已绑定群成员修改，未加管理员白名单（测试群边界）。
- 队列状态：waiting 6h、called 15m 自动过期；完成/取消/过期推进下一位；服务重启从未过期 SQLite 行恢复；后台 30 秒 sweeper。页面不伪造队列数据。

## 机厅地图数据

`data/arcades/` 是 Arcadegent 合并机厅数据集（`datasets/arcades`，2026-11-29 快照）的中国子集，4,152 家；默认舞萌 3,531 家，其中 GCJ-02 3,410 家可叠加到高德地图。数据为 MPL-2.0，来源 BEMANICN 全国音游地图 / nearcade / Zenius -I- vanisher.com，随目录保留 `LICENSE`、`manifest.json`、`arcadegent-manifest.json`、`SOURCE_README.md`。字段已裁剪：去掉门店/机台评论、原始载荷、图片、认领者/所有者、收藏与内部标记；仅保留公开机厅信息和机台数量/版本/价格。更新用 `scripts/update_arcades.py`。服务器状态来自 isMaiDown 公开 `/api/bot`，30 秒缓存；不写玩家数据。

## 分段索引

`data/segments.jsonl.gz` 是多链路径使用的谱面派生数据：每张谱 8 个等时段的 38 维 fine-tag 向量、NPS 与 2 秒峰值。它不含玩家数据，但需要本地 simai 谱面文件才能生成：

```bash
MAIMAI_LENS_CHARTS=/path/to/charts .venv311/bin/python scripts/build_segments.py
```

没有这个文件时，`/api/chains` 会返回 503，网页自动退回整谱单链，不影响 B50 与分析。

## 二维码抓取

`scripts/extract_player_qr.py` 可以一次读取二维码登录可访问的 `GetUser*` 接口，保存到 `data/players/<uid>/raw.json`。它需要 `nonebot-plugin-rikka-extra` 的 Python 环境。二维码本身是一次性的、只在当前进程内存中使用；网页首次绑定只做登录/全量抓取，**不自动捕获凭据**。需要自动更新时，在 B50 页点「启用自动更新」，使用**第二张全新二维码**；服务只调用 `get_uid_encrypted` 并用新凭据拉一次成绩与当前 raw 做账号指纹校验，不标题登录、不等待 62 秒；校验通过后才保存 `arcade_credential.json`（600）。失败、过期码、不同账号都不会写凭据或改 raw。二维码不会写入 raw、凭据、状态文件或日志。抓到的 JSON 里有玩家 ID、昵称、成绩、道具等，凭据文件与玩家目录都**不要提交或发到公共频道**。`arcade_credential.json` 与 `raw.json` 的权限都应为 600；如果不再需要自动更新，删除凭据文件即可，后台线程会跳过。

如果要把这个项目公开部署给别人用：

- 默认的 `web/api_server.py` 只绑定 `127.0.0.1`；**不要把 8765 直接暴露公网**。
- 小范围测试可以设置 `MAIMAI_LENS_INVITE` 共享邀请码，并通过 HTTPS 隧道（Cloudflare Tunnel / Tailscale Funnel 等）对外；每个浏览器有独立的会话 cookie，数据按玩家分目录保存，互不可见。
- 不要设置 `MAIMAI_LENS_DEV_UID`（它会让未绑定的访客直接看到该玩家数据）；也不要绑定 `0.0.0.0` 到没有 TLS/限流的公网接口。
- 每次 `POST /api/b50` 在登录、数据抓取、raw 保存和 profile 构建后返回；绑定**不调用**凭据捕获，也不生成 `arcade_credential.json`。官方 `sdgb_client` 会话继续在后台完成原始 62 秒安全等待、退出请求和 `isLogin=false` 确认。返回后该 uid 的玩家锁和绑定槽位仍保留到后台登出结束/失败才释放，第 N+1 个请求因此排队；同一 uid 的后续绑定或手动 `/api/refresh` 在窗口内立即返回 409。默认 12 路（`MAIMAI_LENS_BIND_CONCURRENCY` 可调，非法/小于 1 回退 12），当前测试服配置 12 路；绑定不占用手动刷新/自动更新之间的 `_bind_lock`。绑定二维码只在内存中使用，不落盘/不写日志。
- **自动更新启用**（方案 A）：`POST /api/auto-refresh/enable` 需要已有会话 Cookie；使用另一张全新二维码，只调用 `get_uid_encrypted`，并用新凭据拉一次成绩与当前 raw 作账号指纹校验（不标题登录、不等待 62 秒、不占绑定槽位）。只有校验通过才保存 `arcade_credential.json`（600）；失败/不同账号/过期码不写凭据、不改 raw。之后后台自动更新由 `MAIMAI_LENS_AUTO_REFRESH_MINUTES` 控制（默认 30 分钟，`0` 关闭），只读取简化成绩（不含 PC / FC / FS）；失败不改旧 raw，B50 显示“自动更新失效，请重新启用”。
- 后台登出可观测性：`data/players/<uid>/pending_logout.json` 只在后台安全登出未确认期间存在，不包含二维码或 token；成功确认后删除，失败保留并记录错误。sdgb_client 本次清理内部有 3 次“登出+验证”尝试；最终失败后体验版不持久化 token，无法安全手动重试，只能等官方会话释放或重新扫码。服务启动时会打印残留 marker（含 uid），`GET /api/health` 返回 `pending_logout_count` / `pending_logout_error_count`。因此进程重启后不要把 HTTP 已返回当成已完成官方登出；维护者应检查这些 marker/账号。
- 当前没有账号体系、密码找回或删除接口；公开大规模使用前需要补上账号、真正的鉴权、删除与审计。API 已加按 IP 滑动窗口限流（`/api/chains` 60/分钟、`POST /api/b50` 30/10 分钟、`POST /api/refresh` 20/分钟、`POST /api/auto-refresh/enable` 20/10 分钟等）和邀请码错误尝试限制（10 次/10 分钟）；限流是内存态、重启用重置，且不是鉴权。当前 8 位固定邀请码建议在公开分享前换长随机码。
- 手动备份/恢复：`scripts/backup_data.py` 生成 `data/backups/maimai-lens-backup-*.tar.gz`（chmod 600，未加密），包含 `players/`、`sessions.json`、`national_ranks.json`；`scripts/restore_data.py <archive> --dry-run`，停服务后 `--yes` 恢复，恢复前默认再存 `maimai-lens-pre-restore-*.tar.gz`。恢复是 overlay，不删除当前比备份更新的玩家目录；自动备份/离机备份尚未实现。详情见 [EXPERIENCE_LIMITS.md](EXPERIENCE_LIMITS.md)。
- B50 完整版画像使用当前玩家数据：B50/能力/分析接口 + 头像 `GET /api/avatar`（需要会话 cookie，读取 `data/players/<uid>/icon.png`）。头像是游戏账号的 `iconId` 图标（来自公开 lxns 头像资源，缓存在本地）；`GetUserPortraitApi` 的真人玩家肖像不抓取、不落盘、不展示，历史 `portrait*.jpg` 与 raw 中的肖像字段已清除。图像在浏览器本地 Canvas 生成，头像不进入公开静态目录。全国排名百分比读取手工维护的 `data/national_ranks.json`（当前账号按用户给定记录 15.2%）；它不是官方实时排名源，需自行更新，缺失时画像回退为 Rating 段位色标。

## 删除自己的数据

```bash
rm -rf data/players/<你的 uid>
```

（后续会提供 `scripts/forget_player.py` 做同样的删除，并清理本地缓存。）玩家目录同时包含头像、完整成绩、自动更新凭据和失败状态文件，删除后会立即失去自动更新能力；服务进程定时任务会跳过不存在的目录。

## 第三方数据

`chart_stats`（水鱼）、别名库（落雪）、谱面文件（Maichart-Converts）等属于各自作者/社区；仓库不打包它们，使用时请遵守对应来源的许可和署名要求。本项目与 SEGA / 华立官方无关，不包含官方谱面、曲绘或音乐文件。
