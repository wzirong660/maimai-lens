# 奶萌 QQ 群机器人补丁（QQ 群精简版）

这个目录把 Linux 服务器 `/home/maimai/.dsh/profiles/qqbot` 中直接改在
`node_modules/@tencent-connect/dsh-qqbot` 的补丁收回仓库。**不包含 AppSecret、token、openid**。

## 版本与路径

- `@tencent-connect/dsh-qqbot` **0.5.6**（`package.json` 的 `^0.5.6` 当前锁定版本）
- `@deepseek-ai/dsh` **0.3.0-rc.4**，Node **v26.14.0**
- 当前生产 profile：`/home/maimai/.dsh/profiles/qqbot`
- 当前 DSH CLI：`/tmp/dsh-probe/cli`
- 当前启动方式：tmux `dshqqbot`，环境从 `/etc/dsh-qqbot.env` 读，profile 用 `--profile qqbot`

## 目录

- `files/lib/gateway/middleware-setup.js`：完整最终文件（wake gate / greeting / ack / privacy recall / group_openid 注入 / game TTL 移除）
- `files/lib/media/send-file-tool.js`：完整最终文件（工具注册重试 + 注册 qqbot_maimai）
- `files/lib/transport/outbound.js`：完整最终文件（NO_REPLY 过滤）
- `qq-command-tool.mjs`：新增的安全工具源码；应用时复制为 `lib/media/qq-command-tool.js`（唯一源）
- `dsh-qqbot-0.5.6.patch`：相对 npm 0.5.6 干净包的 unified diff，便于审计；**已打过旧补丁的服务器用 `apply.sh` 复制最终文件，不要重复 patch**
- `upstream-0.5.6.sha256`：三个被修改的 upstream 文件的校验值
- `cordis.patch.example.yml`：非密钥配置样例（`<QQ_APP_ID>` / `<QQ_APP_SECRET>` / `<ALLOWED_QQ_OPENID>` 需替换）
- `apply.sh`：备份后复制最终文件（`--dry-run` 可对比）

## 内容摘要

1. **QQ 群精简后的门控**：保留 B50/查分、最近/回顾、能力/分析、查成绩、搜歌、机厅、绑定/解绑/我的绑定、排卡、帮助/菜单；移除练法、随机、运势、计算、猜歌、字母、完成表、FC/AP、地图、状态等路由和 HELP 文案（网站在仓库的其他提交里完全保留）。
2. **已下线命令提示**：未 @ 的已下线命令由 middleware 直接回 `QQ群已精简，去网站用；发 帮助 看可用命令。`；@ 到的由 groupPrompt 用同一句。
3. **安全传参**：`qqbot_maimai` 工具用 `child_process.spawn(shell:false)`，把用户原文作为单个 `--text=<原文>` argv 参数传给 `scripts/qq_bridge.py`；不会拼 bash 字符串。`groupPrompt` 禁用 bash 调用，profile 里还禁用了 `tool-bash`。旧的 `qqbot_send_file` 流程保留。
4. **隐私撤回收窄**：保留带标签的绑定码/手机号/QQ 号/身份证/邮箱/openid/UID；不再因为裸 11 位数字、裸 17 位数字或裸 32 位 hex 就撤回。
5. **其他**：wake gate 覆盖现有保留命令和口语（闲聊如“今天中午吃什么/我最近有点累/你好可爱”不误唤醒）；`/new`、`/bot-help` 等斜杠命令在 `requireMention:false` 的群里也能在无 @ 时执行；game TTL 移除；`NO_REPLY` 缓冲出口过滤；qqbot_send_file 延迟注册重试；group_openid 注入；先发短预告；奶龙式 prompt 和 reasoningEffort off；关闭 tool-web / 搜索。

## 应用（当前生产 / 任意 qqbot profile）

```bash
# 在仓库里先看差异，再传
scp -r docs/qqbot-patches maimai-home:/tmp/qqbot-patches
ssh maimai-home 'bash /tmp/qqbot-patches/apply.sh --dry-run /home/maimai/.dsh/profiles/qqbot'
ssh maimai-home 'bash /tmp/qqbot-patches/apply.sh /home/maimai/.dsh/profiles/qqbot'
```

`apply.sh` 会在 `$PROFILE/.qqbot-patch-backups/<timestamp>/` 备份旧文件；只接受版本号为
`0.5.6` 的包。干净的新 checkout 也可以直接用 `dsh-qqbot-0.5.6.patch`（`patch -p1 -d node_modules/@tencent-connect/dsh-qqbot < ...`），再复制 `qq-command-tool.mjs` 为
`lib/media/qq-command-tool.js`。

配置：把 `cordis.patch.example.yml` 复制为 profile 的 `cordis.patch.yml` 并填 secrets；已有 profile
只需合入 `im-qqbot.config.groupPrompt`、`tool-bash: disabled: true`、以及原有
`agent-default-model`/`llm-deepseek` 的 `reasoningEffort: off`。不要提交真实凭据。
配置里 `appId`/`appSecret` 也可按当前部署从环境/secret 管理注入；模板只是占位。

重启（当前 Linux 生产）：

```bash
tmux kill-session -t dshqqbot
tmux new-session -d -s dshqqbot 'set -a; . /etc/dsh-qqbot.env; set +a; export PATH=/tmp/dsh-probe/node-v26.14.0-linux-x64/bin:$PATH; cd /tmp/dsh-probe/cli; exec ./node_modules/.bin/dsh --profile qqbot >> /tmp/qqbot_run.log 2>&1'
```

查看 `/tmp/qqbot_run.log` 和 DSH 日志，确认 `qqbot_maimai 工具已注册`、`gateway connection: connected`。
测试：`node web/test_qq_command_tool.js` 验证 6 种输入（单引号、反引号、`$()`、换行、`--`、超长）。
