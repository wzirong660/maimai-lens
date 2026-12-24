# maimai-lens 舞萌链路

把「舞萌 DX」的一张谱拆成**难点**，默认先给你一条普通玩家能直接照着练的简单顺序（默认 10 首含目标，可自己调长/调短）；完整算法结果和全部难点段练习顺序收在高级选项里。同时用你的 **B50 / 全部成绩 / 游玩次数（PC）** 找出真正的弱项和卡点。

> 非官方项目，与 SEGA / 华立无关。谱面、曲绘、音乐版权归原作者所有；本仓库**不包含**任何游戏数据。

## 功能

- **只看某一个难点（原拆歌）**：把目标谱按时间切成 N 段，每段算 38 个细标签（交互、楼梯、滑键、双押、变速、峰值密度…），标出这段的"难点"。
- **练习顺序（原链路 / 算法）**：
  - **Web 练法页**（`#/path/<序号>`）：默认给一条推荐练法，**默认目标 10 首（9 首练习 + 目标）**，不会为了首屏简短截短；结果页可用「短一点 / 长一点 / 恢复推荐设置」调节。首屏是目标、主要难点、一句话结论、路线一览、主按钮「生成练习分享图」和第一首；下方是纵向步骤卡，逐首说明练什么、为什么选它、练的是哪一段；最后回到目标。完整的多条难点段练习顺序保留在「高级选项 → 查看全部难点链 / 高级分析」，原技术树图、原始数据也都在里面。先拆目标再逆推，不要求候选谱的整谱 BPM / NPS 单调。
  - **简单练习分享图**：目标在顶，下面是一条从易到难的纵向主链，最后回到目标；每首写清练什么、为什么、对应哪一段。独立的技术树图按实际难点段数生成，继续作为高级版保留。
  - `chain`：DP 搜索一条从简单到难的路径（相似度 + 强度单调约束 + 定数步长；整谱相似度）。
  - `greedy`：从目标往下，每步找最相似的低定数谱（可限制每步最大降幅）。
  - `focus`：在 `greedy` 基础上只挑含有指定难点标签的谱。
  - `weak`：按你的弱项标签加权排序（需要先做 B50 分析）。
- **B50 分析**：
  - 细标签加权平均达成率（弱项 / 强项）
  - KNN 四象限：真卡点 / 没练 / 强项 / 已掌握（相对同类平均达成率 + 相对 PC）
  - 带 `log(PC)` 的 ridge 回归：每个配置的"个人系数"
- **能力页（#/ability）**：
  - 能力雷达：8 个分组相对全服同谱平均的加权残差
  - 术语解释：8 个分组各有「?」；雷达旁「这些词是什么意思？」列出玩家向说明。`手` 只把显示名改为「手序」（旧称/统计键仍为手），不改变数值、排序或残差口径；说明不是官方定义。
  - 短板 / 强项标签（细标签残差 + 权重）
  - B50 评价（等级分布、平均达成率 / 定数、B35 与 B15 均单曲、14.4+ 曲目）
  - 吃分推荐（只看下一档，按 rating 增量排序）
  - 紫谱推荐 + 练习顺序（以吃分推荐中的 Master 谱为目标，从练习起点向上生成贪心链；旧算法不变）
  - 一键生成能力海报 PNG、B50 专属分享图、B50 完整版玩家画像和分链训练树图（浏览器 Canvas 绘制，不依赖外部服务或 CDN；生成后可预览并保存到本机）
- **Web 版（PWA）**：首页只保留 B50 查分入口；绑定后才显示能力 / 谱面 / 分析导航，未绑定时仍保留次级“机厅”入口。谱面库（搜索含别名）、谱面详情、默认简单练法与高级全部难点链/树图、B50 页与 B50 专属 / 完整版玩家画像 PNG、分析页（四象限 / 弱项 / 真卡点）、能力页、详情页「只看某一个难点」、曲绘。`web/` 下是完整的纯静态应用，分析类功能由本地 API 提供。
- **轻量自动更新（先绑定，再单独扫码启用）**：首次绑定只做登录/全量抓取，不自动捕获凭据；绑定后在 B50 页点「启用自动更新」用一张全新的第二张二维码启用（只调 Aime 只读凭据接口 + 账号成绩指纹校验，不标题登录、不等 62 秒）。之后每 30 分钟和「同步成绩」都不再传二维码，只拉取达成率 / DX 分并重算 B50。见下方「自动更新」。
- **PC 回顾 / 全成绩（2026-12-24 第一批）**：新增「全成绩」`#/scores` 和「回顾」`#/review` 两个导航入口。全成绩页列出当前绑定账号全部成绩，支持曲名/别名、难度、评级、等级/定数区间、FC/FS/AP 状态筛选与 Rating/达成率/等级/PC 排序、40 条分页；谱面详情页显示「我的成绩」。回顾页聚合当前/最高 Rating、B35/B15、段位/Class、总 PC、全成绩数、首次/最近游玩、总 Sync/DX、按难度可折叠的总达成率、最近活动、32 条课程记录、PC/难度/等级/评级/FC-FS-AP 分布、常玩曲、收藏、官方推荐和本地历史快照。数据全部来自当前账号 `raw.json` 与 `history.jsonl`；不展示虚构排名。详见下方「PC 回顾与全成绩」。
- **曲库在线试听（2026-12-24）**：本项目不盈利；谱面详情接入 LXNS 落雪咖啡屋公开音源 `https://assets2.lxns.net/maimai/music/{cueId}.mp3`（cueId=song.id%10000；已有精确 cueId 字段优先）。仅用浏览器 audio 元素在线流播，不下载、不落盘、不进仓库/数据包/Release；初始不自动播放，支持加载/暂停/继续/重试，切歌/关闭页面停止；源失败显示“试听暂不可用”并保留外链。详情固定标注“LXNS 落雪咖啡屋公开音源 · 非盈利社区工具，仅在线播放，不存储音频”；猜歌/开字母仍无音频。
- **浅色毛玻璃界面**：网页使用浅色主题与 `backdrop-filter` 毛玻璃面板；固定背景层有缓慢漂移的雾面渐变色块、两条缓慢呼吸/漂移的低饱和柔光带、82 秒顶部光泽和细颗粒纹理。桌面端有不超过约 9px 的鼠标视差，移动端关闭；只动画 transform/opacity，遵循 `prefers-reduced-motion`（全部静止），不需要外部图片或字体。

## 安装

### 一键安装（推荐）

