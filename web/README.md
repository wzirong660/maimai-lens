# 舞萌链路 PWA

> **2026-12-24 自动更新（方案 A，真机已启用）**：首次绑定不自动捕获；B50 页「启用自动更新」要求第二张新码，只调用 `get_uid_encrypted` + 拉一次成绩做指纹校验，**不做标题登录、不等待 62 秒**，成功才保存 `arcade_credential.json`（600）。2026-12-24 03:17 真机第二张码启用成功（uid 11753521；enable 1.53s；指纹 1613/1613，overlap/not_lower 1.0），随后不扫码手动刷新 200（0.42s；merge 0/0/1613；Rating 15289），B50 来源变为 `arcade_auto`，PC/FC/FS 仍标完整扫码。错误/过期码和不同账号码仍待验收。

> **2026-12-24 第一批新功能（真机数据已验收）**：新增「全成绩」`#/scores` 与「回顾」`#/review`。全成绩列出当前绑定账号全部 1613/2277 条成绩，支持别名/难度/评级/定数区间/FC-FS-AP 筛选、排序和分页；谱面详情显示「我的成绩」。回顾聚合 Rating、B35/B15、段位/Class、PC、首次/最近游玩、Sync/DX、总达成率、最近活动、课程、分布、常玩曲、收藏、官方推荐和 `history.jsonl` 快照；不展示排名，也不回填历史。详见 [README](../README.md#pc-回顾与全成绩2026-12-24-第一批)。

> **历史**：03:03 首次“一码捕获”绑定成功但同码捕获 `AimeServerError`；用户选择方案 A，停止一码自动启用。首张码已消耗，当前第二轮验收未复用。

把「maimai 谱面分析 + 默认练法（默认 10 首）/ 完整难点链 + 本地 B50 + 只看某一个难点 + 曲绘」做成了移动端可用的 PWA。**谱面库、搜索、详情与整谱单链可离线使用**；默认/完整练法需要本地 `/api/chains` 和 `data/segments.jsonl.gz`，B50、分析、只看某一个难点需要同一个服务的 `api_server.py`；没有索引或纯静态托管时会退回整谱单链。

- 首页 `#/`：只有品牌标题、价值说明、`B50 查分` 和隐私说明；搜索和其他功能通过绑定后的顶部导航进入。已绑定的浏览器会自动把主按钮改成「查看我的能力」。
- 谱面库 `#/charts`：曲名 / song_id / chart_id / 别名子串搜索，难度筛选，**区域筛选（国服默认 / 日服 / 全部）**与分页；默认只显示 5653 张国服谱面，全部 7095 张。顶部导航「谱面」进入，详情页「返回列表」也回到这里。区域数据与统计见 [REGIONS.md](../REGIONS.md)。
- 详情：首屏曲名、难度/定数、主按钮「这首歌难在哪 / 给我一条练法」、BPM、物量、时长和 note 构成；NPS、2 秒峰值、粗类、难点标签/强度条折叠在「高级数据」；原拆歌/焦点链折叠为「只看某一个难点」，默认不展开。
- 练法页：默认自动给**一条**推荐练法：**默认目标 10 首（含目标）**。默认模型 V2 按目标+能力带动态分配舒适/挑战（不是固定 6:4）；`min_level` 默认是建议，可回退到能力带，只有勾选“锁定最低难度”才硬卡；顶部显示预计时长、总物量、体力负荷、今日体力、能力带/舒适挑战分配/是否拆课。旧模型可用 `/api/chains?...&model=legacy` 对比。首屏有目标、主要难点、一句话结论、路线一览、第一首和主按钮「生成练习分享图」；纵向步骤卡逐首显示「练什么 / 练的是哪一段 / 为什么选它」，最后回到目标。普通页面不使用配置、链路、焦点链、相似度、Δ、NPS、峰值、粗类等算法词。
- 高级选项（默认折叠；页面顶部推荐结果上方有「高级选项 / 换个练法」入口，点击展开原表单并滚到它）：可改推荐练法的目标首数/起点/每首难度升幅；另有完整多链设置（默认 10 首、原参数），点「查看全部难点链 / 高级分析」后按 `/api/chains` 结果展示全部难点段，高级数据（NPS/峰值/目标段）、可复制/导出的练法、原始 JSON 下载都在里面；技术树按实际分支数生成。两组表单实时预检当前条件（如「最多只能排到 3 首」）；自动顺序为同档/步长→首数→整谱单链，**显式起点不自动降低**，最后只提供手动「降低起点到 X」按钮。连单链都没有时显示中文原因和放宽/换目标/推荐设置按钮。
- B50：通过同服务的 `/api/b50` 读取 Rating、B35/B15 两张表；支持粘贴 `SGWCMAID` 文本、机台/微信链接（`.../qrcode/req/MAID...` 自动转 `SGWCMAID`）、上传二维码图片或直接粘贴二维码截图（本地 jsQR 解析）；按单曲 rating 降序、点击行跳转对应谱面详情（表格含 PC 列）；支持生成 B50 专属分享图（玩家名 / Rating / B35+B15 全部曲目、封面、达成率、PC 与单曲 rating）和完整版玩家画像；生成后先预览再保存到本机。首次绑定不再自动捕获；B50 页点「启用自动更新」用第二张新码完成单独启用，日常更新走「同步成绩」/后台，不再传码。
- 分析：顶部导航「分析」每次进入请求 `/api/analysis?level_min=...&tag_scope=...`；显示当前账号、全成绩/定数范围、四象限、真卡点/没练的下位练习、弱项配置和可折叠的全部标签；标签默认与四象限同范围，可切到全成绩。
- 全成绩 `#/scores`：读取 `/api/scores`，全部成绩 40 条分页；搜索曲名/别名/曲 ID、难度、评级、等级/定数区间、连击/同步筛选，按 Rating/达成率/等级/PC 排序；每行可去详情或链路。宴不参与单曲 Rating。
- 回顾 `#/review`：读取 `/api/review`；总览、最近游玩、段位/课程、PC/等级/评级分布、常玩曲、收藏/推荐、历史快照和数据边界。历史快照在完整绑定和自动/手动刷新时追加；从本功能上线开始，过去不补。
- 曲库详情：新增「我的成绩」面板，读取 `/api/scores` 并按 chart_id 匹配当前账号；未游玩/未绑定均有中文空态。
- 能力：顶部导航「能力」进入 `#/ability`，请求 `/api/ability`；展示能力雷达、短板/强项标签、B50 评价、吃分推荐、紫谱推荐与练习顺序；练习起点可切换，点「生成海报」由 `poster.js` 在 Canvas 上绘制，在站内预览后可保存 PNG。
- 只看某一个难点：详情页折叠区「只看某一个难点」里点「查看各段难点」请求 `/api/breakdown`，展示 8 段时间/NPS/峰值/Top 标签；chips 选择难点后按 `/api/focus` 给出只练这些难点的顺序（按钮已改成玩家文案），行可点击跳详情。默认页面不显示 NPS/峰值。
- 曲绘：谱面库结果 40px、详情/目标头部 180px、练法页目标头 128px/96px、步骤卡 88px/72px、高级/回退表 44px、B50 行 36px；链条交互页只读本地 `web/covers/<song_id>.webp`，缺失时直接显示首字渐变占位（不外链）。分享图/技术树节点用本地封面，缺失为首字占位；封面加载 4 秒超时。
- 离线：`manifest.webmanifest` + service worker 预缓存 app 与 data；使用 192/512 PNG 图标，支持添加到主屏幕。`/api/*` 明确不经过 SW 缓存，B50/分析/只看某一个难点永远读取实时数据；外链曲绘断网时自然走占位。
- 算法：复刻 `maimai_lens/chain.py` 的层级候选池、25 定数分箱、动态规划与强度惩罚。

## 视觉与背景

- 整个前端是浅色毛玻璃主题：`index.html` 里的 `.ambient` 是固定背景层，包含 3 个缓慢漂移的径向渐变色块、2 条低饱和柔光带（粉/淡紫、蓝/暖金，38s / 46s 漂移+轻微呼吸）和一层 82s 的缓慢顶部光泽，低对比度 `feTurbulence` 噪点层保留。所有动画只改变 transform / opacity，不动态改 blur/filter / background-position。
- `.topbar`、`.toolbar`、`.panel`、`.chart-card`、`.b50-state-card`、`.ability-chain-card` 等通过 `--glass*`、`--blur`、`--shadow-inset` 等 CSS 变量共用毛玻璃样式；顶部栏使用较高不透明度，保证滚动时导航文字不被下方内容干扰。
- 背景光斑分 3 个 depth 包装层；桌面端用 `(hover: hover) and (pointer: fine)` 判定，鼠标视差仅 `translate3d` 位移，最大约 9px / 7px（实测 8.85px / 6.86px），由 820ms transform 过渡平滑跟随，移动端不绑定。屏幕宽度 ≤600px 时降低模糊半径和光带不透明度。
- `prefers-reduced-motion: reduce` 下三个动画组全部 `animation: none`，depth 层强制无 transform/transition，JS 也跳过视差并清空位移；实测前后帧零像素差。页面主体不参与背景动画，卡片/正文位置不动。
- 主题相关资源都是纯 CSS/HTML，不加载第三方字体、图片或 CDN；改完 `index.html` / `style.css` / `manifest.webmanifest` 后照常重跑 `build.py` 更新 service worker 版本。

## 首页与谱面库

- 首页 `#/` 的定位是「进站第一眼」：只保留品牌标题、价值说明、`B50 查分` 按钮和隐私说明，不再放搜索、示例词或演示入口。
- 首页加载时请求 `/api/me`（只读、不缓存）：已绑定时，主按钮变成「查看我的能力」，顶部导航（谱面 / B50 / 全成绩 / 回顾 / 能力 / 分析）显示；未绑定（404）时隐藏顶部导航，只保留 B50 绑定入口。纯静态托管或接口不可用时不隐藏导航。
- 谱面库 `#/charts` 保留搜索 / 难度筛选 / 分页列表；顶部「谱面」、详情页「返回列表」都指向这里。详情页与链路页底部仍按原逻辑返回谱面库，并记住谱面库的滚动位置。
- 初始只引导扫码查 B50；绑定后再显示其他功能导航。

## 本地预览

### 只预览谱面分析与训练链路（纯静态）

在项目根目录（`maimai-lens/`）执行：

```bash
python3 -m http.server 8080 -d web
# 浏览器打开 http://localhost:8080
```

注意：直接双击 `index.html` 以 `file://` 打开时，浏览器会阻止 `fetch('./data/charts.json')`，因此必须通过 HTTP/HTTPS 访问。也可以在 `web/` 目录内运行 `python3 -m http.server 8080`，效果相同。

这种纯静态预览下打开 B50 页会显示 **「B50 需要本地服务」**，打开分析页/点击拆歌会显示 **「需要本地服务」**，这是预期行为。`python3 -m http.server` 不会自动压缩；`api_server.py` 会在客户端支持 gzip 时直接返回预压缩的 `data/charts.json.gz`。

### 启用本地服务（B50 / 分段多链 / 分析 / 拆歌 / 焦点链）

上述接口由现成的 `web/api_server.py` 提供，它同时托管 `web/` 静态文件：

```bash
cd /path/to/maimai-lens
python3 web/api_server.py 8765
# 浏览器打开 http://127.0.0.1:8765/
```

- 浏览器只持有会话 cookie；长期自动更新凭据保存在后端 `data/players/<uid>/arcade_credential.json`（chmod 600），仅在 B50「启用自动更新」完成第二张码捕获和成绩指纹校验后保存；二维码本身不落盘、不写日志；前端不保存凭据，也不缓存 B50 响应。刷新失败状态保存在 `auto_refresh_state.json`（600），不修改旧成绩。
- 回顾历史快照保存在 `data/players/<uid>/history.jsonl`（600，追加式）；每次完整绑定与自动/手动刷新各写一条，只从上线后开始记录。请勿提交或分享。
- 体验版边界见 [docs/EXPERIENCE_LIMITS.md](../docs/EXPERIENCE_LIMITS.md)。当前 API 已加按 IP 滑动窗口限流（`/api/chains` 60/min、绑定 30/10min、刷新 20/min 等）和邀请码错误尝试限制（10 次/10min）；但 **不是鉴权**，固定 8 位邀请码公开分享前应换长随机码。`MAIMAI_LENS_RATE_LIMIT=0` 可临时关闭。
- 手动备份：`.venv311/bin/python scripts/backup_data.py`（data/backups/*.tar.gz，600；未加密）；恢复见 `scripts/restore_data.py`，恢复前停服务并默认再备份当前数据，overlay 不删除额外玩家。自动/离机备份尚未实现。
- 如果从未绑定，GET 会返回 404，页面显示二维码输入框；二维码文本只在同源 POST 给本地服务。
- 同一个服务还提供 `/api/analysis`、`/api/ability`、`/api/breakdown`、`/api/focus`、`/api/scores`、`/api/review`；`POST /api/refresh` 触发一次自动更新，`POST /api/auto-refresh/enable` 用第二张新码启用自动更新；前端不缓存这些响应。
- 自动更新需要额外安装 `maimai-ffi`（`pip install -e '.[arcade]'`）；未安装时 B50 / 能力页仍可正常使用，只显示「自动更新组件未安装」。后台更新间隔由 `MAIMAI_LENS_AUTO_REFRESH_MINUTES` 控制，默认 30 分钟，设 `0` 关闭。
- 详细 API 行为见下方「B50 功能」和「分析 / 只看某一个难点」。

## 分析 / 只看某一个难点（原拆歌 / 焦点链）

- 分析页 `#/analysis`：`GET /api/analysis?level_min=14&tag_scope=filtered`；下拉可切换 13.0 / 13.5 / 14.0 / 14.4，标签范围可切换“与四象限一致 / 全成绩”。顶部显示当前账号与玩家名，统计卡分开列全成绩条数和定数≥下限条数；四象限显示合计。四象限下「真卡点/没练 · 下位练习」默认各显示 5 首目标谱，每首目标由 chain V2 选 2–3 首更低的 CN 同配置谱并给曲库/练法链接；最多 25 首/区，其余展开，非 CN 目标或池不足给中文说明。弱项配置最多 3 个，每配置 2–3 首 CN 匹配配置练习，完整弱项/强项表折叠在「查看全部标签」；标签少于 5 首样本不参与排序。下位帮助在 `?` 和术语列表中，明确不推 100.5%+、不写 B50、不承诺分数。
- 详情页折叠区「只看某一个难点」里点「查看各段难点」：`GET /api/breakdown?query=<song_id>&difficulty=<difficulty_name>&segments=8`。表格展示时间、NPS、峰值和 Top 标签 chips；默认选中跨分段中强度最高的 3 个标签，chips 可点选/取消。
- 「只练这些难点」：`GET /api/focus?chart_id=...&region=cn&focus_tags=...&floor=...&max_drop=...&min_focus=0.3&beta=0.3&max_steps=12`（默认区域 `cn`）。高档目标（≥14）的 floor 仍是 13.0/13.5/12.5；低档目标自动按目标定数调整（如 Basic 7.9 → 6.9/7.4/6.4），避免只剩目标自己。`chart_id` 路径可省略 query/difficulty。max_drop 可选 0.6/0.8/1.0。结果包括谱名、定数、similarity、你的 ach/PC（没有显示 —），行可点击。
- 分段多链：`GET /api/chains?chart_id=<chart_id>&region=cn&steps=10&min_level=0&min_gap=0.45&max_gap=1.10&model=v2&stamina=standard`（默认区域 `cn`，候选池与 fallback 都只使用该区域谱面）。`min_level` 填正数是建议起点；`lock_min_level=1` 才硬卡。填 0/未填时按玩家能力带（B50 下沿，目标-0.5 封顶）自动定带。默认 `model=v2` 按目标配置聚合、用命中分选课并排课；`model=legacy` 保留旧模型。返回目标配置、每步的段命中/体力代价/可练性/命中分、每条链的时长/物量/体能负荷/拆课计划。需要先运行 `scripts/build_segments.py` 生成 `data/segments.jsonl.gz`；没有索引时退回 V2 整谱单链。
- 纯静态托管时上述接口 404，界面显示 **「需要本地服务」**，不影响静态的搜索、详情、整谱链路和 B50 降级页。

## 能力页

- 进入 `#/ability` 后请求 `GET /api/ability`（可选 `floor` 参数，如 `?floor=11.5` 覆盖练习起点）；需要已绑定玩家。
- 能力雷达与分组条：`maimai_lens/ability.py` 用 `chart_stats.avg` 计算同谱残差，按细标签强度聚合到 8 个分组（`体能` 合并为 `耐力`）。
- 术语解释：能力组条每行有 `?`，桌面 hover / 点击 / 键盘可打开，移动端点开、点空白或再点关闭，Esc 关闭；雷达旁「这些词是什么意思？」打开 8 组完整说明。`手` 仅显示名改为「手序」，旧称/统计键仍是 `手`；只改展示，不改数值/排序/残差口径。页脚仍保留残差口径，说明注明非官方定义。能力海报和 `b50poster`/QQ 完整画像的「手序」和注释同步。
- 覆盖口径：`/api/ability` 返回 `total_scores`、`feature_matched`、`stat_matched`、`unmatched_chart`、`missing_chart_stats`、`below_min_ach`、`excluded_total`，并保留兼容字段 `count` / `matched`。页面顶部显示「纳入能力分析 stat_matched / total_scores」，雷达下可展开数据覆盖明细（未匹配谱面/缺全服同谱均值）；强弱点旁标明只统计有全服同谱平均的谱面，且是相对残差。
- B50 评价、吃分推荐（下一档 rating 增量）与紫谱练习顺序：吃分推荐按 `next threshold` 计算在榜/未在榜的增量；练习顺序以 Master 目标调用 `greedy_chain`，练习起点默认 `max(9.0, floor((B50 均定 - 1) × 2) / 2)`，并排除 `宴` 谱。B50/能力页自己的成绩和 B50 评价不按区域过滤；吃分推荐、紫谱链按区域（默认 CN）过滤，避免推荐国服打不了的歌。关联谱面显示区域标签。
- 「生成海报」：`poster.js` 用 Canvas 2D 重绘能力雷达、评价、Top 8 吃分推荐和 4 条练习顺序，导出 1200×宽的自适应 PNG；生成后在图片预览层点「保存到本机」。不请求 CDN、不把数据发给第三方。

## B50 功能

- 进入时间：页面每次进入 `#/b50` 都 `GET /api/b50`。
- 有绑定数据：显示 Rating / B35 / B15 三张评分卡片，以及 B35、B15 两张表。列包括曲名、难度、定数、达成率、DX 分、单曲 rating，并按 `dx_rating` 降序排序（前端再次排序）。
- 未绑定（404 JSON）：显示二维码输入框；粘贴 `SGWCMAID` 文本、机台链接或二维码图片后 `POST /api/b50`，数据返回后直接用返回数据渲染，不用等后台安全登出。标准文本、`MAID...` 文本和 `/qrcode/req/MAID...` 链接都会在服务端归一化；二维码图片只在本地浏览器解析。二维码通常几分钟过期。
- 绑定时序与并发：`POST /api/b50` 在官方数据抓取、raw 保存和 profile 构建后立即返回（目标 5–10 秒）；原始 62 秒安全登出、退出请求及 `isLogin=false` 确认在后台 worker 中完成。玩家锁和绑定槽位直到后台登出结束才释放；同一 uid 在登出前再次绑定或手动 `POST /api/refresh` 会得到 409/“正在绑定或同步”。后端默认 12 路（`MAIMAI_LENS_BIND_CONCURRENCY` 可调，非法值回退 12），当前测试服配置 12 路；满员时新请求排队。前端绑定表单显示并发配置；等待超过约 80 秒会提示可能正在排队/等待前一批后台登出。`GET /api/health` 只返回待完成安全登出的数量和错误数量，不暴露 uid。
- 后台安全登出可观测性：成功绑定会在 `data/players/<uid>/pending_logout.json` 留 marker，确认登出后删除；sdgb_client 本次清理内部有 3 次“登出+验证”尝试，最终仍失败则保留 marker 并写错误。服务启动日志会列出残留 marker（含 uid），`/api/health` 提供数量；进程重启导致后台清理中断时，维护者可据此发现，不能把“数据已返回”误认为已安全登出。体验版不持久化 token，最终失败后无安全的手动重试入口，只能等官方会话释放或重新扫码；见 [docs/EXPERIENCE_LIMITS.md](../docs/EXPERIENCE_LIMITS.md)。
- 绑定失败：把后端返回的 `error` 字符串原样显示在表单错误区，同时保留输入内容。
- 点击 B50 行：用 `title + level_index + level_value` 在 `charts.json` 里匹配谱面。标题比较会做 NFKC（全半角归一）、大小写折叠，并去掉末尾 `[DX]`/`[SD]`；`ReMASTER` 与 `Re:MASTER` 视为同一难度。匹配成功后跳到 `#/chart/<行号>` 详情页；找不到时提示 **「不在谱面库」**。
- 纯静态托管（GitHub Pages 等）：`/api/b50` 会 404（可能是 HTML），页面显示 **「B50 需要本地服务」**，不影响谱面库和链路功能。
- B50 专属图片：`b50poster.js` 以 1200px 宽、5 列卡片重排 Best 50；顶部显示玩家名、全成绩 / PC、B35+B15 与 Rating，B35 / B15 每张卡显示本地曲绘、DX/SD、达成率、档位标签、定数、单曲 rating 与 PC，底部给出 B50 评价。生成后进入站内预览层，点「保存到本机」下载 PNG；手机上也可长按预览图保存。
- B50 完整版玩家画像：作为 B50 页主分享图入口（顶部主按钮 + 下方 CTA），保留原「B50 图片」作为第二入口。点击时按需请求 `/api/ability` 与 `/api/analysis?level_min=14`，由 `b50poster.js` 的 `renderFull` 在 Canvas 上生成 **1200×3458 PNG**（目标参考 1200×2800，因内容完整与 B50 四列可读性加高）：首屏头像/昵称/段位/全国前百分比/全成绩/PC、Rating、B35/B15、能力雷达、一句话结论、强项/短板；随后 B50 评价、4 张吃分推荐、个人能力详情/卡点，最后是四列 Best 50 全部 50 首。B50 评价前移，B50 卡片加高、曲名最多三行并自动缩字，达成率/单曲 rating 放大；详情不再重复列出强弱标签。头像通过需要会话 cookie 的 `GET /api/avatar` 读取；全部图像和数字来自当前玩家，不请求外部服务。生成后进入同一站内预览层并保存 PNG。
- 简单练习分享图：练法页主按钮「生成练习分享图」调用 `chaintree.js` 的 `renderSimple`，按内容动态生成高度（默认 9 首练习 + 目标时 1200×2642）：目标在顶，下面练习 + 目标纵向主链，每首有「练什么 / 练的是哪一段 / 为什么」；目标在底部再次出现。技术型多分支树图和「生成技术树图」按钮保留在高级结果里（raputa 1800×2035，Re:MASTER 1928×2078）。
- 全国排名百分比：B50 / 能力页和完整画像读取 `data/national_ranks.json`（需要会话 cookie 才跟头像一起使用；当前账号 11753521 写入用户给定值 15.2%）。这是手工数据，不是官方实时排名接口；文件缺失/无效时完整画像回退为 Rating 段位色标。
- **自动更新（先绑定，再单独启用）**：`GET /api/b50` 返回 `meta`（同步时间、是否启用、是否安装组件、刷新失败状态）。首次绑定不捕获凭据；无凭据/刷新失效时页面显示「启用自动更新」/「重新启用自动更新」，点击后用第二张新码调用 `POST /api/auto-refresh/enable`：只取 Aime 凭据并拉一次成绩作指纹校验，不标题登录、不等 62 秒；成功保存凭据并出现「同步成绩」（`POST /api/refresh`，不传码）。失败保留旧凭据/旧 raw，刷新失败显示「自动更新失效，请重新启用」并保留旧 B50。`auto_refresh_capture` 为旧字段，不再暴露。
- **清除绑定**：当前后端没有删除/清空接口，所以没有做按钮，避免出现假操作。需要时删除 `data/players/<uid>/` 或 `data/sessions.json` 中对应会话，并重启服务；自动更新凭据也在 `data/players/<uid>/arcade_credential.json`，失败状态在 `auto_refresh_state.json`，删除玩家目录时会一起清掉。

## 曲绘

- 来源顺序：本地 `web/covers/{song_id}.webp` → 通用页面再试 `https://www.diving-fish.com/covers/{song_id}.png` → `https://assets.lxns.net/maimai/jacket/{song_id}.png` → 本地占位（CSS 渐变 + 曲名首字）。链条交互页（目标头、步骤卡、高级/回退表、焦点表）使用 `localOnly`，本地缺失立即首字占位，不等待外链；分享图/技术树的 `loadImage` 每张封面 4 秒超时后也转占位。
- 位置：谱面库结果列表 40px；详情页/目标头 180px；练法页目标头 128px/96px；步骤卡 88px/72px；高级/回退表和焦点表 44px；B50 行 36px；分析卡点行使用小图。
- B50 行优先使用标题 + 难度 + 定数匹配到的 charts `song_id` 请求曲绘（当前 50 首 B50 全部匹配成功），匹配不到时退回 API 返回的 score `id`。
- 所有曲绘 `<img>` 使用 `loading="lazy"`、`referrerpolicy="no-referrer"`；`onerror` 里依次切换下一级源，全部失败后隐藏图片并显示占位，不留破图。
- 本地 `covers/` 命中时是同源资源，由 Service Worker 按现有运行时逻辑缓存；未命中时才跨域请求外链，SW 对跨域请求直接放行、不预缓存、不做 runtime cache。离线且本地未命中时显示占位。
- 本地 `covers/` 是数据生成物（当前约 1743 个 webp），不属于 SW 的预缓存版本哈希；第三方源的可访问性会变化，占位始终可用。

## 添加到 iPhone 主屏幕

Service worker / 离线缓存需要 **HTTPS**（`localhost` 是浏览器唯一允许的 HTTP 例外）。iPhone 上访问 `http://<Mac 的局域网 IP>:8080` 不会启用离线，因此推荐：

### 方式 A：cloudflared quick tunnel（最快）

```bash
# 终端 1
cd /path/to/maimai-lens
python3 -m http.server 8080 -d web

# 终端 2（需要安装 cloudflared：brew install cloudflared）
cloudflared tunnel --url http://localhost:8080
```

把输出里的 `https://xxxx.trycloudflare.com` 在 iPhone Safari 中打开：

1. Safari 底部「分享」→「添加到主屏幕」。
2. 名称会取 manifest 的 `short_name`：**舞萌链路**。
3. 首次联网打开完成后，可开飞行模式验证离线；或直接从主屏幕图标启动。

quick tunnel 的 URL 每次重启都会变化，适合临时自用；长期使用建议任意静态托管（Cloudflare Pages / Netlify / GitHub Pages / 自己的 HTTPS 服务器），把整个 `web/` 目录原样上传即可，无需构建服务端。

注意：iPhone 上请用 Safari 的「添加到主屏幕」；Chrome for iOS 的行为可能不同。若系统长时间不打开，iOS 可能回收离线缓存，联网再打开一次会重新缓存。

> **安全提示（B50 / 分析）**：`web/api_server.py` 的 `/api/b50`、`/api/analysis`、`/api/breakdown`、`/api/focus` 没有额外鉴权，B50 还会把二维码 POST 到本机。**不要把 8765 服务直接通过 cloudflared/公网 tunnel 暴露**，否则拿到 URL 的人可以读取你的 B50 / 游玩数据或覆盖绑定。iPhone 上使用这些功能时，请限制在可信本机/局域网，或在隧道/反向代理前增加 Cloudflare Access 等认证。上方 cloudflared 方案只建议暴露纯静态的 `python3 -m http.server`。iPhone 通过局域网 HTTP 可以打开 B50 / 分析，但因非 HTTPS 不会注册 service worker 离线缓存。

## 目录结构

```text
web/
├── index.html              # 页面壳
├── style.css               # 系统字体、移动端适配、安全区
├── audio.js                # LXNS 公开试听 cueId 映射与 URL 生成（不下载/不存音频）
├── app.js                  # 着陆页/谱面库/详情（含试听播放器）/默认练法/高级分析/B50/只练一个难点、路由、复制导出
├── pathsimple.js           # 把多链结果整理成一条玩家可读的练法模型（默认页面与简单分享图共用）
├── path.js                 # 训练链路纯算法（浏览器与 Node 共用）
├── b50.js                  # B50 标题/难度匹配辅助（浏览器与 Node 共用）
├── poster.js               # 能力页一键海报：Canvas 2D 绘制导出 PNG
├── b50poster.js            # B50 专属图与完整版玩家画像：Canvas 2D 绘制、预览与导出 PNG
├── chaintree.js            # 简单练习分享图 + 多分支技术训练树图：Canvas 2D 绘制、预览与导出 PNG
├── vendor/jsqr.js          # 本地上传二维码图片解码（Apache-2.0，附 LICENSE）
├── manifest.webmanifest    # PWA manifest，应用名「舞萌链路」
├── sw.js                   # service worker：预缓存 + 离线导航，明确绕过 /api/* 与外链音频
├── api_server.py           # 现成本地服务：静态托管 + /api/b50 /analysis /ability /breakdown /focus
├── data/
│   ├── charts.json         # 7095 条精简谱面数据
│   ├── charts.json.gz      # 同一份数据的预压缩副本（api_server 按 Accept-Encoding 直接返回）
│   ├── taxonomy.js         # VECTOR_NAMES / VECTOR_WEIGHTS / 标签分组等
│   ├── aliases.json        # 曲名别名（搜索用，来自 MAIMAI_LENS_DATA）
│   └── version.js          # 由数据 + app shell 内容哈希生成的 SW 缓存版本
├── covers/                 # 本地曲绘缓存（webp，按 song_id 命名）
├── icons/
│   ├── icon-192.png
│   ├── icon-512.png
│   ├── apple-touch-icon.png
│   └── favicon-32.png
├── build.py                # 从 MAIMAI_LENS_DATA 重建 data/ 并刷新 SW 版本的可重跑脚本
├── make_icons.py           # 重新生成图标（可选，需要 Pillow/numpy）
├── test_path.js            # 与仓库 analysis/path_raputa.md 的 Node 比对测试
├── test_b50.js             # B50 实时 API + 全量谱面匹配冒烟测试
├── test_audio.js           # cueId 映射与 LXNS 试听 URL 的 Node 测试
└── README.md
```

详情页/链路页的 URL 参数是**数据行序号**（如 `#/chart/1975`），不是 chart_id。原因是 `features.jsonl` 中有 8 个重复 chart_id（例如 `521-5`、`11478-5` 各有两条，来源 `path` 不同、特征相同）；按行序号路由可以完整保留 7095 条记录。谱面库按 chart_id 搜索仍然会搜到它们。

## 重新生成数据

读取 `MAIMAI_LENS_DATA` 指向的 `features.jsonl`（默认 `data/features.jsonl`）与 `maimai_lens/taxonomy.py`，只写 `web/data/`：

```bash
cd /Users/gugugaga/Desktop/maimai-lens/web
MAIMAI_LENS_DATA=/Users/gugugaga/Desktop/maimai-lens/data python3 build.py
```

脚本会：

1. 精简字段并生成 `web/data/charts.json`（`vector` 保留 3 位小数，`fine_tags` 只保留 ≥0.01 的项），同时写出 `web/data/charts.json.gz`（预压缩副本，避免 api_server 读到旧压缩数据）。
2. 从 `taxonomy.py` 导出 `VECTOR_NAMES`、`VECTOR_WEIGHTS`、`FINE_TAG_NAMES`、`FINE_GROUP_BY_TAG` 等到 `web/data/taxonomy.js`。
3. 用 `charts.json + taxonomy.js + aliases.json + app shell`（index/style/path/pathsimple/b50/b50poster/poster/chaintree/vendor-jsqr/arcadetools/arcades/audio/app/manifest/sw/图标）的 SHA-256 生成 `web/data/version.js`，service worker 用它当缓存版本。**修改前端资源后也要重跑 `build.py`**，否则已安装的 SW 可能继续使用旧缓存。数据或前端变化后重新部署，SW 会安装新缓存；新 SW 接管后当前页会自动刷新一次（从很旧的版本首次升级时，如果仍看到旧数据，手动刷新一次即可）。

图标已经提交，只有想改设计时才需要 `python3 make_icons.py`（依赖 Pillow、numpy 和 macOS 系统字体 Hiragino Sans GB / Arial Bold）。

分段多链索引不随 `build.py` 生成；有本地 simai 谱面文件时单独运行：

```bash
MAIMAI_LENS_CHARTS=/path/to/charts .venv311/bin/python scripts/build_segments.py
```

默认写入 `data/segments.jsonl.gz`。没有该文件时 `/api/chains` 返回 503，前端自动回退到整谱单链。

## 本次数据体积

在 macOS / Python 3.9 上由 `build.py` 生成：

| 文件 | 原始大小 | gzip（level 9） |
|---|---:|---:|
| `data/charts.json` | 8,768,380 bytes（约 8.77 MB） | 1,465,459 bytes（约 1.47 MB） |
| `data/charts.json.gz` | 1,465,459 bytes（随包携带的预压缩副本） | — |
| `covers/`（1743 个本地 webp） | 约 10.74 MB | 按需加载，SW 运行时缓存 |
| 整个 `web/`（含 data / covers / 源码） | 约 25 MB | 首次网络数据约 1.47 MB + 代码/图标 |
| `data/arcades/arcades-cn.jsonl.gz` | 4.98 MB raw（裁剪后） | 759 KB（gzip；源 Arcadegent 12.83 MB） |

纯静态托管开启 gzip / brotli 后，首次下载约 1.5 MB。`python3 -m http.server` **不会**自动 gzip，所以本地直接用 Python 静态服务会传输约 8.6 MB；使用 `api_server.py` 时浏览器会拿到约 1.47 MB 的 `charts.json.gz`。

## 绑定 QQ / 群 B50（2026-12-24）

- B50 页顶部与未绑定 QR 页有「绑定 QQ」入口；面板未绑定生成 6 位码（600 秒、一次性、旧码作废、生成 5 次/10 分钟、尝试 10 次/10 分钟）；已绑定显示昵称/标识并提供站内解绑确认。所有生码/查询都只使用 `ml_sid → uid`，API 不接收 uid/openid。
- 站内：`POST /api/qq/bind-code`、`GET /api/qq/status`、`POST /api/qq/unbind`（响应不返回完整 openid/UID）。
- 本地 CLI（图片优先）：`scripts/qq_bridge.py command --openid ... --group-openid ... --text "$text"` 输出 JSON `caption/images/link/fallback_text`。`images` 非空时发 caption+图片；为空时发 fallback_text。`handle` 保留纯文本兼容，`--json` 也给结构化结果。命令覆盖 B50/查分、回顾/最近/最近游玩、查成绩、能力、完成表/未完成/定数表/FCAP、搜歌、练法/链法、机厅、地图、状态、随机、今日运势、猜歌/开字母、计算、排卡、帮助、绑定/解绑/我的绑定。排卡命令返回文字（不做票据图片卡），群默认店/群内提醒需 `groupOpenid`。
- **B50 / 能力完整画像**：两个命令入口默认发同一张 `b50poster.js` `renderFull` 的 1200×3458 完整玩家能力画像（Rating、能力雷达、强项/短板、B50 评价、吃分推荐、个人能力详情、B35+B15 全 50 首）；`B50` 与 `能力` 的 `images` 相同，caption 分别为 B50/能力。图片由本地 Chromium headless 执行网站 renderFull，数据来自当前账号（117：`１＋１＝３`、15289、1613 首、PC 6929；106：2277/11008），不使用旧海报脚本硬编码。不再发单独紧凑 B50/能力卡。
- 其他图片卡：`web/qqcards.css`（同源浅色玻璃样式）+ 本地 Chromium headless；最近游玩、查成绩、回顾、练法 V2、完成表/FCAP 等专用卡，搜歌/机厅/地图/状态/计算/帮助/猜歌/开字母为通用文字卡。图片缓存按玩家+数据 mtime+模板（完整画像 `portrait-v1`，其他 `qqcards-v6`），输出到 `~/.dsh-qqbot/workspace/qq-outbox`（`MAIMAI_LENS_QQ_OUTBOX` 可改），文件名 HMAC 不含 UID/openid；旧图 7 天清理。图片生成失败时 `images=[]`，caption/fallback_text 返回完整文字。
- 最近游玩：接口最多 15 条、过滤非游玩并按时间/曲目/难度去重；117 为 15→11→9 条，106 为 15→9→9 条，卡片注明不是逐局历史；不伪造 15 条。
- 内部桥：主服务另起 127.0.0.1:8766，需 `X-QQ-Bridge-Token`；提供 `/api/qq/command`（图片优先结构化）及 `/api/queue/*`（队列/通知回执）；公网 8765 的 /api/qq/bind 与 /api/qq/command 为 404，公网 8766 不可达；日志不写 query/body。数据在 `data/qq_bridge/`（700），SQLite/secret/token 600；码/openid 只以 HMAC 保存。排卡通知为了实际发送在本地 `data/queue/queue.sqlite`（600，目录 700）保存目标 openid/群 openid；`notifications --list` 脱敏、不打印，完整映射只经 600 导出文件交给美咕噜。
- 测试：`tests/test_qq_bridge.py`、`tests/test_qq_bridge_api.py`、`tests/test_qq_bridge_cli.py`、`tests/test_qq_commands.py`、`tests/test_qq_images.py`、`tests/test_qq_queue_commands.py`、`tests/test_queue_cli.py`；全量 236 个 Python 测试；390/1280 CDP 无横向溢出。

## 高级搜索 / 成绩表 / FC-AP（2026-12-24）

- 高级筛选入口（2026-12-24 小批）：搜索/难度/区域下方有可见的「高级筛选」按钮，带「已选 N 项」和箭头；默认折叠，展开原 BPM / 曲师 / 谱师 / 版本 / 类别 / 定数面板；active chips 与「清空高级条件」在折叠状态也保留（只清高级字段，保留搜索/难度/区域）；点击空白/Esc 收起。字段、缺失提示、服务端口径、结果与 URL 未变。
- 练链入口（2026-12-24 小批）：推荐结果上方有「高级选项 / 换个练法」入口，点击展开原高级表单并滚到它；默认仍是简单推荐。原「查看全部难点链 / 高级分析」、锁定最低难度、今天体力保留。
- 测试：新增 `web/test_advanced_entries.js`（入口/默认折叠/Esc/空白关闭接线静态回归）；全量 240 Python + 5 Node；Chromium 390/1280 截图验收。
- 服务端搜索：`GET /api/charts?q=&region=cn&difficulty=&bpm_min=&bpm_max=&artist=&charter=&version=&category=&level_min=&level_max=&page=&page_size=`。BPM 按区间重叠；曲师/谱师/版本/类别精确匹配；字段缺失不命中；`#/charts?` 可刷新/返回。
- 搜索库：5,645 个唯一 CN chart ID + 1 条 12025 catalog-only 曲目（5,653 条 CN 行里 8 个重复 chart ID 忽略）；12025 无 features，定数/BPM/物量/谱师显示未知；标题、曲师、类别仍可搜。
- `/api/tables?status=complete|incomplete|unplayed|all&q=&difficulty=&level_min=&level_max=&combo=&sync=&rank=&page=&page_size=`：完成 ≥80%、未完成 <80%、未游玩无成绩；宴和 CN 外成绩不进 CN 分母，但覆盖率单独列出。
- `/api/progress` 与全成绩页 `FC/AP 统计`：FC/FC+/AP/AP+、FS/FS+/FDX/FDX+/SYNC；全成绩与回顾共用同源计数；按难度/等级/完成状态拆分；PC/FC/FS 来自完整扫码，可能陈旧。
- 117/106 计数见 README；测试 `tests/test_search_tables.py`、`tests/test_search_tables_api.py` 与 236 个 Python 测试；390/1280 无横向溢出。

## 机厅 / 工具与娱乐入口（#/arcades，2026-12-24）

- 数据：`data/arcades/` 是 Arcadegent 中国子集（MPL-2.0，快照 2026-11-29），4,152 家；默认舞萌 3,531 家，GCJ-02 3,410 家可地图。没有把 4,152 家塞进页面。
- 页面：Leaflet 1.9.4（MIT，vendor）+ 高德 GCJ-02 栅格瓦片；城市级聚合（319 城市/舞萌筛选）→ 点击城市加载城市门店；省/市、店名/地址/拼音、机台类型、全部机种筛选；新增舞萌机台 ≥1/≥2/≥4/未知、可地图/仅列表、营业中/已打烊/未知、默认/机台多/店名排序；40 条分页；详情含交通/营业时间/机台版本价格/来源/日期；列表与地图联动；手机 390px 无横向溢出、地图可全屏。
- 手机筛选：搜索框 + 可见“筛选 N”按钮 + 底部弹层；省/市/机种是自定义可搜索列表（省/市联动、城市 338 项、滚动搜索），不依赖长原生 `<select>`；active chips 单删/清空；列表计数“筛选后 X / 共 3,531 家”；URL `#/arcades?...` 可刷新/返回复现；空态“没有匹配的机厅”。
- 口径：舞萌数量取 `arcades` 中 `machine_group=maimai` 的 `quantity` 合计；缺失/未知单独标注，不按 0。地图可用性按 GCJ-02；WGS-84/无坐标仅列表。营业状态按数据营业时间 + 当前北京时间估算，处理 `+1` 跨夜；缺失/异常未知，**非实时**；当前快照舞萌 142 家未知、0 家数量未知。未做机台版本筛选、距离排序。
- API：`/api/arcades/meta`（≈27 KB）、`/api/arcades`（40 条约 19 KB）、`/api/arcades/map`（≈43 KB）、`/api/arcades/{id}`、`/api/arcades/status`、`/api/arcades/manifest`、`/api/arcades/license`、`/api/arcades/source`；列表/地图支持 `maimai_qty=1|2|4|unknown`、`map_filter=map|list`、`open_filter=open|closed|unknown`、`sort=maimai_desc|name`。状态 30 秒缓存；外部源 isMaiDown；失败显示暂不可用。数据/许可/来源在页脚与 `data/arcades/`。
- 娱乐：曲库随机抽一首/今天练什么、练法随机选目标（绑定 B50 后）；B50/回顾今日签；曲库猜歌/开字母（无音频）；详情试听为 LXNS 落雪咖啡屋公开音源在线流播，不存音频，失败显示暂不可用。排卡已上线（见下）；好友/谱面预览在工具页保留入口，不伪造数据；Rating 计算器可用。
- 测试：`tests/test_arcades.py`、`tests/test_arcades_api.py`、`web/test_arcadetools.js`，以及浏览器 CDP 390/1280 截图验收；全量 240 个 Python 测试通过；QQ 内置浏览器未真机验证。

## 排卡：站内队列 + QQ 群（#/arcades，2026-12-24）

- 站内：列表每行「排卡」按钮、门店详情队列面板、工具栏“我的排队”。默认全店 FIFO；有 N 台舞萌时另开 1..N 号机队列；1P/2P 只是偏好；同玩家同店只能一个有效排队，跨店可多个；每队列上限 50、加入限流 10 次/10 分钟。未绑定可看队列概览/当前叫号，但加入/取消/完成要求绑定，提示去 B50。
- API：`GET /api/queue/store`（公开只读；未绑定 bound=false）、`GET /api/queue/my`（会话）、`POST /api/queue/join|leave|complete|status`（会话）。只认 `ml_sid → uid`，忽略 body uid；默认店/通知/管理员路由不公开。SQLite 数据 `data/queue/queue.sqlite`（600，目录 700）；后台 30 秒 sweeper，重启保留未过期队列。
- QQ：`排队`、`排队 店名`、`排队 店名 2号机 1P`、`排队 2号机 1P`（默认店）、`取消 [店名]`、`我的排队`、`排队情况 [店名]`、`完成 [店名]`、`默认店 [店名]`；必须绑定 QQ；1P/2P 是偏好；单独 `1P/2P` 在机台位按“机台号+对应偏好”解析（`2P` = `2号机/2P`），全店偏好写 `全店 1P/2P`；机台号可用 `1`/`1号机`/`2P`。叫号通知写 group/private 两行，唯一键防重；`notifications --list/--ack/--fail/--export-targets` 与 `queue-admin` 维护。
- 默认店：实际测试群为 `猫窝（大石店）`（广州，5 台）；当前快照无广州 AKIBAGO 6 台，AKIBAGO 上海为 7 台。默认店允许已绑定群成员修改（未加管理员白名单）。
- 测试：`tests/test_arcade_queue.py`、`tests/test_queue_api.py`、`tests/test_qq_queue_commands.py`、`tests/test_queue_cli.py`；全量 236 个 Python 测试通过。CDP 390/1280 无横向溢出、无 JS 错误；截图 `舞萌/分析输出/排卡_390_入口.png`、`排卡_390_详情.png`、`排卡_390_未绑定.png`、`排卡_1280_详情.png`、`排卡_1280_工具.png`。真实测试群 4–6 人与群通知实际发送待美咕噜；本地 5 个真实玩家 + 模拟 openid 流程已跑。

## 随机推分 V2（全 CN 曲池，2026-12-24）

- 入口：曲库「随机抽一首 / 今天练什么」、练法页「随机选目标」、QQ `随机` / `随机推分`。三处调用同一 `maimai_lens/recommend.py` / `GET /api/recommend`；未绑定返回中文空态，不新增一级导航。
- 候选：全 CN 可用非宴谱（不限于 B50）；有成绩直接评估，未游玩只有 `chart_stats` 有全服均值时才估，并标「预估 / 首次游玩」。100.5%+ 一律排除。
- 强项：能力组 + 细标签残差，0.65 标签 / 0.35 能力组加权，减去全成绩平均残差；弱项降权/超阈值排除；没有命中强项的候选排除。117 强项 BPM突变/触摸+滑/32分等按实时数据计算。
- 吃分：已有成绩下一档单曲 Rating 必须严格高于当前；B50 外必须严格高于对应 B35/B15 末位线；B50 内可推；未游玩预估必须严格高于对应档末位线并标预估；B50 内/外/未游玩分层（35%/40%/25%）取各层优先级前 12 再随机 1 首；无候选返回空态，不回退到 100.5%+。
- UI：结果弹层显示曲名/难度/定数、B50 内/外/未游玩预估、命中强项、能力组、弱项提示、为什么能吃分、口径；按钮「查看谱面/开始练法」「再抽一首」。QQ 用 `random` 类型图卡（`qqcards-v6`）和文本回退；站内 390/1280 无横向溢出、无 JS 错误。
- 测试：`tests/test_recommend.py`、`tests/test_qq_bridge_api.py` 新增 2 项、`tests/test_qq_commands.py` 新增 2 项、`tests/test_qq_images.py` 新增 1 项；全量 236 个 Python 测试。117/106 各 20 次：0 条 ≥100.5%、均有强项理由、出现 B50 外与未游玩预估；构造全 B50 100.5% + 裁剪池的空态测试通过。
- 边界：未游玩是统计预估，不是已知成绩；B50 外“预计进 B50”按下一档阈值，实际仍受同分/版本影响；不写 B50/成绩，旧 B 不自动回写；未做多首候选页。

## 曲库试听（LXNS 公开音源，2026-12-24）

- 本项目不盈利，仅作为社区学习/练习工具；试听只在线播放第三方公开音源。
- 映射：`cueId = song.id % 10000`；如果构建数据里有更准确的 `cueId`/`cue_id` 字段则优先使用。11662-5/raputa → 1662、11778-4 → 1778、11835-4 → 1835，均已 HTTP 200 `audio/mpeg`；宴谱如 100018-7 → 18 也可用。12025 等无 features/缺 ID 的路径没有 cueId，详情保持“试听暂不可用”。
- 播放：详情页 audio 元素直接请求 `https://assets2.lxns.net/maimai/music/{cueId}.mp3`，不经过本站 API、不生成音频文件、不保存到 localStorage/IndexedDB/仓库/数据包/Release；初始不自动播放（src 为空），点击后才加载/播放；支持暂停/继续/重播/重试，切歌/关闭页面停止（`pagehide`）。
- 状态：加载中“加载中…”；播放“暂停”；暂停“继续试听”；失败按钮“重试”并显示“试听暂不可用：LXNS 公开音源加载失败（不伪造、不换源）”；始终有“LXNS 落雪咖啡屋公开音源 · 非盈利社区工具，仅在线播放，不存储音频”标注和“外链打开”。
- 跨域：audio 元素不设 crossorigin；实测本地/localhost 与公网 443 Funnel 均可播放，未发现 Funnel 域名限制；元素 `referrerpolicy="no-referrer"`。若第三方源失效，只回退不可用状态与外链，不换源。
- 测试：`web/test_audio.js`、`tests/test_audio_preview.py`；浏览器 CDP 实测 11753521 raputa/はいよろこんで/宴会/未绑定/加载/失败/暂停/继续/切歌；无 audio 文件进入仓库。
- 说明：浏览器自身的媒体缓冲是播放所需，不是项目下载/落盘；项目代码不提供保存音频按钮。

## 算法（与 `maimai_lens/chain.py` 对齐）

链条 V2 的算法（`maimai_lens/chain_v2.py`）：

- 单曲体力代价：duration 0.28、total_notes 0.18、NPS 0.18、2 秒峰值 0.13、4 秒峰值 0.05、BPM 0.05、hold+slide 占比 0.06、长条耐力细标签 0.04、峰值细标签 0.03，再按休息段比例最多减免 10%；14.0 短疏曲约 0.5–0.65，长密 14.9 可达 1.2–1.5。
- 玩家画像：全成绩对全服平均的 high_cost/密度/时长/长条/BPM/耐力组残差（权重 0.25/0.20/0.15/0.15/0.10/0.15）映射为 0.85–1.15 系数；置信度由高代价样本数、PC、最近活动决定；无数据用 0.90/0 置信度。弱项采用玩家自身标签残差中位数以下的细标签，避免只用“耐力”。
- 难度带：下沿 = B50 最低定数（无数据目标-2.0，最多目标-0.5）；上沿 = `min(目标-0.9 向下取 0.5, 稳定 100.5 级+1, 目标-0.5)`，稳定级 = 有 ≥3 首 100.5%+ 的最高等级。10 首的舒适/挑战数量由目标距能力带、带宽、候选命中/体力、课堂容量和候选可用量动态推导（_band_slot_plan），不是固定比例；目标 11/能力 9 当前合成首链为 5 首 9–10 + 5 首 >10（含目标 11）。
- 建议/锁定：`min_level` 默认是软建议。先按建议起点并用同一自适应分配试排；高段不足逐级回退到能力带，并在 `relaxed.min_level` / `reason` 明示，绝不掉到 9；`lock_min_level=1` 才硬卡，不足则少首数。`model=legacy` 仍保留旧硬下限与 5×10。
- 选课命中分：`0.45×段相似度 + 0.15×弱项覆盖 + 0.20×可练性 + 0.20×体力缓冲`（标准体力）；门槛 0.70；近目标高段（floor≥目标-0.25）用 0.55 门槛保留同档候选；100.5%+ 排除。
- 排课：目标最后；两首最低代价为热身，其余主练/缓冲按高负荷阈值交替；课堂容量 `8.5×体力系数×今日体力系数`；超过 3 节或低命中候选则减少首数。轻体力系数 0.75 且目标首数减 2；重体力 1.25。
- 模型权重、门槛、画像和容量都在 API（`weights`、`stamina_profile`、`load_capacity`）和 `chain_v2_compare.py` 报告中可复算；旧模型回归仍使用 `model=legacy`。
- V2 验收（2026-12-24 更正）：默认 117/106 均 5×10 首；动态分配当前首链 7 舒适 +3 挑战（其它路线随候选/体力变化），117 默认能力带 13.2–14.0；建议 14 时前 3 条优先 14.0，两条低命中配置回退能力带；**锁定 14** 时 117 为 `10/10/10/5/3` 首、106 为 `10/10/10/4/5` 首且所有 step ≥14；目标 15 建议 15 回退 13.2–14，锁定 15 只保留 3 首 15.0；目标 11/能力 9 等价合成当前 5+5。旧链 5×10 保留作对比。

旧版整谱单链仍实现于 `web/path.js`，核心逻辑：
旧版整谱单链仍实现于 `web/path.js`，核心逻辑：

1. **相似度**
   `0.85 × weighted_cosine(vector, target.vector, weights) + 0.15 × Jaccard(active_tags)`。
   `持续时间` 的向量权重强制为 0（`SUPPRESS_TAGS`）。
2. **候选池**
   - 排除目标自身与 `level_num < max(1, target.level_num - 9, min_level)`；通常还排除距目标 0.25 以内的候选。高起点且下层池不足时允许同档/目标同档候选，不降低 `min_level`。
   - 重复 chart_id 的目标也会被排除（与 path.py 的 `r["chart_id"] == target["chart_id"]` 一致）。
   - tier 0：同粗类（目标非「综合型」）或共享 ≥3 个目标 `top_fine_tags[:10]`（单项强度阈值 0.30）；tier 1：≥2；tier 2：≥1；tier 3：全部。
3. **分箱**
   每 0.25 定数一个箱，按相似度降序（并列按 chart_id）保留前 12；同曲更简单的谱无条件追加。分箱函数复刻了 Python `round()` 的银行家舍入。
4. **DP**
   目标为终点；总步数（含目标）默认 10，允许 2–14。候选严格递增，相邻 gap 先限制在 `[min_gap, max_gap]`（默认 0.45–1.10）。硬约束：后一步 `bpm_max / notes_per_sec / peak_density_2s` 均不得低于前一步的 98%。强度惩罚：NPS 下降 >8%、2 秒峰值下降、BPM 峰值下降 >10% 扣分；NPS 跳升 >35% 扣分；目标 `bpm_changes ≥ 2` 时，含变速的相邻候选减 0.12。gap 在 0.5–1.0 之外有线性惩罚。
5. **尝试顺序**
   步数：`[steps, steps-1, steps+1, steps-2, steps+2, steps-3, steps+3]`（过滤 2–14）；gap：请求值、`(0.35, 1.30)`、`(0.30, 1.60)`；tier 从 0 逐级放宽。返回实际的步数、gap 与 tier 说明。
6. **报告标签**
   每步相对目标 Top 10 细标签给出 common / missing，隐藏 `持续时间`，并给出与目标的相似度、Δ定数。

### 关于 common / 缺失标签的阈值

`maimai_lens/chain.py` 定义了 `MISSING_TAG_THRESHOLD = 0.15`，但 `make_path_doc()` 实际用 `REPORT_COMMON_TAG_THRESHOLD = 0.25` 同时判断 common 与 missing。为了与 `analysis/path_raputa.md` 完全一致，本 PWA 也使用 **0.25 作为两者的分界**，并同样隐藏 `持续时间`。如果按 0.15 判断 missing，raputa 第 1 步的「峰值密度（0.217）」会从缺失标签中消失，与参考报告不一致，因此这里选择复刻实际行为。

## 分段多链（/api/chains）

- 目标按 8 等时间段拆开，每个段是 38 维 fine-tag 向量；段间加权 cosine ≥ 0.80 的合并为同一“配置”。
- 每个配置选 NPS 最高的段作代表；候选池是定数低于目标、且与代表段局部相似度 ≥ threshold 的谱面，取每张谱 8 段中的最高相似段。
- 每配置用与旧链相同的定数 gap / 步数 DP，但**去掉**整谱 BPM / NPS / 峰值强度单调约束；分数由局部相似度决定。每条链都包含目标。
- 候选池按 0.25 定数分箱保留 12 首；目标同曲的更简单难度会保留。链与链可以共享曲目；同一配置只输出一条链。
- `/api/chains`（V2 默认）按能力带/建议/锁定选课排课：`min_level` 是建议，高段不足回退能力带并写 `relaxed.min_level`；`lock_min_level=1` 才硬卡。返回 `ability_band` / `min_level_mode` / `suggestion_fallback` / `suggestion_honored` / `comfort_count` / `challenge_count` / `floor_used` / `requested` / `actual` / `relaxed` / `reason` / `suggested` / `manual_lower_floor` / `recommended` / `fallback` / `floor_source`。`model=legacy` 仍按旧同档→步长→首数→整谱单链和旧硬起点。`probe=1` 预览同样的建议/能力带结果。`11778-6` 仍返回 6 条难点段链。
- 目标段/候选段都是等时长切分，切点不保证是乐句边界；阈值与配置聚类是启发式。`raputa` 目标会拆出楼梯/纵扫、交互、跨手、变速、单双押等配置，楼梯链包含 Death Scythe Master。
- 练法页主按钮「生成练习分享图」调用 `chaintree.js` 的 `renderSimple`，按练习数动态生成单链纵向图（默认 10 首含目标）；高级结果里的「技术树图」按钮调用原 `render`，按实际分支数生成训练树。两者都先站内预览，再点「保存到本机」；不请求第三方服务，曲绘只读本地 `web/covers/`，缺失时用首字渐变占位。技术树的节点大小 = 局部配置相似度 × 定数进度（越靠近目标、相似度越高越大）；目标为最大根节点；树从上到下是“目标 → 更难 → 更易”，练习方向从下往上。

## 测试与验证

- `python3 -m unittest tests.test_multichain`: 用合成 38 维分段数据验证配置聚类、候选匹配和“每条链以目标收尾”；需要 web 依赖中的 numpy。
- `python3 -m unittest tests.test_qr_normalize`: 验证 SGWCMAID 文本、WeChat 链接、MAID 文本和空白字符的归一化。
- `python3 -m unittest tests.test_bind_concurrency`: 验证并发环境变量 0/负数/非整数回退 12、同 uid 绑定锁与刷新锁互斥、不同 uid 可并行、单次二维码解析缓存（sdgb_client 复用首次解析结果）。
- `python3 -m unittest tests.test_background_logout`: 验证绑定不自动捕获、绑定日志/锁/槽位/安全登出、HTTP 409、旧 `auto_refresh_capture` 不再暴露、后台清理 marker，以及 15 槽位排队模拟（真实并发仍单独验收）。
- `python3 -m unittest tests.test_re_master_targets`: 验证 `chart_id=11778-6`（Re:MASTER）的 chains/breakdown/focus 均可用、普通 Master 的 `11662-5` 结果不变、chart_id 无 query 也能解析，以及错误文案不再含内部英文。
- `python3 -m unittest tests.test_chain_relax`: 旧模型保底回归；`python3 -m unittest tests.test_chain_v2`: V2 体力代价、画像、命中门槛、低命中缩短、拆课、手动体力、近目标高段、probe、整谱回退、旧模型保留；`test_regions.py` 验证 CN 限制与起点高于目标的中文错误。
- `python3 -m unittest tests.test_all_difficulties`: 验证 7095 个 features chart_id（区域全部）逐个通过 API 解析 helper、各难度分布、六种难度（宴使用 JP 区域）的 chains/breakdown/focus、chart_id 优先于错误 difficulty、query-only difficulty 过滤，以及 API/CLI 都走共享 resolver。
- `python3 -m unittest tests.test_regions`: 验证区域统计/源、每张谱面区域记录、全部 5645 个 CN chart_id 目标、CN 链/fallback/focus 节点、随机 20 条链抽检、JP-only/unknown/宴拦截、同歌 CN Master 不生成非 CN Re:MASTER、能力链、B50 自有成绩和区域不足提示。
- `python3 -m unittest tests.test_arcade_sync`: 验证第二张码启用成功后才保存凭据（600、不含二维码）、不同账号指纹拒绝且不改 raw/保留旧凭据、捕获失败/组件缺失/空成绩拒绝、额外新成绩同账号允许、刷新失败不改旧 raw 且写独立失败状态、刷新成功清除失败状态。
- `python3 -m unittest tests.test_auto_refresh_enable`: HTTP 验证启用入口需要会话、成功返回快于 62 秒、无标题登录/pending marker、成功后 meta/凭据、不同账号 400、错误码 400、同 uid 锁 409。
- `python3 -m unittest tests.test_ability`: 验证标签/分组残差、B50 评价、吃分推荐、紫谱链，以及能力覆盖字段 total_scores/feature_matched/stat_matched/unmatched_chart/missing_chart_stats/below_min_ach/excluded_total、兼容字段和 B50 评价不变。
- `python3 -m unittest tests.test_rate_limit tests.test_backup_restore`: 验证滑动窗口/邀请码限流、429/Retry-After、代理头 IP 处理、备份归档 600、包含 raw/session/credential、恢复与路径穿越拒绝、恢复前快照和 overlay 行为。

在项目根目录：

```bash
node web/test_path.js
```

当前结果（Node v26.14.0）：

```text
target: raputa[DX] Master 14.9 11662-5
steps: 12 | tier: 同粗类或共享≥3个目标Top10细标签
avg similarity (candidates): 0.761
levels: 6.8, 7.8, 8.6, 9.1, 10.0, 11.0, 11.5, 12.2, 12.7, 13.2, 14.2, 14.9
titles: おても☆Yan[SD] | planet dancer[SD] | GO!!![SD] | READY STEADY GO[SD] | サラバ、愛しき悲しみたちよ[SD] | BREAK YOU!![SD] | BLUE ZONE[DX] | Yorugao[DX] | BLACK SWAN[DX] | Glorious Crown[SD] | 殿ッ！？ご乱心！？[DX] | raputa[DX]
PASS: 12-step levels/titles match analysis/path_raputa.md
```

测试脚本会直接解析 `analysis/path_raputa.md` 的第 2 节路径表并逐项比对标题、难度和定数，同时断言步数、tier 与平均相似度（0.761258…）。新主副本初始缺少这份基准报告，本次从旧副本补回了 `analysis/path_raputa.md`；`path.js`/`b50.js` 未改动。

补充：`chart_id` 是权威目标：`chart_id` 存在时显式 difficulty 也不会过滤掉它；只有没有 chart_id、按曲名搜索时才按 difficulty 过滤（未指定默认 Master）。区域另行强制，默认 `region=cn`：`11778-6` 在 CN 下 chains 6 条×10 首、breakdown 8 段、focus 3 首；普通 Master `raputa` 仍 5 条×10 首。

补充：本地服务运行时，新接口巡检结果为 `GET /api/analysis?level_min=14` → 200（使用本地测试账号；count 与四象限为个人数据），`GET /api/breakdown?query=11662&difficulty=Master&segments=8` → 200（8 段），`GET /api/focus?...` → 200（steps 数组）。

### B50 API 与谱面匹配测试

本地服务运行时（`python3 web/api_server.py 8765`）：

```bash
node web/test_b50.js
# 或指定服务地址
node web/test_b50.js http://127.0.0.1:8765
```

本次实测结果：

```text
base: http://127.0.0.1:8765
GET 200: rating=<账号当前 Rating> b35=35 b15=15 b35_rating=<B35 合计> b15_rating=<B15 合计>
PASS all 50 B50 scores match charts.json
PASS fabricated score reports no match
PASS POST /api/b50 route reached; raw 400 error: 无法识别二维码：请粘贴 SGWCMAID 开头的文本，或机台/微信链接（包含 MAID...）
NOTE: a successful POST requires a fresh SGWCMAID QR and is not tested automatically.
```

`test_b50.js` 会用无效二维码验证 POST 路由（不会覆盖已保存凭证）；真正的绑定成功仍需要机器上刚生成的 `SGWCMAID` 二维码。

额外做过的验证：

- 从 7095 张谱中随机抽取目标，对 25 个目标 × 3 组（steps/min_level）配置，跑了与 `path.py` 的 Python/JS 差分测试：**75 组（含 22 组不可行）结果 0 不一致**。
- `node --check` 检查了 `app.js`、`audio.js`、`b50poster.js`、`chaintree.js`、`poster.js`、`vendor/jsqr.js`、`path.js`、`b50.js`、`sw.js`、`data/taxonomy.js`、`test_path.js`、`test_b50.js`、`test_audio.js`。
- B50 / 多链 / 能力海报在 WKWebView 实测：B50 页「B50 图片」弹出预览层，图片 1200×1928；完整版画像入口弹出预览层，图片 1200×3458（文件名 `完整画像_…_15289_20261223.png`）；技术树图 1800×2035；能力海报 1200×2499；预览层「保存到本机」链接带 PNG 文件名。多链结果图和能力海报改为先预览再保存，不再生成后直接下载。
- 2026-12-23 全难度目标解析验收（区域上线前；之后默认 CN，宴需 JP/全部）：本地与公共入口的 `11662-4` Expert、`11778-4` Expert、`11778-6` Re:MASTER、`11662-5` Master 均返回 200；Basic/Advanced 的 chain/breakdown/focus 可用；全量 7095/7095 chart_id（区域全部）解析通过；全量 236 个 Python 测试通过（含区域测试、方案 A 启用/校验/失败状态与 16 组参数矩阵）。
- 2026-12-23 区域过滤验收（Chromium CDP + WKWebView，生产 8765）：谱面库默认 CN 5653 张、切日服搜索 10560 回レ得到 4 条、全部 7095 张；`回レ！雪月花`、`コネクト[DX]` 及宴在 CN 模式被拦截/不进链；JP-only 目标切日服后可出链；同一首歌 `11007-5` CN Master 的 CN 链不含非 CN `11007-6` Re:MASTER；随机 20 条链所有节点均 CN；全量 5645 个 CN chart_id 目标解析通过；链/树/分享图/焦点表/B50/能力页区域标签显示，390px 无横向溢出；B50 自有成绩不筛选，能力页推荐与紫谱链按 CN 过滤。
- 2026-12-23 默认 10 首 / 放宽验收（历史；其中“12/12 → 9 首”旧行为已被 2026-12-24 硬起点/同档修复覆盖，保留记录）：raputa / Re:MASTER 默认均为 10 首（9 练习 + 目标），390px 无横向滚动，目标头/步骤/高级表曲绘可见；简单分享图 1200×2642；raputa 的 14 首 / 13.0 起点自动放宽并排满 14 首；12 首 / 12.0 起点显示「只能排到 9 首」、一键放宽/就按 9 首/恢复推荐；12 首 / 12.0 在实际点「一键放宽」后得到 12 首；恢复推荐回到 10 首。高级表单 12/12 与 14/13 均显示实时可行性提示。低级 Basic 1.0 目标显示中文无链兜底和「放宽条件/换目标/用推荐设置」按钮。
- 2026-12-23 背景动态验收（Chromium CDP + WKWebView，生产 8765）：6 个动画图层（3 色块 + 2 光带 + 1 顶部光泽）动画时长 22/28/34s、38/46s、82s；实时帧对比 6s / 12s 分别有约 17% / 38% 像素发生 2 级以上变化，最大差异 17/255。桌面指针视差各 depth 实测最大 8.85px / 6.86px；390px 移动端 `finePointer=false`，视差层保持 `none`；`prefers-reduced-motion` 时全部 animationName=none、depth 无 transform、3 秒后帧差 0；桌面动画下 rAF 约 57–59fps，`scrollWidth=innerWidth`，正文/顶栏位置不变。
- 2026-12-23 链条封面验收（WKWebView，生产 8765）：目标头 180/96/128px、步骤卡 72/88px；默认 10 首的步骤封面中 Re:MASTER 有 3 张本地缺图显示首字占位；高级表 raputa 50/60 个封面中缺图的 2/4 个显示占位；分享图与技术树节点均有封面/占位；390px 文档无横向滚动。
- 用 headless Chromium + CDP 做了端到端冒烟：谱面库区域全部 7095 条 / 默认国服 5653 条、搜索 `raputa` 得到 4 条、进入详情、默认 10 步链路、改成 12 步后路径与参考一致、非法步数提示、service worker 激活并缓存、离线重载仍能加载首页与数据。
- 在 `http://127.0.0.1:8765/#/b50` 的 headless 验证：GET 200；Rating/B35/B15 与账号当前值一致；B35=35 行、B15=15 行且按 `dx_rating` 降序；点击首行跳到对应谱面详情；人为把行改坏后点击提示「不在谱面库」。
- 404 JSON（未绑定）会显示二维码表单；用模拟接口验证了 POST 失败时 error 原样显示、输入保留、成功后自动刷新为 B50；纯静态 `http.server` 下显示「B50 需要本地服务」。
- 模拟服务停掉后，SW 下 `fetch('/api/b50')` 仍走网络并失败（证明没有被旧缓存返回），B50 页降级为本地服务提示；此时应用壳仍由 SW 离线提供。
- 曲绘：通用页面本地 `covers/` 优先，未命中再走 diving-fish / lxns，最后占位；链条交互页只读本地，缺失立即占位。沿用 `loading="lazy"`、`referrerpolicy="no-referrer"`、`onerror` 逐级切换，SW 不缓存外链、`/api/*` 也始终绕过缓存。
- headless Chromium（390px 宽）验证新界面：分析页加载全成绩记录、四象限计数、弱项/强项标签、真卡点 20 行、下拉 13.0/13.5/14.0/14.4 重取；点卡点行可进入详情。详情页「拆歌（分段）」得到 8 段，默认选中 3 个标签；chips 可点选/取消；「按这些难点生成链」得到焦点链表，含 similar / 定数 / 我的 ach/PC，行可跳详情。floor=13.0/13.5/12.5、max_drop=0.6/0.8/1.0。
- 静态 `http.server` 验证：分析页和详情页拆歌都显示「需要本地服务」，B50 仍显示自己的降级提示，不影响静态的搜索/详情/训练链路。
- `python3 -m http.server` 下 `curl` 检查 `index.html / app.js / audio.js / path.js / b50.js / data/charts.json / manifest / sw.js / icons` 均返回 200。

### 旧模型高起点保底验收（2026-12-24，`model=legacy`）

- 旧模型 `chart_id=11662-5, steps=10, min_level=14, min_gap=0.45, max_gap=1.1`：5 条链均为 10 首，5 条链全部 step ≥14.0；`relaxed` 仅 `min_gap 0.45→0`、`max_gap 1.1→1.6`，无 `min_level` 降低；`floor_honored=true`。
- 默认（会话玩家 11753521，`min_level=0`）：`floor_source=player_b50`，默认起点 13.2，10 首，不再从 9.1 起；10667199 默认 13.1。
- `11663-6, steps=10, min_level=15`（旧模型）：实际 3 首，全部 15.0；`relaxed.steps=10→3`；`suggested.steps=3`、`manual_lower_floor=14.5`。V2 建议 15 默认回退能力带 13.2–14.0，锁定 15 才只保留 3 首 15.0，手动降低到 13.2。
- 简单练法/本地 `path.js` 备用：`minLevel=14` 的 10 首全部 ≥14（`node web/test_path.js` 断言）；回退整谱单链同样不低于 14（`test_whole_path_fallback_respects_high_floor`）。
- 匹配比较：旧模型 5 条链仍使用目标 5 种配置；前 3 条平均段相似度高于旧低段链，后 2 条因 CN 14+ 池缺少对应配置的高相似候选而低于旧低段链。V2 默认不硬凑：默认按能力带动态分配；建议14回退能力带；锁定14才把后 2 条缩为 5/3 首（11753521）或 4/5 首（10667199），不把低段歌拉回来；旧链保留作对比。

## 已知限制

- **向量精度**：按任务要求 `vector` 存入 JSON 时保留 3 位小数（原始特征约 6 位）。对参考目标与 75 组差分配置没有造成路径差异，但理论上极边缘的相似度并列可能不同；如需完全逐位一致，可把 `build.py` 中的 `round(float(v), 3)` 改回全精度后重建。
- **fine_tags 截断**：只存 ≥0.01 的细标签；算法报告阈值为 0.25/0.30，因此不会影响候选过滤与 common/missing 判断；详情页 Top 15 也只显示正强度标签。
- **数据字段**：为控制体积未打包 `bpm`、`coarse_class_confidence`、原始 `fine_raw_vector` 等字段；页面 BPM 使用 `bpm_max`，变速信息使用 `bpm_changes`。原始数据仍在 `data/features.jsonl`。
- **重复 chart_id**：8 个重复 chart_id 的谱面全部保留；链接使用行序号而不是 chart_id。
- **低定数目标**：默认目标 10 首在部分低等级目标上无法排满；接口会按同档/步长→首数自动放宽，**不自动降起点**，并返回实际首数与中文原因；页面给出一键放宽/就按实际首数/手动降低起点/恢复推荐。连一条链都没有时显示中文空状态与换目标按钮。
- **B50 依赖本地服务**：`/api/b50` 不在纯静态包里，必须和 `api_server.py` 同源运行；纯静态托管只显示降级提示。前端按“标题 + 难度 + 定数”严格匹配，当前 B50 的 50 首全部可匹配；若未来谱面库缺歌或改名，会提示「不在谱面库」。
- **B50 清除绑定**：后端目前没有删除/清空接口，因此没有清除按钮。请删除 `data/players/<uid>/`（含 `raw.json` 与 `arcade_credential.json`）或 `data/sessions.json` 中对应会话；前端不缓存 B50 响应，也不接触凭据文件。
- **自动更新边界**：自动更新用的是只读 Arcade 简化成绩接口，不返回 PC / FC / FS；这些字段只有完整扫码（B50 页「完整扫码」）才更新。B50 / Rating 由本地按当前达成率重算；当前规则下与官方 B50 逐首核对一致，但 AP / FC 加成或未来规则变化仍以完整扫码为准。后台计划任务只在本地服务运行期间生效；如服务停了，重新启动后会按间隔补一次。
- **完整画像的全国排名**：全国排名百分比没有自动数据源。当前值由本地 `data/national_ranks.json` 手工提供（当前账号按用户给定记录 15.2%）；B50 / 能力页和画像读取同一值。它可能随官方/社区排名变化而过期，需要手工更新；文件缺失时画像回退为 Rating 段位色标，不自行猜测。
- **完整画像数据口径**：全成绩使用当前 B50 接口的 `score_count`（当前账号 1613），不是目标旧图的 1593；评价分布、均定、吃分推荐、能力雷达、强弱项与卡点都以生成时的当前接口为准；目标图里仅用于视觉参考的旧值不会被写回。
- **完整画像头像**：`GET /api/avatar` 需要当前会话 cookie，返回 `data/players/<uid>/portrait*.jpg`；未绑定或无头像时不暴露玩家目录。
- **B50 / 分析接口安全**：`/api/b50`、`/api/refresh`、`/api/analysis`、`/api/breakdown`、`/api/focus` 没有登录鉴权；本轮加了按 IP 的滑动窗口限流和邀请码错误尝试限制，但这只是防误用/轻量滥用，不是访问控制。不要把这个 8765 服务直接暴露到公网；如果通过 HTTPS tunnel 访问，应在前方加访问控制。成功绑定需要新鲜的 `SGWCMAID` 二维码；启用自动更新需要另一张全新的二维码，只调用 Aime 捕获与成绩指纹校验，不做标题登录。自动化测试覆盖了绑定不捕获、启用校验、失败保留、二维码不落盘和刷新状态；**方案 A 的第二张码真机启用已成功；错误/过期/不同账号码仍待验收**。体验版完整边界见 [docs/EXPERIENCE_LIMITS.md](../docs/EXPERIENCE_LIMITS.md)。
- **分析 / 拆歌 / 焦点链依赖本地服务**：`/api/analysis`、`/api/breakdown`、`/api/focus` 不在纯静态包里，纯静态托管只能显示「需要本地服务」。分析页弱项/强项按相对全服同谱面平均的差值排序（与能力页同高低口径），不再是原始 avg 最低/最高；默认 focus tags 取跨分段最高强度、首次出现顺序的前 3 个。
- **曲绘**：diving-fish / lxns 可能对部分 song_id 没有图、限流或不可达；此时显示本地渐变占位。本地 `covers/` 为生成物且被 gitignore，未命中时首次显示需要联网。
- **离线与 iOS**：service worker 只能在 HTTPS/localhost 下启用；iPhone 从局域网 IP 的 HTTP 打开不会离线（B50 页面仍可在局域网 HTTP 下工作，但无离线壳）。iOS 可能回收长期未使用站点的存储；quick tunnel 地址不固定。剪贴板/文件下载在 iOS 独立 PWA 中受系统权限影响；复制失败时会退回 `execCommand('copy')`，导出通过 Blob 下载，若系统拦截可改用复制文本。
- **字体/图标**：界面只用系统字体，无图标字体、无 CDN。图标由本地系统字体栅格化生成，不依赖网络。

## 数据来源与版权

- 谱面特征来自本仓库只读数据 `data/features.jsonl`，由 `maimai_lens/extract_features.py` 与 `maimai_lens/taxonomy.py` 分析产出。
- **maimai / 舞萌的谱面、音乐及相关素材版权归 SEGA 所有**；曲绘同样归其权利人所有。本工具仅做特征分析与练习路径推荐，不内置谱面文件或可替代官方游玩的资源；试听不包含本地音频文件，仅通过浏览器 audio 元素在线流播第三方 LXNS 落雪咖啡屋公开音源，不下载、不缓存到项目目录、不进数据包/Release；本地 `covers/` 为曲绘缓存、被 gitignore，仓库不随包提交曲绘；仅供个人学习、研究自用，请勿再分发相关素材或用于商业用途。曲绘未命中本地缓存时从第三方站点（diving-fish / lxns）外链读取。
- 谱面分析、链路与后端没有统计；外链曲绘请求使用 `referrerpolicy="no-referrer"`。B50 成绩通过本机 `api_server.py` 使用完整扫码数据与 `maimai-ffi` 的长期只读凭据读取；`data/players/<uid>/arcade_credential.json` 仅由后端读写，前端不会收到或持久化登录凭据，请勿把该文件、玩家目录或带 B50 / 分析 API 的服务暴露给不受信的人。
