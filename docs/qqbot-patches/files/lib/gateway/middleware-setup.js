import { errorHandler, messageFilter, accessPolicy, mentionGate, contentSanitizer, rateLimiter, slashCommand, typingIndicator, quoteRef, historyBuffer, envelopeFormatter, } from '@tencent-connect/qqbot-nodejs';
import { buildCommandList } from "../commands/index.js";
import { attachmentProcessor } from "../middleware/attachment.js";
import { questionAnswer } from "../middleware/question-answer.js";
import { createMessageHandlingMiddleware } from "../middleware/message-handling.js";
import { getHistoryStore, historyGroupKey } from "../features/history-store.js";
import { messageSenderName } from "../shared/message-sender-name.js";


const GROUP_ACK_LINES = [
    "奶萌看看，稍等～",
    "来啦来啦，奶萌翻翻小本本～",
    "让奶萌瞅一眼，马上！",
    "嘿嘿，交给我！",
    "奶萌翻翻小本本……稍等！",
    "小场面，奶萌这就查～",
    "啊？这个我得看看，等我一下～",
    "收到收到，奶萌这就去～",
];
const ACK_SKIP_RE = /^(?:奶萌)?\s*(?:在吗|在不在|你好|哈喽|嗨|你是谁|你叫什么)|^(?:帮助|菜单|help)$/i;
function pickAckLine() {
    return GROUP_ACK_LINES[Math.floor(Math.random() * GROUP_ACK_LINES.length)];
}

const GROUP_WAKE_RE = /奶萌|网站|网址|官网|网站地址|邀请码|链接|^(?:@\S+\s*)?(?:b50|查分|查成绩(?:\s.*)?|最近(?:游玩)?|回顾|能力|分析|帮助|菜单|我的绑定|解绑|确认解绑|绑定(?:\s.*)?|搜歌(?:\s.*)?|机厅(?:\s.*)?|排队.*|取消.*|我的排队|排队情况.*|完成.*|默认店.*)(?:$|[\s?？!！。])|^(?:在吗|在不在|你好|哈喽|嗨|你是谁|你叫什么)(?:$|[\s?？!！。~～])/i;
const RETIRED_QQ_RE = /(?:完成表|未完成表|未完成|定数表|fcap|fc\/ap|(?:^|\s)(?:fc|ap)(?:\s|$)|练法|链法|随机推分|随机|今日运势|运势|计算|猜歌|开字母|开字|地图|服务器状态|服务器|状态)/i;
const FUZZY_WAKE_RE = /(?:我.{0,6}(?:强|水平|实力|能力|打得|成绩|怎么样|如何)|帮我.{0,4}(?:看|查|找|搜|排|绑定|分析)|怎么.{0,3}(?:绑定|用|玩|弄)|你能.{0,4}(?:干|做|嘛|啥)|什么水平|强不强|强弱|强项|弱项|曲师|bpm|定数|最近.{0,4}(?:打|玩|成绩|活动|表现|怎么样|如何)|回顾一下)/i;
function shouldWakeUnmentionedGroup(content) {
    const text = String(content || "").replace(/<@!?\d+>/g, "").trim();
    if (!text) return false;
    return GROUP_WAKE_RE.test(text) || FUZZY_WAKE_RE.test(text);
}


const PRIVACY_RECALL_RE = /(?:绑定|绑定码|绑定账号|绑一下|换绑|重新绑定)[^\d]{0,6}\d{6}\b|(?:qq|扣扣|q号|qq号|q号码)\s*(?:号|号码)?\s*[:：=]?\s*[1-9]\d{4,11}\b|(?:手机|电话|tel|phone)\s*(?:号|号码)?\s*[:：=]?\s*1[3-9]\d{9}\b|(?:身份证|身份证号)\s*(?:号码)?\s*[:：=]?\s*\d{17}[\dXx]\b|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|(?:openid|open\s*id|用户标识|用户openid|玩家标识)\s*[:：=]?\s*[A-Za-z0-9_-]{16,64}\b|(?:uid|player\s*uid|玩家uid|玩家号)\s*[:：=]?\s*\d{5,12}\b/i;

