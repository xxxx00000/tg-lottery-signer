/** Complete AutomationConfig form editor covering all 3 trigger types and all 14 handlers. */

import { h } from '../dom.js';
import { icon } from '../icons.js';
import {
  HANDLER_DEFS,
  applyChatTargets,
  applyThreadTargets,
  defaultHandlerParams,
  defaultTrigger,
  mergeChatTargets,
  mergeThreadTargets,
  parseChatIdToken,
  parseCsvList,
  parseFloatOrNull,
  parseIntOrNull,
} from '../schemas.js';

function textField(label, value, { placeholder = '', mono = false, onInput, hint = '' }) {
  const id = `fld_${Math.random().toString(36).slice(2, 9)}`;
  return h(
    'div',
    { className: 'field' },
    h('label', { for: id }, label),
    h('input', {
      id,
      type: 'text',
      className: mono ? 'mono' : '',
      value: value ?? '',
      placeholder,
      autocomplete: 'off',
      spellcheck: 'false',
      onInput: (e) => onInput(e.target.value),
    }),
    hint ? h('span', { className: 'field-hint' }, hint) : null
  );
}

function numField(label, value, { step = 'any', min = undefined, placeholder = '', onInput }) {
  const id = `num_${Math.random().toString(36).slice(2, 9)}`;
  return h(
    'div',
    { className: 'field' },
    h('label', { for: id }, label),
    h('input', {
      id,
      type: 'number',
      step,
      min,
      className: 'tabular',
      value: value === null || value === undefined ? '' : String(value),
      placeholder,
      autocomplete: 'off',
      onInput: (e) => onInput(e.target.value),
    })
  );
}

function checkField(label, checked, onChange) {
  return h(
    'label',
    { className: 'check-label' },
    h('input', { type: 'checkbox', checked: Boolean(checked), onChange: (e) => onChange(e.target.checked) }),
    label
  );
}

function areaField(label, value, { rows = 2, mono = false, placeholder = '', onInput }) {
  const id = `ta_${Math.random().toString(36).slice(2, 9)}`;
  return h(
    'div',
    { className: 'field' },
    h('label', { for: id }, label),
    h(
      'textarea',
      {
        id,
        rows,
        className: mono ? 'mono' : '',
        placeholder,
        autocomplete: 'off',
        spellcheck: 'false',
        onInput: (e) => onInput(e.target.value),
      },
      value ?? ''
    )
  );
}

