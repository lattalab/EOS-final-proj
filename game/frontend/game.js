import { touchControls, useTouch } from './touch.js';
import { aboutPage } from './about.js';
import {
  createFloor
} from '/eos/floor.js';
import {
  $,
  patientStatus
} from '/eos/shared.js';
import {
  defaults,
  actions,
  keyLabel,
  names,
  validate,
  inputSystem
} from './input.js';
import {
  overlay,
  sound
} from './effects.js';

import {
  lessonHTML,
  highlight
} from './briefing.js';
import {
  art,
  replacements
} from './art.js';
import {
  performancePage,
  hospitalPage
} from './report.js';
$('#portrait').innerHTML = art('king', '戴著歪皇冠、懶洋洋地靠在桌上的死神大王') +
  '<strong>✦　死神大王　✦</strong><small>THE GRIM REAPER KING</small>';
if (replacements.intern) {
  document.documentElement.classList.add('intern-art');
  document.documentElement.style.setProperty('--intern', 'url(' + replacements.intern + ')');
}
const storage = 'reaper.v1.';

function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(storage + key)) ?? fallback;
  } catch {
    return fallback;
  }
}

function save(key, value) {
  try {
    localStorage.setItem(storage + key, JSON.stringify(value));
  } catch {
    hint('無法寫入本機紀錄');
  }
}
const initial = {
  mode: 'auto',
  master: 60,
  smooth: true,
  music: 22,
  fx: 70,
  hospital: 55,
  effects: true,
  shake: true,
  pop: true,
  scale: 100,
  fps: false,
  normal: false,
  range: true,
  detail: true,
  verbose: true,
  focus: true,
  tips: true,
  confirm: true,
  keys: defaults
};
const saved = read('settings', {});
let prefs = Object.fromEntries(Object.entries(initial).map(([k, v]) => [k, saved[k] ?? v]));
if (validate(prefs.keys)) prefs.keys = defaults;
let records = read('records', []);
const best = () => Math.max(read('best', 0), ...records.map(r => r.score));
const panel = $('#panel'),
  floor = $('#floor'),
  renderer = createFloor(),
  draw = overlay(floor),
  audio = sound(() => prefs, () => g?.phantom);
// Static fixtures follow the original dashboard's slot classes.
for (let i = 0; i < 10; i++) {
  const suffix = String(i + 1).padStart(2, '0');
  $('#beds').insertAdjacentHTML('beforeend', `<div class="bed" data-slot="B${suffix}">B${suffix}</div>`);
  $('#waiting-bays').insertAdjacentHTML('beforeend',
    `<div class="bay-slot" data-slot="W${suffix}" style="--bay-column:${i%5};--bay-row:${Math.floor(i/5)}">W${suffix}</div>`
  );
}
for (const [parent, codes] of [
    ['#triage-slots', ['TR01', 'TR02']],
    ['#er-slots', ['ER01', 'ER02']],
    ['#or-slot', ['OR01']]
  ]) {
  for (const code of codes) $(parent).insertAdjacentHTML('beforeend',
    `<div data-slot="${code}"><i></i>${code}</div>`);
}
const arena = $('#arena'),
  home = $('#home');
const lights = {
  GREEN: '低負載',
  YELLOW: '正常負載',
  RED: '高負載'
};
let dialogue, power = 'disturb',
  endTimer, stepKey = '',
  autoAt = 0;
const symbols = {
  attack: '☾',
  sweep: '✧',
  empower: '✦',
  blink: '➤',
  zone: '◎'
};
let b, story, scenarios, ws, g, board, selected = '',
  hover = '',
  lastFx = 0,
  context = '',
  auto = false;
let showExam = false;
let prevBoard, lastHud = 0,
  lastLog = -1;
let toastTimer, page = '',
  pending = false,
  connected = false,
  chapterPending = false;
const button = (action, label, style = '') => `<button class="${style}" data-do="${action}">${label}</button>`;
const key = a => keyLabel(prefs.keys[a]);
const controlLabel = a => a === 'attack' && useTouch(prefs.mode) ? '普攻' : key(a);
const clock = n => [Math.floor(Math.max(0, n) / 60), Math.floor(Math.max(0, n) % 60)].map(x => String(x).padStart(
  2, '0')).join(':');
const enabled = () => !!(g && !g.ended && !g.chapter && !g.paused && !panel.open && !
    pending && connected);
const input = inputSystem(floor, () => prefs, enabled, send, select, menu, hint);
touchControls(input, () => ({g,b}), enabled, send, hint);
function device() {
  input.clear();
  document.documentElement.classList.toggle('touch', useTouch(prefs.mode));
  if (g && !g.chapter && !g.ended) send('touch', null, useTouch(prefs.mode));
  arena.classList.remove('expanded');
  $('#stats-toggle').setAttribute('aria-expanded', 'false');
  context = '';
}
window.addEventListener('orientationchange', device);
window.addEventListener('resize', () => {
  if (useTouch(prefs.mode) !== document.documentElement.classList.contains('touch')) device();
});
$('#stats-toggle').onclick = e => e.target.setAttribute('aria-expanded', arena.classList.toggle('expanded'));

function hint(text) {
  clearTimeout(toastTimer);
  $('#toast').hidden = false;
  $('#toast').textContent = text;
  toastTimer = setTimeout(() => $('#toast').hidden = true, 2300);
}

function send(action, point, value) {
  if (ws?.readyState === 1) ws.send(JSON.stringify({
    action,
    point,
    value,
    id: g?.id
  }));
}

function showCase(code, marker, links, follow) {
  selected = code;
  renderer.setCase(marker, links, follow && code ? 'follow' : 'overview');
  $('#unfollow').hidden = !code;
  $('#unfollow').textContent = '追蹤 ' + code + '　× 全景';
}

