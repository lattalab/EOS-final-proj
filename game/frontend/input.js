export const defaults = Object.freeze({
  attack: 'Space',
  sweep: 'KeyQ',
  empower: 'KeyW',
  blink: 'KeyE',
  zone: 'KeyR'
});
export const actions = Object.keys(defaults);
export const names = {
  attack: '普通攻擊',
  sweep: '幽冥斬',
  empower: '冥界祝福',
  blink: '幽冥閃現',
  zone: '死亡領域'
};
export const keyLabel = code => code.replace(/^(Key|Digit)/, '');
export function validate(keys) {
  const codes = actions.map(a => keys?.[a]);
  if (codes.some(c => !/^(Space|Key[A-Z]|Digit[0-9])$/.test(c))) return '保留鍵或不支援的按鍵，請用英文字母、數字或 Space';
  return new Set(codes).size !== actions.length ? '按鍵已被使用，請改用其他按鍵' : '';
}

export function inputSystem(floor, settings, enabled, send, select, menu, hint) {
  const input = {
    aim: [12, 30],
    casting: false,
    held: false,
    capture: null
  };

  function release() {
    if (input.held) send('release');
    input.held = false;
  }
  input.clear = () => {
    input.clearTouch?.();
    release();
    input.casting = false;
    input.capture = null;
  };
  input.use = action => {
    if (!enabled()) return;
    if (action === 'blink' && settings().normal) {
      release();
      input.casting = !input.casting;
      hint(input.casting ? '左鍵確認閃現 · 右鍵或 Esc 取消' : '已取消');
      return;
    }
    if (input.casting) return;
    send(action, input.aim);
  };

  function aim(e) {
    const b = floor.getBoundingClientRect();
    input.aim = [(e.clientX - b.left) * 100 / b.width, (e.clientY - b.top) * 100 / b.height];
  }
  let pendingAim = false;
  floor.addEventListener('pointermove', e => {
    if (e.pointerType === 'touch') return;
    aim(e);
    pendingAim = true;
  });
  setInterval(() => {
    if (pendingAim && enabled()) send(input.held ? 'hold' : 'aim', input.aim);
    pendingAim = false;
  }, 40);
  floor.addEventListener('contextmenu', e => {
    e.preventDefault();
    if (!enabled()) return;
    if (input.casting) {
      input.casting = false;
      hint('已取消');
      return;
    }
    aim(e);
    send('move', input.aim);
  });
  floor.addEventListener('click', e => {
    e.preventDefault();
    aim(e);
    if (input.casting) {
      if (document.documentElement.classList.contains('touch')) return;
      input.casting = false;
      if (enabled()) send('blink', input.aim);
      return;
    }
    select(e.target.closest('[data-case-actor]')?.dataset.caseActor || '');
  });
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    if (input.capture) {
      e.preventDefault();
      if (!e.repeat) input.capture(e.code);
      return;
    }
    if (e.code === 'Escape') {
      e.preventDefault();
      if (e.repeat) return;
      if (input.casting) {
        input.casting = false;
        hint('已取消');
      } else {
        input.clear();
        menu();
      }
      return;
    }
    if (!enabled() || e.target.closest('input,textarea,select,[contenteditable]')) return;
    const action = actions.find(a => settings().keys[a] === e.code);
    if (!action) return;
    e.preventDefault();
    if (e.repeat || input.casting) return;
    if (action === 'attack') input.held = true;
    input.use(action);
  });
  window.addEventListener('keyup', e => {
    if (e.code === settings().keys.attack) release();
  });
  function blur() {
    input.clear();
    if (enabled()) send('blur');
  }
  window.addEventListener('blur', blur);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) blur();
  });
  setInterval(() => {
    if (input.held && enabled()) send('hold', input.aim);
  }, 100);
  return input;
}