function renderHandlerParams(handlerObj, updateDirty) {
  const p = handlerObj.params || (handlerObj.params = {});
  const key = handlerObj.handler;

  if (key === 'click_inline_button') {
    return h(
      'div',
      { className: 'stack', style: 'gap:10px;' },
      h(
        'div',
        { className: 'field-grid' },
        textField('按钮匹配文本', p.button_text ?? '', {
          placeholder: '参与…',
          onInput: (v) => updateDirty(() => { p.button_text = v || null; }),
        }),
        h(
          'div',
          { className: 'field' },
          h('label', null, '匹配方式'),
          h(
            'select',
            {
              onChange: (e) => updateDirty(() => { p.match_mode = e.target.value; }),
            },
            ...['contains', 'exact', 'regex'].map((m) =>
              h('option', { value: m, selected: (p.match_mode || 'contains') === m }, m)
            )
          )
        ),
        numField('按钮索引 (备用)', p.button_index, {
          step: '1', min: '0', placeholder: '留空…',
          onInput: (v) => updateDirty(() => { p.button_index = parseIntOrNull(v); }),
        }),
        numField('点击前延时 (ms)', p.delay_ms ?? 0, {
          step: '50', min: '0',
          onInput: (v) => updateDirty(() => { p.delay_ms = parseIntOrNull(v) ?? 0; }),
        }),
        numField('超时 (秒，可填 0)', p.timeout, {
          step: '0.5', min: '0', placeholder: '20',
          onInput: (v) => updateDirty(() => { p.timeout = parseFloatOrNull(v); }),
        }),
        numField('重试次数', p.max_retries ?? 2, {
          step: '1', min: '0',
          onInput: (v) => updateDirty(() => { p.max_retries = parseIntOrNull(v) ?? 0; }),
        }),
        numField('重试间隔 (秒)', p.retry_interval_seconds ?? 0.3, {
          step: '0.1', min: '0',
          onInput: (v) => updateDirty(() => { p.retry_interval_seconds = parseFloatOrNull(v); }),
        }),
        textField('跨群去重正则 (可选)', p.dedup_regex ?? '', {
          mono: true, placeholder: '#(\\d+)…',
          onInput: (v) => updateDirty(() => { p.dedup_regex = v.trim() || null; }),
        })
      ),
      h(
        'div',
        { className: 'field-grid' },
        textField('成功关键词 (逗号分隔)', (p.success_keywords || []).join(', '), {
          placeholder: '成功, 已参与…',
          onInput: (v) => updateDirty(() => {
            const list = parseCsvList(v);
            if (list.length) p.success_keywords = list;
            else delete p.success_keywords;
          }),
        }),
        textField('失败关键词 (逗号分隔)', (p.failure_keywords || []).join(', '), {
          placeholder: '已结束, 已满, 失败…',
          onInput: (v) => updateDirty(() => {
            const list = parseCsvList(v);
            if (list.length) p.failure_keywords = list;
            else delete p.failure_keywords;
          }),
        })
      ),
      h(
        'div',
        { className: 'row', style: 'gap:14px;' },
        checkField('忽略大小写', p.ignore_case !== false, (c) => updateDirty(() => { p.ignore_case = c; })),
        checkField('按消息去重', p.dedup_message !== false, (c) => updateDirty(() => { p.dedup_message = c; })),
        checkField('仅成功后记录去重', p.dedup_on_success_only !== false, (c) => updateDirty(() => { p.dedup_on_success_only = c; })),
        checkField('跳过时中断链路', p.stop_on_skip !== false, (c) => updateDirty(() => { p.stop_on_skip = c; })),
        checkField('出错时中断链路', Boolean(p.stop_on_error), (c) => updateDirty(() => { p.stop_on_error = c; }))
      )
    );
  }

  if (key === 'extract_regex') {
    return h(
      'div',
      { className: 'stack', style: 'gap:8px;' },
      h(
        'div',
        { className: 'field-grid' },
        textField('正则表达式', p.pattern ?? p.regex ?? '', {
          mono: true, placeholder: '#(\\d+)…',
          onInput: (v) => updateDirty(() => { p.pattern = v; }),
        }),
        numField('捕获组序号', p.group ?? 1, {
          step: '1', min: '0',
          onInput: (v) => updateDirty(() => { p.group = parseIntOrNull(v) ?? 0; }),
        }),
        textField('写入变量名', p.var ?? '', {
          mono: true, placeholder: 'item_id…',
          onInput: (v) => updateDirty(() => { p.var = v.trim(); }),
        })
      ),
      checkField('忽略大小写', p.ignore_case !== false, (c) => updateDirty(() => { p.ignore_case = c; }))
    );
  }

  if (key === 'send_text' || key === 'reply_text') {
    return h(
      'div',
      { className: 'stack', style: 'gap:8px;' },
      h(
        'div',
        { className: 'field-grid' },
        textField('目标 chat_id / @username / me', p.chat_id ?? '', {
          mono: true, placeholder: key === 'reply_text' ? '留空回复原群…' : 'me…',
          onInput: (v) => updateDirty(() => { p.chat_id = parseChatIdToken(v); }),
        }),
        numField('话题 message_thread_id', p.message_thread_id, {
          step: '1', placeholder: '可选…',
          onInput: (v) => updateDirty(() => { p.message_thread_id = parseIntOrNull(v); }),
        }),
        numField('自动撤回秒数', p.delete_after, {
          step: '1', min: '0', placeholder: '不撤回…',
          onInput: (v) => updateDirty(() => { p.delete_after = parseIntOrNull(v); }),
        })
      ),
      areaField('消息模板内容', p.text ?? '', {
        rows: 3, placeholder: '支持 {click_status} / {item_id} / {message.text}…',
        onInput: (v) => updateDirty(() => { p.text = v; }),
      })
    );
  }

  if (key === 'forward') {
    return h(
      'div',
      { className: 'field-grid' },
      textField('目标 chat_id / me', p.chat_id ?? p.to_chat_id ?? '', {
        mono: true, placeholder: 'me…',
        onInput: (v) => updateDirty(() => { p.chat_id = parseChatIdToken(v); delete p.to_chat_id; }),
      }),
      textField('来源 chat_id (留空当前群)', p.from_chat_id ?? '', {
        mono: true, placeholder: '可选…',
        onInput: (v) => updateDirty(() => { p.from_chat_id = parseChatIdToken(v); }),
      })
    );
  }

  if (key === 'blacklist_filter') {
    return h(
      'div',
      { className: 'stack', style: 'gap:8px;' },
      textField('关键词 (逗号分隔)', (p.keywords || []).join(', '), {
        placeholder: '广告, 推广…',
        onInput: (v) => updateDirty(() => { p.keywords = parseCsvList(v); }),
      }),
      textField('正则列表 (逗号分隔)', (p.regexes || []).join(', '), {
        mono: true, placeholder: '可选…',
        onInput: (v) => updateDirty(() => {
          const list = parseCsvList(v);
          if (list.length) p.regexes = list;
          else delete p.regexes;
        }),
      }),
      checkField('忽略大小写', Boolean(p.ignore_case), (c) => updateDirty(() => { p.ignore_case = c; }))
    );
  }

  if (key === 'delay') {
    return numField('等待秒数', p.seconds ?? p.delay_seconds ?? 1, {
      step: '0.1', min: '0',
      onInput: (v) => updateDirty(() => { p.seconds = parseFloatOrNull(v) ?? 0; delete p.delay_seconds; }),
    });
  }

  if (key === 'server_chan') {
    return h(
      'div',
      { className: 'stack', style: 'gap:8px;' },
      h(
        'div',
        { className: 'field-grid' },
        textField('推送标题', p.title ?? '', { onInput: (v) => updateDirty(() => { p.title = v; }) }),
        textField('SendKey (留空读环境变量)', p.send_key ?? '', {
          mono: true, placeholder: 'SCT…',
          onInput: (v) => updateDirty(() => { p.send_key = v.trim() || null; }),
        })
      ),
      areaField('推送正文', p.body ?? '', {
        rows: 2, placeholder: '{message.text}…',
        onInput: (v) => updateDirty(() => { p.body = v; }),
      })
    );
  }

  if (key === 'schedule_next') {
    return h(
      'div',
      { className: 'field-grid' },
      textField('目标触发器 ID', p.trigger_id ?? p.target_trigger_id ?? '', {
        mono: true, placeholder: 'timer_1…',
        onInput: (v) => updateDirty(() => { p.trigger_id = v.trim(); delete p.target_trigger_id; }),
      }),
      numField('延时秒数', p.delay_seconds, {
        step: '1', min: '0', placeholder: '可选…',
        onInput: (v) => updateDirty(() => { p.delay_seconds = parseFloatOrNull(v); }),
      }),
      numField('延时分钟数', p.delay_minutes, {
        step: '1', min: '0', placeholder: '可选…',
        onInput: (v) => updateDirty(() => { p.delay_minutes = parseFloatOrNull(v); }),
      }),
      textField('来源变量名 (from_var)', p.from_var ?? '', {
        mono: true, placeholder: '可选…',
        onInput: (v) => updateDirty(() => { p.from_var = v.trim() || null; }),
      })
    );
  }

  if (key === 'store_state' || key === 'load_state') {
    return textField('变量键名 (逗号分隔，留空全量)', (p.keys || []).join(', '), {
      mono: true, placeholder: 'item_id, last_code…',
      onInput: (v) => updateDirty(() => { p.keys = parseCsvList(v); }),
    });
  }

  if (key === 'random_pick') {
    return h(
      'div',
      { className: 'stack', style: 'gap:8px;' },
      textField('候选项 (逗号分隔)', (p.choices || []).join(', '), {
        placeholder: '选项A, 选项B…',
        onInput: (v) => updateDirty(() => { p.choices = parseCsvList(v); }),
      }),
      h(
        'div',
        { className: 'field-grid' },
        textField('写入变量名 (可选)', p.var ?? '', {
          mono: true, placeholder: 'picked…',
          onInput: (v) => updateDirty(() => { p.var = v.trim() || null; }),
        }),
        textField('直接发送至 chat_id (可选)', p.chat_id ?? '', {
          mono: true, placeholder: 'me…',
          onInput: (v) => updateDirty(() => { p.chat_id = parseChatIdToken(v); }),
        })
      )
    );
  }

  if (key === 'ai_reply') {
    return h(
      'div',
      { className: 'stack', style: 'gap:8px;' },
      areaField('提示词 (Prompt)', p.prompt ?? '', {
        rows: 2, onInput: (v) => updateDirty(() => { p.prompt = v; }),
      }),
      h(
        'div',
        { className: 'field-grid' },
        numField('最近历史条数', p.recent_limit ?? 5, {
          step: '1', min: '0',
          onInput: (v) => updateDirty(() => { p.recent_limit = parseIntOrNull(v) ?? 0; }),
        }),
        textField('写入变量名 (store_var)', p.store_var ?? '', {
          mono: true, placeholder: '留空直接发送…',
          onInput: (v) => updateDirty(() => { p.store_var = v.trim() || null; }),
        }),
        textField('发送目标 chat_id', p.chat_id ?? '', {
          mono: true, placeholder: '留空回复原群…',
          onInput: (v) => updateDirty(() => { p.chat_id = parseChatIdToken(v); }),
        })
      ),
      checkField('包含当前消息', p.include_current !== false, (c) => updateDirty(() => { p.include_current = c; }))
    );
  }

  // external_forward & unknown plugin handlers -> inline JSON editor
  return areaField('参数 JSON', JSON.stringify(p, null, 2), {
    rows: 4, mono: true,
    onInput: (v) => {
      try {
        const parsed = JSON.parse(v);
        if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
          updateDirty(() => { handlerObj.params = parsed; });
        }
      } catch {
        // Keep draft while user is typing JSON.
      }
    },
  });
}

