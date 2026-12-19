# ER Command: Reaper's Challenge v0.3

在自主運作的急診室裡接受三分鐘的單人考核。玩家操作小死神實習生，靠走位、瞄準與技能組合取得分數。遊戲重用 EOS 的 C 排程器、醫院地圖和人物動畫。HP、危機與靈魂收割都是虛構的遊戲機制。

## 安裝與啟動

建議在 Windows 的 WSL2 Ubuntu 或 Linux PC 使用 Python 3.10 以上版本。需要完整的 EOS repository，包含 `rpi/`、`server/`、`web/` 與 `game/`。無須 Raspberry Pi、GPIO、LED、實體鍵盤控制器或外部服務。

1. Windows 使用者可在系統管理員 PowerShell 執行 `wsl --install -d Ubuntu`，依提示重新開機並進入 Ubuntu。已有 Linux 環境可直接進入下一步。
2. 在 Ubuntu 終端機安裝工具。以下範例適用於全新 checkout。已有專案時，直接在遊戲分支的 repository 根目錄操作，略過 clone 和 cd。

```bash
sudo apt update
sudo apt install git build-essential python3 python3-venv
git clone --branch game/reaper-challenge https://github.com/lattalab/EOS-final-proj.git
cd EOS-final-proj
python3 -m venv game/.runtime/venv
game/.runtime/venv/bin/python -m pip install -r server/requirements.txt
game/.runtime/venv/bin/python -m game.app
```

已有 EOS 虛擬環境可直接執行 `.venv/bin/python -m game.app`。以後只需執行啟動指令。