function briefingFocus(manual) {
  const {actor, links} = highlight(g, board, floor, renderer);
  // The floor renderer needs a marker even when the camera stays at overview.
  if (g.chapter === 1) {
    if (manual) links.add(manual);
    showCase(manual, manual || actor, links, true);
  } else {
    showCase(actor, actor, links, prefs.focus);
  }
}

function select(code) {
  if (panel.open || !g) return;
  if (g.chapter === 1) return briefingFocus(code);
  showCase(code, code, new Set([code]), true);
}

function open(title, html, type = 'other') {
  input.clear();
  page = type;
  panel.dataset.page = type;
  if (g && !g.ended) send('pause', null, true);
  panel.innerHTML = `<small>ER　COMMAND　 /　 冥界考核局</small><h2>${title}</h2>${html}`;
  if (!panel.open) panel.showModal();
  panel.scrollTop = 0;
  typeLine(panel);
}

function back() {
  if (g?.ended) return;
  input.clear();
  panel.close();
  page = '';
  if (g) send('pause', null, false);
}

function start(mode, chapter = 0, chosen = power) {
  if (!connected || pending) return;
  input.clear();
  panel.close();
  page = '';
  pending = true;
  ws.send(JSON.stringify({
    action: 'start',
    mode,
    chapter,
    power: chosen
  }));
}

function leave() {
  input.clear();
  panel.close();
  auto = false;
  page = '';
  pending = true;
  send('menu');
}

function menu() {
  if (g?.ended) return;
  if (panel.open) {
    back();
    return;
  }
  if (!g) return;
  open('已暫停', button('back', '繼續遊戲', 'prime') + button('settings', '遊戲設定') +
    (g.mode === 'exam' ? button('restart', '重新考核') : '') + button('exit', '返回主選單'), 'pause');
}
const help = () => useTouch(prefs.mode) ? '左搖桿移動 · 普攻自動選最近一人，長按連擊 · 拖曳閃現，拉回取消，點按沿移動方向閃現 · 點角色追蹤' : `左鍵追蹤人物 · 右鍵移動 · 滑鼠瞄準 · ${key('attack')} 揮刀（可長按） · Esc 選單`;

function apply() {
  device();
  save('settings', prefs);
  lastLog = -1;
  arena.style.setProperty('--scale', prefs.scale / 100);
  $('#fps').hidden = !prefs.fps;
  context = '';
}

function settings() {
  const groups = [
    ['音效', [
      ['master', '主音量'],
      ['music', '背景音樂'],
      ['fx', '攻擊與技能'],
      ['hospital', '醫院事件']
    ]],
    ['畫面', [
      ['effects', '技能特效'],
      ['shake', '畫面震動'],
      ['pop', '浮動傷害與分數'],
      ['smooth', '流暢特效（30 FPS）'],
      ['scale', 'HUD 比例'],
      ['fps', '顯示 FPS']
    ]],
    ['輔助', [
      ['range', '技能範圍'],
      ['detail', '詳細負載'],
      ['verbose', '詳細事件'],
      ['focus', '簡報自動聚焦'],
      ['tips', '操作提示'],
      ['confirm', '退出考核前確認']
    ]]
  ];
  const field = ([k, name]) =>
    `<label>${name}${typeof prefs[k]==='boolean'?
    `<input type="checkbox" data-pref="${k}" ${prefs[k]?'checked':''}>`:
    `<input type="range" data-pref="${k}" min="${k==='scale'?80:0}" max="${k==='scale'?120:100}" value="${prefs[k]}"><output>${prefs[k]}%</output>`}</label>`;
  open('遊戲設定', `<div class="prefs"><section><h3>操作</h3><label>操作模式<select data-pref="mode">${[['auto','自動'],['desktop','鍵鼠'],['touch','觸控']].map(([v,n])=>`<option value="${v}" ${prefs.mode===v?'selected':''}>${n}</option>`).join('')}</select></label><p>${help()}</p>
    ${actions.map(a=>`<label>${names[a]}${button('bind-'+a,key(a))}</label>`).join('')}
    <div id="warning">點選按鍵即可重新綁定</div>${button('keys','恢復預設按鍵')}
    ${field(['normal',key('blink')+' 一般施法'])}<p>一般施法時左鍵確認，右鍵或 Esc 取消。關閉後為快速施法，直接閃向游標。其他技能按下即施放。</p></section>
    <section>${groups.map(([title,fields])=>'<h3>'+title+'</h3>'+fields.map(field).join('')).join('')}</section></div>
    ${button('reset','恢復所有預設')}${button('back','完成','prime')}`, 'settings');
}

function bind(action) {
  $('#warning').textContent = '請按新按鍵 · Esc 取消';
  input.capture = code => {
    if (code === 'Escape') {
      settings();
      return;
    }
    const keys = {
      ...prefs.keys,
      [action]: code
    };
    const error = validate(keys);
    if (error) {
      $('#warning').textContent = error;
      return;
    }
    prefs.keys = keys;
    apply();
    settings();
  };
}

let reportEntry;

function report(entry, hospital = false) {
  reportEntry = entry;
  const history = !g?.ended;
  const nav = button('performance', '死神表現', hospital ? '' : 'prime') + button('hospital', '醫院表現', hospital ?
    'prime' : '');
  const controls = history ? button('history', '返回歷史成績') : button('begin', '再考一次', 'prime') + button('home',
    '返回主選單');
  const content = hospital ? hospitalPage(entry, lights, !history && !entry.comparison) : performancePage(entry, b, best(), dialogue);
  open(history ? '成績明細' : '考核結算', '<nav>' + nav + '</nav>' + content + '<nav>' + controls + '</nav>', history ?
    'record' : 'summary');
}