function renderTriggerCard(trig, idx, rule, updateFull, updateDirty) {
  const p = trig.params || (trig.params = {});
  const body = [];

  if (trig.type === 'timer') {
    body.push(
      h(
        'div',
        { className: 'field-grid' },
        textField('Cron 表达式', p.cron ?? '', {
          mono: true, placeholder: '0 9 * * *…',
          onInput: (v) => updateDirty(() => { p.cron = v.trim() || null; }),
        }),
        numField('间隔秒数 (interval_seconds)', p.interval_seconds, {
          step: '1', min: '1', placeholder: '与 Cron 二选一…',
          onInput: (v) => updateDirty(() => { p.interval_seconds = parseIntOrNull(v); }),
        }),
        numField('随机延迟上限 (秒)', p.random_seconds ?? 0, {
          step: '1', min: '0',
          onInput: (v) => updateDirty(() => { p.random_seconds = parseIntOrNull(v) ?? 0; }),
        })
      )
    );
  } else if (trig.type === 'startup') {
    body.push(
      textField('关联 chat_id (可选)', p.chat_id ?? '', {
        mono: true, placeholder: '留空全局…',
        onInput: (v) => updateDirty(() => { p.chat_id = parseChatIdToken(v); }),
      })
    );
  } else {
    body.push(
      h(
        'div',
        { className: 'field-grid' },
        textField('目标对话 (支持逗号分隔多个)', mergeChatTargets(p).join(', '), {
          mono: true, placeholder: '-1001111111111, @group…',
          onInput: (v) => updateDirty(() => { applyChatTargets(p, v); }),
        }),
        textField('论坛话题 ID (支持多个)', mergeThreadTargets(p).join(', '), {
          mono: true, placeholder: '1001, 1002…',
          onInput: (v) => updateDirty(() => { applyThreadTargets(p, v); }),
        }),
        textField('限定发送者 ID / @username', (p.from_user_ids || []).join(', '), {
          mono: true, placeholder: '留空匹配所有人…',
          onInput: (v) => updateDirty(() => {
            const list = parseCsvList(v).map(parseChatIdToken).filter((x) => x !== null);
            p.from_user_ids = list.length ? list : null;
          }),
        }),
        textField('触发时间窗口 (逗号分隔)', (p.time_windows || []).join(', '), {
          mono: true, placeholder: '09:00-09:15…',
          onInput: (v) => updateDirty(() => {
            const list = parseCsvList(v);
            p.time_windows = list.length ? list : null;
          }),
        }),
        textField('时区 (可选)', p.timezone ?? '', {
          mono: true, placeholder: 'Asia/Shanghai…',
          onInput: (v) => updateDirty(() => { p.timezone = v.trim() || null; }),
        }),
        numField('限定回复消息 ID', p.reply_to_message_id, {
          step: '1', placeholder: '可选…',
          onInput: (v) => updateDirty(() => { p.reply_to_message_id = parseIntOrNull(v); }),
        })
      ),
      h(
        'div',
        { className: 'row', style: 'gap:14px;' },
        checkField('包含编辑后的消息 (include_edited)', p.include_edited !== false, (c) => updateDirty(() => { p.include_edited = c; })),
        checkField('仅回复我的消息 (reply_to_me)', Boolean(p.reply_to_me), (c) => updateDirty(() => { p.reply_to_me = c; })),
        checkField('忽略大小写', p.ignore_case !== false, (c) => updateDirty(() => { p.ignore_case = c; }))
      )
    );
  }

  return h(
    'div',
    { className: 'handler-row stack', style: 'gap:8px;' },
    h(
      'div',
      { className: 'row-between' },
      h(
        'div',
        { className: 'row', style: 'gap:8px;' },
        h('span', { className: 'pill pill-accent' }, `触发器 #${idx + 1}`),
        h(
          'select',
          {
            style: 'width:auto; height:28px;',
            'aria-label': '触发器类型',
            onChange: (e) => updateFull(() => {
              const nextType = e.target.value;
              const fresh = defaultTrigger(nextType, idx + 1);
              fresh.id = trig.id || fresh.id;
              rule.triggers[idx] = fresh;
            }),
          },
          ...['message', 'timer', 'startup'].map((t) =>
            h('option', { value: t, selected: trig.type === t }, t === 'message' ? '消息触发 (message)' : t === 'timer' ? '定时触发 (timer)' : '启动触发 (startup)')
          )
        ),
        h('input', {
          type: 'text',
          className: 'mono',
          style: 'width:130px; height:28px;',
          value: trig.id || '',
          placeholder: '触发器 ID…',
          'aria-label': '触发器 ID',
          autocomplete: 'off',
          spellcheck: 'false',
          onInput: (e) => updateDirty(() => { trig.id = e.target.value.trim() || null; }),
        })
      ),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-sm btn-ghost',
          'aria-label': '删除此触发器',
          onClick: () => updateFull(() => { rule.triggers.splice(idx, 1); }),
        },
        icon('trash', { size: 14 }),
        '删除'
      )
    ),
    ...body
  );
}