3. 用桌面瀏覽器開啟終端機顯示的網址，預設為 [http://127.0.0.1:8765](http://127.0.0.1:8765)。WSL2 可使用 Windows 瀏覽器。若連不上，確認 WSL 的 localhost 轉送可用。連接埠已占用時會自動改用空閒埠。
4. 回主選單會釋放該局的醫院程序。在終端機按 Ctrl+C 關閉遊戲服務與它管理的 Core。關閉分頁後服務仍會執行，逾重連期限會清理該局。

啟動器將 PC 版 Core 編譯至忽略的 `game/.runtime/`。每局使用獨立的本機 TCP 連接埠。每個瀏覽器設定檔使用獨立的 HttpOnly 工作階段 Cookie，同一份 Cookie 同時只允許一個控制分頁。斷線後預設保留 30 秒，連線中閒置 300 秒會逾時。無須先啟動原本的 EOS 網站或 Core。

## 手機與平板

建議橫向遊玩。設定中的操作模式可選自動、鍵鼠或觸控，存放於本機瀏覽器。左下搖桿移動，放開停止。右下普攻可點按、長按及拖曳瞄準。點擊其餘技能施放，閃現需按住拖曳，綠圈顯示伺服器計算的合法落點，放開施放，拉回起點取消。可同時操作移動與攻擊。點病患追蹤，點「資訊」展開醫院統計或訓練設定。右上選單可暫停。

## 預設操作

| 操作 | 效果 |
| --- | --- |
| 滑鼠左鍵 | 選取、聚焦及追蹤人物。點空地或全景按鈕解除 |
| 滑鼠右鍵 | 依醫院走道移動 |
| 游標 | 決定揮刀方向及閃現目標 |
| Space | 近距離單體普攻，金框標示候選目標，長按依伺服器冷卻時間連擊 |
| Q | 幽冥斬，360° 範圍傷害 |
| W | 冥界祝福，強化下一次命中 |
| E | 幽冥閃現，可穿牆瞬移到合法落點並短暫加速 |
| R | 死亡領域，八秒內強化普攻 |
| Esc | 暫停或繼續，正式考核也會同步停止醫院時鐘 |

在「遊戲設定」的操作區點選按鍵，再按英文字母、主鍵盤數字或 Space。使用實體位置 `KeyboardEvent.code`，不支援組合鍵、重複綁定或改綁 Esc 與滑鼠。可單獨恢復按鍵，也可重設全部設定。切換視窗、開啟設定或切換模式時會停止連擊。

閃現預設快速施法。開啟一般施法後，先按閃現鍵預覽，再按左鍵確認。此時不會切換追蹤人物。右鍵或 Esc 取消。其他技能按下即施放。點選下方技能按鈕也可施放。

## 遊戲模式

- **開始考核**先選一種自動發動的權能。開局暖機完成才開始倒數。瞄準合法目標，長按普攻可逐刀重新瞄準。HP 歸零即請求緊急評估，15 秒內未完成可獲得收割獎勵。最後 30 秒解除移動牆壁限制。結束動畫約五秒，結算畫面可切換死神表現與醫院表現。正式局結束後，系統會在本機用同一種子重跑無干擾的醫院。對照完成時會自動更新畫面和歷史成績。若提前離開、重開或模擬失敗，仍可查看單場統計。
- **冥界訓練場**提供十步引導與不限時假人練習。可跳過教學、調整假人分級、EP、技能 CD、領域次數與覺醒。權能實測另外啟動獨立醫院，三分鐘後回到假人練習，可提前返回。訓練不保存成績。
- **死神大王的簡報**有八章，台詞及完成條件可在 `game/config/story.json` 修改。預設由玩家逐步前進。點擊下方對話框可立即讀完本句。純等待步驟會在背景推進醫院模擬，到達指定條件後停住。可選章、重播、跳過、切換 1×、2×、4× 或自動播放。上一步及重播會從原情境重新模擬。原始九場展示仍可由 EOS Dashboard 進入。
- **歷史成績**保存最近 100 局及個人最佳。**遊戲設定**提供改鍵、音效、施法、HUD 和特效選項。成績及設定存在瀏覽器 localStorage，不同瀏覽器、主機名稱或連接埠各自獨立。
- **關於專題**介紹原始 EOS Scheduler 與遊戲層的分工。

### 被動權能

| 權能 | 作用 |
| --- | --- |
| 冥界騷動 | 每 40 秒請求最多三次合法 SOS，目標不足時只建立可用的任務 |
| 命運召喚 | 每 15 秒額外召喚一輛救護車，全局最多增加 11 輛 |
| 冥界詛咒 | 尚未開放。原始 Core 沒有只調整一般看診速率的執行期介面 |

完整規則與設定檔請見 [GAME_DESIGN.md](GAME_DESIGN.md)。

## 驗證

從 repository 根目錄執行。已有虛擬環境時可替換 Python 路徑。

```bash
source game/.runtime/venv/bin/activate
python -m unittest discover -s game/tests -v
python -m pip install playwright
python -m playwright install chromium --only-shell
python -m unittest game.tests.browser -v
python -m game.tests.profile_round disturb 9
python -m game.tests.profile_round summon 9
python -m game.tests.profile_round --render summon
```

瀏覽器測試會啟動獨立服務，包含一次真實 180 秒考核。Linux 缺少瀏覽器系統函式庫時可使用 Playwright 的 `install-deps chromium`。遊戲本身不需要 Playwright。

原始專題回歸測試依照 EOS README 執行。測試會建立自己的模擬情境，請勿對正在展示的服務執行重設。

```bash
make -C rpi
python -m unittest discover -s tests -v
python tests/run_browser.py browser_presentation.py browser_controller.py browser_players.py browser_views.py
```

## 已知限制

- 桌面建議至少 1280×720，手機建議橫向。觸控已用 Chromium 模擬，尚未以實體手機驗收。原生 Windows 缺 POSIX 執行環境，請用 WSL2。未在實體 Windows 或 Raspberry Pi 上驗收。
- 網路中斷時瀏覽器自動重連。未暫停的考核時間持續流逝，若遊戲服務或 Core 故障則需重新開局。沒有整局存檔。
- NPC 路徑採原始 250 ms 步進與畫面插值。人群重疊、轉送或換路瞬間可能有視覺差異。遊戲判定以伺服器為準。
- 有效按鈴、留觀與搶占次數受當局負載、角色資格與玩家行動影響。固定 Seed 可重播事件安排，無法固定玩家介入後的結果。
- 原始 Core 目前沒有能同步候診病患位置、SOS 與醫護路徑的自主移動指令。候診座位沿用原版，尚無廁所或額外閒置移動。
- 原始 Core 上限為九名護理師。開局和命運召喚情境可能長時間亮紅燈。效能測試指令會各自啟動單一 Core，建議依序執行。
- 正式考核每次隨機開局。開發用的固定 Seed 只在測試與簡報中指定。以高負載環境遊玩時若連擊停止，請重新按下普攻鍵。伺服器收不到持續按住的訊號時會主動停止連擊。
