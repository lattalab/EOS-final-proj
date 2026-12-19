import {
  art
} from './art.js';
import {
  names,
  actions
} from './input.js';
import {
  patientStatus
} from '/eos/shared.js';

const number = (n, unit) => n == null ? '—' : n + unit;
const counters = rows => '<div class="counters">' + rows.map(([k, v]) =>
  `<div><small>${k}</small><strong>${v}</strong></div>`).join('') + '</div>';

export function performancePage(s, b, best, dialogue) {
  const points = Object.values(s.points);
  const count = name => s.outcomes.filter(row => row[2] === name).length;
  const rank = s.rank[0];
  const line = dialogue.rank[rank];
  return `<div class="verdict">${art('king','死神大王')}<section>
    <div class="summary"><b>${s.rank.join(' · ')}</b><strong>${s.score} 分</strong></div>
    <p>個人最佳 ${best}　${s.record?'✦ 刷新紀錄':''}</p>
    <p class="voice">${art(['D','C','SS'].includes(rank)?'smug':'laughing')}「${line}」 <button data-do="voice">再聽一次</button></p>
    </section></div>
    ${counters([['普攻命中率',s.used.attack && s.hits!=null?Math.round(s.hits*100/s.used.attack)+'%':'—'],
      ['危機',s.outcomes.length],['靈魂收割',count('bonus')],['成功救援',count('assessed')]])}
    <table><tr><th>計分分級</th><th>得分人數</th><th>危機分數</th><th>收割獎勵</th></tr>
    ${b.levels.map((_,i)=>{
      const a=points.filter(p=>p.level===i);
      return `<tr><td>L${i}</td><td>${a.length}</td><td>${a.reduce((n,p)=>n+p.base,0)}</td><td>${a.reduce((n,p)=>n+p.bonus,0)}</td></tr>`;
    }).join('')}</table>
    <p>${actions.map(a=>names[a]+' × '+s.used[a]).join('　')}</p>
    ${s.power?`<p>${b.powers[s.power].label} · 發動 ${s.triggers} 次　成功建立 ${s.successes} 個事件</p>`:''}`;
}

export function hospitalPage(s, lights) {
  const t = s.stats;
  const table = {
    nurses: '護理師',
    rooms: '一般診間',
    er: '急救床',
    beds: '留觀床',
    trolleys: '推床',
    or: '手術室'
  };
  const outcomes = {};
  for (const state of t.summoned || []) {
    const key = patientStatus[state] || state;
    outcomes[key] = (outcomes[key] || 0) + 1;
  }
  const impact = s.power === 'summon' ?
    `額外救護車 ${s.successes} 輛。終局狀態　${Object.entries(outcomes).map(([k,v])=>k+' × '+v).join('、')}` :
    `額外 SOS ${s.successes} 次　可關聯搶占 ${t.related} 次`;
  return `<h3>醫院負載　${lights[t.final]||''}　峰值 ${t.peak.toFixed(1)}%</h3>
    ${t.timeline?`<div class="timeline" aria-label="逐秒負載">${[...t.timeline].map(k=>'<i class="'+({G:'GREEN',Y:'YELLOW',R:'RED'})[k]+'"></i>').join('')}</div>
    <small>0 秒　→　180 秒　　${Object.entries(t.duration).map(([k,v])=>lights[k]+' '+v+'s').join('　')}</small>
    <h3>平均資源占用　<small>每 250 ms 取樣，含預留</small></h3>
    <div class="capacity">${Object.entries(t.utilization).map(([k,v])=>`<label>${table[k]} <progress value="${v}" max="100"></progress>${v}%</label>`).join('')}</div>
    ${counters([['總到院（含開局）',t.arrivals],['本局離院',t.discharged],['離院量／分',(t.discharged/3).toFixed(1)],['一般候診',t.waiting]])}
    <p>終局仍在一般候診者　平均等待 ${number(t.mean,' 秒')}　最長 ${number(t.longest,' 秒')}</p>
    <p>${impact}</p>`:''}
    <p>看診完成 ${t.visits}　救護車 ${t.ambulance}　按鈴 ${t.bell}　留觀巡房 ${t.ward}<br>
    安全搶占 ${t.preempt}　任務恢復 ${t.resume}　Aging ${t.aging}</p>`;
}
