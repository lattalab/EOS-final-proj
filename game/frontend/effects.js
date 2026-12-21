import {
  routeHint
} from './briefing.js';
// Procedural sound and score. No audio assets or network requests.
let ctx, beat = 0;
export function sound(settings, awakened) {
  function play(freq, seconds = .22, group = 'fx', delay = 0, end = freq) {
    if (!ctx || document.hidden || !settings().master || !settings()[group]) return;
    const now = ctx.currentTime + delay,
      o = ctx.createOscillator(),
      g = ctx.createGain();
    o.type = group === 'music' ? 'sine' : 'triangle';
    o.frequency.setValueAtTime(freq, now);
    o.frequency.exponentialRampToValueAtTime(end, now + seconds);
    const volume = settings().master * settings()[group] * .000019;
    g.gain.setValueAtTime(0, now);
    g.gain.linearRampToValueAtTime(volume, now + .018);
    g.gain.exponentialRampToValueAtTime(.00001, now + seconds);
    o.connect(g).connect(ctx.destination);
    o.start(now);
    o.stop(now + seconds);
  }
  document.addEventListener('pointerdown', () => {
    if (!ctx) ctx = new AudioContext();
    if (ctx.state === 'suspended') ctx.resume();
  });
  setInterval(() => {
    const note = [146.83, 220, 293.66, 329.63, 174.61, 261.63, 220, 196, 130.81, 196, 261.63, 329.63, 110,
      164.81, 220, 246.94
    ][beat++ % 16];
    if (awakened()) play(note * 2, .4, "music", .26);
    play(note, 1.5, 'music');
    if (beat % 4 === 1) play(note / 2, 2.4, 'music');
  }, 520);
  return kind => {
    if (kind === 'ambulance') {
      for (let i = 0; i < 4; i++) play(i % 2 ? 560 : 840, .31, 'hospital', i * .31);
    } else if (kind === 'bell' || kind === 'crisis') {
      play(970, .75, 'hospital');
      play(740, 1, 'hospital', .14);
    } else if (kind === 'attack') play(390, .35, 'fx', 0, 52);
    else if (kind === 'miss') play(190, .1, 'fx', 0, 88);
    else if (kind === 'assessed') play(530, .3, 'hospital', 0, 830);
    else if (kind === 'bonus') play(320, .8, 'fx', 0, 1250);
    else if (kind === 'hit') play(115, .14);
    else if (kind === 'score' || kind === 'practice') play(660, .28, 'fx', 0, 990);
    else if (['sweep', 'empower', 'zone', 'blink', 'awaken'].includes(kind)) {
      const tone = {
        sweep: 260,
        empower: 392,
        zone: 110,
        blink: 530,
        awaken: 165
      } [kind];
      for (let i = 0; i < 3; i++) play(tone * (1 + i * .5), .5, 'fx', i * .085);
    }
  };
}

