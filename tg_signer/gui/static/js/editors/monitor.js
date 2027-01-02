/** Complete MonitorConfig form editor including AI reply, regex template, external forwards, and ServerChan. */

import { h } from '../dom.js';
import { icon } from '../icons.js';
import { parseChatIdToken, parseCsvList, parseIntOrNull } from '../schemas.js';

export function renderMonitorEditor(config, { updateFull, updateDirty }) {
  const root = h('div');
  const matches = Array.isArray(config.match_cfgs) ? config.match_cfgs : (config.match_cfgs = []);

  const section = h(
    'div',
    { className: 'editor-section stack' },
    h(
      'div',
      { className: 'row-between' },
      h('h3', { className: 'surface-title tabular' }, `监控规则 (${matches.length})`),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-sm has-leading-icon',
          onClick: () => updateFull(() => {
            matches.push({
              chat_id: -1001111111111,
              rule: 'contains',
              rule_value: '关键词',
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
            });
          }),
        },
        icon('plus', { size: 14 }),
        '新增监控规则'
      )
    )
  );

  matches.forEach((m, idx) => {
    const ext = Array.isArray(m.external_forwards) ? m.external_forwards : [];
    const card = h(
      'div',
      { className: 'sub-card stack', style: 'gap:10px;' },
      h(
        'div',
        { className: 'row-between' },
        h('span', { className: 'pill pill-accent tabular' }, `规则 #${idx + 1}`),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-sm btn-danger has-leading-icon',
            onClick: () => updateFull(() => { matches.splice(idx, 1); }),
          },
          icon('trash', { size: 14 }),
          '删除规则'
        )
      ),
      h(
        'div',
        { className: 'field-grid' },
        h(
          'div',
          { className: 'field' },
          h('label', null, '监听 chat_id / @username'),
          h('input', {
            type: 'text', className: 'mono', value: m.chat_id ?? '', placeholder: '-1001111111111…',
            autocomplete: 'off', spellcheck: 'false',
            onInput: (e) => updateDirty(() => { m.chat_id = parseChatIdToken(e.target.value) ?? ''; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '匹配规则'),
          h(
            'select',
            { onChange: (e) => updateDirty(() => { m.rule = e.target.value; }) },
            ...['exact', 'contains', 'regex', 'all'].map((r) =>
              h('option', { value: r, selected: (m.rule || 'exact') === r }, r)
            )
          )
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '规则值'),
          h('input', {
            type: 'text', value: m.rule_value ?? '', placeholder: '关键词或正则…',
            autocomplete: 'off', spellcheck: 'false',
            onInput: (e) => updateDirty(() => { m.rule_value = e.target.value || null; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '限定发送者 (逗号分隔)'),
          h('input', {
            type: 'text', className: 'mono', value: (m.from_user_ids || []).join(', '), placeholder: '留空全部…',
            autocomplete: 'off', spellcheck: 'false',
            onInput: (e) => updateDirty(() => {
              const list = parseCsvList(e.target.value).map(parseChatIdToken).filter((x) => x !== null);
              m.from_user_ids = list.length ? list : null;
            }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '转发目标 chat_id (可选)'),
          h('input', {
            type: 'text', className: 'mono', value: m.forward_to_chat_id ?? '', placeholder: '留空回发原群…',
            autocomplete: 'off', spellcheck: 'false',
            onInput: (e) => updateDirty(() => { m.forward_to_chat_id = parseChatIdToken(e.target.value); }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '自动撤回 (秒)'),
          h('input', {
            type: 'number', min: '0', className: 'tabular', value: m.delete_after ?? '', placeholder: '不撤回…',
            onInput: (e) => updateDirty(() => { m.delete_after = parseIntOrNull(e.target.value); }),
          })
        )
      ),
      h(
        'div',
        { className: 'field-grid' },
        h(
          'div',
          { className: 'field' },
          h('label', null, '默认发送文本'),
          h('input', {
            type: 'text', value: m.default_send_text ?? '', placeholder: '可选…',
            onInput: (e) => updateDirty(() => { m.default_send_text = e.target.value || null; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '提取正则 (send_text_search_regex)'),
          h('input', {
            type: 'text', className: 'mono', value: m.send_text_search_regex ?? '', placeholder: 'code: (\\w+)…',
            autocomplete: 'off', spellcheck: 'false',
            onInput: (e) => updateDirty(() => { m.send_text_search_regex = e.target.value || null; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '回复模板 (send_text_template)'),
          h('input', {
            type: 'text', value: m.send_text_template ?? '', placeholder: '{extracted}…',
            onInput: (e) => updateDirty(() => { m.send_text_template = e.target.value || null; }),
          })
        )
      ),
      h(
        'div',
        { className: 'row', style: 'gap:14px;' },
        h(
          'label', { className: 'check-label' },
          h('input', { type: 'checkbox', checked: Boolean(m.always_ignore_me), onChange: (e) => updateDirty(() => { m.always_ignore_me = e.target.checked; }) }),
          '忽略自己发送的消息'
        ),
        h(
          'label', { className: 'check-label' },
          h('input', { type: 'checkbox', checked: m.ignore_case !== false, onChange: (e) => updateDirty(() => { m.ignore_case = e.target.checked; }) }),
          '忽略大小写'
        ),
        h(
          'label', { className: 'check-label' },
          h('input', { type: 'checkbox', checked: Boolean(m.ai_reply), onChange: (e) => updateFull(() => { m.ai_reply = e.target.checked; }) }),
          '启用 AI 回复'
        ),
        h(
          'label', { className: 'check-label' },
          h('input', { type: 'checkbox', checked: Boolean(m.push_via_server_chan), onChange: (e) => updateFull(() => { m.push_via_server_chan = e.target.checked; }) }),
          'Server酱推送'
        )
      ),
      m.ai_reply
        ? h(
            'div',
            { className: 'field' },
            h('label', null, 'AI 回复提示词'),
            h('textarea', {
              rows: 2, placeholder: '请用简洁中文回复…',
              onInput: (e) => updateDirty(() => { m.ai_prompt = e.target.value || null; }),
            }, m.ai_prompt ?? '')
          )
        : null,
      m.push_via_server_chan
        ? h(
            'div',
            { className: 'field' },
            h('label', null, 'Server酱 SendKey (留空读环境变量)'),
            h('input', {
              type: 'text', className: 'mono', value: m.server_chan_send_key ?? '', placeholder: 'SCT…',
              autocomplete: 'off', spellcheck: 'false',
              onInput: (e) => updateDirty(() => { m.server_chan_send_key = e.target.value.trim() || null; }),
            })
          )
        : null,
      h(
        'div',
        { className: 'field' },
        h('label', null, `外部转发 JSON (UDP / HTTP Webhook，当前 ${ext.length} 项)`),
        h(
          'textarea',
          {
            rows: 3, className: 'mono', placeholder: '[{"type": "http", "url": "https://example.com/hook"}]…',
            autocomplete: 'off', spellcheck: 'false',
            onInput: (e) => {
              const raw = e.target.value.trim();
              if (!raw) {
                updateDirty(() => { m.external_forwards = null; });
                return;
              }
              try {
                const parsed = JSON.parse(raw);
                if (Array.isArray(parsed)) updateDirty(() => { m.external_forwards = parsed; });
              } catch {
                // Allow typing incomplete JSON.
              }
            },
          },
          ext.length ? JSON.stringify(ext, null, 2) : ''
        )
      )
    );
    section.appendChild(card);
  });

  root.appendChild(section);
  return root;
}