export function renderAutomationEditor(config, { updateFull, updateDirty }) {
  const root = h('div');

  // Global window & polling section
  root.appendChild(
    h(
      'div',
      { className: 'editor-section stack' },
      h('h3', { className: 'surface-title' }, '全局窗口与轮询兜底'),
      h(
        'div',
        { className: 'field-grid' },
        textField('活跃窗口 (留空全天候)', (config.active_windows || []).join(', '), {
          mono: true, placeholder: '09:00-09:15, 20:00-20:15…',
          onInput: (v) => updateDirty(() => {
            const list = parseCsvList(v);
            config.active_windows = list.length ? list : null;
          }),
        }),
        textField('时区', config.timezone ?? '', {
          mono: true, placeholder: 'Asia/Shanghai…',
          onInput: (v) => updateDirty(() => { config.timezone = v.trim() || null; }),
        }),
        numField('轮询间隔 (秒，0.5~300)', config.poll_interval_seconds, {
          step: '0.5', min: '0.5', placeholder: '留空关闭…',
          onInput: (v) => updateDirty(() => { config.poll_interval_seconds = parseFloatOrNull(v); }),
        }),
        numField('轮询最大消息时龄 (秒)', config.poll_max_age_seconds ?? 120, {
          step: '1', min: '5',
          onInput: (v) => updateDirty(() => { config.poll_max_age_seconds = parseIntOrNull(v) ?? 120; }),
        })
      )
    )
  );

  // Rules section
  const rules = Array.isArray(config.rules) ? config.rules : (config.rules = []);
  const rulesSection = h(
    'div',
    { className: 'editor-section stack' },
    h(
      'div',
      { className: 'row-between' },
      h('h3', { className: 'surface-title tabular' }, `自动化规则 (${rules.length})`),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-sm has-leading-icon',
          onClick: () => updateFull(() => {
            rules.push({
              id: `rule_${rules.length + 1}`,
              enabled: true,
              triggers: [defaultTrigger('message', 1)],
              filters: { text_rule: 'contains', text_value: '关键词', ignore_case: true },
              handlers: [{ handler: 'click_inline_button', params: defaultHandlerParams('click_inline_button') }],
              vars: {},
            });
          }),
        },
        icon('plus', { size: 14 }),
        '新增规则'
      )
    )
  );

  rules.forEach((rule, rIdx) => {
    const f = rule.filters || (rule.filters = { text_rule: 'all', text_value: '', ignore_case: true });
    const triggers = Array.isArray(rule.triggers) ? rule.triggers : (rule.triggers = []);
    const handlers = Array.isArray(rule.handlers) ? rule.handlers : (rule.handlers = []);

    const ruleCard = h(
      'div',
      { className: 'sub-card stack', style: 'gap:12px;' },
      h(
        'div',
        { className: 'row-between' },
        h(
          'div',
          { className: 'row', style: 'gap:10px;' },
          h('input', {
            type: 'text',
            className: 'mono',
            style: 'width:180px; height:28px;',
            value: rule.id || '',
            placeholder: 'rule_id…',
            'aria-label': '规则 ID',
            autocomplete: 'off',
            spellcheck: 'false',
            onInput: (e) => updateDirty(() => { rule.id = e.target.value; }),
          }),
          checkField('启用', rule.enabled !== false, (c) => updateDirty(() => { rule.enabled = c; }))
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-sm btn-danger has-leading-icon',
            onClick: () => updateFull(() => { rules.splice(rIdx, 1); }),
          },
          icon('trash', { size: 14 }),
          '删除规则'
        )
      ),
      // Triggers
      h(
        'div',
        { className: 'stack', style: 'gap:6px;' },
        h(
          'div',
          { className: 'row-between' },
          h('span', { className: 'field-hint', style: 'font-weight:600;' }, `触发器 (${triggers.length})`),
          h(
            'button',
            {
              type: 'button',
              className: 'btn btn-sm btn-ghost has-leading-icon',
              onClick: () => updateFull(() => { triggers.push(defaultTrigger('message', triggers.length + 1)); }),
            },
            icon('plus', { size: 13 }),
            '添加触发器'
          )
        ),
        ...triggers.map((t, tIdx) => renderTriggerCard(t, tIdx, rule, updateFull, updateDirty))
      ),
      // Filter
      h(
        'div',
        { className: 'handler-row stack', style: 'gap:8px;' },
        h('span', { className: 'field-hint', style: 'font-weight:600;' }, '文本过滤条件'),
        h(
          'div',
          { className: 'field-grid' },
          h(
            'div',
            { className: 'field' },
            h('label', null, '过滤规则'),
            h(
              'select',
              { onChange: (e) => updateDirty(() => { f.text_rule = e.target.value; }) },
              ...['all', 'contains', 'exact', 'regex'].map((opt) =>
                h('option', { value: opt, selected: (f.text_rule || 'all') === opt }, opt)
              )
            )
          ),
          textField('匹配值', f.text_value ?? '', {
            mono: f.text_rule === 'regex', placeholder: '参与|领取…',
            onInput: (v) => updateDirty(() => { f.text_value = v || null; }),
          })
        ),
        checkField('忽略大小写', f.ignore_case !== false, (c) => updateDirty(() => { f.ignore_case = c; }))
      ),
      // Handlers
      h(
        'div',
        { className: 'stack', style: 'gap:6px;' },
        h(
          'div',
          { className: 'row-between' },
          h('span', { className: 'field-hint', style: 'font-weight:600;' }, `动作链 Handlers (${handlers.length})`),
          h(
            'button',
            {
              type: 'button',
              className: 'btn btn-sm btn-ghost has-leading-icon',
              onClick: () => updateFull(() => {
                handlers.push({ handler: 'send_text', params: defaultHandlerParams('send_text') });
              }),
            },
            icon('plus', { size: 13 }),
            '添加动作'
          )
        ),
        ...handlers.map((hd, hIdx) =>
          h(
            'div',
            { className: 'handler-row stack', style: 'gap:8px;' },
            h(
              'div',
              { className: 'row-between' },
              h(
                'div',
                { className: 'row', style: 'gap:8px;' },
                h('span', { className: 'pill tabular' }, `#${hIdx + 1}`),
                h(
                  'select',
                  {
                    style: 'width:auto; height:28px;',
                    'aria-label': '处理器类型',
                    onChange: (e) => updateFull(() => {
                      const nextKey = e.target.value;
                      handlers[hIdx] = { handler: nextKey, params: defaultHandlerParams(nextKey) };
                    }),
                  },
                  ...HANDLER_DEFS.map((d) =>
                    h('option', { value: d.key, selected: hd.handler === d.key }, `${d.label} (${d.key})`)
                  ),
                  !HANDLER_DEFS.some((d) => d.key === hd.handler)
                    ? h('option', { value: hd.handler, selected: true }, `自定义插件 (${hd.handler})`)
                    : null
                )
              ),
              h(
                'button',
                {
                  type: 'button',
                  className: 'btn btn-sm btn-ghost',
                  'aria-label': '删除此动作',
                  onClick: () => updateFull(() => { handlers.splice(hIdx, 1); }),
                },
                icon('trash', { size: 14 }),
                '删除'
              )
            ),
            renderHandlerParams(hd, updateDirty)
          )
        )
      )
    );
    rulesSection.appendChild(ruleCard);
  });

  root.appendChild(rulesSection);
  return root;
}