export function overlay(floor) {
  const canvas = document.createElement('canvas');
  canvas.width = 1600;
  canvas.height = 1000;
  floor.append(canvas);
  const c = canvas.getContext('2d');
  let previous = '', lastBoard;
  new ResizeObserver(([entry]) => {
    const {width,height} = entry.contentRect;
    if (!width || !height) return;
    canvas.width = Math.min(1600, Math.ceil(width * devicePixelRatio));
    canvas.height = Math.min(1000, Math.ceil(height * devicePixelRatio));
    c.setTransform(canvas.width / 1600,0,0,canvas.height / 1000,0,0);
    previous = '';
  }).observe(floor);
  const xy = p => [p[0] * 16, p[1] * 10];

  function ring(point, r, color, fill = false, start = 0, end = Math.PI * 2) {
    const [x, y] = xy(point);
    c.beginPath();
    if (start !== 0 || end !== Math.PI * 2) c.moveTo(x, y);
    c.arc(x, y, r * 10, start, end);
    c.closePath();
    c.strokeStyle = color;
    c.lineWidth = 3;
    c.stroke();
    if (fill) {
      c.fillStyle = color + '23';
      c.fill();
    }
  }

  function sector(pos, aim, reach, arc, color) {
    const angle = Math.atan2((aim[1] - pos[1]) * 10, (aim[0] - pos[0]) * 16);
    const width = Math.PI * arc / 360;
    ring(pos, reach, color, true, angle - width, angle + width);
  }

  function text(point, s, color, offset) {
    const [x, y] = xy(point);
    c.font = 'bold 24px system-ui';
    c.textAlign = 'center';
    c.lineWidth = 7;
    c.strokeStyle = '#100d26';
    c.strokeText(s, x, y - offset);
    c.fillStyle = color;
    c.fillText(s, x, y - offset);
  }
  return (g, b, settings, input, hover, board) => {
    // Paint stationary aim and HP once per Core update, independently of rAF.
    const animated = g.effects.length || g.path.length || g.phantom || g.buff.zone || g.buff.empower;
    const key = animated || Object.keys(g.shields).length || Object.keys(g.active).length ? '' : [g.id,g.mode,g.pos,g.aim,g.preview,g.decay,g.touch,g.locked,g.deferred,g.canBlink,g.landing,input.destination,input.aim,input.casting,hover,settings.range,
      g.brief?.index,g.brief?.ready,g.tools.count,g.tools.level,board ? '' : JSON.stringify(g.damage)].join('|');
    if (key && key === previous && board === lastBoard) return;
    previous = key;
    lastBoard = board;
    c.clearRect(0, 0, 1600, 1000);
    if (!g || g.ended) return;
    if (g.chapter) {
      routeHint(c, board, g.brief.focus);
      return;
    }
    const interrupted = board?.tasks.find(t => t.preempted_task && t.nurse);
    if (interrupted) routeHint(c, board, {
      task: interrupted.id
    });
    const range = b.attack.range * (g.buff.zone ? b.zone.attack.scale : 1);
    if (g.buff.zone) ring(g.pos, range, '#f580ee', true);
    if (g.buff.empower) ring(g.pos, 5, '#ffd16f', true);
    if (g.phantom && settings.effects) ring(g.pos, 6 + Math.sin(g.t * 5), '#c489ff', true);
    if (g.path.length) {
      c.beginPath();
      c.moveTo(...xy(g.pos));
      g.path.forEach(p => c.lineTo(...xy(p)));
      c.setLineDash([7, 9]);
      c.strokeStyle = '#72ffdb';
      c.lineWidth = 3;
      c.stroke();
      c.setLineDash([]);
      ring(g.path.at(-1), 1, '#72ffdb');
    }
    if (g.locked?.[3] === 360) ring(g.pos, g.locked[2], '#fff4bd');
    else if (g.locked) sector(...g.locked.slice(0, 4), '#fff4bd');
    if (input.casting || !g.locked && settings.range && hover === 'blink') {
      ring(g.pos, b.blink.range, '#5befff', true);
      if (!document.documentElement.classList.contains('touch')) ring(input.aim, 2, '#fff');
      if (input.destination && g.landing) {
        const color = g.canBlink ? '#71ffcb' : '#ff6579';
        const [x,y] = xy(g.pos), [tx,ty] = xy(g.landing);
        const angle = Math.atan2(ty - y, tx - x);
        c.save();
        c.strokeStyle = color;
        c.lineWidth = 6;
        c.beginPath();
        c.moveTo(x,y);
        c.lineTo(tx,ty);
        for (const d of [-.55,.55]) {
          c.moveTo(tx,ty);
          c.lineTo(tx - 23*Math.cos(angle+d),ty - 23*Math.sin(angle+d));
        }
        c.stroke();
        c.restore();
        ring(g.landing, 3.5, color, true);
        if (!g.canBlink) text(g.landing, '×', color, 42);
      }
    } else if (!g.locked && settings.range && ['sweep', 'zone'].includes(hover)) {
      ring(g.pos, hover === 'sweep' ? b.sweep.range : b.attack.range * b.zone.attack.scale, '#eac3ff', true);
    } else if (!g.locked && settings.range) {
      if (g.touch) ring(g.pos, range, '#bdabef');
      else sector(g.pos, g.aim, range, b.attack.arc, '#bdabef');
    }
    for (const [i, target] of Object.entries(g.targets)) {
      if (target.harvested) {
        text(target.pos, target.protected, '#d6c1f4', 53);
        continue;
      }
      const hp = Math.max(0, b.hp - (g.damage[i] || 0));
      const [x, y] = xy(target.pos);
      const waiting = g.deferred.includes(Number(i));
      c.fillStyle = '#211328ed';
      c.fillRect(x - 29, y - 54, 58, 10);
      c.fillStyle = g.active[i] ? '#ff4c65' : target.protected || waiting || g.shields[i] > g.t ? '#aba3bf' : '#70efc2';
      c.fillRect(x - 27, y - 52, 54 * hp / b.hp, 6);
      c.fillStyle = '#211328';
      for (let n = 1; n < 4; n++) c.fillRect(x - 27 + 13.5 * n, y - 52, 2, 6);
      if (g.active[i]) text(target.pos, 'SOS 評估 ' + Math.ceil(g.active[i][1] - g.t) + 's', '#ff778f', 61);
      else if (g.shields[i] > g.t) text(target.pos, '保護 ' + Math.ceil(g.shields[i] - g.t) + 's', '#88ffe8', 61);
      else if (waiting || target.protected) text(target.pos, waiting ? '等待交接' : '◇ ' + target.protected, '#c9c3e8', 60);
      else if (g.damage[i]) text(target.pos, 'L' + target.level + ' · ' + hp, '#ffd6f3', 59);
    }
    const predicted = g.targets[g.preview];
    if (predicted && !input.casting && (g.touch || !hover || hover === 'attack')) {
      ring(predicted.pos, 4, '#ffda83');
      text(predicted.pos, (g.touch && g.locked ? '鎖定 ' : '▼ ') + predicted.code + (g.decay < 1 ? ' ×' + g.decay : ''), '#ffe27a', 90);
    }
    for (const [, time, kind, pos, val] of g.effects) {
      const a = g.t - time;
      if (!settings.effects && !['score', 'hit', 'practice', 'protected', 'miss', 'bonus', 'assessed'].includes(
          kind)) continue;
      c.save();
      c.globalAlpha = Math.max(0, 1 - a);
      if (kind === 'attack') {
        const missed = g.effects.some(e => e[2] === 'miss' && e[1] === time + val[2]);
        const recovery = missed ? Math.min(val[3], b.attack.miss - val[2]) : val[3];
        if (a < val[2] || a >= val[2] + recovery) {
          c.restore();
          continue;
        }
        const angle = Math.atan2(val[0][1] - pos[1], 1.6 * (val[0][0] - pos[0]));
        const width = b.attack.arc * Math.PI / 180;
        const end = angle - width / 2 + width * Math.min(1, (a - val[2]) * 2 / recovery);
        c.beginPath();
        c.arc(...xy(pos), val[1] * 10, angle - width / 2, end);
        c.lineWidth = 10;
        c.strokeStyle = '#ffe3ff';
        c.stroke();
        c.globalAlpha = a < val[2] ? .3 : Math.max(0, 1 - (a - val[2]) / recovery);
        sector(pos, val[0], val[1], b.attack.arc, '#fff4bd');
      } else if (kind === 'sweep') ring(pos, b.sweep.range * Math.min(1, a * 3), '#d778ff', true);
      else if (kind === 'trail') {
        c.beginPath();
        c.moveTo(...xy(pos));
        c.lineTo(...xy(val));
        c.strokeStyle = '#85ffea';
        c.lineWidth = 7;
        c.stroke();
      } else if (kind === 'miss' || kind === 'protected') {
        if (settings.pop) text(pos, kind === 'miss' ? 'MISS · ' + val : 'PROTECTED · ' + val, '#fff', 78 + 40 * a);
      } else if (kind === 'assessed' || kind === 'bonus') {
        const saved = kind === 'assessed';
        c.globalAlpha = Math.max(0, 1 - a / 1.5);
        if (settings.pop) text(pos, saved ? '救援成功' : '靈魂收割', saved ? '#77ffa5' : '#eda2ff', 130 + 75 * a);
        if (settings.effects) {
          const [x, y] = xy(pos);
          c.fillStyle = saved ? '#69ffa5' : '#d99cff';
          for (let i = 0; i < 10; i++) {
            c.beginPath();
            c.arc(x + Math.cos(i * 2.4) * a * 43, y - 40 - a * 85 + Math.sin(i * 2.4) * a * 40, i === 0 ? 10 : 4,
              0, Math.PI * 2);
            c.fill();
          }
        }
      } else if (['score', 'hit', 'practice'].includes(kind)) {
        if (kind === 'hit' && a < .2 && settings.effects) ring(pos, 4, '#fff', true);
        if (settings.pop) text(pos, kind === 'score' ? '+' + val : kind === 'hit' ? 'HIT −' + val : '危機！',
          '#ffda82', 95 + a * 60);
      } else ring(pos, 3 + 10 * a, '#ffe3ff', true);
      c.restore();
    }
  };
}