export function setupMiddlewares(bot, config, manager, logger) {
    // 1. 错误兜底（最外层洋葱皮）
    bot.use(errorHandler());
    // 2. 消息过滤：bot 回声 + 消息去重
    bot.use(messageFilter({ skipSelfEcho: false }));
    const mention = mentionGate({ requireMentionInGroup: config.requireMention });
    const limit = rateLimiter();
    // 有效网页邀请是加白入口，必须先于访问控制；普通消息仍走下方策略。
    bot.use(async (ctx, next) => {
        const service = manager.accountAccess;
        const content = ctx.message.content
            .replaceAll(`<@!${config.appId}>`, '').replaceAll(`<@${config.appId}>`, '').trim();
        if (!service || !content || content.length > 32 || !service.isActivePairCode(content)) {
            await next();
            return;
        }
        await mention(ctx, async () => limit(ctx, async () => {
            try {
                const result = service.beginClaimFromMessage(ctx.replyTarget.scope, ctx.replyTarget.targetId, content, ctx.message.senderId, messageSenderName(ctx.message));
                await ctx.bot.sendText(ctx.replyTarget, result.message);
            }
            catch (err) {
                logger.error(`im-qqbot: 认领处理失败: ${err instanceof Error ? err.message : String(err)}`);
                try {
                    await ctx.bot.sendText(ctx.replyTarget, '⚠️ 认领处理失败，请稍后重试。');
                }
                catch { /* reply best-effort */ }
            }
            ctx.stop('claim-result');
        }));
    });
    // 3. 访问控制（空名单 = 拒绝所有人，fail-closed）
    bot.use((ctx, next) => {
        const access = manager.accountAccess?.currentAccess() ?? config.access;
        return accessPolicy({
            c2c: { mode: access.c2cMode, allow: access.c2cAllow },
            group: { mode: access.groupMode, allow: access.groupAllow },
            onBlock: (_ctx, reason) => { if (config.debug)
                logger.debug('Access blocked: ' + reason); },
        })(ctx, next);
    });
    // 4. 群历史缓冲 — 放在门控之前，确保所有消息（含未 @bot）都计入上下文
    //    store 走共享单例（getHistoryStore），groupKey 带 appId 前缀，供回复后清空
    bot.use(historyBuffer({
        limit: config.historyLimit,
        store: getHistoryStore(),
        recordOnSkip: true,
        groupKey: (ctx) => {
            const gid = ctx.message.groupOpenid;
            if (ctx.message.kind !== 'group' || !gid)
                return undefined;
            return historyGroupKey(config.appId, gid);
        },
    }));
    // 5. 群聊隐私消息自动撤回（需机器人是群管理员；只做静默删除）
    bot.use(async (ctx, next) => {
        if (ctx.message.kind === "group" && PRIVACY_RECALL_RE.test(String(ctx.message.content || ""))) {
            try {
                await bot.recallMessage({ scope: "group", targetId: ctx.message.groupOpenid }, ctx.message.messageId);
                logger.info("privacy recall: recalled group message " + String(ctx.message.messageId || ""));
            } catch (err) {
                logger.warn("privacy recall failed: " + (err instanceof Error ? err.message : String(err)));
            }
        }
        await next();
    });
    // 6. 无 @ 时的低成本唤醒门控：只让像命令/在叫机器人的消息进入 LLM
    if (config.requireMention === false) {
        bot.use(async (ctx, next) => {
            if (ctx.message.kind !== "group") { await next(); return; }
            if (ctx.message.rawEventType === "GROUP_AT_MESSAGE_CREATE") { await next(); return; }
            const gid = ctx.message.groupOpenid || "group";
            if (String(ctx.message.content || "").trim().startsWith("/")) { await next(); return; }
            if (RETIRED_QQ_RE.test(String(ctx.message.content || ""))) {
                try {
                    await bot.sendMarkdown({ scope: "group", targetId: gid }, "QQ群已精简，去网站用；发 帮助 看可用命令。");
                } catch (err) {
                    logger.warn("retired command notice failed: " + (err instanceof Error ? err.message : String(err)));
                }
                ctx.stop("retired-qq-command");
                return;
            }
            if (shouldWakeUnmentionedGroup(ctx.message.content)) { await next(); return; }
            ctx.stop("unmentioned-non-command");
        });
    }
    // 6. 群聊 @bot 门控
    bot.use(mention);
    // 6. 群聊先应一声，再执行命令/发图（用户要求：先说话，再发图片或执行命令）
    bot.use(async (ctx, next) => {
        if (ctx.message.kind === "group") {
            const text = String(ctx.message.content || "").trim();
            if (text && !text.startsWith("/") && !PRIVACY_RECALL_RE.test(text) && !ACK_SKIP_RE.test(text)) {
                try {
                    await bot.sendMarkdown({ scope: "group", targetId: ctx.message.groupOpenid }, pickAckLine());
                } catch (err) {
                    logger.warn("group ack failed: " + (err instanceof Error ? err.message : String(err)));
                }
            }
        }
        await next();
    });
    // 6. 内容清洗（去 @marker、表情标签、多余空白）
    bot.use(contentSanitizer({
        parseFaceTags: true,
    }));
    // 7. 三层限流（sender / group / global）
    bot.use(limit);
    // 8. 斜杠命令（在 concurrencyGuard 之前，命令匹配后不排队直接响应）
    const slash = slashCommand({
        // 关闭 autoHelp：help 命令由 qqbot 注册为 /bot-help，
        // 避免 SDK 再自动注册一个无前缀的 /help 造成重复
        autoHelp: false,
        commands: buildCommandList({ manager, config, logger }),
    });
    // The SDK slashCommand only accepts group commands when the message is an
    // @-message.  This profile runs with requireMention=false, so for group
    // slash commands we temporarily satisfy that check; non-slash messages are
    // still controlled by the wake gate above.
    if (config.requireMention === false) {
        bot.use(async (ctx, next) => {
            const content = String(ctx.message.content || '').trim();
            if (ctx.message.kind === 'group' && !content.startsWith('/')) {
                await slash.middleware(ctx, next);
                return;
            }
            if (ctx.message.kind === 'group' && ctx.message.rawEventType !== 'GROUP_AT_MESSAGE_CREATE') {
                const previous = ctx.message.rawEventType;
                ctx.message.rawEventType = 'GROUP_AT_MESSAGE_CREATE';
                try { await slash.middleware(ctx, next); }
                finally { ctx.message.rawEventType = previous; }
                return;
            }
            await slash.middleware(ctx, next);
        });
    } else {
        bot.use(slash.middleware);
    }
    bot.use(async (ctx, next) => {
        if (ctx.message.content.trim().startsWith('/')) {
            const service = manager.accountAccess;
            const error = service ? service.commandAccessError(ctx.message.senderId) : '斜杠命令服务尚未就绪。';
            await ctx.bot.sendText(ctx.replyTarget, error ?? '未知命令，请发送 /bot-help 查看可用命令。');
            ctx.stop(error ? 'slash-command-access-denied' : 'unknown-command');
            return;
        }
        await next();
    });
    // 8.5. 待答问题截获（在 concurrencyGuard 之前，答案消息不排队直接作答）
    bot.use(questionAnswer(manager));
    // 9. 消息处理方式：排队（同 peer 串行 + 忙时缓冲合并）／插话（不串行直通）
    //    斜杠命令与待答问题在上方，不受影响。插话模式不挂守卫，消息直接抵达
    //    handleInbound 后由 agent.steer() 补充到当前任务。
    const handling = createMessageHandlingMiddleware(config);
    if (handling)
        bot.use(handling);
    // 10. C2C 输入状态指示
    bot.use(typingIndicator());
    // 11. 引用消息解析（记录 + 解析被引用原文）
    bot.use(quoteRef({
        maxSize: 500,
        preferMsgElements: true,
    }));
    // 11.5. 附件下载（file 附件下载到本地，供 @提及 / 工具访问）
    bot.use(attachmentProcessor(config, logger));
    bot.use(async (ctx, next) => {
        if (ctx.message.kind === "group" && ctx.message.groupOpenid) {
            ctx.message.content = `${ctx.message.content}\n[group_openid:${ctx.message.groupOpenid}]`;
        }
        await next();
    });
    // 12. 上下文组装（将 history + quote + sender 组成 envelope）
    bot.use(envelopeFormatter({
        historyLimit: config.historyLimit,
        includeQuote: true,
        includeSender: true,
    }));
}
//# sourceMappingURL=middleware-setup.js.map