const highlights = [
  ['Priority Scheduling', '依照病患的緊急程度及優先權安排醫療任務。'],
  ['Aging & Starvation', '逐步提升久候病患的排程優先權，緩解長時間等待的問題。'],
  ['Preemption & Resume', '安全中斷可搶佔的任務，保存執行進度，並於緊急事件處理後恢復任務。'],
  ['Synchronization & Resource Protection', '透過同步機制保護共享資料，並由 Scheduler 協調醫療資源的等待、分配與釋放，避免同一資源被重複分配。'],
  ['Multithreading', '透過多執行緒處理網路、GPIO 與計時器事件，利用 Producer–Consumer 機制集中收集事件，並由單一 Scheduler 統一更新病患狀態及分配醫療資源。'],
  ['Timer & I/O', '運用 Software Timer、GPIO Edge Events、Debouncing 與 Socket Communication，處理定期巡房、硬體輸入及網路事件。']
];
const layers = [
  ['Web / Mobile Registration & Dashboard','病患掛號及醫院狀態監控。','HTTP / WebSocket'],
  ['PC — Python FastAPI Server','網路通訊、資料轉送及視覺化服務。','TCP Socket'],
  ['Raspberry Pi — C Core','醫療任務排程、資源分配及事件處理。','GPIO'],
  ['Keypad / Emergency Button / LEDs / Buzzer','實體操作、緊急事件輸入及醫院負載提示。']
];

export function aboutPage() {
  return `<article class="about">
    <section><h3>01　Project Background</h3>
      <strong>Embedded Operating Systems Final Project</strong>
      <p>急診室是一個充滿突發事件、病患傷勢有輕重緩急，且醫療資源有限的環境。</p>
      <p>本專題應用嵌入式作業系統課堂所學，建立一套自動化醫院模擬系統，透過 Scheduler 協調醫護人員的任務，依照病患的緊急程度安排就醫順序，並利用動態提升優先權的機制（Aging），減少病患長時間等待的情況。</p>
      <p>為因應突發事件及有限的醫療資源，系統引入任務搶佔（Preemption）與同步機制（Synchronization），使醫院在高負載環境下仍能維持有效且安全的資源分配。</p>
    </section>
    <section><h3>02　Core OS Technical Highlights</h3>
      <div class="features">${highlights.map(([title,body]) => `<div><b>✦　${title}</b><p>${body}</p></div>`).join('')}</div>
    </section>
    <section><h3>03　Original System Architecture</h3>
      <div class="architecture">${layers.map(([title,body,link]) => `<div><b>${title}</b><p>${body}</p></div>${link ? `<span>${link}</span>` : ''}`).join('')}</div>
    </section>
    <section><h3>04　從課堂專題到遊戲</h3>
      <p>Reaper's Challenge 延續原始 EOS 專題的醫院排程系統，加入死神考核、技能與計分機制，讓玩家從不同角度探索醫院在突發事件與有限資源下的運作方式。</p>
      <p>玩家可以透過「大王的簡報」了解醫院的排程機制，並在考核結束後觀察自己的行動對醫院造成的影響。</p>
      <div class="credits">
        <div><b>ORIGINAL PROJECT</b><br>原始 EOS 專題<br>自動化醫院模擬系統<br>三人團隊共同開發</div>
        <div><b>GAME EXTENSION</b><br>Reaper's Challenge<br>互動式單人考核遊戲<br>個人延伸開發</div>
      </div>
      <p>本系統為教學模擬與虛構遊戲，並非實際醫療系統。HP、危機與收割均屬虛構，與實際醫療結果無關。</p>
    </section>
  </article><nav><button class="prime" data-do="back">← 返回主選單</button></nav>`;
}
