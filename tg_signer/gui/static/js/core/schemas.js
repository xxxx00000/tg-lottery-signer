/** Pure declarative schemas, defaults, and parsing helpers (browser & Node testable). */

export const KIND_META = {
  automation: { label: '自动化任务', short: '自动化', desc: '按时间窗口、消息或定时器执行规则引擎动作链' },
  signer: { label: '每日定时签到', short: '签到', desc: '按 Cron 或时间定时向机器人与群组执行签到动作' },
  monitor: { label: '消息监控转发', short: '监控', desc: '实时监控指定群组/频道消息并自动转发、回复或推送' },
};

export const DICE_OPTIONS = [
  { value: '\uD83C\uDFB2', label: '骰子 (dice)' },
  { value: '\uD83C\uDFAF', label: '飞镖 (dart)' },
  { value: '\uD83C\uDFC0', label: '篮球 (basketball)' },
  { value: '\u26BD', label: '足球 (football)' },
  { value: '\uD83C\uDFB3', label: '保龄球 (bowling)' },
  { value: '\uD83C\uDFB0', label: '老虎机 (slot)' },
];

export const HANDLER_DEFS = [
  { key: 'click_inline_button', label: '点击内联按钮', desc: '匹配消息回调按钮并点击，支持超时重试与去重' },
  { key: 'extract_regex', label: '正则提取变量', desc: '从文本提取捕获组写入规则变量' },
  { key: 'send_text', label: '发送文本消息', desc: '向指定聊天/话题发送模板文本' },
  { key: 'reply_text', label: '回复当前消息', desc: '回复触发消息（支持话题 ID）' },
  { key: 'forward', label: '转发消息', desc: '转发到目标聊天或收藏夹 (me)' },
  { key: 'external_forward', label: '外部 Webhook / UDP 转发', desc: '将消息 JSON 发送到外部 HTTP 或 UDP 服务' },
  { key: 'ai_reply', label: 'AI 智能回复', desc: '调用大模型生成回复或存入变量' },
  { key: 'blacklist_filter', label: '黑名单过滤', desc: '命中黑名单关键词或正则时停止后续动作' },
  { key: 'delay', label: '延时等待', desc: '暂停指定秒数后继续执行' },
  { key: 'server_chan', label: 'Server酱推送', desc: '通过 Server酱推送标题与正文' },
  { key: 'schedule_next', label: '动态调度下次执行', desc: '覆写指定 timer 触发器的下次运行时间' },
  { key: 'store_state', label: '持久化变量', desc: '将规则变量写入本地 state.json' },
  { key: 'load_state', label: '读取持久化变量', desc: '从 state.json 载入变量到当前上下文' },
  { key: 'random_pick', label: '随机抽取项', desc: '从候选列表中随机抽取并存入变量或发送' },
];

export const SIGNER_ACTION_LABELS = {
  1: '发送文本',
  2: '发送 Dice',
  3: '点击内联键盘',
  4: 'AI 识图选择',
  5: 'AI 计算题回复',
};

export function deepClone(value) {
  return JSON.parse(JSON.stringify(value));
}

export function parseIntOrNull(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isInteger(n) ? n : null;
}

