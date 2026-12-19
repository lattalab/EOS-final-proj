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
  master: 60,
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
let prefs = {
  ...initial,
  ...read('settings', {})
};
if (validate(prefs.keys)) prefs.keys = defaults;
let records = read('records', []);
const best = () => Math.max(read('best', 0), ...records.map(r => r.score));
const panel = $('#panel'),
  floor = $('#floor'),
  renderer = createFloor(),
  draw = overlay(floor),
  audio = sound(() => prefs);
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
let prevBoard, lastHud = 0,
  lastLog = -1;
let toastTimer, page = '',
  pending = false,
  connected = false,
  chapterPending = false;
const button = (action, label, style = '') => `<button class="${style}" data-do="${action}">${label}</button>`;
const key = a => keyLabel(prefs.keys[a]);
const clock = n => [Math.floor(Math.max(0, n) / 60), Math.floor(Math.max(0, n) % 60)].map(x => String(x).padStart(
  2, '0')).join(':');
const input = inputSystem(floor, () => prefs, () => !!(g && !g.ended && !g.chapter && !g.paused && !panel.open && !
    pending && connected),
  send, select, menu, hint);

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

function select(code) {
  if (panel.open || !g) return;
  selected = code;
  renderer.setCase(code, new Set([code]), code ? 'follow' : 'overview');
  $('#unfollow').hidden = !code;
  $('#unfollow').textContent = '追蹤 ' + code + '　× 全景';
}

function open(title, html, type = 'other') {
  input.clear();
  page = type;
  if (g && !g.ended) send('pause', null, true);
  panel.innerHTML = `<small>ER　COMMAND　 /　 冥界考核局</small><h2>${title}</h2>${html}`;
  if (!panel.open) panel.showModal();
}

function back() {
  if (g?.ended) return;
  input.clear();
  panel.close();
  page = '';
  if (g) send('pause', null, false);
}

