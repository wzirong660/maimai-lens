/**
 * qqbot_maimai — call the local QQ bridge with an argv array, without a shell.
 *
 * The user's message is passed as a single argv item (`--text=<original>`), so
 * single quotes, backticks, $(), newlines, leading -- and long text stay data.
 * Never construct a command string or enable `shell` here.
 *
 * Default paths target the Linux production layout; override with:
 *   MAIMAI_LENS_ROOT (default /opt/maimai-lens)
 *   QQBOT_BRIDGE_PYTHON, QQBOT_BRIDGE_SCRIPT, QQBOT_BRIDGE_DATA
 */
import { spawn } from 'node:child_process';
import { resolve } from 'node:path';

export const QQ_COMMAND_TOOL_NAME = 'qqbot_maimai';
export const MAX_QQ_TEXT_CHARS = 16000;
const OPENID_RE = /^[A-Za-z0-9_-]{1,128}$/;

export function bridgePaths(options = {}) {
    const root = options.root || process.env.MAIMAI_LENS_ROOT || '/opt/maimai-lens';
    return {
        python: options.python || process.env.QQBOT_BRIDGE_PYTHON || resolve(root, '.venv/bin/python'),
        script: options.script || process.env.QQBOT_BRIDGE_SCRIPT || resolve(root, 'scripts/qq_bridge.py'),
        dataDir: options.dataDir || process.env.QQBOT_BRIDGE_DATA || process.env.MAIMAI_LENS_DATA || '/srv/maimai/data',
    };
}

/** Return argv only. `--text=...` is one argument, so a leading -- is data too. */
export function buildQQBridgeArgv(args, paths) {
    const text = typeof args.text === 'string' ? args.text : '';
    if (!text) throw new Error('qqbot_maimai: text 不能为空');
    if (text.length > MAX_QQ_TEXT_CHARS) throw new Error('qqbot_maimai: text 太长');
    if (text.includes('\u0000')) throw new Error('qqbot_maimai: text 不能包含 NUL');
    const openid = typeof args.openid === 'string' ? args.openid : '';
    if (!OPENID_RE.test(openid)) throw new Error('qqbot_maimai: openid 格式不对');
    const nickname = typeof args.nickname === 'string' ? args.nickname : '';
    if (nickname.length > 100) throw new Error('qqbot_maimai: nickname 太长');
    const group = typeof args.group_openid === 'string' ? args.group_openid : '';
    if (group && !OPENID_RE.test(group)) throw new Error('qqbot_maimai: group_openid 格式不对');
    const p = paths || bridgePaths();
    const argv = [p.script, '--data-dir', p.dataDir, 'command', '--text=' + text,
        '--openid=' + openid, '--nickname=' + nickname];
    if (group) argv.push('--group-openid=' + group);
    return { command: p.python, argv };
}

/** Spawn the bridge process directly (shell:false); resolve the JSON payload. */
export function runQQBridge(args, options = {}) {
    const inv = buildQQBridgeArgv(args, bridgePaths(options));
    return new Promise((resolvePromise, reject) => {
        let child;
        try {
            child = spawn(inv.command, inv.argv, {
                shell: false,
                cwd: options.cwd || undefined,
                stdio: ['ignore', 'pipe', 'pipe'],
                env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
                signal: options.signal,
            });
        } catch (err) {
            reject(err);
            return;
        }
        let out = '';
        let err = '';
        let size = 0;
        child.stdout.setEncoding('utf8');
        child.stderr.setEncoding('utf8');
        child.stdout.on('data', (chunk) => {
            size += Buffer.byteLength(chunk);
            if (size > 8 * 1024 * 1024) {
                child.kill('SIGTERM');
                reject(new Error('qqbot_maimai: bridge 输出过大'));
                return;
            }
            out += chunk;
        });
        child.stderr.on('data', (chunk) => { err += chunk; });
        child.on('error', (e) => reject(e));
        child.on('close', (code) => {
            if (code !== 0) {
                reject(new Error('qqbot_maimai: bridge 退出码 ' + code + (err ? ': ' + err.slice(0, 300) : '')));
                return;
            }
            try {
                resolvePromise(JSON.parse(out));
            } catch (e) {
                reject(new Error('qqbot_maimai: bridge 没有返回 JSON'));
            }
        });
    });
}

/** Register the DSH tool. The tool returns a JSON string for the group model. */
export function registerQQCommandTool(ctx, logger) {
    const tools = ctx.get('tools');
    if (!tools?.register) {
        logger?.warn?.('im-qqbot: tools 服务不可用，qqbot_maimai 工具未注册');
        return false;
    }
    const definition = {
        name: QQ_COMMAND_TOOL_NAME,
        description: 'Query the local Maimai QQ bridge for one current group message. '
            + 'Pass the user text unchanged as a data argument; this tool never uses a shell. '
            + 'Use ONLY this tool for Maimai queries; do not run qq_bridge via bash.',
        parameters: {
            type: 'object',
            properties: {
                text: { type: 'string', description: 'The user message in full, exactly as written.' },
                openid: { type: 'string', description: 'The sender QQ openid extracted from the message envelope.' },
                nickname: { type: 'string', description: 'The sender nickname from the message envelope.' },
                group_openid: { type: 'string', description: 'The group_openid from the [group_openid: ...] line, if present.' },
            },
            required: ['text', 'openid'],
            additionalProperties: false,
        },
        output: {
            schema: {
                type: 'object',
                properties: { result: { type: 'string' } },
                required: ['result'],
                additionalProperties: false,
            },
            render: (_args, value) => [{ type: 'text', text: value.result }],
        },
        async execute(args, exec) {
            const payload = await runQQBridge(args, { signal: exec?.signal });
            return { result: JSON.stringify(payload) };
        },
    };
    tools.register(definition);
    logger?.info?.('im-qqbot: qqbot_maimai 工具已注册');
    return true;
}
