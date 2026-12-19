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
  const line = error || (ready ? chapter.steps[index][1] : '正在等候醫院的實際進度…');
  const end = index === chapter.steps.length - 1;
  const detail = [focus.nurse, focus.code, focus.task ? '#' + focus.task : '',
    patientStatus[focus.stage] || taskStatus[focus.stage] || focus.stage,
    focus.remaining > 0 ? '剩餘 ' + (focus.remaining / 1000).toFixed(1) + ' 秒' : ''
  ].filter(Boolean).join(' · ');
  const side = `<small>CHAPTER 0${g.chapter}　/　${index+1} · ${chapter.steps.length}</small>
    <h3>${chapter.title}</h3>${quote(line, index%2?'smug':'laughing')}
    <small>${detail}</small><p>${seek>index?'正在還原前一步':ready?'已停在此步 · 按下一步繼續':'觀察中 · 可切換速度'}</p>`;
  const next = ready ? button('next', end ? (g.chapter === 8 ? '前往考核' : '下一章') : '下一步', 'prime') :
    '<button disabled>觀察中</button>';
  const controls = button('prev', index ? '上一步' : '上一章') + button('replay', '重播本步') + next +
    button('skipChapter', '跳過本章') + button('brief', '章節選擇') + button('auto', auto ? '自動 ✓' : '自動') +
    `<select aria-label="簡報速度" id="speed">${[1,2,4].map(n=>`<option value="${n}" ${speed===n?'selected':''}>${n}×</option>`).join('')}</select>` +
    button('home', '退出');
  return {
    side,
    controls,
    line
  };
}

export function highlight(g, board, floor, renderer, follow) {
  const f = g.brief.focus;
  const task = board.tasks.find(t => t.id === f.task || t.patient === f.code);
  const people = [f.code, f.nurse, task?.nurse, task?.patient, task?.trolley].filter(Boolean);
  const actor = people.find(id => renderer.casePosition(id)) || '';
  const links = new Set([...people, f.resource, task?.destination, task?.location].filter(Boolean));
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
  if (!task || !task.nurse || !task.approach?.length) return;
  const points = task.approach.filter(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite));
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
