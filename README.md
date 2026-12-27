# maimai-lens

本地部署的「舞萌 DX」谱面分析、练习链与 B50 工具：拆解谱面难点、生成练习顺序、分析 B50 / 能力、查看全成绩与回顾、查歌、机厅与排卡。

> 非官方项目，与 SEGA / 华立无关。谱面、曲绘、音乐版权归原作者所有；本仓库不包含任何玩家数据。

## 功能

- 谱面难点拆解：按时间分段，计算 38 个细标签，标出难点段。
- 练习链：给目标谱生成从易到难的练习顺序；支持多链、焦点链、弱项推荐。
- B50 / 能力 / 分析：个人成绩画像、强弱项、吃分推荐、能力雷达、完整 B50 图。
- 回顾 / 全成绩：成绩列表、完成表、未完成表、定数表、FC/AP 统计、历史快照。
- 查歌、曲库筛选、机厅地图与排卡；可选 QQ 群桥接。
- 所有数据只保存在本机 `data/`；不带遥测，不含共享的玩家数据。

## 安装

需要 Python 3.11+（推荐 3.11）。macOS / Linux：

```bash
git clone https://github.com/wzirong660/maimai-lens.git
cd maimai-lens
bash scripts/install.sh
```

脚本会建虚拟环境、安装 Web 依赖、下载共享数据包（不含玩家数据）到本地并生成 `web/data`。
也可以手动安装：

```bash
python3 -m venv .venv311
.venv311/bin/pip install -e '.[web,arcade]'
# 不需要自动更新：.[web]；只要 CLI：.[stats]
```

公开数据包见 Release `data-v1`；若 GitHub 下载慢，可手动下载后用 `MAIMAI_LENS_DATA_PACK=/path/to/maimai-lens-data-v1.zip bash scripts/install.sh`。

## 运行网页版

```bash
MAIMAI_LENS_DATA="$PWD/data" .venv311/bin/python web/api_server.py 8765
```

打开 `http://127.0.0.1:8765`，在 B50 页用二维码绑定自己的账号。二维码只在内存中处理，不写入日志或数据文件。每个浏览器各自绑定，数据保存在 `data/players/<uid>/`。

服务默认监听本机；若要暴露到公网，请自行在前面加访问控制（本项目不是多用户安全产品，详见代码内注释）。

可选环境变量：

- `MAIMAI_LENS_DATA`：数据目录，默认 `./data`
- `MAIMAI_LENS_CHARTS`：谱面文件（simai）目录
- `MAIMAI_LENS_PUBLIC_URL`：需要对外给出绑定链接时填写
- `MAIMAI_LENS_AUTO_REFRESH_MINUTES`：自动刷新间隔，默认 30
- `MAIMAI_LENS_BIND_CONCURRENCY`：扫码绑定并发，默认 12

## 准备本地数据

数据都在 `data/`，不会进入 Git；`data/README.md` 列了每个文件。公开数据包可提供 features / 谱面统计 / 别名 / 曲绘 / 合成 demo。机厅数据在 `data/arcades/`，为公开脱敏数据。

## 可选：QQ 桥

仓库含一个可选的 QQ 桥接层（`maimai_lens/qq_bridge.py` 与 `web/api_server.py` 的内部桥接口）。它需要你自己的 QQ 机器人配置；默认不连接任何外部服务。

## 隐私

- 玩家数据（二维码、成绩、历史、凭据）只存本机 `data/players/`，被 `.gitignore` 排除。
- 不提交真实玩家数据、头像、二维码或聊天记录。
- 本仓库代码公开分发，不包含任何具体部署的账号、域名、群号或个人资料。

## License

MIT。第三方数据（机厅、谱面元数据、曲绘等）遵循各自来源许可。
## 文档

- [docs/README.md](docs/README.md)：文档索引
- [docs/METHOD.md](docs/METHOD.md)：特征、相似度、练习链、B50 / 能力方法
- [docs/DATA.md](docs/DATA.md)：数据文件、隐私、绑定与自动更新
- [docs/WEB.md](docs/WEB.md)：Web 页面、接口、运行
- [docs/QQBOT.md](docs/QQBOT.md)：可选 QQ 桥
- [docs/EXPERIENCE_LIMITS.md](docs/EXPERIENCE_LIMITS.md)：体验版限制

## 测试

公共测试使用通用数据和合成 demo，不依赖真实玩家数据；先按上面的安装步骤准备好数据包，然后运行：

```bash
.venv311/bin/python -m unittest discover -s tests -q
```

测试说明见 [tests/README.md](tests/README.md)。