function finish() {
  input.clear();
  panel.close();
  page = 'ending';
  const el = $('#finale');
  el.hidden = false;
  el.innerHTML = art('laughing') + '<h2>考核結束</h2><p>' + dialogue.finish + '</p>';
  endTimer = setTimeout(() => {
    el.hidden = true;
    if (g?.ended) summary();
  }, 5000);
}

function summary() {
  const {
    id,
    score,
    rank,
    points,
    outcomes,
    used,
    stats,
    hits,
    triggers,
    successes,
    power: chosen
  } = g;
  let entry = records.find(r => r.id === id);
  if (!entry) {
    entry = {
      id,
      score,
      rank,
      points,
      outcomes,
      used,
      stats,
      hits,
      performance: g.performance,
      triggers,
      successes,
      power: chosen,
      record: score > best() || !records.length,
      date: new Date().toLocaleString('zh-TW')
    };
    records = [entry, ...records].slice(0, 100);
    save('records', records);
    save('best', best());
  }
  if (g.comparison && !entry.comparison) {
    entry.comparison = g.comparison;
    save('records', records);
  }
  report(entry);
}

function history() {
  open('歷史成績', `<p>個人最佳　${best()} 分</p>` + (records.length ? records.map((s, i) =>
      button('record-' + i, `${s.date}　${s.rank[0]}　${s.score} 分`, 'row')).join('') :
    '<p>尚未完成考核。</p>') + button('back', '返回'));
}

function chapters() {
  open('死神大王的簡報', story.map(({
      title
    }, i) => button('chapter-' + (i + 1), `0${i+1}　${title}`, 'row')).join('') +
    button('playAll', '自動播放', 'prime') + button('back', '返回'));
}

function quote(text, face = 'laughing') {
  return '<div class="quote">' + art(face, '死神大王') +
    '<div><small>✦　死神大王</small><p>' + text + '</p></div></div>';
}

