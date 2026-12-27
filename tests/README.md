# 测试

本目录只包含不依赖真实玩家数据的合成/单元测试；测试需要本地安装依赖，并需要共享数据包里的通用数据（`features.jsonl`、`chart_stats.json`、`aliases.json`、曲绘、合成 demo）。

```bash
# 先按根 README 安装依赖和数据包（scripts/install.sh 或 Release data-v1）
.venv311/bin/python -m unittest discover -s tests -q
```

覆盖：能力/分析、谱面区域与机厅、排卡队列与同步、链多链、玩家模型、二维码规范化、限流、基础冒烟。真实玩家相关的测试不在公开仓里。
