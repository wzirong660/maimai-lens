# 可选 QQ 桥

`maimai_lens/qq_bridge.py` 和 `web/api_server.py` 的内部桥接口可以让 QQ 群机器人把消息转给本地服务，实现群 B50 / 查分 / 搜歌 / 排卡等命令。它是**可选组件**：不配置时不连接任何外部服务。

- 需要自己的 QQ 机器人、OpenID 与桥接 token；相关配置只放本机，不进仓库。
- 桥数据（绑定、别名、验证码、队列通知）保存在本地 `data/qq_bridge/` 与 `data/queue/`，secret/token 600。
- 群内私密信息（绑定码、手机号、QQ 号、邮箱、OpenID 等）可由机器人管理员撤回；不要把真实群 ID、openid 或 token 写进代码。
- 群命令可按本地需求裁剪；完整命令实现见 `maimai_lens/qq_commands.py`。

QQ 桥不是身份认证系统；请只在自己控制的群里使用。
