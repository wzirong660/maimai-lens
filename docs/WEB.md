# Web 端

## 页面

- **B50**：绑定账号、查看 B50、完整能力画像、自动更新与重新扫码。
- **回顾 / 全成绩**：历史快照、总览、最近游玩、课程、全成绩与完成表/定数表/FC-AP 统计。
- **能力 / 分析**：38 细标签强弱项、四象限、吃分推荐与下位练习。
- **练法 / 链**：目标谱的多链、焦点链、弱项链和分享图。
- **曲库 / 查歌 / 机厅 / 排卡**：搜索、谱面详情、机厅地图与本地队列。

## 运行

```bash
MAIMAI_LENS_DATA="$PWD/data" .venv311/bin/python web/api_server.py 8765
# 打开 http://127.0.0.1:8765
```

需要先按 `README.md` 安装依赖并准备数据（共享数据包不含玩家数据）。二维码只在内存中处理；数据写入 `data/players/<uid>/`，每个浏览器各自绑定。

## 常用环境变量

| 变量 | 说明 |
|---|---|
| `MAIMAI_LENS_DATA` | 数据目录，默认 `./data` |
| `MAIMAI_LENS_CHARTS` | 谱面文件目录 |
| `MAIMAI_LENS_PUBLIC_URL` | 对外展示绑定链接时填写（默认留空） |
| `MAIMAI_LENS_INVITE` | 站点访问邀请码；不设置则空 |
| `MAIMAI_LENS_AUTO_REFRESH_MINUTES` | 自动刷新间隔，默认 30 |
| `MAIMAI_LENS_BIND_CONCURRENCY` | 扫码绑定并发，默认 12 |

## 接口与安全

- 绑定与个人数据接口使用浏览器会话 cookie；服务本身不是多用户鉴权系统，默认只监听本机，请不要直接暴露到公网。
- `/api/health` 用于健康检查；其余接口以 `web/api_server.py` 为准。
- 二维码、凭据与聊天数据不写入日志；敏感文件只存在本地 `data/`。
- 浏览器首次访问由本地服务返回页面；无外部遥测、无自动上传。

## 限制

见 [EXPERIENCE_LIMITS.md](EXPERIENCE_LIMITS.md)。
