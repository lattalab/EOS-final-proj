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

const counters = rows => '<div class="counters">' + rows.map(([k, v]) =>
  `<div><small>${k}</small><strong>${v}</strong></div>`).join('') + '</div>';

export function performancePage(s, b, best, dialogue) {
  const points = Object.values(s.points);
  const perf = s.performance;
  const share = perf?.damage ? (100 * perf.skill / perf.damage).toFixed(1) + '%' : '—';
  const count = name => s.outcomes.filter(row => row[2] === name).length;
  const rank = s.rank[0];
  const line = dialogue.rank[rank];
  return `<div class="verdict">${art('king','死神大王')}<section>
    <div class="summary"><b>${s.rank.join(' · ')}</b><strong>${s.score} 分</strong></div>
    <p>個人最佳 ${best}　${s.record?'✦ 刷新紀錄':''}</p>
    <p class="remark">${art(['D','C','SS'].includes(rank)?'smug':'laughing')}「${line}」</p>
    </section></div>
    ${counters([['普攻命中率',s.used.attack && s.hits!=null?Math.round(s.hits*100/s.used.attack)+'%':'—'],
      ['危機',s.outcomes.length],['靈魂收割',count('bonus')],['成功救援',count('assessed')]])}
    ${perf ? counters([['不同命中人數',perf.unique],['技能傷害占比',share],
      ['步行距離',perf.walked],['閃現距離',perf.blinked]]) +
      `<small>實際 HP 傷害 ${perf.damage}　技能 ${perf.skill}（含強化普攻，疊加只計一次）</small>` : ''}
    <table><tr><th>計分分級</th><th>得分人數</th><th>危機分數</th><th>收割獎勵</th></tr>
    ${b.levels.map((_,i)=>{
      const a=points.filter(p=>p.level===i);
      return `<tr><td>L${i}</td><td>${a.length}</td><td>${a.reduce((n,p)=>n+p.base,0)}</td><td>${a.reduce((n,p)=>n+p.bonus,0)}</td></tr>`;
    }).join('')}</table>
    <p>${actions.map(a=>names[a]+' × '+s.used[a]).join('　')}</p>
    ${s.power?`<p>${b.powers[s.power].label} · 發動 ${s.triggers} 次　成功建立 ${s.successes} 個事件</p>`:''}`;
}

const format = n => n == null ? '—' : Number(n.toFixed(2)).toString();
const signed = n => (n > 0 ? '+' : '') + format(n);

function delta(value, base, points = false) {
  if (base == null || value == null) return '—';
  const change = value - base;
  if (points) return signed(change) + ' 百分點';
  return signed(change) + (base ? '　' + signed(change / base * 100) + '%' : '');
}

function trend(title, stats) {
  if (!stats?.timeline) return '';
  const colors = {G:'GREEN', Y:'YELLOW', R:'RED'};
  return `<div class="trend">${title}<div class="timeline" aria-label="${title}逐秒負載">${
    [...stats.timeline].map(k => '<i class="' + colors[k] + '"></i>').join('')
  }</div></div>`;
}

