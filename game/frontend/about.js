const highlights = [
  ['Priority Scheduling', '依照病患的緊急程度及優先權安排醫療任務。'],
  ['Aging & Starvation', '逐步提升久候病患的排程優先權，緩解長時間等待的問題。'],
  ['Preemption & Resume', '安全中斷可搶佔的任務，保存執行進度，並於緊急事件處理後恢復任務。'],
  ['Synchronization & Resource Protection', '透過 Mutex、Condition Variable 與資源預留機制，保護共享狀態並避免資源分配衝突。'],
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
      <p>急診室是一個充滿突發事件的環境。病患的傷勢有輕重緩急，而醫護人員、診間、病床及推床等醫療資源也相當有限，如何妥善分配資源並即時處理緊急狀況，是醫院運作的重要挑戰。</p>
      <p>本專題希望應用嵌入式作業系統課堂所學，建立一套自動化醫院模擬系統，透過排程器（Scheduler）協調醫護人員的任務，依照病患的緊急程度安排就醫順序，並利用 Aging 機制減少病患長時間等待的情況。</p>
      <p>為了因應突發事件，系統引入任務搶佔（Preemption）機制，讓醫護人員能夠安全地中斷與恢復任務，並透過同步機制（Synchronization）與資源保護（Resource Protection），避免共享狀態及資源分配發生衝突，使醫院在高負載環境下仍能維持安全且有效的運作。</p>
      <p>我們也結合多執行緒（Multithreading）、軟體計時器（Software Timer）、GPIO 與網路通訊，模擬醫院在不同負載及突發狀況下的即時運作，藉此呈現作業系統概念在實際情境中的應用。</p>
    </section>
    <section><h3>02　Core OS Technical Highlights</h3>
      <div class="features">${highlights.map(([title,body]) => `<div><b>✦　${title}</b><p>${body}</p></div>`).join('')}</div>
    </section>
    <section><h3>03　Original System Architecture</h3>
      <div class="architecture">${layers.map(([title,body,link]) => `<div><b>${title}</b><p>${body}</p></div>${link ? `<span>${link}</span>` : ''}`).join('')}</div>
    </section>
    <section><h3>04　Game Extension & Credits</h3>
      <p>Reaper's Challenge 是基於原始 EOS 期末專題所開發的個人單人遊戲延伸。遊戲保留原始醫院排程核心，加入死神考核、技能及計分機制，讓玩家透過互動式挑戰，觀察醫院在突發事件與資源競爭下的運作方式。</p>
      <p>透過 King's Briefing 與 Baseline Comparison，將原本的 OS 技術概念轉化為可操作、可觀察的遊戲體驗。</p>
      <p>目前 Web 遊戲由同一台 PC 或容器執行 Python 服務與 C Core，手機和電腦透過瀏覽器操作，無需 Raspberry Pi 或 GPIO 硬體。</p>
      <b>原始專題</b>　Embedded Operating Systems 三人團隊期末專題。<br>
      <b>遊戲版本</b>　Reaper's Challenge — 個人延伸開發。
      <p>本系統為教學模擬與虛構遊戲，並非實際醫療系統。HP、危機與收割均屬虛構，與實際醫療結果無關。</p>
    </section>
  </article><nav><button class="prime" data-do="back">← 返回主選單</button></nav>`;
}