function start(mode, chapter = 0, seed = null) {
  if (!connected || pending) return;
  input.clear();
  panel.close();
  page = '';
  pending = true;
  ws.send(JSON.stringify({
    action: 'start',
    mode,
    chapter,
    seed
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
const help = () => `左鍵追蹤人物 · 右鍵移動 · 滑鼠瞄準 · ${key('attack')} 揮刀（可長按） · Esc 選單`;

function apply() {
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
      ['pop', '浮動印記與分數'],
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
  open('遊戲設定', `<div class="prefs"><section><h3>操作</h3><p>${help()}</p>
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

function report(s) {
  const t = s.stats;
  return `<div class="summary"><b>${s.rank.join(' · ')}</b><strong>${s.score} 分</strong></div>
    <p>最高紀錄 ${best()}　${s.record?'✦ 新紀錄':''}　 Seed ${s.seed}</p>
    <table><tr><th>原分級</th><th>挑戰數</th><th>基礎</th><th>額外</th></tr>${b.levels.map((_,i)=>{
      const a=Object.values(s.points).filter(p=>p.level===i+1);
      return `<tr><td>L${i+1}</td><td>${a.length}</td><td>${a.reduce((n,p)=>n+p.base,0)}</td><td>${a.reduce((n,p)=>n+p.bonus,0)}</td></tr>`;
    }).join('')}</table>
    <p>挑戰達成 ${s.outcomes.filter(a=>a[2]==='bonus').length} · 及時評估 ${s.outcomes.filter(a=>a[2]==='assessed').length}</p>
    <p>${actions.map(a=>names[a]+' × '+s.used[a]).join('　')}</p>
    <h3>醫院統計</h3><p>到院 ${t.arrivals} · 看診完成 ${t.visits} · 救護車 ${t.ambulance} · 按鈴 ${t.bell} · 留觀事件 ${t.ward}<br>
    搶占 ${t.preempt} · 恢復 ${t.resume} · Aging ${t.aging} · 最高負載 ${lights[t.light]} / ${t.peak.toFixed(1)}%</p>`;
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
    seed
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
      seed,
      record: score > best() || !records.length,
      date: new Date().toLocaleString('zh-TW')
    };
    records = [entry, ...records].slice(0, 100);
    save('records', records);
    save('best', best());
  }
  open('考核結算', report(entry) + button('begin', '再考一次', 'prime') + button('home', '返回主選單'), 'summary');
}

function history() {
  open('歷史成績', `<p>個人最佳　${best()} 分</p>` + (records.length ? records.map((s, i) =>
      button('record-' + i, `${s.date}　${s.rank[0]}　${s.score} 分　#${s.seed}`, 'row')).join('') :
    '<p>尚未完成考核。</p>') + button('back', '返回'));
}

function chapters() {
  open('死神大王的簡報', story.map(([title], i) => button('chapter-' + (i + 1), `0${i+1}　${title}`, 'row')).join('') +
    button('playAll', '自動播放', 'prime') + button('back', '返回'));
}

function exam() {
  open('初級死神，準備好了嗎？', `<p>「我只給你三分鐘。標記候診的靈魂，趁醫院忙碌時發起挑戰。最後三十秒，我會解開你的枷鎖。」</p>
    <p>${help()}<br>${actions.slice(1).map(a=>key(a)+' '+names[a]).join('　')}</p>
    <label>固定 Seed（留白隨機）<input id="seed" type="number" min="1" max="2147483647"></label>
    ${button('begin','開始 180 秒考核','prime')}${button('tutorial','先看教學')}${button('back','返回')}`);
}
const handlers = {
  exam,
  settings,
  back,
  history,
  menu,
  home: leave,
  overview: () => select(''),
  begin: () => {
    const field = $('#seed');
    if (!field || field.reportValidity()) start('exam', 0, field?.value ? Number(field.value) : null);
  },
  training: () => open('冥界訓練場', '<p>假人可以反覆練習，不計入正式成績。</p>' + button('tutorial', '引導式教學', 'prime') + button(
    'practice', '自由訓練') + button('back', '返回')),
  tutorial: () => start('tutorial'),
  practice: () => start('practice'),
  skip: () => {
    input.clear();
    send('skip');
  },
  about: () => open('關於專題',
    '<p>ER Command: Reaper’s Challenge</p><p>EOS 期末專題的單人延伸遊戲。C Core 管理醫院排程與資源，Python 負責考核規則，瀏覽器呈現模擬。印記、挑戰與分數均屬虛構，與實際醫療結果無關。</p>' +
    button('back', '返回')),
  brief: chapters,
  playAll: () => {
    auto = true;
    start('story', 1);
  },
  next: () => g.chapter === 8 ? leave() : start('story', g.chapter + 1),
  prev: () => start('story', Math.max(1, g.chapter - 1)),
  replay: () => start('story', g.chapter),
  auto: () => {
    auto = !auto;
    context = '';
  },
  restart: () => open('重新考核？', '<p>本局進度將清除。</p>' + button('back','取消並繼續') + button('begin','確定重新考核','prime')),
  exit: () => g.mode === 'exam' && prefs.confirm ?
    open('退出考核？', '<p>未完成的成績不會保存。</p>' + button('back', '繼續考核', 'prime') + button('home', '確定退出')) :
    leave(),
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
  else if (op === 'record') open('成績明細', report(records[arg]) + button('history', '返回歷史成績'));
  else if (op === 'chapter') start('story', Number(arg));
  else if (op === 'skill') {
    input.use(arg);
    if (arg === 'attack') send('release');
  } else if (op === 'tool') send('tool', arg);
  else if (op === 'lesson') send(arg);
  else handlers[action]?.();
});
document.addEventListener('input', e => {
  const el = e.target,
    k = el.dataset.pref,
    tool = el.dataset.tool;
  const value = el.type === 'checkbox' ? el.checked : Number(el.value);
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
  const prompts = [
    '在主走廊按右鍵，走向左邊的假人。',
    `游標瞄準假人，按 ${key('attack')} 揮刀。長按可在冷卻後連擊。`,
    `普通命中附加印記。再按 ${key('attack')} 命中同一假人，集滿兩層觸發挑戰。`,
    `按 ${key('sweep')}，向周圍釋放一層印記。`,
    `按 ${key('empower')}。下一次有效普攻多一層印記，八秒內有效。`,
    `游標移向走廊遠端，按 ${key('blink')} 閃現${prefs.normal?'，再按左鍵確認':''}。短暫加速會逐漸消退。`,
    `按 ${key('zone')} 開啟領域，攻速與範圍提升，試試長按 ${key('attack')}。`,
    '技能消耗 EP，每秒恢復 3。下方按鈕的遮罩顯示冷卻秒數。' + button('lesson-energy', '了解 EP 與 CD'),
    '最後 30 秒能穿牆移動及閃現。' + button('lesson-phantom', '體驗幻影覺醒'),
    '正式考核限時三分鐘。達標先得基礎分，15 秒內未完成評估再得額外分。每人各一次。' + button('lesson-finish', '完成，進入自由訓練')
  ];
  return `<small>引導教學　${g.step+1} / 10</small><p>${prompts[g.step]}</p>` + button('skip', '跳過教學');
}

function tools() {
  const t = g.tools;
  const toggle = (k, n) => `<label>${n}<input type="checkbox" data-tool="${k}" ${t[k]?'checked':''}></label>`;
  const select = (k, n, min) =>
    `<label>${n}<select data-tool="${k}">${[1,2,3,4,5].filter(v=>v>=min).map(v=>`<option ${t[k]===v?'selected':''}>${v}</option>`).join('')}</select></label>`;
  return '<small>自由訓練　 /　 ∞</small>' + toggle('infinite', '無限 EP') + toggle('instant', '無技能 CD') +
    toggle('unlimited', '不限領域次數') + toggle('phantom', '幻影覺醒') + select('count', '假人數量', 1) + select('threshold',
      '印記門檻', 2) +
    button('tool-resetEP', '補滿 EP') + button('tool-resetCD', '重置 CD') + button('tool-resetMarks', '清除印記') + button(
      'tool-defaults', '恢復預設');
}

function sidebar() {
  const version = [g.mode, g.step, g.chapter, auto, JSON.stringify(g.tools)].join('-');
  if (context === version) return;
  context = version;
  $('#tray').hidden = !!g.chapter;
  $('#storybar').hidden = !g.chapter;
  if (g.chapter) {
    const [title, voice, info] = story[g.chapter - 1];
    $('#context').innerHTML =
      `<small>CHAPTER　0${g.chapter}</small><h3>${title}</h3><p class="voice">「${voice}」</p><p>${info}</p>`;
    $('#storybar').innerHTML = button('prev', '上一章') + button('replay', '重播') + button('next', g.chapter === 8 ?
        '結束' : '下一章', 'prime') +
      button('brief', '章節選擇') + button('auto', auto ? '自動播放 ✓' : '自動播放') +
      `<select aria-label="簡報速度" id="speed">${[1,2,4].map(n=>`<option value="${n}" ${board.simulation.speed===n?'selected':''}>${n}×</option>`).join('')}</select>` +
      button('home', '跳過簡報') + button('exit', '退出');
  } else {
    $('#context').innerHTML = g.mode === 'tutorial' ? lesson() : g.mode === 'practice' ? tools() : '';
    $('#abilities').innerHTML = actions.map(a => {
      const s = b[a];
      return `<button class="skill" data-do="skill-${a}" title="${names[a]} · CD ${s.cd}s"><kbd>${key(a)}</kbd>
        <i>${symbols[a]}</i><span>${names[a]}</span><small></small><b></b></button>`;
    }).join('');
    for (const el of $('#abilities').children) {
      el.onmouseenter = () => hover = el.dataset.do.slice(6);
      el.onmouseleave = () => hover = '';
    }
  }
}

function hud() {
  const remaining = Math.ceil(b.round - g.t);
  $('#score').innerHTML = g.chapter ? `<b>大王的簡報</b>　0${g.chapter} / 08` :
    `<b>${g.score.toString().padStart(4,'0')}</b>　${g.rank.join(' · ')}`;
  $('#time').innerHTML =
    `<b>${g.mode==='exam'?clock(remaining):g.chapter?clock(g.t):'∞'}</b> ${g.phantom?'幻影覺醒':g.phase||'冥界訓練場'}`;
  arena.classList.toggle('phantom', g.phantom);
  const load = board?.resource_load;
  $('#led').className = load?.state || 'idle';
  $('#load').textContent = load ? `${lights[load.state]} · ${board.patients.length} 人` : '訓練模式';
  const q = board?.queue || [];
  const p = board?.patients.find(p => p.code === selected);
  const row = q.find(r => r.patient_id === p?.id) || q[0];
  $('#details').innerHTML = (p ?
      `<p>${p.code} · ${patientStatus[p.status]} · 原 L${p.initial_level||'待定'}${g.targets[p.id]?' · '+(g.marks[p.id]||0)+'/'+g.targets[p.id].limit:''}</p>` :
      '') +
    (load && prefs.detail ?
      `<small>負載 ${load.score.toFixed(1)}%　候診 ${load.queue} 人</small><p>${Object.entries(load.resources).map(([k,v])=>({nurses:'護理',rooms:'診間',er:'急救',beds:'病床',trolleys:'推床'}[k]+' '+v.used+'/'+v.enabled)).join('　')}</p>` :
      '') +
    (row ? `<small>一般候診　 /　 L → P</small>` + [row, ...q.filter(r => r !== row)].slice(0, g.chapter ? 4 : 3).map(
      r => {
        const person = board.patients.find(p => p.id === r.patient_id);
        return `<div class="queue">${person?.code||'—'}　L${person?.initial_level||'–'} → P${r.effective_priority}　${r.wait_seconds}s ${r.aging_boost?' ↑'+r.aging_boost:''}</div>`;
      }).join('') : '');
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
  $('#energy').innerHTML =
    `<b>${Math.floor(g.ep)} / ${b.energy} EP</b><progress max="${b.energy}" value="${g.ep}"></progress>
    <small>${Object.entries(g.buff).map(([k,v])=>(names[k]||{discount:'共鳴',speed:'加速'}[k])+' '+(v-g.t).toFixed(1)+'s').join(' · ')||'每秒 +'+b.regen+' EP'}</small>`;
  for (const el of $('#abilities').children) {
    const a = el.dataset.do.slice(6),
      cd = Math.max(0, g.cd[a] - g.t),
      cost = (b[a].cost || 0) * (g.buff.discount ? scenarios.discount : 1);
    const count = a === 'zone' && !g.tools.unlimited ? b.zone.limit - g.used.zone : null;
    el.style.setProperty('--cd', Math.min(100, cd / b[a].cd * 100) + '%');
    el.classList.toggle('unavailable', g.ep < cost || count === 0);
    el.classList.toggle('active', !!g.buff[a] || (a === 'blink' && input.casting));
    el.querySelector('small').textContent = a === 'attack' ? '長按連擊' : cost + ' EP' + (count === null ? '' : ' · ' +
      count + '次');
    el.querySelector('b').textContent = cd ? cd.toFixed(1) : '';
  }
  $('#controls').textContent = input.casting ? '閃現 · 左鍵確認 / 右鍵取消' : prefs.tips ? help() : '';
}

function paint() {
  const last = g.effects.findLast(e => e[2] === 'attack');
  const sim = board?.simulation || {
    clock_ms: g.t * 1000,
    running: true,
    speed: 1
  };
  const controller = {
    visible: !g.chapter,
    from: g.pos,
    to: g.pos,
    move_ms: 0,
    direction: (g.locked ? g.locked[1][0] < g.locked[0][0] : input.aim[0] < g.pos[0]) ? 'west' : 'east',
    attack_event_id: last?.[0] || 0,
    attack_at: sim.clock_ms - (g.t - (last?.[1] || 0)) * 1000,
    attack_ms: last ? (last[4][2] + last[4][3]) * 1000 : 1
  };
  const dummies = board ? [] : Object.values(g.targets).map(t => ({
    code: t.code,
    id: t.code,
    location: 'A',
    stop_position: t.pos,
    simulated: true,
    posture: 'standing'
  }));
  const body = $('.grim-reaper');
  const dummyKey = g.mode + '-' + g.tools.count;
  if ((!board && floor.dataset.dummies !== dummyKey) || board !== prevBoard || (!body && !g.chapter) || (last && last[0] > lastFx) || (board && board.paused !== g.paused)) {
    floor.dataset.dummies = dummyKey;
    prevBoard = board;
    if (board) {
      board.controller = controller;
      board.paused = g.paused;
    }
    renderer.update({
      staff: [],
      patients: dummies,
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
        running: !g.paused
      },
      clock_ms: board?.clock_ms || sim.clock_ms
    });
  } else if (body && !g.chapter) {
    if (prevBoard) Object.assign(prevBoard.controller, controller);
    body.style.left = g.pos[0] + '%';
    body.style.top = g.pos[1] + '%';
    body.dataset.direction = controller.direction;
  }
  if (selected && !renderer.casePosition(selected)) select('');
  if (g.chapter && prefs.focus && !chapterPending && (g.chapter !== 5 || g.t > 1.3)) {
    const target = board.presentation.result.patient_code || board.patients.find(p => p.location.startsWith(story[g
      .chapter - 1][3]))?.code;
    if (target && g.chapter !== 8 && renderer.casePosition(target)) {
      select(target);
      chapterPending = true;
    }
  }
  for (const [seq, , kind, text] of [...g.logs, ...g.effects]) {
    if (seq <= lastFx) continue;
    audio(kind);
    if (['king', 'awaken', 'ambulance', 'bell', 'crisis'].includes(kind)) hint(text);
    if (kind === 'awaken' && prefs.effects) arena.animate([{
      filter: 'brightness(1.55)'
    }, {
      filter: 'none'
    }], 1200);
    if (kind === 'hit' && prefs.shake) $('#viewport').animate([{
      translate: '-2px'
    }, {
      translate: '2px'
    }, {
      translate: '0'
    }], 130);
  }
  lastFx = Math.max(lastFx, ...g.logs.map(e => e[0]), ...g.effects.map(e => e[0]));
}

function receive(data) {
  if (data.balance) {
    ({
      balance: b,
      story,
      scenarios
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
    $('#best').textContent = '個人最佳　' + best().toString().padStart(4, '0');
    return;
  }
  if (g?.id !== data.id || g.mode !== data.mode) {
    input.clear();
    pending = false;
    context = '';
    lastFx = 0;
    lastLog = -1;
    prevBoard = null;
    board = null;
    selected = '';
    chapterPending = false;
    $('#unfollow').hidden = true;
    renderer.setCase('', new Set(), 'overview');
    home.hidden = true;
    arena.hidden = false;
    $('aside').scrollTop = 0;
    $('#toast').hidden = true;
  }
  if (data.board || !board) {
    board = data.board;
    const occupied = new Set(board?.patients.map(p => p.location));
    for (const el of floor.querySelectorAll('[data-slot]')) el.classList.toggle('occupied', occupied.has(el.dataset.slot));
  }
  const resumed = !g || g.id !== data.id;
  g = data;
  if (resumed && g.paused && !panel.open && !pending) menu();
  if (g.ended) {
    if (page !== 'summary' && !pending) summary();
    return;
  }
  const now = performance.now();
  const changed = !context || context.split('-')[1] !== String(g.step);
  sidebar();
  if (changed || data.board || now - lastHud > 110 || lastLog !== g.logs[0]?.[0]) {
    hud();
    lastHud = now;
  }
  paint();
  if (g.chapter && auto && !g.paused && !panel.open && !pending && g.t >= scenarios.chapterSeconds) handlers.next();
}

function connect() {
  ws = new WebSocket('ws://' + location.host + '/play');
  ws.onmessage = e => receive(JSON.parse(e.data));
  ws.onclose = () => {
    pending = false;
    connected = false;
    input.clear();
    $('#connection').hidden = false;
    $('#connection').textContent = '正在重新連線 · 請只開啟一個遊戲分頁';
    setTimeout(connect, 700);
  };
}
let lastDraw = 0,
  frames = 0,
  since = performance.now();

function frame(now) {
  if (g && !g.ended && now - lastDraw > 30) {
    draw(g, b, prefs, input, hover);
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
