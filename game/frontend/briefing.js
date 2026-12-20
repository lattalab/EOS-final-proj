import {
  patientStatus,
  taskStatus
} from '/eos/shared.js';

export function lessonHTML(g, chapters, speed, button, quote, auto) {
  const chapter = chapters[g.chapter - 1];
  const {
    index,
    ready,
    focus,
    error,
    seek
  } = g.brief;
  const step = chapter.steps[index];
  const skip = step.mode === 'time_skip';
  const kind = step.condition.split(':')[0];
  const cue = {
    priority: '盯著同一位 L5 病患，看等待時間和 P 值如何改變。',
    called: '看看哪位候診病患會先被叫號。',
    preempt: '看空推床停在哪裡，再看原護理師前往 SOS 現場。',
    resume: '看停放點的推床，等原任務重新派工。',
    er_departing: '先快轉等待時間。留意兩張急救床，哪一位會先完成急救？',
    er_reassigned: '看原病患離床的那一刻，接著追蹤候床者的預留床位。',
    handoff: '留意到床的病患、推床和交接人員。',
    review: '注意留觀床旁的病患與接到複診任務的醫師。'
  }[kind] || [
    '', '跟著病患走，留意他的所在區域與醫療狀態。', '比較候診隊列的等級和叫號順序。',
    '注意這位久候病患的優先權。', '看標記的任務編號、護理師和空推床。',
    '從救護車入口跟著同一位病患，觀察接駁與醫療團隊。',
    '留意急救床與等待轉送的病患。', '看留觀區的病患，留意前來巡房或評估的護理師。',
    '看全院負載燈號和忙碌中的醫護人員。'
  ][g.chapter];
  const line = error || (ready ? step.dialogue : cue);
  const end = index === chapter.steps.length - 1;
  const detail = [g.brief.mode === "time_skip" && ready ? g.brief.seconds + " 秒後" : "", focus.nurse, focus.doctor, focus.code, focus.trolley,
    focus.resource !== 'led' && focus.resource,
    focus.interrupted && focus.interrupted !== focus.task ? '原任務 #' + focus.interrupted : '',
    focus.prior && '原負責 #' + focus.prior, focus.queue?.join(' → '), focus.task ? '#' + focus.task : '',
    patientStatus[focus.stage] || taskStatus[focus.stage] || focus.stage,
    focus.remaining > 0 ? '剩餘 ' + (focus.remaining / 1000).toFixed(1) + ' 秒' : ''
  ].filter(Boolean).join(' · ');
  const side = `<small>CHAPTER 0${g.chapter}　/　${index+1} · ${chapter.steps.length}</small>
    <h3>${chapter.title}</h3>
    <small>${detail}</small><p>${seek>index?'正在還原前一步':ready?'已停在此步 · 點對話顯示全文':skip?'正在推進醫院模擬':step.mode==='fast_forward'?'加速觀察中':'觀察中 · 可切換速度'}</p>`;
  const next = ready ? button('next', end ? (g.chapter === 8 ? '前往考核' : '下一章') : '下一步', 'prime') :
    '<button disabled>觀察中</button>';
  const actors = [focus.code, focus.nurse, focus.doctor, focus.trolley, focus.resource !== 'led' && focus.resource].filter(Boolean);
  const speech = quote(line, !index ? 'king' : error || skip ? 'smug' : 'laughing');
  const controls = button('prev', index ? '上一步' : '上一章') + button('replay', '重播本步') + next +
    button('skipChapter', '跳過本章') + button('brief', '章節選擇') + button('auto', auto ? '自動 ✓' : '自動') +
    `<select aria-label="簡報速度" id="speed">${[1,2,4].map(n=>`<option value="${n}" ${speed===n?'selected':''}>${n}×</option>`).join('')}</select>` +
    button('home', '退出');
  return {
    side,
    controls: speech.replace('</small>', actors.length ? '　·　' + actors.join(' / ') + '</small>' : '</small>') + '<nav>' + controls + '</nav>'
  };
}

export function highlight(g, board, floor, renderer, follow) {
  const f = g.brief.focus;
  const task = board.tasks.find(t => t.id === f.task);
  const people = [f.code, f.nurse, f.doctor, f.trolley, task?.nurse, task?.patient, task?.trolley].filter(Boolean);
  const original = board.tasks.find(t => t.id === f.interrupted);
  if (original && original !== task) people.push(...[original.nurse, original.trolley].filter(Boolean));
  const actor = g.chapter !== 8 && g.brief.index && people.find(id => renderer.casePosition(id)) || '';
  const links = new Set([...people, ...(f.beds || []), f.resource, task?.destination, task?.location].filter(Boolean));
  renderer.setCase(actor, links, follow && actor ? 'follow' : 'overview');
  for (const el of floor.querySelectorAll('[data-slot]')) {
    el.classList.toggle('lit', links.has(el.dataset.slot));
  }
  document.querySelector('#led').classList.toggle('lit', g.chapter === 8);
  return actor;
}

// The two endpoints belong to the same active Core task. Only real route
// points from the Core are drawn between them.
export function routeHint(canvas, board, focus) {
  const task = board.tasks.find(t => t.id === focus?.task);
  if (!task || !task.nurse) return;
  const path = task.status === 'picked_up' ? task.loaded_path :
    task.status === 'parking_cart' ? task.parking_path :
    ['resuming', 'en_route'].includes(task.status) ? task.approach : null;
  if (!path) return;
  const points = path.filter(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite));
  if (points.length < 2) return;
  canvas.save();
  canvas.setLineDash([8, 6]);
  canvas.strokeStyle = '#ffd569';
  canvas.lineWidth = 4;
  canvas.beginPath();
  points.forEach(([x, y], i) => i ? canvas.lineTo(x * 16, y * 10) : canvas.moveTo(x * 16, y * 10));
  canvas.stroke();
  canvas.restore();
}
