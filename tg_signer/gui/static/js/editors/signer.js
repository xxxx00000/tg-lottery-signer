/** Complete SignConfigV3 form editor including action_interval and all 5 actions. */

import { h } from '../dom.js';
import { icon } from '../icons.js';
import {
  DICE_OPTIONS,
  SIGNER_ACTION_LABELS,
  defaultSignerAction,
  parseChatIdToken,
  parseFloatOrNull,
  parseIntOrNull,
} from '../schemas.js';

export function renderSignerEditor(config, { updateFull, updateDirty }) {
  const root = h('div');

  const signAtInput = h('input', {
    id: 'signerSignAt',
    type: 'text',
    className: 'mono',
    value: config.sign_at ?? '',
    placeholder: '0 8 * * * 或 08:30:00…',
    autocomplete: 'off',
    spellcheck: 'false',
    onInput: (e) => updateDirty(() => { config.sign_at = e.target.value; }),
  });

  root.appendChild(
    h(
      'div',
      { className: 'editor-section stack' },
      h('h3', { className: 'surface-title' }, '定时调度设置'),
      h(
        'div',
        { className: 'field-grid' },
        h(
          'div',
          { className: 'field' },
          h('label', { for: 'signerSignAt' }, '签到时间 (Cron 或 HH:MM:SS)'),
          signAtInput,
          h(
            'div',
            { className: 'row', style: 'gap:6px; margin-top:2px;' },
            ...['06:00', '08:00', '09:30', '00:05'].map((t) =>
              h(
                'button',
                {
                  type: 'button',
                  className: 'chip tabular',
                  onClick: () => updateFull(() => { config.sign_at = `${t}:00`; }),
                },
                t
              )
            )
          )
        ),
        h(
          'div',
          { className: 'field' },
          h('label', { for: 'signerRand' }, '随机延迟上限 (秒)'),
          h('input', {
            id: 'signerRand',
            type: 'number',
            min: '0',
            className: 'tabular',
            value: String(config.random_seconds ?? 0),
            onInput: (e) => updateDirty(() => { config.random_seconds = parseIntOrNull(e.target.value) ?? 0; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', { for: 'signerInterval' }, '目标间隔 (秒)'),
          h('input', {
            id: 'signerInterval',
            type: 'number',
            min: '0',
            className: 'tabular',
            value: String(config.sign_interval ?? 1),
            onInput: (e) => updateDirty(() => { config.sign_interval = parseIntOrNull(e.target.value) ?? 0; }),
          })
        )
      )
    )
  );

  const chats = Array.isArray(config.chats) ? config.chats : (config.chats = []);
  const chatsSec = h(
    'div',
    { className: 'editor-section stack' },
    h(
      'div',
      { className: 'row-between' },
      h('h3', { className: 'surface-title tabular' }, `签到目标 (${chats.length})`),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-sm has-leading-icon',
          onClick: () => updateFull(() => {
            chats.push({
              chat_id: '@example_bot',
              message_thread_id: null,
              name: '',
              delete_after: null,
              actions: [defaultSignerAction(1)],
              action_interval: 1.0,
            });
          }),
        },
        icon('plus', { size: 14 }),
        '新增签到目标'
      )
    )
  );

  chats.forEach((chat, cIdx) => {
    const actions = Array.isArray(chat.actions) ? chat.actions : (chat.actions = []);
    const card = h(
      'div',
      { className: 'sub-card stack', style: 'gap:10px;' },
      h(
        'div',
        { className: 'row-between' },
        h('span', { className: 'pill pill-accent tabular' }, `目标 #${cIdx + 1}`),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-sm btn-danger has-leading-icon',
            onClick: () => updateFull(() => { chats.splice(cIdx, 1); }),
          },
          icon('trash', { size: 14 }),
          '删除目标'
        )
      ),
      h(
        'div',
        { className: 'field-grid' },
        h(
          'div',
          { className: 'field' },
          h('label', null, '目标 chat_id / @username'),
          h('input', {
            type: 'text',
            className: 'mono',
            value: chat.chat_id ?? '',
            placeholder: '@example_bot…',
            autocomplete: 'off',
            spellcheck: 'false',
            onInput: (e) => updateDirty(() => { chat.chat_id = parseChatIdToken(e.target.value) ?? ''; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '备注名称'),
          h('input', {
            type: 'text',
            value: chat.name ?? '',
            placeholder: '可选…',
            onInput: (e) => updateDirty(() => { chat.name = e.target.value || null; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '话题 ID (可选)'),
          h('input', {
            type: 'number',
            className: 'tabular',
            value: chat.message_thread_id ?? '',
            placeholder: '留空…',
            onInput: (e) => updateDirty(() => { chat.message_thread_id = parseIntOrNull(e.target.value); }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '动作间隔 (秒)'),
          h('input', {
            type: 'number',
            step: '0.5',
            min: '0',
            className: 'tabular',
            value: String(chat.action_interval ?? 1),
            onInput: (e) => updateDirty(() => { chat.action_interval = parseFloatOrNull(e.target.value) ?? 0; }),
          })
        ),
        h(
          'div',
          { className: 'field' },
          h('label', null, '自动撤回 (秒)'),
          h('input', {
            type: 'number',
            min: '0',
            className: 'tabular',
            value: chat.delete_after ?? '',
            placeholder: '不撤回…',
            onInput: (e) => updateDirty(() => { chat.delete_after = parseIntOrNull(e.target.value); }),
          })
        )
      ),
      h(
        'div',
        { className: 'stack', style: 'gap:6px;' },
        h(
          'div',
          { className: 'row-between' },
          h('span', { className: 'field-hint', style: 'font-weight:600;' }, `动作流 (${actions.length})`),
          h(
            'button',
            {
              type: 'button',
              className: 'btn btn-sm btn-ghost has-leading-icon',
              onClick: () => updateFull(() => { actions.push(defaultSignerAction(1)); }),
            },
            icon('plus', { size: 13 }),
            '添加动作'
          )
        ),
        ...actions.map((act, aIdx) =>
          h(
            'div',
            { className: 'handler-row row-between', style: 'gap:8px;' },
            h(
              'div',
              { className: 'row', style: 'flex:1; gap:8px;' },
              h(
                'select',
                {
                  style: 'width:160px; height:30px;',
                  'aria-label': '签到动作类型',
                  onChange: (e) => updateFull(() => { actions[aIdx] = defaultSignerAction(e.target.value); }),
                },
                ...Object.entries(SIGNER_ACTION_LABELS).map(([code, lbl]) =>
                  h('option', { value: code, selected: Number(act.action) === Number(code) }, `${code}. ${lbl}`)
                )
              ),
              Number(act.action) === 2
                ? h(
                    'select',
                    {
                      style: 'flex:1; min-width:140px; height:30px;',
                      'aria-label': 'Dice 类型',
                      onChange: (e) => updateDirty(() => { act.dice = e.target.value; }),
                    },
                    ...DICE_OPTIONS.map((opt) =>
                      h('option', { value: opt.value, selected: act.dice === opt.value }, opt.label)
                    )
                  )
                : Number(act.action) === 1 || Number(act.action) === 3
                ? h('input', {
                    type: 'text',
                    style: 'flex:1; min-width:140px; height:30px;',
                    value: act.text ?? '',
                    placeholder: Number(act.action) === 1 ? '/checkin…' : '按钮文字…',
                    onInput: (e) => updateDirty(() => { act.text = e.target.value; }),
                  })
                : h('span', { className: 'field-hint' }, '无需额外参数（运行期需配置大模型）')
            ),
            h(
              'button',
              {
                type: 'button',
                className: 'btn btn-sm btn-ghost',
                'aria-label': '删除动作',
                onClick: () => updateFull(() => { actions.splice(aIdx, 1); }),
              },
              icon('trash', { size: 14 })
            )
          )
        )
      )
    );
    chatsSec.appendChild(card);
  });

  root.appendChild(chatsSec);
  return root;
}
