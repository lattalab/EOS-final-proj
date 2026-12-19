// Procedural sound and score. No audio assets or network requests.
let ctx, beat = 0;
export function sound(settings) {
  function play(freq, seconds = .22, group = 'fx', delay = 0, end = freq) {
    if (!ctx || document.hidden) return;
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
  return (g, b, settings, input, hover) => {
    c.clearRect(0, 0, 1600, 1000);
    if (!g || g.chapter || g.ended) return;
    const range = b.attack.range * (g.buff.zone ? b.zone.attack.scale : 1);
    if (g.buff.zone) ring(g.pos, range, '#f580ee', true);
    if (g.buff.empower) ring(g.pos, 5, '#ffd16f', true);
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
    if (g.locked) sector(...g.locked.slice(0,4), '#fff4bd');
    else if (input.casting || settings.range && hover === 'blink') {
      ring(g.pos, b.blink.range, '#5befff', true);
      ring(input.aim, 2, '#fff');
    } else if (settings.range && ['sweep', 'zone'].includes(hover)) {
      ring(g.pos, hover === 'sweep' ? b.sweep.range : b.attack.range * b.zone.attack.scale, '#eac3ff', true);
    } else if (settings.range) sector(g.pos, input.aim, range, b.attack.arc, '#bdabef');
    for (const [i, target] of Object.entries(g.targets)) {
      const n = g.marks[i] || 0;
      if (g.active[i]) text(target.pos, '◷ ' + Math.ceil(g.active[i][1] - g.t) + 's', '#ffb15a', 73);
      else if (g.shields[i] > g.t) text(target.pos, '◇ ' + Math.ceil(g.shields[i] - g.t), '#88ffe8', 73);
      else if (n) text(target.pos, target.level ? '◆ ' + n + '/' + target.limit : '◆ 待檢', '#ff9ede', 73);
      else if (target.level) ring(target.pos, 2, '#d9b3ff');
    }
    for (const [, time, kind, pos, val] of g.effects) {
      const a = g.t - time;
      if (!settings.effects && !['score', 'hit', 'practice'].includes(kind)) continue;
      c.save();
      c.globalAlpha = Math.max(0, 1 - a);
      if (kind === 'attack' && a >= val[2] && a < val[2] + val[3]) {
        c.globalAlpha = a < val[2] ? .3 : Math.max(0, 1 - (a - val[2]) / val[3]);
        sector(pos, val[0], val[1], b.attack.arc, '#fff4bd');
      } else if (kind === 'sweep') ring(pos, b.sweep.range * Math.min(1, a * 3), '#71ffed', true);
      else if (kind === 'trail') {
        c.beginPath();
        c.moveTo(...xy(pos));
        c.lineTo(...xy(val));
        c.strokeStyle = '#85ffea';
        c.lineWidth = 7;
        c.stroke();
      } else if (['score', 'hit', 'practice'].includes(kind)) {
        if (settings.pop) text(pos, kind === 'score' ? '+' + val : kind === 'hit' ? '✧ ' + val : '挑戰！',
          '#ffda82', 95 + a * 60);
      } else ring(pos, 3 + 10 * a, '#ffe3ff', true);
      c.restore();
    }
  };
}
