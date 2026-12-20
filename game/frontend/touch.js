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
  function attack(a) {
    if (!enabled()) return;
    const {pos, aim} = state().g;
    // Preserve the visible sector on tap and its direction while walking.
    input.aim = a.offset ? target(a.offset) : aim;
    a.offset ??= [(aim[0] - pos[0]) * 1.6, aim[1] - pos[1]];
    send(a.committed ? 'hold' : 'attack', input.aim);
    a.committed = true;
  }
  function move(e) {
    const a = active.get(e.pointerId);
    if (!a || !enabled()) return;
    const x = e.clientX - a.x, y = e.clientY - a.y;
    const length = Math.hypot(x, y);
    if (a.name === 'stick') {
      const radius = stick.clientWidth * .34;
      vector = length < 6 ? [0,0] : [x,y].map(v => v / Math.max(radius, length));
      stick.firstElementChild.style.translate = vector.map(v => v * radius + 'px').join(' ');
      send('stick', vector);
    } else if (a.name === 'attack' && length > 8) {
      a.offset = [12 * x / length, 12 * y / length];
      if (a.committed) attack(a);
      else send('aim', target(a.offset));
    } else if (a.name === 'blink') {
      const reach = state().b.blink.range;
      offset = length < 12 ? null : [x,y].map(v => v * reach / Math.max(56,length));
      input.destination = offset && target(offset);
      send('landing', input.destination);
      a.element.classList.toggle('cancel', !offset);
    }
  }
  function down(e) {
    if (!touch() || !enabled() || e.button !== 0) return;
    const el = e.target.closest('button');
    if (!el) return;
    e.preventDefault();
    const name = el === stick ? 'stick' : el.dataset.do.slice(6);
    if (owns(name)) return;
    el.setPointerCapture(e.pointerId);
    const rect = el.getBoundingClientRect();
    active.set(e.pointerId, {name, element:el, x: name === 'stick' ? rect.x + rect.width / 2 : e.clientX,
      y: name === 'stick' ? rect.y + rect.height / 2 : e.clientY});
    if (name === 'attack') {
      // Give a drag time to set the first swing. Quick taps fire on release.
      const a = active.get(e.pointerId);
      a.timer = setTimeout(() => attack(a), 150);
    } else if (name === 'blink') {
      input.casting = true;
      hint('拖曳閃現 · 拉回起點取消');
      move(e);
    } else if (name === 'stick') move(e);
    else send(name, input.aim);
  }
  function end(e) {
    const a = active.get(e.pointerId);
    if (!a) return;
    const cast = e.type === 'pointerup' && enabled();
    if (cast && (a.name === 'blink' || (a.name === 'attack' && !a.committed))) move(e);
    active.delete(e.pointerId);
    if (a.name === 'stick') {
      vector = [0,0];
      stick.firstElementChild.style.translate = '';
      send('stick', vector);
    } else if (a.name === 'attack') {
      clearTimeout(a.timer);
      if (cast && !a.committed) attack(a);
      send('release');
    } else if (a.name === 'blink') {
      if (cast && offset) send('blink', target(offset));
      send('landing');
      a.element.classList.remove('cancel');
      input.casting = false;
      offset = input.destination = null;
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
    for (const pointerId of active.keys()) end({pointerId});
  };
  setInterval(() => {
    if (!active.size || !enabled()) return;
    if (owns('stick')) send('stick', vector);
    for (const a of active.values()) if (a.name === 'attack' && a.committed) attack(a);
    if (offset) send('landing', input.destination = target(offset));
  }, 100);
}

export function useTouch(mode) {
  if (mode !== 'auto') return mode === 'touch';
  return navigator.maxTouchPoints > 0 &&
    (matchMedia('(pointer: coarse), (hover: none)').matches || innerWidth < 900);
}
