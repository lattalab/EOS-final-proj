// Each captured pointer owns exactly one control. The engine owns timing and range.
export function touchControls(input, state, enabled, send, hint) {
  const stick = document.querySelector('#stick');
  const abilities = document.querySelector('#abilities');
  const active = new Map();
  let vector = [0, 0], offset = null;
  const touch = () => document.documentElement.classList.contains('touch');
  const owns = name => [...active.values()].some(a => a.name === name);
  function target([x,y]) {
    const {g} = state();
    return [g.pos[0] + x / 1.6, g.pos[1] + y];
  }
  let pending = false, timeout;
  const same = (a,b) => a === b || (a && b && a[0] === b[0] && a[1] === b[1]);
  function preview() {
    const point = offset && target(offset);
    if (same(point, input.destination)) return;
    input.destination = point;
    send('landing', point);
  }
  function clearBlink() {
    clearTimeout(timeout);
    pending = input.casting = false;
    if (input.destination) send('landing');
    offset = input.destination = null;
  }
  // A fast flick may end before the corrected landing arrives. Never submit
  // raw screen coordinates, or a preview from a previous drag.
  input.confirmTouch = () => {
    if (!pending) return;
    const {g} = state();
    if (!enabled() || !touch()) return clearBlink();
    if (!same(g.landingAim, input.destination)) return;
    if (g.canBlink) send('confirmBlink', g.landing);
    else hint('無法閃現 · 檢查落點、冷卻或 EP');
    clearBlink();
  };
  function move(e) {
    const a = active.get(e.pointerId);
    if (!a || !enabled()) return;
    const x = e.clientX - a.x, y = e.clientY - a.y;
    if (x === a.dx && y === a.dy) return;
    a.dx = x;
    a.dy = y;
    const length = Math.hypot(x, y);
    if (a.name === 'stick') {
      const radius = stick.clientWidth * .34;
      const next = length < 6 ? [0,0] : [x,y].map(v => v / Math.max(radius, length));
      if (same(vector, next)) return;
      vector = next;
      stick.firstElementChild.style.translate = vector.map(v => v * radius + 'px').join(' ');
      send('stick', vector);
    } else if (a.name === 'blink') {
      const reach = state().b.blink.range;
      offset = length < 12 ? null : [x,y].map(v => v * reach / Math.max(56,length));
      if (offset) a.dragged = true;
      preview();
      a.element.classList.toggle('cancel', !offset);
    }
  }
  function down(e) {
    if (!touch() || !enabled() || e.button !== 0) return;
    const el = e.target.closest('button');
    if (!el) return;
    e.preventDefault();
    const name = el === stick ? 'stick' : el.dataset.do.slice(6);
    if (owns(name) || (name === 'blink' && pending)) return;
    el.setPointerCapture(e.pointerId);
    const rect = el.getBoundingClientRect();
    active.set(e.pointerId, {name, start:e.timeStamp, element:el, x: name === 'stick' ? rect.x + rect.width / 2 : e.clientX,
      y: name === 'stick' ? rect.y + rect.height / 2 : e.clientY});
    if (name === 'attack') {
      send('attack');
    } else if (name === 'blink') {
      input.casting = true;
      hint('拖曳閃現 · 綠色可施放 · 拉回取消');
      move(e);
    } else if (name === 'stick') move(e);
    else send(name, input.aim);
  }
  function end(e) {
    const a = active.get(e.pointerId);
    if (!a) return;
    const cast = e.type === 'pointerup' && enabled();
    if (cast && a.name === 'blink') move(e);
    active.delete(e.pointerId);
    if (a.name === 'stick') {
      vector = [0,0];
      stick.firstElementChild.style.translate = '';
      send('stick', vector);
    } else if (a.name === 'attack') {
      send('release');
    } else if (a.name === 'blink') {
      a.element.classList.remove('cancel');
      if (cast && offset) {
        pending = true;
        timeout = setTimeout(() => { clearBlink(); hint('等待落點逾時，已取消'); }, 1000);
        input.confirmTouch();
        return;
      }
      clearBlink();
      if (cast && !a.dragged && e.timeStamp - a.start < 250) {
        if (state().g.heading || vector.some(Boolean)) send('quickBlink');
        else hint('沒有移動方向 · 請拖曳瞄準');
      } else if (cast) hint('已取消閃現');
    }
  }
  for (const element of [stick, abilities]) {
    element.addEventListener('pointerdown', down);
    element.addEventListener('pointermove', e => {
      const a = active.get(e.pointerId);
      if (!a || e.timeStamp - (a.last || 0) < 35) return;
      a.last = e.timeStamp;
      move(e);
    });
    for (const type of ['pointerup','pointercancel','lostpointercapture']) element.addEventListener(type, end);
    element.addEventListener('click', e => { if (touch()) e.stopPropagation(); });
    element.addEventListener('contextmenu', e => { if (touch()) e.preventDefault(); });
  }
  input.clearTouch = () => {
    if (pending) clearBlink();
    for (const pointerId of active.keys()) end({pointerId});
  };
  setInterval(() => {
    if (!active.size || !enabled()) return;
    // Refresh only live input leases, independently of keyboard repeat.
    if (owns('stick') && vector.some(Boolean)) send('stick', vector);
    if (owns('attack')) send('hold');
    if (offset && !pending) preview();
  }, 150);
}

export function useTouch(mode) {
  if (mode !== 'auto') return mode === 'touch';
  return navigator.maxTouchPoints > 0 &&
    (matchMedia('(pointer: coarse), (hover: none)').matches || innerWidth < 900);
}