function typeLine(container) {
  const box = container.querySelector('.quote');
  if (!box || !prefs.effects || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const p = box.querySelector('p');
  const text = p.textContent;
  const rest = document.createElement('span');
  rest.style.visibility = 'hidden';
  const visible = document.createTextNode('');
  p.replaceChildren(visible, rest);
  const start = performance.now();
  function frame(now) {
    if (!p.isConnected || rest.parentNode !== p) return;
    const count = Math.max(1, Math.ceil((now - start) / 35));
    visible.data = text.slice(0, count);
    rest.textContent = text.slice(count);
    if (count < text.length) requestAnimationFrame(frame);
    else reveal();
  }
  function reveal() {
    p.textContent = text;
    box.onclick = null;
  }
  box.onclick = reveal;
  frame(start);
}

let fadeTimer, lastRemark;
function remark(text, face = 'laughing') {
  const box = $('#line');
  clearTimeout(fadeTimer);
  box.innerHTML = quote(text, face);
  typeLine(box);
  lastRemark = g.t;
  fadeTimer = setTimeout(() => box.replaceChildren(), 5200);
}

function readingTime() {
  const step = story[g.chapter - 1].steps[g.brief.index];
  return Math.max(6500, step.dialogue.length * 190) + (step.mode === 'observe' ? 1800 : 0) + (step.mode === 'time_skip' ? 2200 : 0);
}

function transition() {
  $('#timeskip')?.remove();
  const step = g.brief;
  if (step.mode !== 'time_skip' || step.error || step.index < step.seek) return;
  const shade = document.createElement('div');
  shade.id = 'timeskip';
  shade.textContent = step.ready ? step.seconds + ' 秒後……' : '醫院模擬推進中……';
  $('#viewport').append(shade);
  if (step.ready) {
    shade.animate([{opacity: 0}, {opacity: 1, offset: .2}, {opacity: 1, offset: .7},
      {opacity: 0}], 2200).onfinish = () => shade.remove();
  }
}

function exam() {
  open('實習生考核　·　180 秒', quote(dialogue.opening) +
    '<div class="phases"><b>0 – 150 秒　走廊追擊</b><b>最後 30 秒　幻影覺醒</b></div>' +
    '<p class="keys">' + actions.map(a => '<kbd>' + controlLabel(a) + '</kbd> ' + names[a] + ' ' + b[a].cd + 's').join('　') + '</p><p>' +
  help() + '</p><p>金色準星是預計目標。' + (useTouch(prefs.mode) ? '出刀鎖定最近一人，離開圓圈就會落空。' : '出刀後方向鎖定，目標仍可移動。') + '轉送、急救、手術也可攻擊。SOS 評估中、獲救後 25 秒與已收割者受到保護。連砍同一人每刀降一成，最低五成。換人命中恢復，技能不受影響。</p>' +
    '<h3>選擇一項冥界權能　<small>自動發動 · 不消耗 EP</small></h3><div class="powers">' +
    Object.entries(b.powers).map(([id, spec]) => `<button data-do="power-${id}" ${spec.enabled?'':'disabled'} aria-pressed="${power===id}">
    ${art(id)}<b>${spec.label}</b><small>${spec.enabled?'每 '+spec.interval+' 秒':'尚未支援'}</small>
    ${({disturb:'最多 3 次合法 SOS',summon:'額外召喚 1 輛救護車',curse:'最多 3 次留觀巡房'})[id]}</button>`).join('') +
    '</div><nav>' + button('begin', '開始 180 秒考核', 'prime') + button('tutorial', '先看教學') + button('back', '返回') +
    '</nav>', 'exam');
}
const handlers = {
  exam,
  settings,
  back,
  history,
  menu,
  home: leave,
  overview: () => select(''),
  begin: () => start('exam'),
  performance: () => report(reportEntry),
  hospital: () => report(reportEntry, true),
  training: () => open('冥界訓練場', '<p>假人可以反覆練習，不計入正式成績。</p>' + button('tutorial', '引導式教學', 'prime') + button(
    'practice', '自由訓練') + button('back', '返回')),
  tutorial: () => start('tutorial'),
  practice: () => start('practice'),
  skip: () => {
    input.clear();
    send('skip');
  },
  about: () => open('ER Command — 急診掛號與即時調度系統', aboutPage(), 'about'),
  brief: chapters,
  playAll: () => {
    auto = true;
    start('story', 1);
  },
  next: () => {
    if (!g.brief?.ready) return;
    autoAt = 0;
    if (g.brief.index + 1 < story[g.chapter - 1].steps.length) send('next');
    else handlers.skipChapter();
  },
  skipChapter: () => {
    if (g.chapter === 8) {
      leave();
      showExam = true;
    } else start('story', g.chapter + 1);
  },
  prev: () => g.brief.index ? send('prev') : start('story', Math.max(1, g.chapter - 1)),
  replay: () => send('replay'),
  auto: () => {
    auto = !auto;
    autoAt = performance.now() + readingTime();
    context = '';
  },
  restart: () => open('重新考核？', '<p>本局進度將清除。</p>' + button('back', '取消並繼續') + button('begin', '確定重新考核', 'prime')),
  exit: () => g.mode === 'exam' && prefs.confirm ?
    open('退出考核？', '<p>未完成的成績不會保存。</p>' + button('back', '繼續考核', 'prime') + button('home', '確定退出')) : leave(),
  reset: () => {
    prefs = {
      ...initial
    };
    apply();
    settings();
  },
  keys: () => {
    prefs.keys = defaults;
    apply();
    settings();
  }
};
document.addEventListener('click', e => {
  const target = e.target.closest('button');
  if (!target) return;
  target.blur();
  const action = target.dataset.do || '';
  const [op, arg] = action.split('-');
  if (op === 'bind') bind(arg);
  else if (op === 'record') report(records[arg]);
  else if (op === 'power' && b.powers[arg]?.enabled) {
    power = arg;
    for (const el of panel.querySelectorAll('.powers button')) el.setAttribute('aria-pressed', String(el ===
      target));
    panel.querySelector('.quote p').textContent = dialogue.powers[power];
    typeLine(panel);
  } else if (op === 'lab') start('lab', 0, arg);
  else if (op === 'chapter') start('story', Number(arg));
  else if (op === 'skill') {
    input.use(arg);
    if (arg === 'attack') send('release');
  } else if (op === 'tool') send('tool', arg);
  else if (op === 'lesson') {
    input.clear();
    send(arg, null, g.step);
  }
  else handlers[action]?.();
});
document.addEventListener('input', e => {
  const el = e.target,
    k = el.dataset.pref,
    tool = el.dataset.tool;
  const value = k === 'mode' ? el.value : el.type === 'checkbox' ? el.checked : Number(el.value);
  if (k) {
    prefs[k] = value;
    apply();
    if (el.type === 'range') el.nextElementSibling.textContent = value + '%';
  }
  if (tool) send('tool', tool, value);
  if (el.id === 'speed') send('speed', null, value);
});
document.addEventListener('change', e => e.target.blur());
panel.addEventListener('cancel', e => {
  e.preventDefault();
  back();
});

function lesson() {
  const mobile = useTouch(prefs.mode), attack = controlLabel('attack');
  const q = key('sweep'), w = key('empower'), e = key('blink'), r = key('zone');
  const combo = [attack, q, w, attack];
  const prompts = [
    mobile ? '拖動左下搖桿走幾步，點人物可追蹤。完成後由你按下一步。' : '在走廊按右鍵移動，左鍵追蹤人物。完成後由你按下一步。',
    mobile ? '點普攻，自動鎖定圓內最近一人。金框就是目標，距離 8.5。長按連擊。' :
      `滑鼠瞄準金框假人，按 ${attack} 揮刀。距離 8.5，每刀鎖定方向，長按連擊。`,
    `假人有 100 HP。L2 受傷兩倍，第一刀 50。用 ${attack} 把同一人的 HP 打到零。`,
    `欸，你打算一直砍同一個人嗎？對 L4 連砍兩刀。每刀降一成，最低五成，等著也不會恢復。`,
    g.step === 4 && !g.lesson.last ? '先命中一個假人，再換人命中，看看傷害如何恢復。' :
      mobile ? '走到另一個假人旁邊，等金框換人再攻擊。換人命中，傷害恢復！' :
      `瞄準另一個假人，用 ${attack} 命中。傷害恢復！揮空不算換人。`,
    `按 ${q} 一次掃中兩人。範圍傷害不會遞減。技能消耗 EP，每秒回復 2.5，按鈕顯示冷卻。`,
    `別忘了你是死神！按 ${w}，八秒內用 ${attack} 命中。這一刀傷害加倍，不受遞減影響。`,
    mobile ? '拖曳閃現，綠點可落地，拉回取消。短按沿搖桿方向施放。可穿牆，落地走三秒感受加速與疲勞。' :
      `移動游標，按 ${e} 閃現${prefs.normal?'再左鍵確認':''}。可穿牆，落地立即走動。先加速，再疲勞，三秒後恢復。`,
    `按 ${r} 開啟八秒領域，趁現在命中一刀！傷害加倍，CD 0.4 秒，疊加祝福最高三倍。`,
    g.lesson.ready ? '漂亮！這套連招有 105 點基礎傷害，實際扣血以上限 100 HP 為準。' :
      `對同一位 L4 用 ${combo.join(' → ')}。技能不會增加或清除連擊遞減。下一招用 ${combo[g.lesson.combo]}。`,
    g.lesson.ready ? '假人獲救，HP 回滿，保護 25 秒。試著再打他，或換個人吧。正式考核 15 秒內未獲救才有收割獎勵。' :
      g.active && Object.keys(g.active).length ? '教學模擬 SOS 評估中，先別浪費力氣！三秒後示範救援成功。' :
      '將假人 HP 打到零，示範危機得分。手術、急救或轉送仍可攻擊。正式考核須等醫院接受 SOS，每人危機與收割各計一次。',
    '冥界騷動每 40 秒引發 SOS，命運召喚每 30 秒叫救護車，冥界詛咒每 15 秒催巡房。三選一，自動發動。',
    '最後 30 秒幻影覺醒！移動穿過一道牆試試。速度從醫護的 70% 提到 100%，保護、EP 和冷卻仍有效。'
  ];
  const bar = $('#storybar');
  const title = '引導教學　' + (g.step+1) + ' / ' + prompts.length;
  const line = prompts[g.step];
  if (bar.dataset.cue !== line) {
    bar.dataset.cue = line;
    bar.innerHTML = quote(line, 'king') + '<nav></nav>';
    typeLine(bar);
  }
  bar.querySelector('nav').innerHTML = (g.step ? button('lesson-lessonPrev','上一步') : '') +
    button('lesson-retry','重練') + (g.lesson.ready ?
      button('lesson-lessonNext', g.step === prompts.length-1 ? '自由訓練' : '下一步', 'prime') :
      '<button disabled>練習中</button>') + button('skip','跳過教學');
  return `<small>${title}</small><p>${g.lesson.ready?'已完成 ✓':'請依大王提示操作'}</p>` +
    (g.lesson.last ? `<p>上次普攻 T${g.lesson.last}</p>` : '');
}

function tools() {
  const t = g.tools;
  const toggle = (k, n) => `<label>${n}<input type="checkbox" data-tool="${k}" ${t[k]?'checked':''}></label>`;
  const select = (k, n, min) =>
    `<label>${n}<select data-tool="${k}">${[0,1,2,3,4,5].filter(v=>v>=min).map(v=>`<option ${t[k]===v?'selected':''}>${v}</option>`).join('')}</select></label>`;
  const guide = useTouch(prefs.mode) ? '<p>' + help() + '</p>' : '';
  return '<small>自由訓練　 /　 ∞</small>' + guide + toggle('infinite', '無限 EP') + toggle('instant', '無技能 CD') +
    toggle('phantom', '幻影覺醒') + select('count', '假人數量', 1) + select('level', '假人等級',
      0) +
    button('tool-resetEP', '補滿 EP') + button('tool-resetCD', '重置 CD') + button('tool-resetMarks', '重置 HP') + button(
      'tool-defaults', '恢復預設') + '<p>權能實測 · 另開獨立醫院，三分鐘後回到假人訓練</p>' +
    button('lab-disturb', '冥界騷動') + button('lab-summon', '命運召喚') + button('lab-curse', '冥界詛咒');
}

function sidebar() {
  const version = [g.mode, g.step, g.lesson?.ready, g.lesson?.combo, g.lesson?.last, g.lesson && Object.keys(g.active).length, g.chapter, auto, g.brief?.index, g.brief?.ready, g.brief?.seek, board?.simulation
    .speed, JSON.stringify(g.tools)
  ].join('-');
  if (context === version) return;
  context = version;
  arena.dataset.mode = g.mode;
  $('#tray').hidden = !!g.chapter;
  $('#storybar').hidden = !g.chapter && !g.lesson;
  if (g.chapter) {
    const {
      side,
      controls
    } = lessonHTML(g, story, board.simulation.speed, button, quote, auto);
    $('#context').innerHTML = side;
    const bar = $('#storybar');
    const cue = [g.id, g.brief.index, g.brief.ready].join('/');
    if (bar.dataset.cue !== cue) {
      bar.dataset.cue = cue;
      bar.innerHTML = controls;
      typeLine(bar);
      transition();
    } else {
      const template = document.createElement('template');
      template.innerHTML = controls;
      bar.querySelector('nav').replaceWith(template.content.querySelector('nav'));
    }
    const id = g.id + '/' + g.brief.index;
    if (g.brief.ready && g.brief.index >= g.brief.seek && stepKey !== id) {
      stepKey = id;
      autoAt = performance.now() + readingTime();
    }
  } else {
    fragments.delete($('#context'));
    $('#context').innerHTML = g.mode === 'tutorial' ? lesson() : g.mode === 'practice' ? tools() : g.mode ===
      'lab' ? button('practice', '返回假人訓練') : '';
    // Tutorial steps may advance while a finger still owns a skill button.
    html('#abilities', actions.map(a => {
      const s = b[a];
      return `<button class="skill" data-do="skill-${a}" title="${names[a]} · CD ${s.cd}s" aria-label="${names[a]}"><kbd>${key(a)}</kbd>
        <i>${a==='attack'?symbols[a]:art(a,names[a])}</i><span>${names[a]}</span><small></small><b></b></button>`;
    }).join(''));
    hover = '';
    const mobile = useTouch(prefs.mode);
    for (const el of $('#abilities').children) {
      el.onmouseenter = mobile ? null : () => hover = el.dataset.do.slice(6);
      el.onmouseleave = mobile ? null : () => hover = '';
    }
  }
}

const fragments = new WeakMap();

function html(selector, value) {
  const el = $(selector);
  if (fragments.get(el) !== value) {
    fragments.set(el, value);
    el.innerHTML = value;
  }
}

function setText(element, value) {
  if (element.textContent !== value) element.textContent = value;
}

function hud() {
  const remaining = Math.ceil(b.round - g.t);
  const passive = b.powers[g.power];
  const next = Math.ceil(g.powerAt - g.t);
  const caption = g.powerAt >= b.round ? '本局已發動 ' + g.triggers + ' 次' : next + 's';
  const previous = g.lastPower == null ? '' : '上次新增 ' + g.lastPower +
    ({curse:' 項巡房',summon:' 輛救護車',disturb:' 次 SOS'}[g.power] || '');
  setText($('#timer-power'), passive ? passive.label + ' ' + caption +
    (previous && g.t < g.powerAt - passive.interval + 3 ? ' · +' + g.lastPower : '') : '');
  html('#power', passive ?
    `<div class="power ${next<=3?'ready':''}">${art(g.power)} <span>${passive.label}<br><small>${g.t<g.powerAt-passive.interval+2&&g.triggers?'已發動 · ':''}${caption}${previous ? '<br>'+previous : ''}</small></span></div>` :
    '');
  html('#score', g.chapter ? `<b>大王的簡報</b>　0${g.chapter} / 08` :
    `<b>${g.score.toString().padStart(4,'0')}</b>　${g.rank.join(' · ')}`);
  html('#time',
    `<b>${g.mode==='exam'||g.mode==='lab'?clock(remaining):g.chapter?clock(g.t):'∞'}</b> ${g.phantom?'幻影覺醒':g.phase||'冥界訓練場'}`
    );
  arena.classList.toggle('phantom', g.phantom);
  const load = board?.resource_load;
  $('#led').className = (load?.state || 'idle') + (g.chapter === 8 ? ' lit' : '');
  setText($('#load'), load ? `${lights[load.state]} · ${board.patients.length} 人` : '訓練模式');
  const q = board?.queue || [];
  const p = board?.patients.find(p => p.code === selected);
  const row = q.find(r => r.patient_id === p?.id) || q[0];
  const nextTask = board?.tasks.find(t => t.preempted_task && t.nurse && t.status !== 'done');
  const interrupted = board?.tasks.find(t => t.id === nextTask?.preempted_task);
  html('#assignment', interrupted && nextTask ?
    `<small>安全搶占 · ${nextTask.nurse}</small><p>#${interrupted.id} ${interrupted.kind} → #${nextTask.id} ${nextTask.kind} · ${nextTask.location}</p>` :
    '');
  if (g.mode === 'exam' && prefs.tips) {
    const regions = {};
    for (const [id, target] of Object.entries(g.targets)) {
      if (target.protected || g.deferred.includes(Number(id)) || g.active[id] || g.shields[id] > g.t || target.scored) continue;
      const [x, y] = target.pos;
      const area = y < 42 ? (x < 24 ? '' : x < 78 ? '診間' : '急救區') :
        y <= 56 ? '走廊' : x < 24 ? '入口' : x < 39 ? '檢傷區' : x >= 56 ? '留觀區' : '';
      if (area) regions[area] = (regions[area] || 0) + 1;
    }
    const options = Object.entries(regions).map(([k,n]) => k + ' ' + n).join('　');
    html('#context', options ? '<small>候診區外 · 可觸發危機</small><p>' + options + '</p>' : '');
  }
  const target = p && g.targets[p.id];
  let combat = '';
  if (target?.harvested) {
    combat = '<br>已收割 · 醫療照常進行';
  } else if (target) {
    const status = g.active[p.id] ? 'SOS ' + Math.ceil(g.active[p.id][1] - g.t) + 's' :
      g.shields[p.id] > g.t ? '保護 ' + Math.ceil(g.shields[p.id] - g.t) + 's' :
      g.deferred.includes(p.id) ? '等待交接' : target.protected;
    combat = ' · HP ' + (b.hp - (g.damage[p.id] || 0)) + '<br>' + status;
  }
  html('#details', (p ?
      `<p>${p.code} · ${patientStatus[p.status]} · 原 L${p.initial_level||0}${combat}</p>` :
      '') +
    (load && prefs.detail ?
      `<small>負載 ${load.score.toFixed(1)}%　候診 ${load.queue} 人</small><p>${Object.entries(load.resources).map(([k,v])=>({nurses:'護理',rooms:'診間',er:'急救',beds:'病床',trolleys:'推床'}[k]+' '+v.used+'/'+v.enabled)).join('　')}</p>` :
      '') +
    (row ? `<small>一般候診　 /　 L → P</small>` + (g.chapter ? q : [row, ...q.filter(r => r !== row)]).slice(0, g.chapter ? 4 : 3).map(
      r => {
        const person = board.patients.find(p => p.id === r.patient_id);
        return `<div class="queue">${person?.code||'—'}　L${person?.initial_level||'–'} → P${r.effective_priority}　${r.wait_seconds}s ${r.aging_boost?' ↑'+r.aging_boost:''}</div>`;
      }).join('') : ''));
  if (lastLog !== g.logs[0]?.[0]) {
    lastLog = g.logs[0]?.[0];
    $('#log').replaceChildren(...g.logs.filter(l => prefs.verbose || ['king', 'awaken', 'phase', 'score',
      'ambulance', 'bell'
    ].includes(l[2])).map(([, t, k, text]) => {
      const el = document.createElement('p');
      el.className = k;
      el.textContent = clock(t) + '　' + (k === 'bell' ? '♢ ' : '') + text;
      return el;
    }));
  }
  if (g.chapter) return;
  const elapsed = b.blink.duration - (g.buff.blink - g.t);
  const speed = !g.buff.blink ? '' : elapsed < 4/3 ? '幽冥加速' : '閃現疲勞';
  html('#energy',
    `<b>${Math.floor(g.ep)} / ${b.energy} EP</b>${g.touch && speed ? '<br>'+speed : ''}<progress max="${b.energy}" value="${g.ep}"></progress>
    <small>${Object.entries(g.buff).map(([k,v])=>(k==='blink'?speed:names[k]||{discount:'共鳴',speed:'加速'}[k])+' '+(v-g.t).toFixed(1)+'s').join(' · ')||'每秒 +'+b.regen+' EP'}</small>`
    );
  for (const el of $('#abilities').children) {
    const a = el.dataset.do.slice(6),
      cd = Math.max(0, g.cd[a] - g.t),
      cost = (b[a].cost || 0) * (g.buff.discount ? scenarios.discount : 1);
    el.style.setProperty('--cd', Math.min(100, cd / b[a].cd * 100) + '%');
    el.classList.toggle('unavailable', g.ep < cost);
    el.classList.toggle('active', !!g.buff[a] || (a === 'blink' && input.casting));
    setText(el.querySelector('small'), a === 'attack' ? '長按連擊' : cost + ' EP');
    setText(el.querySelector('b'), cd ? cd.toFixed(1) : '');
  }
  const controls = $('#controls');
  if (g.touch) {
    const target = g.targets[g.preview];
    const feedback = prefs.pop && g.effects.findLast(([,t,k]) =>
      g.t - t < .75 && ['hit','miss','protected'].includes(k));
    const result = !feedback ? '' : feedback[2] === 'hit' ? 'HIT −' + feedback[4] :
      (feedback[2] === 'miss' ? 'MISS · ' : '保護 · ') + feedback[4];
    const label = target ? (g.locked ? '鎖定 ' : '▼ ') + target.code +
      (g.decay < 1 ? ' ×' + g.decay : '') : '範圍內無目標';
    const blink = !input.destination ? '拖曳瞄準' : g.canBlink ? '放開閃現' : '無法閃現';
    setText(controls, input.casting ? blink + '\n拉回取消' : label + (result ? '\n' + result : ''));
  } else {
    const decay = g.decay < 1 ? key('attack') + ' 揮刀 · 連擊傷害 ×' + g.decay + ' · 換人命中可恢復' : '';
    setText(controls, input.casting ? '閃現 · 左鍵確認 / 右鍵取消' : decay || (prefs.tips ? help() : ''));
  }
}

function paint() {
  const last = g.effects.findLast(e => e[2] === 'attack');
  const sim = board?.simulation || {
    clock_ms: g.t * 1000,
    running: true,
    speed: 1
  };
  const aim = document.documentElement.classList.contains('touch') ? g.aim : input.aim;
  const controller = {
    visible: !g.chapter,
    from: g.pos,
    to: g.pos,
    move_ms: 0,
    direction: (g.locked ? g.locked[1][0] < g.locked[0][0] : aim[0] < g.pos[0]) ? 'west' : 'east',
    attack_event_id: last?.[0] || 0,
    attack_at: sim.clock_ms - (g.t - (last?.[1] || 0)) * 1000,
    attack_ms: last ? (last[4][2] + last[4][3]) * 1000 : 1
  };
  const dummies = () => Object.values(g.targets).map(t => ({
    code: t.code,
    id: t.code,
    location: 'A',
    stop_position: t.pos,
    simulated: true,
    posture: 'standing'
  }));
  const body = floor.querySelector('.grim-reaper');
  const paused = g.paused || !!g.brief?.ready;
  const dummyKey = g.mode + '-' + g.tools.count;
  if ((!board && floor.dataset.dummies !== dummyKey) || board !== prevBoard || (!body && !g.chapter) || (last &&
      last[0] > lastFx) || (board && board.paused !== paused)) {
    floor.dataset.dummies = dummyKey;
    prevBoard = board;
    if (board) {
      board.controller = controller;
      board.paused = paused;
    }
    renderer.update({
      staff: [],
      patients: board ? board.patients : dummies(),
      tasks: [],
      trolleys: [],
      corridor_bays: [22, 58, 73].map((x, i) => ({
        location: 'CP0' + (i + 1),
        point: [x, 52.5]
      })),
      ...board,
      online: true,
      demo: true,
      controller,
      simulation: {
        ...sim,
        running: !paused
      },
      clock_ms: board?.clock_ms || sim.clock_ms
    });
  } else if (body && !g.chapter) {
    if (prevBoard) Object.assign(prevBoard.controller, controller);
    if (body.style.left !== g.pos[0] + '%') body.style.left = g.pos[0] + '%';
    if (body.style.top !== g.pos[1] + '%') body.style.top = g.pos[1] + '%';
    if (body.dataset.direction !== controller.direction) body.dataset.direction = controller.direction;
  }
  if (selected && !renderer.casePosition(selected)) select('');
  if (!g.chapter && board && board.tasks) {
    const current = board.tasks.find(t => t.preempted_task && t.nurse);
    const name = current?.nurse || '';
    if (floor.dataset.assignment !== name) {
      floor.dataset.assignment = name;
      floor.querySelectorAll('.reassigned').forEach(el => el.classList.remove('reassigned'));
      if (name) floor.querySelector('[data-case-actor="' + name + '"]')?.classList.add('reassigned');
    }
  }
  const focusKey = g.chapter && [g.brief.index, g.brief.ready, g.brief.focus.code,
    g.brief.focus.task, g.brief.focus.nurse, g.brief.focus.doctor, g.brief.focus.trolley,
    g.brief.focus.resource].join('/');
  if (g.chapter && chapterPending !== focusKey) {
    chapterPending = focusKey;
    briefingFocus(selected);
  }
  let shaken = false;
  if (lastFx >= (g.logs[0]?.[0] || 0) && lastFx >= (g.effects.at(-1)?.[0] || 0)) return;
  for (const [seq, , kind, text] of [...g.effects, ...g.logs].sort((a,b)=>a[0]-b[0])) {
    if (seq <= lastFx) continue;
    audio(kind);
    if (['ambulance', 'bell', 'crisis'].includes(kind)) hint(text);
    if (kind === 'awaken') remark(text, 'smug');
    if (kind === 'king' && g.t - lastRemark > 5) remark(text);
    if (kind === 'passive' && g.t - lastRemark > 5) {
      remark(dialogue.triggers[g.power], 'smug');
    }
    if (kind === 'awaken' && prefs.effects) arena.animate([{
      filter: 'brightness(1.55)'
    }, {
      filter: 'none'
    }], 1200);
    if (kind === 'hit' && prefs.shake && !shaken) {
      shaken = true;
      $('#viewport').animate([{
        translate: '-2px'
      }, {
        translate: '2px'
      }, {
        translate: '0'
      }], 130);
    }
  }
  lastFx = Math.max(lastFx, ...g.logs.map(e => e[0]), ...g.effects.map(e => e[0]));
}

function receive(data) {
  if (!data.mode && data.comparison) {
    if (g?.ended && data.id === g.id) {
      g.comparison = data.comparison;
      if (reportEntry?.id === data.id) {
        reportEntry.comparison = data.comparison;
        save('records', records);
        const current = panel.querySelector('.impact');
        if (current) {
          const expanded = current.querySelector('details').open;
          current.outerHTML = hospitalPage(reportEntry, lights, false);
          panel.querySelector('.impact details').open = expanded;
        }
      }
    }
    return;
  }
  if (data.balance) {
    ({
      balance: b,
      story,
      scenarios,
      dialogue
    } = data);
    connected = true;
    $('#connection').hidden = true;
    return;
  }
  if (data.mode === 'menu') {
    if (g || pending) {
      panel.close();
      input.clear();
      g = null;
      pending = false;
      board = null;
      renderer.update({
        online: false
      });
      home.hidden = false;
      arena.hidden = true;
    }
    if (data.error && !panel.open) open('無法繼續', data.error + button('home', '返回主選單'));
    if (showExam) {
      showExam = false;
      exam();
    }
    $('#best').textContent = '個人最佳　' + best().toString().padStart(4, '0');
    return;
  }
  if (g?.id !== data.id || g.mode !== data.mode) {
    input.clear();
    pending = false;
    arena.classList.remove('expanded');
    $('#stats-toggle').setAttribute('aria-expanded','false');
    context = '';
    clearTimeout(endTimer);
    $('#finale').hidden = true;
    $('#line').replaceChildren();
    $('#timeskip')?.remove();
    lastRemark = -Infinity;
    // A restored tab receives recent history with its first full snapshot.
    lastFx = data.t > 0 ? Math.max(data.logs?.[0]?.[0] || 0, data.effects?.at(-1)?.[0] || 0) : 0;
    lastLog = -1;
    prevBoard = null;
    board = null;
    selected = '';
    chapterPending = false;
    $('#unfollow').hidden = true;
    document.querySelectorAll('.lit').forEach(el => el.classList.remove('lit'));
    renderer.setCase('', new Set(), 'overview');
    home.hidden = true;
    arena.hidden = false;
    $('aside').scrollTop = 0;
    $('#toast').hidden = true;
  }
  if (data.board || !board) {
    board = data.board;
    const occupied = new Set(board?.patients.map(p => p.location));
    for (const el of floor.querySelectorAll('[data-slot]')) el.classList.toggle('occupied', occupied.has(el.dataset
      .slot));
  }
  if (data.lesson && data.step !== g?.step) input.clear();
  const resumed = !g || g.id !== data.id;
  data.logs ??= g?.logs || [];
  data.targets ??= g?.targets || {};
  data.stats ??= g?.stats || {};
  g = data;
  input.confirmTouch();
  if (resumed && !g.chapter && !g.ended && g.touch !== useTouch(prefs.mode)) {
    send('touch', null, useTouch(prefs.mode));
  }
  if (g.mode === 'exam') power = g.power;
  if (resumed && g.mode === 'exam' && g.t < 3) remark(dialogue.opening);
  if (resumed && g.paused && !panel.open && !pending) menu();
  if (g.ended) {
    if (!['summary', 'ending'].includes(page) && !pending) finish();
    return;
  }
  const now = performance.now();
  const changed = !context || context.split('-')[1] !== String(g.step);
  sidebar();
  if (changed || data.board || (!g.paused && !g.chapter && now - lastHud > 110) || lastLog !== g.logs[0]?.[0]) {
    hud();
    lastHud = now;
  }
  paint();
  if (g.chapter && auto && !g.paused && !panel.open && !pending && g.brief.ready && autoAt && performance.now() >=
    autoAt) handlers.next();
}

function connect() {
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/play');
  ws.onmessage = e => receive(JSON.parse(e.data));
  ws.onclose = e => {
    pending = false;
    connected = false;
    input.clear();
    $('#connection').hidden = false;
    const reason = {4001:'工作階段已失效，請重新整理',4013:'伺服器忙碌，請稍後重新整理',4008:'閒置逾時，請重新整理',4009:'輸入超過限制，請重新整理'}[e.code];
    if (reason) {
      $('#connection').textContent = reason;
      return;
    }
    $('#connection').textContent = '正在重新連線 · 請只開啟一個遊戲分頁';
    setTimeout(connect, 700);
  };
}
let lastDraw = 0,
  frames = 0,
  since = performance.now();

function frame(now) {
  if (g && !g.ended && !g.paused && now - lastDraw > (prefs.smooth ? 30 : 65)) {
    draw(g, b, prefs, input, hover, board);
    lastDraw = now;
  }
  frames++;
  if (now - since >= 1000) {
    $('#fps').textContent = Math.round(frames * 1000 / (now - since)) + ' FPS';
    since = now;
    frames = 0;
  }
  requestAnimationFrame(frame);
}
apply();
connect();
requestAnimationFrame(frame);