需要 **Python 3.11**（或先装 [uv](https://docs.astral.sh/uv/)，脚本会自动用它建环境）。macOS / Linux：

```bash
git clone https://github.com/wzirong660/maimai-lens.git
cd maimai-lens
bash scripts/install.sh
```

脚本会：建 `.venv311` → 安装 `.[web,arcade]`（含自动更新依赖）→ 下载共享数据包（[Release data-v1](https://github.com/wzirong660/maimai-lens/releases/tag/data-v1)，约 16 MB，含 features / chart_stats / 别名 / 曲绘）→ 生成 `web/data`。数据包**不含任何玩家数据**；如果 GitHub 下载太慢，可以先手动下载，再用 `MAIMAI_LENS_DATA_PACK=/path/to/maimai-lens-data-v1.zip bash scripts/install.sh`。

### 手动安装（自备数据）

```bash
git clone https://github.com/wzirong660/maimai-lens.git
cd maimai-lens
python3.11 -m venv .venv311
.venv311/bin/pip install -e '.[web,arcade]'   # 含 numpy、rikka-extra、自动更新依赖
# 不需要自动更新时用 .[web]；只需 CLI / 分析时用 .[stats]
# 只跑 CLI / 分析：pip install -e '.[stats]' 即可
```

## 运行网页版（每个浏览器独立绑定）

```bash
MAIMAI_LENS_DATA="$PWD/data" .venv311/bin/python web/api_server.py 8765
```

打开 `http://127.0.0.1:8765`，进 B50 页粘贴二维码文本 / 机台或微信链接，或上传 / 粘贴二维码截图。服务端会登录、抓取全成绩 / PC / 收藏 / 头像等数据并立即返回（设计目标约 5–10 秒）；官方会话的 62 秒安全登出及 `isLogin=false` 确认在后台继续，返回后该账号的玩家锁和绑定槽位仍保持到登出结束。数据保存在 `data/players/<uid>/`，其他浏览器看不到。

### 自动更新（先绑定，再单独扫码启用）

首次绑定不再要求自动启用；避免在每次绑定登录后反复尝试同码捕获：

- **首次绑定 / 完整重扫**：`POST /api/b50` 只做官方二维码登录和全量抓取（全成绩 / PC / FC / FS / 收藏等），**不调用 `get_uid_encrypted`**，不生成 `arcade_credential.json`，不写捕获失败红字；绑定响应和 B50 页显示「自动更新暂未启用」。首绑/完整重扫的二维码用完后已消耗。
- **单独启用入口**：已绑定且无凭据的 B50 页显示「启用自动更新」（刷新失效时为「重新启用自动更新」）。点击后要求一张**全新二维码**（第二张）；`POST /api/auto-refresh/enable` 只调用 `maimai-ffi.arcade.get_uid_encrypted` 获取长期只读凭据，并用该凭据拉一次成绩做校验；**不做标题登录、不等待 62 秒安全登出、不占绑定槽位**。二维码只在内存，不落盘/日志。
- **账号一致性校验**：新凭据拉到的成绩与当前浏览器绑定的 `raw.json` 比对（共同谱面覆盖 + 新成绩不得低于当前成绩；当前账号无成绩则拒绝）。不一致、过期/错误码、官方错误均返回明确错误；**不写凭据、不改 raw.json、不覆盖旧数据**。已有旧凭据在失败时保留。
- **成功后**：保存 `data/players/<uid>/arcade_credential.json`（600），清刷新失败状态，启用自动更新；B50 页出现「同步成绩」。之后后台每 `MAIMAI_LENS_AUTO_REFRESH_MINUTES`（默认 30）和手动同步都不再传二维码。PC / FC / FS 仍只来自完整扫码，自动更新只更新达成率 / DX 分并重算 B50；完整扫码按钮继续用于 PC / FC / FS 的显式更新。
- **刷新失败**：自动/手动刷新失败不写回旧 `raw.json`，只在 `data/players/<uid>/auto_refresh_state.json`（600）记录最后一次失败；B50 显示「自动更新失效，请重新启用」并保留旧 B50，刷新成功或重新启用成功后清除。
- **旧用户**：有会话 Cookie 但无凭据的已绑定用户，同样走 B50「启用自动更新」；不需要完整重扫。
- **锁与并发**：启用入口使用现有 `_bind_lock` 和同 uid 玩家锁，不改变 62 秒安全登出、绑定槽位或不同 uid 并发；绑定进行中手动启用返回 409。
- **安全**：二维码不写 raw、凭据、状态文件或日志；后端日志只记 `auto-refresh-enable` 状态。旧 raw 中历史 `auto_refresh_capture` 字段不再暴露到 API/页面。
- **API 限流**：`/api/chains` 60 次/分钟，`/api/scores`、`/api/review` 120 次/分钟，`/api/arcades`/`/api/arcades/map` 240 次/分钟，`/api/arcades/meta` 120 次/分钟，`/api/arcades/status` 60 次/分钟，`POST /api/b50` 30 次/10 分钟，`POST /api/refresh` 20 次/分钟，`POST /api/auto-refresh/enable` 20 次/10 分钟，其他 API 默认 300 次/分钟（`/api/health` 豁免）；错误邀请码同一 IP 10 次/10 分钟后 429。返回 `code=rate_limited` / `invite_rate_limited` 与 `Retry-After`。可用 `MAIMAI_LENS_RATE_LIMIT=0` 关闭；固定 8 位邀请码应在公开分享前换成 ≥16 位随机码。
- **扫码并发与安全登出**：`MAIMAI_LENS_BIND_CONCURRENCY` 默认 `12`（0/负数/非整数也回退到 12），当前测试服配置为 `12`；最多同时处理 N 个不同玩家的“绑定/后台安全登出”。POST 在数据抓取、raw 保存、profile 构建后返回，随后后台继续原始 62 秒等待、退出请求和 `isLogin=false` 确认；返回后玩家锁和槽位仍保留到登出确认（或清理失败）后才释放，因此第 N+1 个请求会等待约 60–70 秒。同一玩家在后台登出完成前再次绑定会返回 409，手动 `/api/refresh` 也会立即返回 409。服务日志会区分“data-visible / 返回”“background safe logout confirmed / failed”“slot-released”“auto-refresh-enable”；另有 `GET /api/health` 显示并发配置和未完成的登出 marker 数。
- **依赖**：`pip install -e '.[arcade]'`；未安装时网页仍可正常绑定 / 查分，只是「自动更新组件未安装」，也不会显示启用按钮。
- **官方没有公开的长期成绩 API**；这是社区接口的只读用法，不保存二维码或登录密码。自动更新接口不提供 FC / FS / PC，B50 由本地按达成率重算；规则变化或 AP 加成仍以完整扫码为准。
- **真机验证状态**：2026-12-24 03:03 首次“一码捕获”尝试失败（绑定 200/5.4s，捕获 `AimeServerError`，无凭据）；用户选择方案 A。2026-12-24 03:17 第二张新码走 `POST /api/auto-refresh/enable` **真机成功**：uid 11753521，HTTP 200，1.53s；捕获只调 Aime、无标题登录/无 62 秒等待；账号指纹 1613/1613/1613（overlap 1.0、not_lower 1.0）；`arcade_credential.json` 600 已保存，`auto_refresh_enabled=true`。随后不扫码 `POST /api/refresh` 200（0.42s，03:17:41），merge 0/0/1613，Rating 15289，`source=arcade_auto`、`pc_stale=true`，PC/FC/FS 仍标“来自 03:03 完整扫码”。我另在 03:18:36 复核一次无码刷新（200/0.384s）。错误/过期码和不同账号码仍未真机验收；成功路径已通过。

### PC 回顾与全成绩（2026-12-24 第一批）

- **导航与数据源**：顶部导航新增「全成绩」`#/scores` 与「回顾」`#/review`。两个页面只读当前浏览器会话对应的玩家，不提供 `?uid=` 参数；数据来自 `data/players/<uid>/raw.json`（`GetUserDataApi` / `GetUserActivityApi` / `GetUserCourseApi` / `GetUserMusicApi` / `GetUserFavoriteItemApi` / `GetUserRecommendRateMusicApi`）和新增的 `history.jsonl`，不另开重复成绩源。
- **回顾页总览**：当前/最高 Rating、B35/B15、courseRank 段位、classRank、总 PC（6929）、全成绩 1613、首次/最近游玩、总 Sync 1006、总 DX 2,781,524、总达成率 96.32%（不含宴的 1594 个有 rating 成绩；按难度用 `<details>` 折叠）；不展示排名/百分位。
- **最近游玩**：`GetUserActivityApi.userActivity.playList` 最多 15 条，过滤 login/活动类非游玩事件（当前账号 15→11 条），按时间倒序；显示时间、曲名、封面、难度、定数、当前最佳达成率/PC，并明确标注“最近 15 条活动，不是每一局成绩；已过滤非游玩事件”。
- **段位/课程**：32 条记录显示日期、bestAchievement、isLastClear、playCount、lastPlayDate。只将可确认的 `courseId` 末三位 `004..010` 映射为四段..十段（当前 11/32 条）；其余显示「课程记录 #ID」，不猜段位名。
- **PC 与成绩分布**：总 PC；按难度/按定数整数段（16 段）/评级分布；FC/FC+/AP/AP+ 与 FS/FS+/FDX/FDX+/SYNC 计数；PC 最高常玩曲 Top 10。宴计入 PC/成绩数，但不计入总达成率/rating。
- **收藏/官方推荐**：7 首收藏与 50 首官方推荐（第二屏轻量展示；推荐默认折叠）。另有 3 个非曲目收藏项只显示数量。
- **历史快照**：`data/players/<uid>/history.jsonl`（600）在每次完整绑定和每次自动/手动刷新时追加紧凑记录：时间、rating、b35/b15、total_pc、course_rank、score_count、highest_rating、source。当前 11753521 通过两次真实手动刷新生成了 2 条（03:36:13 / 03:36:15，Rating 与 PC 变化均为 0）；**不能回填过去，未编造历史**。页面在 ≥2 条后显示 Rating/PC 变化和记录列表；10667199 尚无快照。
- **全成绩页**：全部 1613 条（`GetUserMusicApi` 全量）按 40 条分页；支持曲名/别名/曲 ID 子串搜索、难度、评级、等级/定数区间、FC/FS/AP 状态筛选，按 Rating/达成率/等级/PC 排序；提供详情/链路入口。当前账号默认 Rating 排序、Master 864 首、AP 或以上 61 首、别名“乐意效劳”搜索 2 条均已核对。
- **单曲“我的成绩”**：曲库详情页新增面板，显示达成率、单曲 Rating、DX 分、PC、评级、FC/FS/AP；未打过的谱显示“未游玩”；未绑定显示明确空态。11835-6（Re:MASTER）显示 100.8282% / 297 / PC 4 / FC / FS+。
- **宴与缺失谱面**：全成绩页把 19 条宴成绩用 features 的「宴」行展示；宴不参与 Rating。当前国服 12025《魔法仕掛けのファンタジア》仍不在 `features.jsonl/regions.json`，标题通过已知曲库补丁显示，谱面详情、定数和单曲 Rating 仍明确缺省（不伪造）；10667199 有 2 条同类记录。
- **验收数据**：11753521 = 1613 首 / 总 PC 6929 / Rating 15289 / 十段；10667199 = 2277 首 / 总 PC 11008 / Rating 15249 / 十段。两账号的 B50/能力 API 计数与评分未因新功能改变。Chromium CDP 390px 下新页面与旧 B50/能力均无横向溢出、无 JS 异常；公网 443/8443 的 `/api/scores`、`/api/review` 均为 200。
- **边界**：QR 只给当前最佳成绩、最近 15 条活动、32 条课程记录；没有过去每一局成绩/当时 Rating/B50，历史快照从现在开始；PC / FC / FS 仍来自最近一次完整扫码，自动更新只刷新达成率/DX/B50。课程映射缺失、宴、12025 谱面档案缺失已在页面和报告中标明；第 5 类娱乐/社交功能未开启；牌子进度、完整段位表映射留待下一批。

小范围分享（测试服）时，建议加一个共享邀请码（**至少 16 位随机码**；API 已加滑动窗口限流，但限流不是鉴权），并只通过 HTTPS 隧道对外：

```bash
MAIMAI_LENS_INVITE="一串随机字符" .venv311/bin/python web/api_server.py 8765
```

`MAIMAI_LENS_HOST` 默认 `127.0.0.1`；`MAIMAI_LENS_DEV_UID` 只用于本机调试（会让未绑定访客直接看到该玩家），**不要**在共享或公网服务上设置。完整的数据与隐私说明见 [docs/DATA.md](docs/DATA.md)；体验版已覆盖/未验证/不承诺清单见 [docs/EXPERIENCE_LIMITS.md](docs/EXPERIENCE_LIMITS.md)。

备份/恢复（手动脚本，不是自动离机备份）：

```bash
.venv311/bin/python scripts/backup_data.py
.venv311/bin/python scripts/restore_data.py data/backups/maimai-lens-backup-*.tar.gz --dry-run
# 停服务 → 确认覆盖 → 重启
.venv311/bin/python scripts/restore_data.py data/backups/maimai-lens-backup-*.tar.gz --yes
```

备份归档权限 600，包含 `players/`、`sessions.json`、`national_ranks.json`，**未加密**；恢复前默认自动再备份当前数据。恢复是 overlay，不会删除备份后新增的玩家目录。当前 8 位邀请码应在公开分享前换成 ≥16 位随机码。

小范围容量参考（本机 M5 Pro / 48 GB 实测）：已绑定用户并发浏览 B50 / 能力页，几个人到几十个人没有压力；30 个并发能力页计算约 4 秒完成，50 个并发 B50 请求约 0.5 秒。真正的耗时瓶颈是**二维码绑定/后台安全登出**——数据返回约 5–10 秒，官方会话的安全登出仍在后台继续约 62 秒。绑定槽位和玩家锁到登出结束才释放，所以 12 路满载时第 13 个请求会排队约 60–70 秒。默认 12 路，当前测试服也用 `MAIMAI_LENS_BIND_CONCURRENCY=12`；二维码只有几分钟有效期，建议一次不要堆太多。其次是首次加载约 1.5 MB（gzip）页面数据，取决于家庭上行和隧道带宽。当前后端没有账号体系；已加按 IP 的 API 限流和邀请码错误尝试限制（见 `docs/EXPERIENCE_LIMITS.md`），但仍建议小范围使用并保留邀请码。真实 12 路官方并发尚未验证；30 个并发能力页/50 个 B50 请求是历史本地压测，不是官方登录并发验收。同一账号的二维码不要重复并发提交；前端在多人排队时会提示可能等待槽位以及二维码过期风险。

## 需要你自备的数据（不进仓库）

| 数据 | 生成方式 |
|---|---|
| `data/features.jsonl` | 用 `build-features` 解析一份 simai 谱面库（如 [Neskol/Maichart-Converts](https://github.com/Neskol/Maichart-Converts)） |
| `data/normalization.json` | 同上，自动生成 |
| `data/aliases.json` | 从落雪（LXNS）别名库导出（`maimai-py` 的 `LXNSProvider` 可取） |
| `data/pc_records.json` | （旧数据）CLI 分析用；网页版现在直接使用 `data/players/<uid>/raw.json` |
| `data/chart_stats.json` | 水鱼 `chart_stats`（可选，用来看全服平均 / 拟合定数） |

> 不自己准备也行：Release 的共享数据包包含以上文件与曲绘（不含玩家数据）。机厅地图的 Arcadegent 中国子集是公开、脱敏、MPL-2.0 数据，已随仓库携带在 `data/arcades/`，不属于玩家数据。

二维码的全量抓取见 `scripts/extract_player_qr.py`（需要 `nonebot-plugin-rikka-extra` 的 Python 环境），结果保存在 `data/players/<uid>/raw.json`。数据与隐私的处理方式见 [docs/DATA.md](docs/DATA.md)。

```bash
# 1) 准备谱面：把 Maichart-Converts 的 maidata 放在 maicharts_full/ 下
MAIMAI_LENS_CHARTS=$PWD MAIMAI_LENS_DATA=$PWD/data \
  python3 -m maimai_lens build-features

# 2) 可选：水鱼 chart_stats
curl -s https://www.diving-fish.com/api/maimaidxprober/chart_stats -o data/chart_stats.json
```

## 用法

```bash
# 拆歌：8 段，每段 Top5 标签
python3 -m maimai_lens segment --query raputa --segments 8

# DP 链
python3 -m maimai_lens chain --query raputa --difficulty Master --steps 10 --out path.md

# 贪心链（限制一步最多降 0.8）
python3 -m maimai_lens greedy --query raputa --floor 13.0 --max-drop 0.8

# 焦点链：只看"楼梯/纵扫"配置
python3 -m maimai_lens focus --query raputa --floor 13.0 --max-drop 0.8 \
  --focus-tags "上楼梯,下楼梯,楼梯换手,16分连打" --min-focus 0.3

# 弱项链（需要 data/pc_records.json）
python3 -m maimai_lens weak --query Regulus --difficulty Master \
  --weak-tags "16分连打,折返楼梯,顺时针交互" --min-ach 99

# B50 分析
python3 -m maimai_lens b50 --scores data/pc_records.json --level-min 14 --ridge
```

数据路径用环境变量控制：`MAIMAI_LENS_DATA`（默认 `./data`）、`MAIMAI_LENS_CHARTS`（默认仓库根）。

## Web 版（PWA）

```bash
python3 web/build.py                 # 从 data/features.jsonl 生成 web/data/*
.venv311/bin/python web/api_server.py   # 本地 API：QR 绑定 / B50 / 分析 / 能力 / 拆歌 / 焦点链（QR 需 rikka-extra）
# 或纯静态预览
python3 -m http.server 8080 --directory web
```

B50 的二维码登录是服务端能力（浏览器无法直接调官方接口），需要 `pip install -e '.[web]'`（`nonebot-plugin-rikka-extra`）；自动更新另需 `pip install -e '.[arcade]'`（`maimai-ffi`）。纯静态托管时 B50、分析、能力、只看某一个难点会提示"需要本地服务"。二维码只能使用一次，绑定数据在登录与全量抓取后返回，官方会话仍会在后台完成约 62 秒安全登出；首次绑定不再自动捕获凭据，启用自动更新需在 B50 页用第二张新码单独开启。

**分段多链索引**：多链页面需要 `data/segments.jsonl.gz`（每张谱 8 段的 fine-tag 向量，不含玩家数据）。有本地 simai 谱面文件时在仓库根目录运行：

```bash
MAIMAI_LENS_CHARTS=/path/to/charts .venv311/bin/python scripts/build_segments.py
```

`scripts/build_segments.py` 读取 `features.jsonl` 里的 `path` 与 `slot`，默认写到 `data/segments.jsonl.gz`。没有索引时页面会自动退回旧的整谱相似度单链，并在结果上方说明。

### 能力页（#/ability）

能力页读取 `/api/ability`，使用已绑定的全成绩、官方 B50 与水鱼 `chart_stats.json`：

- **能力雷达 / 标签残差**：每条成绩取 `达成率 − 全服同谱平均达成率`，按细标签强度加权汇总到 8 个分组；`体能` 合并为 `耐力`。残差为正表示高于同谱平均。
- **覆盖口径**：顶部显示 `纳入能力分析 stat_matched / total_scores`；`ability_report` 另给 `feature_matched`、`unmatched_chart`、`missing_chart_stats`（以及 `below_min_ach` / `excluded_total`）。只有同时有曲库特征和 `chart_stats.avg` 的谱面参与雷达/强弱点；可展开查看未纳入数量和原因。没有短板标签只表示相对全服同谱平均不低，不代表没有绝对弱项。
- **B50 评价**：统计 SSS+ / SSS / SS+ 数量、平均达成率与定数、B35 与 B15 均单曲、14.4+ 曲目。
- **吃分推荐**：对每首已打过的谱取"下一个达成率档位"，计算新单曲 rating；在榜计算增量，不在榜则要超过所在 B35/B15 的最低线。按增量排序。
- **紫谱推荐 + 练习顺序**：从吃分推荐中取 Master 目标，用贪心链从练习起点（默认 `max(9, floor((B50 均定 − 1) × 2) / 2)`）向上找最相似的低定数谱；可用 `?floor=11.5` 或页面上的"练习起点"覆盖。
- **海报**：点击"生成海报"在本机用 Canvas 绘制 PNG（雷达、评价、推荐、链路），生成后在站内预览，点「保存到本机」下载；不请求外部服务，也不会把数据发到第三方。


### 分析页（#/analysis）

- **当前账号**：顶部显示当前账号的玩家名和「当前账号」标识；未绑定/无数据时给空态，读取不到名字时显示“玩家名未读取”。
- **统计范围分开**：明确显示“全成绩 2058 条”（分析可用、已匹配特征；115 原始 2081 条中 23 条缺特征不参与）与“定数 ≥14.0 292 条（用于四象限）”；四象限合计 292。117 为 1593/250，106 为 2250/271。标签范围默认与四象限一致，也可切到全成绩；切到全成绩时四象限仍只算定数 ≥14.0，页面会同时标明两个范围。
- **弱项/强项与能力页同口径**：使用相对全服同谱面平均的差值（与能力页同高低口径），不再把原始平均最低/最高叫弱项/强项；默认只统计定数 ≥下限的谱面，可切全成绩。每行同时显示相对值、加权平均达成率、权重、样本数；标签少于 5 首样本不参与硬排，不足时显示样本不足。默认不再铺完整表，完整弱项/强项表折叠到「查看全部标签」。
- **四象限**：真卡点/没练/强项/已掌握按现有的达成率×PC 参考公式分桶，算法未改；每项和整体都可点 `?` 看玩家向解释。说明统一放到帮助弹层/术语列表，不占首屏，不出现残差/KNN/NPS/Δ/rel_ach 等内部分析词。
- **接口**：`GET /api/analysis?level_min=14&tag_scope=filtered|all`（`tag_scope` 默认 `filtered`）；保留 `count`/`weak`/`strong`/`quadrants`/`stuck`/`level_min`，新增 `user`、`count_total`、`count_filtered`、`quadrants_total`、`tag_scope`、`tag_scope_count`、`tag_eligible`、`tag_low_sample`、`tag_min_samples`、`weak_total`、`strong_total`、`no_practice`、`weak_configs`；标签行带 `tag/res/avg/weight/count`。只改分析页展示/口径说明，不改四象限算法、评分或旧 B 数据。
- **真卡点 / 没练 → 下位练习**：四象限下方新增两个可跳转的练习区，默认各显示 5 首目标谱；每首目标按现有 `chain_v2.build_single_v2` 的能力带与候选池选出 2–3 首更低的 CN 同配置谱，标出目标主要配置、同配置标签和定数差。最多 25 首/区，其余用「查看全部」展开；目标不在 CN 或池不足时显示中文说明；不推 100.5%+，不写 B50，不承诺分数。API 新增 `stuck`/`no_practice` 的 `practice`、`practice_note`、`top_tags` 字段。
- **弱项标签 → 弱项配置**：默认不再铺 16 行 avg/weight；按当前标签范围的最负相对标签归并成最多 3 个配置（保留同组标签、当前相对值和说明），每个配置给 2–3 首匹配该配置的 CN 练习谱（来自同一 chain-V2 下位池，优先不重复）。完整弱项/强项表折叠到「查看全部标签」，保留原始平均/权重/样本。115 因全部标签高于全服平均没有弱项配置（空态）；117 需切全成绩才出现 变速/纵连/长滑；106 默认出现 折返楼梯/Swing/跳跃。
- **验收**：`tests/test_analysis.py` 覆盖 115/117/106 的 2058/292、1593/250、2250/271 与四象限合计、范围切换、2–3 首下位练习、CN/低于目标/非 100.5+/共享配置、弱项配置归并与空态、13991443 空范围、未绑定/缺玩家；CDP 1280/390 验证问号/术语卡、5 首默认+查看全部、下位帮助、弱项空态、全标签折叠、目标/练习链接、跳转、无横向溢出/JS 错误。测试 **236 个 Python 测试**；截图 `分析练习指南_*`；报告 `分析页练习指南_20261224.md`。

### 链条页（#/path）：默认 10 首 + 高级分析

- 目标详情页的主按钮是「这首歌难在哪 / 给我一条练法」，点击后直接生成默认练法；原「高级数据」（NPS/2 秒峰值/粗类/难点标签）和「只看某一个难点」（原拆歌/焦点链）折叠在页面下方，默认不展开。
- 默认练法：
  - **默认 10 首（含目标，即 9 首练习 + 目标）**；条件允许时排满，高起点池不足以排满时返回实际首数并说明，不会自动降低起点。结果页有「短一点 / 长一点」和「恢复推荐设置」。
  - 首屏：目标谱面、主要难点、一句话结论、完整路线一览、主按钮「生成练习分享图」、第一首；纵向步骤卡逐一显示 9 首练习，最后回到目标。
  - 每张步骤卡：曲绘放大、曲名换行不截断；「练什么」只显示 2 个贴近目标的动作；「练的是 0:00–0:12 这一段」；「为什么选它」说明与目标哪一段最像、比目标低多少定数、与上一首的渐进；最后一张是「最后回到目标」。
  - 普通页面不使用「配置、链路、焦点链、配置相似度、Δ上一步/Δ目标、匹配段、步数、最低定数、相邻定数步长、相似度、余弦、fine-tag、DP、NPS、峰值、粗类」等算法词。图表里的 NPS/峰值/粗类/fine-tag 说明移动到「高级数据」。
  - 页面标题/站点品牌「舞萌链路」保留；它是产品名，不是练习步骤文案。
- 「高级选项」默认折叠，包含两组表单；页面顶部（推荐结果上方）新增显眼的「高级选项 / 换个练法」入口，点击展开原表单并滚到它；默认首屏仍只有简单推荐。
  - 换个练法：目标首数、从什么难度开始、每首至少/最多难多少，可更新上方推荐练法。
  - 完整多链：保留全部难点段，默认每条 10 首（含目标）；点「查看全部难点链 / 高级分析」生成。技术树图和原始数据也在里面。
  - 两组表单都会**实时预检当前条件**：例如「条件太严，当前最多只能排到 3 首（含目标）」「起点 15.0 保持不变」或「当前条件排不出链」，并给出保底建议（不会自动降低起点）。
- **链条模型 V2（2026-12-24，默认）**：从“纯配置相似”改为“选课 + 排课”。
  - 选课：配置段相似度 0.45 + 玩家弱项覆盖 0.15 + 可练性 0.20 + 体力缓冲 0.20（标准体力；轻体力 0.40/0.15/0.20/0.25，重体力 0.48/0.15/0.20/0.17，均在 API `weights` 返回）。单个候选命中分低于 0.70 不入选；靠近目标的稀缺高段（floor ≥ 目标-0.25）用 0.55 门槛保留同档候选。已有 100.5%+ 候选被排除，97–100% 区间的可练性最高；目标仍强制收尾。
  - 单曲体力代价：由 duration、total_notes、NPS、peak_density_2s/4s、BPM、长条/长滑持续占比、长条耐力/峰值细标签和休息段减免组成，约 0.5–1.6 点（14.0 短疏歌约 0.5–0.65，14.9 长密歌可达 1.2–1.5）。每步返回 `stamina_cost` 和低/中/高。
  - 玩家体力画像：全成绩相对全服平均的体力/密度/时长/长条/BPM/耐力组残差 + PC 经验 + 最近活动置信度；11753521 系数 1.125、置信度 0.92，10667199 系数 0.964、置信度 1.0；没有数据时保守 0.90、置信度 0。手动今日体力轻/标准/重再乘 0.75/1.0/1.25，轻体力同时把目标首数减少 2。
  - 排课：两首最低代价先做热身，之后主练/缓冲交替（高负荷不用相邻）；默认一次 10 首，但按 `8.5 × 体力系数 × 今日体力` 的课堂容量自动拆成 2–3 次或减少首数。默认 117/106 的 14 段首链都可一次练完；106 在建议 14/锁定 14 的高段首链建议拆 2 次，重体力可合并为 1 次；轻体力会缩短路线。每链返回时长、总物量、平均/峰值密度、体力负荷、容量、session_count、sessions。
  - 默认难度带（2026-12-24 更正）：目标 14.9 时 11753521 的 B50 下沿 13.2、稳定 100.5 级 13.7，舒适带 13.2–14.0；10667199 为 13.1–14.0。**舒适/挑战比例不是固定 6:4**，由 `_band_slot_plan` 按目标距舒适带、带宽、候选命中/体力、课堂容量和候选可用量动态推导；当前默认首链 117/106 均为 7 舒适 + 3 挑战（第 5 条等会随候选变为 8+2 等），目标最后。目标 11 / 能力 9 等价合成当前首链为 5 首 9–10 + 5 首 >10（含目标 11），不是硬编码 6/4。
  - 建议/锁定：`min_level` 默认是建议。117 建议 14 时前 3 条配置优先 14.0，但动态分配下首链为 6/4、其它条可能是 5/5、7/3；两条低命中配置回退能力带 13.2–14.0 并写明；`locked14` 才所有 step ≥14（两条低命中路线缩为 5/3 首）。建议 15 / 目标 15 高段不足时回退到能力带 13.2–14.0，不会掉到 9；锁定 15 才只保留 3 首 15.0。旧模型 `model=legacy` 仍是 5×10 的旧保底链，保留作对比。
  - 旧链保留：`GET /api/chains?...&model=legacy` 仍返回旧模型（5×10 首），`model=v2`/默认是 V2。UI 走 V2；旧链结果、旧 `test_chain_relax` 回归都保留。
  - 权重不是静默决定：离线实验比较 sim-first/balanced/stamina-first 三组，最终采用 balanced（0.45/0.15/0.20/0.20）；结果和替代方案在 `链条模型V2_能力带建议与锁定_20261224.md` 中透明列出。
- **全国音游地图 / 机厅工具（#/arcades，2026-12-24）**：
  - 数据：Arcadegent 合并机厅数据集（MPL-2.0，2026-11-29 快照）中国子集 **4,152** 家；默认舞萌 **3,531** 家，地图可叠加 GCJ-02 **3,410** 家；台湾/海外 WGS-84 与无坐标门店只在列表/详情显示，不硬叠到高德瓦片。
  - 页面：Leaflet + 高德 GCJ-02 栅格瓦片（无项目自备 key；版权标注）；城市级聚合 319 个城市，点击城市再加载该市门店；支持省/市、店名/地址/拼音、机台类型、全部机种筛选；列表 40 条分页；地图与列表联动；详情含地址/交通/营业时间/机台数量/版本/价格/来源/数据日期；手机 390px 地图可全屏。
  - 筛选增强（2026-12-24 小批）：手机为搜索框 + 可见“筛选 N”按钮 + 底部弹层；省/市/机种改为自定义可搜索列表，不再依赖长原生 `<select>`；城市选择器支持 338 个（含“全部”）城市、按省联动、滚动与搜索。新增舞萌机台 ≥1/≥2/≥4/未知、可地图/仅列表、营业中/已打烊/未知、默认/机台多/店名排序；筛选结果有 active chips（单删/清空），计数“筛选后 X / 共 3,531 家”，URL 可复现。营业状态按数据营业时间 + 当前北京时间估算（含 `+1` 跨夜；缺失/异常未知），非实时；当前快照 3,531 家舞萌中 142 家营业时间未知、0 家舞萌数量未知（未知仍单独显示，不按 0）。未做机台版本筛选与距离排序。
  - 性能：不把 4,152 家塞进页面；构建后 gzip 数据 759 KB，页面按需请求 meta≈27 KB、城市聚合≈43 KB、列表≈19 KB，初始只读地图/列表所需数据；静态文件在 `data/arcades/`。
  - 归属：保留 MPL-2.0 `LICENSE`、`manifest.json`、`arcadegent-manifest.json`、`SOURCE_README.md` 与页面来源署名；更新脚本 `scripts/update_arcades.py`（校验上游 SHA-256 后重建中国子集）。
  - 服务器状态：同页显示 [isMaiDown](https://mai.chongxi.us) 公开 `/api/bot`，服务端 30 秒缓存/失败降级；当前状态显示“服务器维护中”。来源标注，不伪造状态。
  - 排卡：站内自助队列已上线（全店 FIFO / 指定机台 / 1P/2P 偏好）；列表每行与门店详情有入口，工具卡显示我的排队；QQ 群同步；详见下方“排卡”小节。好友对比需双方授权/分享码（下一批）；谱面预览需 simai/渲染（下一批）。
  - 试听：曲库详情在线播放 LXNS 落雪咖啡屋公开音源 `https://assets2.lxns.net/maimai/music/{cueId}.mp3`（`cueId = song.id % 10000`，已有更准确的 `cueId` 字段优先）；仅用 audio 元素在线流播，不下载、不存储、不进仓库/数据包/Release。详情固定标注“LXNS 落雪咖啡屋公开音源 · 非盈利社区工具，仅在线播放，不存储音频”；初始不自动播放，支持加载/暂停/继续/重试/结束，失败显示“试听暂不可用”，提供外链打开。缺 features/缺 ID 的曲目保持不可用；guess/开字母仍无音频。
  - 工具：单曲 Rating 计算器（当前 rating、目标反推、容错），公式与 `maimai_lens/player.py` 一致，不写入 B50。
- **娱乐入口（不单独占一级导航，2026-12-24）**：
  - 曲库顶部“随机抽一首 / 今天练什么”、练法页“随机选目标”：全 CN 曲池、按强项 + 吃分门槛推荐，不再只从 B50 抽；未绑定显示中文空态。详见下方“随机推分 V2”。
  - 今日运势：B50 与回顾页的“今日签”小卡片，按日期+玩家确定性生成，注明仅供娱乐。
  - 猜歌/开字母：嵌在曲库的小游戏入口，无音频、按谱面线索，失败不影响主流程；未登录也可当曲库小游戏使用。
  - 试听：曲库详情接入 LXNS 落雪咖啡屋公开音源；不存音频、不换盗版源；源不可用显示“试听暂不可用”并保留外链。详情初始不自动播放，切歌/关闭页面停止。
- **起点是能力带 + 建议/锁定**（2026-12-24 更正，替代此前“min_level 全局硬底线”的表述）：
  - 能力带：下沿 = B50 最低定数（无数据时目标-2.0，并封顶目标-0.5）；上沿 = `min(目标-0.9 向下取 0.5, 稳定 100.5 级 + 1, 目标-0.5)`，稳定级 = 最高且有 ≥3 首 100.5%+ 的等级。11753521 目标 14.9：B50 下沿 13.2、稳定级 13.7 → 舒适带 13.2–14.0；10667199：13.1–14.0。10 首里约 6 首在舒适带、4 首在挑战带（含目标），目标固定最后。
  - `min_level` 是建议/软约束：默认先按建议起点并用动态舒适/挑战分配尝试；高段不足时回退到能力带并在 `relaxed` 写 `min_level`、`reason` 解释，不会掉到 7.8/9。只有 `lock_min_level=1`（UI「锁定最低难度」）才硬卡；锁定后不足则少首数，手动按钮只降到能力带下沿。
  - 实测：117 建议 14 时前 3 条优先 14.0（首链 6/4、另一条 5/5，比例由动态分配决定），两条低命中配置回退能力带 13.2–14.0；锁定 14 时所有 step ≥14.0，5 条路线为 10/10/10/5/3 首；106 锁定 14 为 10/10/10/4/5。106 建议 14 后高段首链建议拆 2 次，锁定 14 也是 2 次；重体力可合并为 1 次。目标 15 建议 15 回退能力带 13.2–14.0；锁定 15 时只保留 3 首 15.0，手动降低按钮到 13.2。目标 11 / 能力 9 的等价合成：当前 5 首 9–10 + 5 首 >10（含目标 11），目标最后；非固定在 6/4。
  - 默认（未填起点 / `min_level=0`）：有会话玩家仍用 B50 最低定数作能力带下沿（当前 117 13.2、106 13.1），默认不会从 9.1 起；不再把它解释成所有人的统一门槛。`probe` 预览能力带/建议回退结果；`min_level > 目标` 仍返回中文错误。
  - 返回新增 `ability_band`、`min_level_mode`（ability/suggested/locked）、`min_level_suggestion`、`suggestion_fallback`、`suggestion_honored`、`floor_used`、`comfort_count`、`challenge_count`、`lock_min_level` 等；锁定/建议/能力的语义在 API、UI、报告里一致。
  - 旧模型 `model=legacy` 仍是旧硬起点 5×10 链，保留作对比；旧简单分享图、技术树图、B50/能力/回顾/全成绩不回归。
  - 全量 **236 个 Python 测试** 与 `node web/test_path.js` 通过；含 4 目标（8/11/13/14.9）×4 能力（7/9/12/14）×3 模式（默认/建议/锁定）×3 体力（轻/标准/重）共 144 例矩阵；`region=cn`、自动更新 A、旧 B50/能力/自动更新 A 回归通过。
- 高级结果保留：多条原始难点段、逐首表（顺序、难度/定数、比上一首难多少、离目标差多少、匹配程度、练的是哪一段）、折叠的「高级数据」（NPS/2 秒峰值/目标段）、可复制的文本、`.md` 导出和「下载原始数据」JSON。技术树按实际难点段数量生成（raputa 5 分支，Re:MASTER 6 分支）。
- 曲绘：目标头部在练法页为 128px（桌面）/ 96px（手机），目标详情页为 180px；默认步骤卡覆盖为 88px/72px；高级多链表、回退整谱表和焦点表为 44px。链条交互页的封面全部只读本地 `web/covers/`，本地缺失时直接显示首字渐变占位，不再为封面发外链请求。简单分享图与技术树图的每个节点都使用本地封面/首字占位；图片加载有 4 秒超时。默认 10 首的简单分享图按内容动态变高（raputa 1200×2642）。
- 数据结果：默认 `/api/chains` 走 V2，`model=legacy` 保留旧模型；`test_chain_v2.py` 覆盖体力代价、画像、命中门槛、缩短低命中路线、拆课、手动体力、probe、窄高段和整谱回退；`test_chain_relax.py` 保留旧模型的保底/放宽回归。

### QQ 绑定 / 群全功能（图片卡优先，2026-12-24）

- 网站：`#/b50` 顶部「绑定 QQ」；B50 未绑定时页面内也有入口。面板未绑定显示「生成绑定码」，显示 6 位码、约 10 分钟倒计时、复制与重新生成；已绑定显示昵称与标识（不显示完整 openid/UID）和解绑确认。全部站内状态，不使用浏览器 alert/confirm。
- 码生命周期：6 位数字、600 秒、一次性；同一 uid 重新生成会作废旧码；生成限流 5 次/10 分钟；绑定尝试限流 10 次/10 分钟（并保留全局上限）；无效/过期/已使用统一文案，避免探测码是否存在。
- 站内 API：`POST /api/qq/bind-code`（仅会话 uid，可忽略 body 中的 uid）、`GET /api/qq/status`、`POST /api/qq/unbind`（同样忽略 body 中 uid）。
- 本地桥：`maimai_lens/qq_bridge.py` 本地 SQLite；`scripts/qq_bridge.py` 直接读本地数据（不联网）：
  - **新群 agent 入口**：`command --openid "$openid" --text "$text"`，输出结构化 JSON（`caption`、`images`、`link`、`fallback_text`）。`images` 非空时发送 caption+图片；为空时发送 fallback_text（或 caption）。
  - `handle --openid ... --text "B50"` / `"绑定 123456"`（也接受 `@机器人 B50`；自动拒绝 `!`/`#`/`/`）保留文本兼容；`--json` 时返回结构化结果。
  - `bind --code ... --openid ... [--nickname ...] [--group-openid ...]`、`status`、`b50`、`unbind` 继续可用。
  - 排卡通知：`notifications --list`（内部 id、脱敏目标、目标类型、文本，不输出完整 openid/group）、`--ack ID`、`--fail ID --error ...`、`--export-targets PATH`（本地 600 文件，供美咕噜发送）。队列维护：`queue-admin --list/--sweep/--clear-store ID/--clear-all/--set-default --store-id ID --group-file PATH`；脏数据由 CLI 手工清理，页面不伪造。
  - 命令：B50/查分、回顾/最近/最近游玩、查成绩 曲名、能力/分析、完成表/未完成/定数表/FCAP/FC/AP、搜歌（标题/曲师/谱师/版本/类别/BPM/定数/难度/区域）、练法/链法、机厅、地图、状态/服务器、随机/随机推分、今日运势、猜歌/开字母、计算、排卡、帮助/菜单、绑定/解绑/我的绑定。
  - 排卡命令：排队 [店名] [机台号] [1P/2P]、取消 [店名]、我的排队、排队情况 [店名]、完成 [店名]、默认店 [店名]；必须已绑定 QQ；群默认店/群提醒要求群 agent 传 `groupOpenid`。排卡命令返回文字结果（不是图片卡），通知也为文字；票据小图卡未做。
  - **B50 / 能力默认发同一张完整玩家能力画像**：两个命令入口都保留，但 `B50`、`能力` 的 `images` 为同一张 `web/b50poster.js` `renderFull` 生成的 **1200×3458** 完整长图（含 Rating、能力雷达、强项/短板、吃分推荐、个人能力详情、B50 评价和 B35+B15 全部 50 首）；caption 分别为 `B50 · …` / `能力 · …`，图片内容一致。B50/能力不再发各自单独的紧凑卡。完整图名字/数据来自当前账号（117 当前 `１＋１＝３`，Rating 15289，全成绩 1613，PC 6929；106 为 2277/11008），不使用旧海报脚本的硬编码名字/旧值。
  - 其他图片卡：最近游玩（接口 15 条过滤并去重；117/106 均 9 条，卡片会写明）、查成绩（正常/未游玩/12025 features 缺失）、回顾、练法 V2、完成表/未完成/定数表/FCAP、随机；搜歌/机厅/地图/状态/今日运势/计算/帮助/猜歌/开字母为同主题通用文字卡。
  - 图片缓存按玩家+数据版本+模板版本（完整画像 `portrait-v1`，其他卡 `qqcards-v6`）；文件存 `~/.dsh-qqbot/workspace/qq-outbox/qq-<type>-<hmac>.png`（环境变量可改），不含 UID/openid；旧图 7 天清理。普通卡由本地 Chromium headless 从 `web/qqcards.css` 渲染，完整画像由同一 headless 浏览器执行网站 `renderFull()`。
  - 文字/卡片摘要都不返回 UID、完整 openid、其他玩家数据；B50/最近/查成绩等图片内容也不显示这些值。
- 内部 HTTP：主服务启动时另起 `127.0.0.1:8766`，只接受 `X-QQ-Bridge-Token`（token 在 `data/qq_bridge/token`，600）；提供 `POST /api/qq/bind`、`GET /api/qq/b50`、`GET /api/qq/status-by-openid`、`POST /api/qq/unbind-by-openid`、`POST /api/qq/command`（图片优先结构化）与 `/api/qq/health`。公网 8765 的 `/api/qq/bind`、`/api/qq/command` 为 404，公网 8766 不可达。请求日志只记方法/路径，不记 query/body。
- 存储：`data/qq_bridge/` 700；SQLite/secret/token 600。码用 `HMAC-SHA256(secret, "code:"+code)`，openid 用 HMAC("openid:", ...)，不存明文；昵称可选显示。测试群 `pipeline/qq_group.json` 保持本地 600；QQ 绑定代码不读取它，排卡默认店由本地 `queue-admin --group-file` 显式读取后只把群标识 HMAC 存入 `data/queue/`，不输出、不改文件。
- 测试：`tests/test_qq_bridge.py`（生命周期/过期/一次性/限流/冲突/隐私/B50 摘要）、`tests/test_qq_bridge_api.py`（站内会话隔离/公网无内部路由/内部 token/回环/command 图片）、`tests/test_qq_bridge_cli.py`（文本兼容/结构化 JSON/无 openid/UID/token 泄露）、`tests/test_qq_commands.py`（全功能路由/个人与公开分流/游戏/解绑确认）、`tests/test_qq_images.py`（B50/能力同图完整画像、117/106 当前数据、最近/查成绩、缓存与失败回退）；排卡另见 `tests/test_arcade_queue.py`、`tests/test_queue_api.py`、`tests/test_qq_queue_commands.py`、`tests/test_queue_cli.py`；共 236 个 Python 测试。真实 QQ 群发图由美咕噜用测试群验证；排卡真实群 4–6 人和“轮到你”实际发送仍待美咕噜验收（本地已做 5 个真实玩家账号 + 模拟 openid 流程）。

### 机厅 / 工具与娱乐入口（2026-12-24）

- 地图页 `#/arcades`：公开可打开（未绑定也保留“机厅”次级入口；个人功能仍要求绑定）。数据来源与许可见 `data/arcades/README.md` 和页面底部；快照 2026-11-29。
- API：`/api/arcades/meta`、`/api/arcades`、`/api/arcades/map`、`/api/arcades/{id}`、`/api/arcades/status`、`/api/arcades/manifest`、`/api/arcades/license`、`/api/arcades/source`；只读、无个人数据。许可证/manifest 经 API 提供，页面链接不再是根目录静态路径。`/api/arcades` 列表按需分页，`/api/arcades/map` 先城市聚合再城市门店。
- 状态：`/api/arcades/status` 代理 [isMaiDown](https://mai.chongxi.us) `/api/bot`；服务端 30 秒缓存，失败不返回旧成功。`MAIMAI_LENS_ISMaiDOWN_URL` 可覆盖；未配置/失败显示“暂不可用”。
- 地图：Leaflet 1.9.4（MIT，vendor）；高德栅格瓦片；GCJ-02 城市/门店；WGS-84 与无坐标不叠加。底图来源/版权与数据许可在页面标注。详细报告见 `全国音游地图与娱乐嵌入_20261224.md`。
- 数据更新：`.venv311/bin/python scripts/update_arcades.py`（或 `--source`）；校验上游 manifest SHA-256；保留 LICENSE/manifest/来源。数据文件 759 KB gzip（源 12.83 MB，裁剪后 4.98 MB raw）。
- 工具：Rating 计算器可用；排卡已上线（同店全店/机台、1P/2P 偏好）；好友对比/谱面预览仍为下一批；试听已接入 LXNS 公开音源（在线流播、不存音频；缺 features/ID 或源失败显示不可用）。B50/回顾的日签与曲库随机/猜歌不占一级导航。
- 测试：`tests/test_arcades.py`（数据计数/筛选/地图坐标/隐私/状态缓存/舞萌数量未知/跨夜营业状态/新筛选与排序）、`tests/test_arcades_api.py`（HTTP 路由）、`web/test_arcadetools.js`；全量 240 个 Python 测试；浏览器 CDP 390/1280 验证自定义城市选择、无长原生 select、筛选面板/active chips/URL 刷新、地图仅列表/城市点击、空态、详情、队列与无横向溢出/JS 错误；QQ 内置浏览器未真机验证。

### 排卡：站内队列 + QQ 群（2026-12-24）

- 入口：`#/arcades` 列表每行「排卡」、门店详情、工具栏“我的排队”。不新增一级导航；地图/详情/服务器状态/计算器/试听不回归。未绑定可看队列概览与当前叫号，但加入/取消/完成需要 `ml_sid → uid` 会话，并提示去 B50 绑定。
- 队列模型：默认「全店队列」所有舞萌机台一条 FIFO；有 N 台舞萌的门店另开 1..N 号机各一条 FIFO。1P/2P 只作偏好（any/1P/2P），不拆队列；没有机台数量时只开全店队列。同一玩家/QQ 在**同一门店**同时只能有一个有效排队（全店/机台互斥），跨店可各排一个；取消/完成多店排队时要求写店名。每队列最多 50 人；加入限流 10 次/10 分钟。
- 状态：`waiting → called`（到队首立刻叫号，15 分钟有效）→ `done`/`cancelled`/`expired`；waiting 6 小时未排到自动过期；叫号过期/完成/取消后自动推进下一位并生成提醒；服务重启从未过期 SQLite 行恢复；后台 30 秒 sweeper。无店长后台、无跳过、无真实机台在线状态，不要求实名。
- 站内 API：公开 `GET /api/queue/store?arcade_id=`（只读，未绑定 `bound=false`、`my=[]`）、会话 `GET /api/queue/my`、`POST /api/queue/join|leave|complete|status`；只认会话 uid，忽略 body uid；默认店、通知、队列管理员接口不在公网开放。响应只含昵称/短 HMAC 标识，不含 UID/完整 openid。
- QQ：`排队`（有默认店时排默认店全店）、`排队 店名`、`排队 店名 2号机 1P`、`排队 2号机 1P`（默认店）、`取消 [店名]`、`我的排队`、`排队情况 [店名]`、`完成 [店名]`、`默认店 [店名]`。必须已绑定 QQ；群命令仍由 command 路由，文本可直接发送；必须传 `groupOpenid` 才能用群默认店/群内 @ 提醒。1P/2P 是偏好不拆队列；命令里单独的 `1P/2P` 处在机台位时按“机台号+对应偏好”解析（`2P` = `2号机/2P`），全店偏好写 `全店 1P/2P`；机台号可用 `1`/`1号机`/`2P`；无默认店不猜店。
- 默认店：实际测试群默认 `猫窝（大石店）`（id 10014418，广州，5 台舞萌），由本地 `queue-admin --set-default --group-file ../pipeline/qq_group.json --store-id 10014418` 写入，群标识不打印；当前数据快照没有“广州 AKIBAGO 6 台”，AKIBAGO 上海为 7 台。默认店目前允许任何已绑定群成员设置，未加管理员白名单（测试群边界，后续可收紧）。
- 通知：叫号时写本地通知表，group（`@昵称 轮到你排的 …`）与 private 各一条，唯一键防重；`notifications --list` 只返回内部 id/脱敏目标/类型/文本；`--ack` 回执、`--fail` 记失败重试、`--export-targets <600文件>` 给美咕噜本地发送映射。完整 openid/群 openid 只存在 700 目录的 600 SQLite 和 600 导出文件，不打印/不进公开响应/不进报告；群与私聊的实际发送由美咕噜拉取，本轮不冒充已发。
- 数据：`data/queue/queue.sqlite`（600，目录 700），只存队列/通知/群默认店/限流事件，不写成绩/凭据；群默认店用群标识 HMAC。
- UI：列表每行「排卡」、详情队列面板（我的排队、队列切换/机台/偏好、当前叫号与等待、机台队列、完成/取消/刷新）、工具栏我的排队；20 秒轮询仅在详情打开时；390/1280 无横向溢出、无 JS 错误（截图见 `舞萌/分析输出/排卡_*.png`）。
- 测试与验收：`tests/test_arcade_queue.py` 12 项（状态机/重复/跨店/机台/偏好/过期/推进/重启/TTL/通知去重/ex-ack/限流/队列上限/脱敏）、`tests/test_queue_api.py` 5 项（公开读/会话隔离/站内写入/机台校验/内部桥/通知回执）、`tests/test_qq_queue_commands.py` 7 项（默认店/群命令/机台/冲突/错误/通知）、`tests/test_queue_cli.py` 2 项（通知/管理员/默认店 seed）。全量 236 个 Python 测试通过；本地 5 个真实玩家账号 + 模拟 openid 的 4–6 人流程见 `排卡_五人流程_模拟_20261224.txt`；真实测试群 4–6 人与群通知实际发送待美咕噜。
- 明确未做：真实机台在线/占用状态、店长/店家后台、强制实名、跨店代排、付费/预留/预约、排卡票据图片卡、群公告自动发布。数据是玩家自助排队，不代表机厅官方；到店以现场为准。

### 随机推分 V2（全 CN 曲池，2026-12-24）

- 入口：QQ `随机` / `随机推分`；站内曲库「随机抽一首 / 今天练什么」、练法页「随机选目标」。三处统一走 `maimai_lens/recommend.py` / `GET /api/recommend`；不新增一级导航。
- 候选池：当前 CN 可用、非宴谱（`category=宴会場` 排除）；不限于 B50；有成绩曲目直接评估，未游玩曲目只有 `chart_stats` 有全服均值时才可估，必须标「预估 / 首次游玩」；不伪造宴定数/成绩。
- 强项匹配：使用现有 `ability` 的能力组 + 细标签残差（`groups` + `tags`）。候选匹配 = 0.65 细标签加权残差 + 0.35 能力组加权残差，再减去玩家全成绩平均残差；弱项标签按权重大幅扣分，超过阈值或没有命中强项的候选排除。117 的强项（BPM突变 / 触摸+滑 / 32分）与弱项（变速 / 纵连 / 长滑）按实时数据计算，不写死。
- 吃分门槛（全部严格满足）：
  - 已有成绩必须 <100.5%；≥100.5% 一律排除（含未游玩预估 ≥100.5%）。
  - 下一档预计单曲 Rating 必须高于当前单曲 Rating（B50 内也必须这样），B50 内仍可推。
  - B50 外：下一档预计 Rating 必须**严格高于对应档 B35/B15 末位线**；117 当前为 B35 303 / B15 297，106 为 B35 303 / B15 294，全部从当前 B50 实时计算。用“整体最低”会误把打平当吃分，所以不用它。
  - 未游玩：预估 = 谱面全服均值 + 0.75 × B50 相对全服平均超额 + (候选强项匹配 − 全成绩平均残差)；预估 Rating 必须严格高于对应档末位线。缺 `chart_stats`、预估不可靠或预估不到线就排除，不硬推。
  - 没有合格候选时返回明确空态，不退回 B50 内 100.5%+ 或随机低质曲。
- 排序与随机：合格池先按 0.65×强项分 + 0.35×吃分空间归一化排序；按状态分层 `B50 内 / B50 外已游玩 / 未游玩`（权重 35% / 40% / 25%，无候选的层自动重分配），每层取优先级前 12，再随机抽 1 首；可再抽。分层是为了同时保留 B50 内可推曲、B50 外可进线曲和未游玩预估曲，避免永远同一类/同一首。
- 回报：QQ 文本与 `random` 图卡（`qqcards-v6`）都显示曲名/难度/定数、B50 内/外/未游玩预估、命中强项、能力组、弱项提示、为什么能吃分（当前/下一档或预估 Rating、对应档末位、增量）和口径；站内弹层显示同一套信息，并提供「查看谱面」/「开始练法」与「再抽一首」。
- 验收（2026-12-24）：117 候选 133（B50 内 21 / B50 外 108 / 未游玩 4），106 候选 120（9 / 102 / 9）。各抽 20 次：117 为 4/10/6、106 为 9/9/2；两次均 0 条当前 ≥100.5%、0 条预估 ≥100.5%，20/20 条有强项理由；B50 外合计 16/11 条，均有对应档末位与增量依据。构造/裁剪测试（全部 B50 改为 100.5% 且候选池只留 B50 谱）返回空态。样见 `舞萌/分析输出/随机推分_20次样本_20261224.json`。
- 测试：`tests/test_recommend.py`（5：双玩家 20 次、强项示例、种子复现、全 B50 满 100.5 空态、无 B50 错误）、`tests/test_qq_bridge_api.py`（2：会话门禁 + 20 次 API 样本、106 门槛）、`tests/test_qq_commands.py`（2：20 次 QQ 命令/别名、空态无 card）、`tests/test_qq_images.py`（1：新随机卡）；全量 **236 个 Python 测试**通过。CDP 390/1280 无横向溢出、无 JS 错误；截图 `随机推分_390.png`、`随机推分_1280.png`、`随机推分_390_练法入口.png`、`随机推分_390_未游玩.png`。
- 边界：未游玩是统计预估，不是已知成绩；B50 外“预计进 B50”按下一档阈值，实际仍受同分排序/版本变化影响；没有跨玩家数据、没有自动写入 B50/成绩，旧 B 不自动回写；没有改排卡、试听、地图、链条、B50/能力口径。未做多首候选页；QQ/站内每次 1 首 + 再抽。

### Re:MASTER 目标回归（2026-12-23）

- 修复：`chart_id` 目标不再被默认 `Master` 过滤，且 **chart_id 优先于任何显式 difficulty**；`_api_chains` / `_api_breakdown` / `_api_focus` 统一走 `chain.resolve_target`。只有没有 chart_id、按曲名搜索时才应用 difficulty 过滤（未指定时默认 Master）。
- 验证：`11778-6`（シリウスの輝きのように[DX] / Re:MASTER 14.0）的 chains（10 首）、breakdown（8 段）、focus（默认 3 首）全部 200 可用；`11662-5`（raputa / Master）链内容与 5 条结果不变（响应新增了放宽/实际元数据）；默认查询 raputa 仍取 Master。
- 错误文案：目标定位失败不再返回 `no matching chart... difficulty='Master'`；改为「这首歌是 Re:MASTER，没有 Master 难度数据；请换一个难度，或先按整首练法。」这类玩家可读中文（breakdown/focus 也不带 `ValueError:` 前缀）。
- 防回归：`tests/test_re_master_targets.py` 覆盖 11778-6 的 chains/breakdown/focus、正常 Master 路径、query=None、错误文案；完整 Python 236 个通过。

### 全难度目标解析（2026-12-23）

- 根因是 `chart_id` 路径仍被套用默认 `difficulty=Master`，因此基本/高级/专家/Re:MASTER 全部在目标解析阶段失败；不是 Re:MASTER 单例问题。现在所有目标同时受**区域（默认国服）**约束，详见下一节。
- 统一入口：`maimai_lens.chain.resolve_target(rows, query, difficulty, chart_id)`。
  - 有 `chart_id`：只按 chart_id 找目标，忽略调用方残留的 difficulty（包括默认 Master）。
  - 没有 `chart_id`：按曲名/ song_id 搜索时才应用 difficulty，未指定默认 Master。
  - API 的 `_api_chains` / `_api_breakdown` / `_api_focus` 与 `chain` / `segment` / `greedy` / `weak_chain` CLI 全部改走该入口，不再有调用点各自默认 Master。
- 全量覆盖：features 7095 行 / 7087 个唯一 chart_id。区域全部模式下 **7095/7095** 能解析；默认国服模式下 **5645/5645 个 CN 唯一 chart_id** 也能解析（Basic 1699、Advanced 1699、Expert 1699、Master 1699、Re:MASTER 171、宴 128 的分布不变；宴不进入 CN）。无 `no matching chart`。
- 全难度接口实测（chart_id 不带 difficulty；宴按区域说明单独测 JP）：

| 难度 | 区域 | 目标 | chains | breakdown | focus |
|---|---|---|---|---:|---:|---:|
| Basic | CN | 11820-2 Xaleid◆scopiX | 3 条 × 10 首 | 8 段 | 5 首 |
| Advanced | CN | 834-3 PANDORA PARADOXXX | 4 条 × 10 首 | 8 段 | 6 首 |
| Expert | CN | 11662-4 raputa | 8 条 × 10 首 | 8 段 | 3 首 |
| Master | CN | 11662-5 raputa | 5 条 × 10 首，无 fallback | 8 段 | 6 首 |
| Re:MASTER | CN | 11778-6 シリウスの輝きのように | 6 条 × 10 首 | 8 段 | 3 首 |
| 宴 | JP | 100018-7 [協]Love You | 2 条 × 10 首 | 8 段 | 3 首 |

- 结论：**没有“只支持 Master”**；`11778-6` 正常返回 6 条链，不是靠降级。`宴` 的 128 张谱因 CN 数据库不能验证国服可用性，默认国服模式一律不出链；JP/全部模式按元数据可用性支持（`100018-7` 为 JP 示例；`100772-7` 是元数据/CN 库都查不到的未知宴谱，只能全部模式）。切换到国服以外区域时，目标页会给出明确提示和按钮。
- 附加修正：焦点链默认起点原为固定 13.0，Basic/Advanced/低 Expert 目标只能返回目标自己；现在按目标定数自适应（高档仍是 13.0/13.5/12.5，低档自动降到目标附近），因此 Basic/Advanced 的 focus 也能给出多首练习（含目标）。Re:MASTER 14.0 等高档行为不变。
- 测试：`tests/test_all_difficulties.py` 覆盖 7095 个 chart_id 解析（区域全部模式）、六种难度分布、各难度至少一个目标的 chains/breakdown/focus（宴使用 JP 区域）、chart_id 优先于错误 difficulty、query-only difficulty 过滤；`tests/test_chain_relax.py` 的 16 组参数矩阵与非法参数矩阵验证通用放宽/中文说明。全量 **236 个 Python 测试**通过。

### 国服白名单与谱面区域（2026-12-23）

- **默认 `region=cn`**；国服模式下目标与候选都按**谱面**级 `regions` 过滤，不按歌名一刀切。`region=jp/intl/us/all` 可切换，UI 只暴露国服/日服/全部。
- 数据来源：`realtvop/maimai_music_metadata`（1646 首、6743 谱，MAGiCAL 2026-09-17）的 `availableRegions` 为主；`CrazyKidCN/maimaiDX-CN-songs-database`（1324 首，Ver.CN1.60，2026-12-17）复核 CN。匹配规则、日期、局限见 [REGIONS.md](REGIONS.md)。`data/region_sources/` 为本地源快照，`scripts/build_regions.py` 生成 `data/regions.json`。
- 统计：7095 张谱中 **CN 5653**（唯一 chart_id 5645）、JP 6238、INTL 6050、US 5824、unknown/old 758；CN 元数据初值 5708，被 CN 库否决 55；明确非 CN 684；CN 库无 ID/无宴字段，**宴全部不进入 CN**（99 张元数据有记录但 CN 未验证、29 张未知）。歌曲 1732 首，有 CN 1322 首、没有 CN 410 首（按 metadata music id 合并 SD/DX）。
- 服务端入口：`/api/chains`（多链/整谱 fallback）、`/api/breakdown`、`/api/focus`、`/api/ability` 紫谱链与吃分推荐；CLI `chain`/`segment`/`greedy`/`weak_chain` 全部带 `--region`，默认 `cn`。客户端离线的备用链路也使用 `regionFilteredCharts()`，不会绕过。
- 用户提示：国服模式看到 JP-only 目标时，目标页/练法页显示“这首歌国服没有（日服可用）”并给出切日服/全部按钮，不生成国服链；候选不足时链 feedback 显示“当前仅使用国服谱面...”，并提供切区域/放宽按钮，不静默少歌。
- 不改范围：B50 / 能力页中**玩家自己的成绩、B50 评价**不按区域过滤；B50 图片保留全部成绩。关联谱面显示区域标签。能力页的吃分推荐与紫谱练习顺序按区域过滤，避免继续推荐国服打不了的歌。
- 验收：`tests/test_regions.py` 覆盖统计/来源、每张谱面区域记录、全部 5645 个 CN chart_id 目标、CN 链节点/20 条抽检/整谱 fallback/焦点链、JP-only/unknown/宴拦截、同歌 CN Master 不生成非 CN Re:MASTER、能力链、B50 自有成绩、区域不足提示；全量 236 个 Python 测试通过。UI 用 Chromium CDP + WKWebView 实测：谱面库默认国服 5653 条、切日服搜索 10560 回レ得到 4 条、全部 7095 条；目标页/练法页警告与切换；链页/树图/简单分享图/焦点表/B50/能力页均有区域标签，390px 无横向溢出。截图见 `舞萌/分析输出/区域过滤验收_20261223*.png`。

### B50 完整版玩家画像（#/b50）

B50 页同时保留原有 **B50 图片**入口，并把 **完整版画像**作为主分享图入口（顶部主按钮与页面下方 CTA 均可触发）：

- 点击时按需读取当前 `/api/ability` 和 `/api/analysis?level_min=14`，连同当前 B50 数据、当前头像 `/api/avatar` 一起在浏览器 Canvas 本地绘制；不需要先跳能力页，不请求外部服务/CDN，也不生成静态旧图。
- 分享版结构：首屏（头像/昵称/段位/全国排名/全成绩/PC、Rating 与 B35/B15、8 维能力雷达、一句话结论、强项/短板）→ B50 评价前移 → 4 张吃分推荐 → 个人能力详情/卡点 → Best 50 全部 50 首 → 页脚。B50 评价不再埋在底部，吃分卡和 50 首都在结论之后。
- B50 卡片改为 4 列（B35 35 + B15 15 全部保留），卡片更高、曲名按宽度自动缩字并最多三行，不再 5 列截断；达成率/单曲 rating 放大，等级/PC 弱化。详情只保留分组残差条与卡点，不再在详情里重复堆一遍强/短板标签。当前输出为 **1200×3458 PNG**（目标参考为 1200×2800，因全部内容和更大的 B50 卡片而加高）。生成后仍走站内预览层与「保存到本机」，手机上可长按图片保存。
- 全国排名来自本地手工维护的 `data/national_ranks.json`（当前账号按用户给定值记录为 15.2%，不是官方实时排名接口）；B50 / 能力页和完整画像读取同一份值。缺失该值时画像回退为 Rating 段位色标，不猜测。
- 目标参考中的旧昵称、全成绩 1593、SSS+ 27 等与当前实时数据不同；完整版画像始终使用当前 B50 / 能力接口的值（当前账号为全成绩 1613、SSS+ 29）。



## 高级筛选 / 高级选项可见性（2026-12-24 小批）

- 曲库（#/charts）：搜索/难度/区域下方新增可见的「高级筛选」按钮（齿轮 + 「已选 N 项」+ 箭头），默认折叠；点击展开原 BPM / 曲师 / 谱师 / 版本 / 类别 / 定数面板。高级条件生效时，折叠状态也保留 active chips 和「清空高级条件」（只清高级字段，保留搜索/难度/区域）；点击空白或 Esc 收起，键盘 Enter 可打开；搜索/排序/结果/URL 逻辑未改，字段与缺字段提示未改。
- 练链（#/path）：推荐结果上方新增「高级选项 / 换个练法」入口；点击展开原高级表单并滚到它，默认仍是简单推荐。保留原「查看全部难点链 / 高级分析」、目标首数/起点/每首难度差、锁定最低难度、今天体力等控件；未改链路 V2 算法、随机或搜索口径。
- 验收：240 Python tests + 5 Node tests；Chromium 390/1280 验证入口可见、默认折叠、已选计数/chips/清空、键盘打开、Esc/空白收起、练链表单提交；无横向溢出/JS 错误。旧 B 不自动回写，无新一级导航。截图见 `舞萌/分析输出/高级筛选入口_*`、`高级选项入口_*`；报告 `高级筛选发现性_20261224.md`。

## 方法与已知限制

体验版边界、已验/未验和安全限制见 [docs/EXPERIENCE_LIMITS.md](docs/EXPERIENCE_LIMITS.md)。算法边界见 [docs/METHOD.md](docs/METHOD.md)。重点：

- CLI `chain`、`greedy` 和能力页紫谱链仍用**整首**的 38 维细标签画像（0.85 加权 cosine + 0.15 Jaccard）；Web 分段多链改为把目标切成 8 段后比较局部 fine-tag 向量。切点仍是按时间硬切，不一定是乐句边界。
- 权重 `taxonomy.py` 是**手工设定**，不是学出来的。
- 回归解释力很弱（13+ 的 R² ≈ 14%，带 PC），只能当粗读数；**没有**历史快照，无法验证"练了有没有涨"。
- PC / FC / FS 来自完整扫码的 `GetUserMusicApi`；自动更新使用的 Arcade 简化成绩接口不返回这些字段，所以它们停留在最近一次完整扫码。自动更新后的 B50 是本地按当前达成率重算的结果。
- 体验版仍没有账号体系、跨设备恢复、退出/删除入口，Cookie 无过期；Mac/Tailscale 离线即不可用；12 路真实官方并发、15 路真机并发、方案 A 的“新码启用自动更新”真机成功已确认，但错误/过期/不同账号分支未验收。当前 11753521 已启用，其余 3 个真实玩家目录仍没有 `arcade_credential.json`。详见 [docs/EXPERIENCE_LIMITS.md](docs/EXPERIENCE_LIMITS.md)。

## 致谢

`maimai-py`、`nonebot-plugin-rikka-extra`、`Neskol/Maichart-Converts`、水鱼查分器、落雪查分器、MajdataPlay 等社区项目。

## License

- 代码：MIT。
- 机厅地图数据：Arcadegent 中国子集，**MPL-2.0**，版权/来源见 `data/arcades/`；再分发数据文件时须保留许可证与署名。
- 谱面、曲绘、音乐等游戏数据不在本仓库内，版权归 SEGA / 原作者所有。
- 曲库试听只在浏览器里访问 LXNS 落雪咖啡屋公开音源；项目不下载、不存储、不随仓库/Release 分发音频，不提供下载；音乐版权归 SEGA / 权利人所有。
