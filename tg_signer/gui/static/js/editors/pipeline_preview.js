/** Live Signal Pipeline Preview (Proof: edits beside their effect). */

import { h } from '../dom.js';
import {
  HANDLER_DEFS,
  SIGNER_ACTION_LABELS,
  mergeChatTargets,
  mergeThreadTargets,
} from '../schemas.js';

const handlerLabelMap = new Map(HANDLER_DEFS.map((d) => [d.key, d.label]));

function stepNode(index, label, detail, pillText = '', pillClass = '') {
  return h(
    'div',
    { className: 'pipe-step' },
    h('span', { className: 'pipe-index' }, String(index)),
    h(
      'div',
      { className: 'min-w-0', style: 'flex:1;' },
      h(
        'div',
        { className: 'row-between', style: 'gap:6px;' },
        h('span', { className: 'pipe-label' }, label),
        pillText ? h('span', { className: `pill ${pillClass}` }, pillText) : null
      ),
      detail ? h('div', { className: 'pipe-detail' }, detail) : null
    )
  );
}

function appendSteps(container, nodes) {
  nodes.forEach((node, idx) => {
    if (idx > 0) container.appendChild(h('div', { className: 'pipe-connector', 'aria-hidden': 'true' }));
    container.appendChild(node);
  });
}

function buildAutomationPreview(config) {
  const wrap = h('div', { className: 'pipeline' });
  const windows = Array.isArray(config.active_windows) && config.active_windows.length
    ? config.active_windows.join(', ')
    : '全天候持续监听';
  const tz = config.timezone || '本地时区';
  const poll = config.poll_interval_seconds ? ` · 主动轮询 ${config.poll_interval_seconds}s` : '';
  const nodes = [stepNode(1, '运行窗口', `${windows} (${tz})${poll}`, config.active_windows?.length ? '窗口模式' : '常驻', 'pill-sleep')];

  const rules = Array.isArray(config.rules) ? config.rules : [];
  if (!rules.length) {
    nodes.push(stepNode(2, '尚未配置规则', '在右侧检查器点击“新增规则”开始配置', '空草稿', 'pill-warn'));
  } else {
    rules.forEach((rule, rIdx) => {
      const triggers = Array.isArray(rule.triggers) ? rule.triggers : [];
      const trigDesc = triggers.length
        ? triggers
            .map((t) => {
              const p = t.params || {};
              if (t.type === 'timer') return `定时 ${p.cron || (p.interval_seconds ? `每 ${p.interval_seconds}s` : '未设定')}`;
              if (t.type === 'startup') return '启动时触发';
              const chats = mergeChatTargets(p);
              const threads = mergeThreadTargets(p);
              const cTxt = chats.length ? chats.join(', ') : '任意对话';
              const tTxt = threads.length ? ` · 话题 ${threads.join(', ')}` : '';
              return `消息 (${cTxt}${tTxt})`;
            })
            .join(' | ')
        : '无触发器';

      const f = rule.filters || {};
      const filterDesc = f.text_rule === 'all' || !f.text_rule
        ? '匹配全部文本'
        : `${f.text_rule}: ${f.text_value || '(空)'}`;

      const handlers = Array.isArray(rule.handlers) ? rule.handlers : [];
      const actDesc = handlers.length
        ? handlers.map((hd) => handlerLabelMap.get(hd.handler) || hd.handler).join(' → ')
        : '无动作';

      nodes.push(
        stepNode(
          rIdx + 2,
          rule.id || `rule_${rIdx + 1}`,
          `触发：${trigDesc}\n过滤：${filterDesc}\n动作：${actDesc}`,
          rule.enabled === false ? '已停用' : '已启用',
          rule.enabled === false ? 'pill-warn' : 'pill-ok'
        )
      );
    });
  }
  appendSteps(wrap, nodes);
  return wrap;
}

function buildSignerPreview(config) {
  const wrap = h('div', { className: 'pipeline' });
  const nodes = [
    stepNode(
      1,
      '签到调度',
      `表达式：${config.sign_at || '未设置'} · 随机延迟上限 ${config.random_seconds ?? 0}s · 目标间隔 ${config.sign_interval ?? 1}s`,
      'Cron / 时间',
      'pill-accent'
    ),
  ];
  const chats = Array.isArray(config.chats) ? config.chats : [];
  if (!chats.length) {
    nodes.push(stepNode(2, '暂无签到目标', '点击右侧“新增签到目标”添加机器人或群组', '空草稿', 'pill-warn'));
  } else {
    chats.forEach((c, idx) => {
      const actions = Array.isArray(c.actions) ? c.actions : [];
      const actTxt = actions.map((a) => SIGNER_ACTION_LABELS[a.action] || `动作 ${a.action}`).join(' → ');
      const thread = c.message_thread_id !== null && c.message_thread_id !== undefined ? ` · 话题 ${c.message_thread_id}` : '';
      nodes.push(
        stepNode(
          idx + 2,
          c.name || String(c.chat_id || `目标 ${idx + 1}`),
          `目标：${c.chat_id || '—'}${thread}\n动作链：${actTxt || '无'}`,
          `${actions.length} 步`,
          'pill-ok'
        )
      );
    });
  }
  appendSteps(wrap, nodes);
  return wrap;
}

function buildMonitorPreview(config) {
  const wrap = h('div', { className: 'pipeline' });
  const cfgs = Array.isArray(config.match_cfgs) ? config.match_cfgs : [];
  if (!cfgs.length) {
    appendSteps(wrap, [stepNode(1, '暂无监控规则', '点击右侧“新增监控规则”添加监听目标', '空草稿', 'pill-warn')]);
    return wrap;
  }
  const nodes = cfgs.map((m, idx) => {
    const acts = [];
    if (m.forward_to_chat_id) acts.push(`转发至 ${m.forward_to_chat_id}`);
    if (m.default_send_text) acts.push('发送文本');
    if (m.ai_reply) acts.push('AI 回复');
    if (m.push_via_server_chan) acts.push('Server酱');
    if (Array.isArray(m.external_forwards) && m.external_forwards.length) {
      acts.push(`外部转发 ×${m.external_forwards.length}`);
    }
    return stepNode(
      idx + 1,
      `监听 ${m.chat_id || '—'}`,
      `规则：${m.rule || 'exact'} ${m.rule === 'all' ? '' : `(${m.rule_value || '空'})`}\n执行：${acts.join(' · ') || '仅匹配记录'}`,
      m.always_ignore_me ? '忽略自己' : '含自己',
      'pill-accent'
    );
  });
  appendSteps(wrap, nodes);
  return wrap;
}

export function renderPipelinePreview(kind, config) {
  if (kind === 'automation') return buildAutomationPreview(config || {});
  if (kind === 'signer') return buildSignerPreview(config || {});
  return buildMonitorPreview(config || {});
}