export function hospitalPage(s, lights, pending) {
  const t = s.stats;
  const base = s.comparison?.timeline ? s.comparison : null;
  const resources = {
    nurses:'護理師', rooms:'一般診間', er:'急救床', beds:'留觀床', trolleys:'推床', or:'手術室'
  };
  const outcomes = {};
  for (const state of t.summoned || []) {
    const key = patientStatus[state] || state;
    outcomes[key] = (outcomes[key] || 0) + 1;
  }
  const impact = s.power === 'summon' ?
    `命運召喚帶來 ${s.successes} 輛救護車。終局狀態　${Object.entries(outcomes).map(([k,v])=>k+' × '+v).join('、')}` :
    s.power === 'curse' ? `冥界詛咒新增 ${s.successes} 次留觀巡房，由 Scheduler 安排護理師。` :
    `冥界騷動建立 ${s.successes} 次 SOS，可關聯 ${t.related} 次搶占。`;
  const header = `<div class="metric head"><span>指標</span><span>本場</span>${
    base ? '<span>對照</span><span>差異　／　相對變化</span>' : ''}</div>`;
  function row(label, value, ref, points = false) {
    const max = points ? 100 : Math.max(1, value || 0, ref || 0);
    const cell = n => n == null ? '<span>—</span>' :
      `<span style="--fill:${n / max * 100}%">${format(n)}${points?'%':''}</span>`;
    return `<div class="metric"><span>${label}</span>${cell(value)}${
      base ? cell(ref) + '<span>' + delta(value, ref, points) + '</span>' : ''}</div>`;
  }
  const rows = labels => Object.entries(labels).map(([k,v])=>row(v,t[k],base?.[k])).join('');
  const note = !base ? (pending ? '正在重跑同局的 180 秒醫院模擬，完成後會自動更新。' :
    '此局只有單場紀錄，沒有可用的對照資料。') :
    '同種子對照保留開局、自然到院計畫和排程，移除攻擊與權能。額外救護車會改變病患編號及後續照護抽樣，差異僅供參考。';
  const diff = base && t.discharged - base.discharged;
  const remark = base ? (diff === 0 ? '離院人數打平啦！再看看留下來的人等了多久。' :
    `這回比對照組${diff > 0 ? '多' : '少'}了 ${Math.abs(diff)} 人離院。看看哪種資源最忙？`) :
    `收刀啦！醫院最後是${lights[t.final] || '未知狀態'}，看看這局的紀錄吧。`;
  const rise = base && Object.entries(t.utilization).map(([key,value]) =>
    [resources[key] || key, value - base.utilization[key]]).filter(([,d]) => d > 0)
    .sort((a,b) => b[1] - a[1])[0];
  const kpis = [
    ['本局離院', t.discharged, base?.discharged, '人'],
    ['終局平均候診', t.mean, base?.mean, '秒'],
    ['安全搶占', t.preempt, base?.preempt, '次']
  ];
  return `<section class="impact ${base?'paired':'single'}">
    <div class="report-intro">${art('smug','死神大王')}<div><b>${base?'同局對照':'單場統計'}</b>　${remark}<p>${note}</p></div></div>
    <div class="counters">${kpis.map(([label,v,r,unit])=>
      `<div><small>${label}</small><strong>${format(v)} ${unit}</strong>${
        base ? '<small>對照 ' + format(r) + '　' + delta(v,r) + '</small>' : ''}</div>`).join('')}</div>
    ${base ? '<p class="trace">占用率增加最多　' + (rise ? rise[0] + ' ' + signed(rise[1]) +
      ' 百分點' : '沒有資源增加') + '　·　搶占反映排程應對，兩者都不能單獨判斷效率。</p>' : ''}
    <h3>負載走勢　<small>0 → 180 秒　${Object.entries(lights).map(([k,v])=>'<span class="'+k+'">● '+v+'</span>').join('　')}</small></h3>
    ${trend('本場',t) || '<p>沒有逐秒取樣資料</p>'}${trend('對照',base)}
    <h3>病患流動　<small>候診統計僅計入終局一般候診隊列</small></h3>
    ${header}
    ${row('離院人數',t.discharged,base?.discharged)}
    ${row('離院量／分',t.discharged == null ? null : t.discharged/3,base && base.discharged/3)}
    ${rows({waiting:'一般候診人數',mean:'平均候診（秒）',longest:'最長候診（秒）'})}
    <h3>平均資源占用　<small>含預留，占用率不代表效率</small></h3>
    ${Object.entries(t.utilization || {}).map(([k,v])=>row(resources[k] || k,v,base?.utilization[k],true)).join('')}
    <h3>排程應對</h3>
    ${rows({preempt:'安全搶占',resume:'任務恢復',aging:'Aging'})}
    ${s.power ? '<p class="trace">'+impact+'</p>' : ''}
    <details><summary>負載與醫療事件明細</summary>
    ${header}
    ${rows({meanLoad:'平均負載（%）',peak:'峰值負載（%）'})}
    ${Object.entries(lights).map(([k,v])=>row(v+'（秒）',t.duration?.[k],base?.duration[k])).join('')}
    ${rows({arrivals:'總到院（含開局）',visits:'看診完成',ambulance:'救護車',bell:'按鈴',ward:'留觀巡房'})}
    </details></section>`;
}