export function parseFloatOrNull(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

export function parseChatIdToken(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return null;
  if (s.startsWith('@') || s === 'me' || s === 'self') return s;
  if (/^-?\d+$/.test(s)) return Number(s);
  return s;
}

export function parseCsvList(raw) {
  return String(raw ?? '')
    .split(/[,，\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

/** Merge singular and plural fields into one ordered array without losing data. */
export function mergeChatTargets(obj) {
  const out = [];
  if (obj && obj.chat_id !== undefined && obj.chat_id !== null && String(obj.chat_id).trim() !== '') {
    out.push(obj.chat_id);
  }
  if (obj && Array.isArray(obj.chat_ids)) {
    for (const id of obj.chat_ids) {
      if (id !== undefined && id !== null && !out.includes(id)) out.push(id);
    }
  }
  return out;
}

export function mergeThreadTargets(obj) {
  const out = [];
  if (obj && obj.message_thread_id !== undefined && obj.message_thread_id !== null) {
    out.push(Number(obj.message_thread_id));
  }
  if (obj && Array.isArray(obj.message_thread_ids)) {
    for (const tid of obj.message_thread_ids) {
      const n = Number(tid);
      if (Number.isInteger(n) && !out.includes(n)) out.push(n);
    }
  }
  return out;
}

export function applyChatTargets(targetObj, rawCsv) {
  const parsed = parseCsvList(rawCsv).map(parseChatIdToken).filter((v) => v !== null);
  delete targetObj.chat_id;
  delete targetObj.chat_ids;
  if (parsed.length === 1) targetObj.chat_id = parsed[0];
  else if (parsed.length > 1) targetObj.chat_ids = parsed;
}

export function applyThreadTargets(targetObj, rawCsv) {
  const parsed = parseCsvList(rawCsv)
    .map((s) => parseIntOrNull(s))
    .filter((n) => n !== null);
  delete targetObj.message_thread_id;
  delete targetObj.message_thread_ids;
  if (parsed.length === 1) targetObj.message_thread_id = parsed[0];
  else if (parsed.length > 1) targetObj.message_thread_ids = parsed;
}

export function defaultHandlerParams(handlerKey) {
  switch (handlerKey) {
    case 'click_inline_button':
      return {
        button_text: '参与',
        match_mode: 'contains',
        ignore_case: true,
        delay_ms: 0,
        timeout: 20,
        max_retries: 2,
        retry_interval_seconds: 0.3,
        dedup_message: true,
        dedup_regex: null,
        dedup_on_success_only: true,
        stop_on_skip: true,
        stop_on_error: false,
      };
    case 'extract_regex':
      return { pattern: '#(\\d+)', group: 1, var: 'item_id', ignore_case: true };
    case 'send_text':
      return { chat_id: 'me', message_thread_id: null, text: '[自动化] {click_result}' };
    case 'reply_text':
      return { chat_id: null, message_thread_id: null, text: '已收到：{message.text}' };
    case 'forward':
      return { chat_id: 'me' };
    case 'external_forward':
      return { targets: [{ type: 'http', url: 'https://example.com/webhook', method: 'post' }] };
    case 'ai_reply':
      return { prompt: '请简明总结以下消息', recent_limit: 5, include_current: true };
    case 'blacklist_filter':
      return { keywords: ['广告'], ignore_case: true };
    case 'delay':
      return { seconds: 1 };
    case 'server_chan':
      return { title: '自动化通知', body: '{message.text}', send_key: null };
    case 'schedule_next':
      return { trigger_id: 'timer_1', delay_minutes: 30 };
    case 'store_state':
      return { keys: ['item_id'] };
    case 'load_state':
      return { keys: ['item_id'] };
    case 'random_pick':
      return { choices: ['选项A', '选项B'], var: 'picked' };
    default:
      return {};
  }
}

export function defaultTrigger(type = 'message', idx = 1) {
  if (type === 'timer') {
    return {
      id: `timer_${idx}`,
      type: 'timer',
      params: { chat_id: null, cron: '0 9 * * *', interval_seconds: null, random_seconds: 0 },
    };
  }
  if (type === 'startup') {
    return {
      id: `startup_${idx}`,
      type: 'startup',
      params: { chat_id: null },
    };
  }
  return {
    id: `trigger_${idx}`,
    type: 'message',
    params: {
      chat_id: -1001111111111,
      include_edited: false,
      ignore_case: true,
      reply_to_me: false,
      reply_to_message_id: null,
      from_user_ids: null,
      time_windows: null,
      timezone: null,
    },
  };
}

export function defaultSignerAction(actionType = 1) {
  const code = Number(actionType);
  if (code === 2) return { action: 2, dice: DICE_OPTIONS[0].value };
  if (code === 3) return { action: 3, text: '签到' };
  if (code === 4) return { action: 4 };
  if (code === 5) return { action: 5 };
  return { action: 1, text: '/checkin' };
}

export function defaultBlankConfig(kind) {
  if (kind === 'automation') {
    return {
      active_windows: ['09:00-09:15'],
      timezone: 'Asia/Shanghai',
      poll_interval_seconds: 3.0,
      poll_max_age_seconds: 120,
      rules: [
        {
          id: 'rule_1',
          enabled: true,
          triggers: [defaultTrigger('message', 1)],
          filters: { text_rule: 'contains', text_value: '关键词', ignore_case: true },
          handlers: [{ handler: 'click_inline_button', params: defaultHandlerParams('click_inline_button') }],
          vars: {},
        },
      ],
    };
  }
  if (kind === 'signer') {
    return {
      sign_at: '0 8 * * *',
      random_seconds: 60,
      sign_interval: 1,
      chats: [
        {
          chat_id: '@example_bot',
          message_thread_id: null,
          name: '示例签到目标',
          delete_after: null,
          actions: [defaultSignerAction(1)],
          action_interval: 1.0,
        },
      ],
    };
  }
  return {
    match_cfgs: [
      {
        chat_id: -1001111111111,
        rule: 'contains',
        rule_value: '重要通知',
        from_user_ids: null,
        always_ignore_me: true,
        ignore_case: true,
        default_send_text: null,
        send_text_search_regex: null,
        send_text_template: null,
        ai_reply: false,
        ai_prompt: null,
        delete_after: null,
        forward_to_chat_id: null,
        external_forwards: null,
        push_via_server_chan: false,
        server_chan_send_key: null,
      },
    ],
  };
}

export function stableSerialize(obj) {
  return JSON.stringify(obj, (_, val) => {
    if (val && typeof val === 'object' && !Array.isArray(val)) {
      const sorted = {};
      for (const k of Object.keys(val).sort()) sorted[k] = val[k];
      return sorted;
    }
    return val;
  });
}
