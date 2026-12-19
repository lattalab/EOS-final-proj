# ER Command: Reaper's Challenge

在自主運作的急診室裡接受三分鐘的單人考核。玩家操作初級死神，靠走位、印記與技能組合取得分數。遊戲重用 EOS 的 C 排程器、醫院地圖和人物動畫。印記與挑戰都是虛構的遊戲機制。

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
4. 回主選單會釋放該局的醫院程序。在終端機按 Ctrl+C 關閉遊戲服務與它管理的 Core。單純關閉分頁仍會保留服務，方便重新連線。

啟動器將 PC 版 Core 編譯至忽略的 `game/.runtime/`。每局使用獨立的本機 TCP 連接埠。無須先啟動原本的 EOS 網站或 Core。

## 預設操作

| 操作 | 效果 |
| --- | --- |
| 滑鼠左鍵 | 選取、聚焦及追蹤人物。點空地或全景按鈕解除 |
| 滑鼠右鍵 | 依醫院走道移動 |
| 游標 | 決定揮刀方向及閃現目標 |
| Space | 普攻，長按依伺服器冷卻時間連擊 |
| Q | 幽冥斬，周圍附加印記 |
| W | 冥界祝福，強化下一次命中 |
| E | 幽冥閃現，瞬移並短暫加速 |
| R | 死亡領域，八秒內強化普攻 |
| Esc | 選單。訓練與簡報暫停，正式考核繼續倒數 |

在「遊戲設定」的操作區點選按鍵，再按英文字母、主鍵盤數字或 Space。使用實體位置 `KeyboardEvent.code`，不支援組合鍵、重複綁定或改綁 Esc 與滑鼠。可單獨恢復按鍵，也可重設全部設定。切換視窗、開啟設定或切換模式時會停止連擊。

閃現預設快速施法。開啟一般施法後，先按閃現鍵預覽，再按左鍵確認。此時不會切換追蹤人物。右鍵或 Esc 取消。其他技能按下即施放。點選下方技能按鈕也可施放。

## 遊戲模式

- **開始考核**可直接開始、填寫固定 Seed 或先看教學。右鍵前往上方的候診區，游標對準人群，搭配 W 與普攻累積印記。達標後留意倒數與護理師的反應。
- **冥界訓練場**有十步引導與無限時自由訓練。可跳過教學，練習假人、調整資源及切換覺醒。訓練不計分。
- **死神大王的簡報**重播八個 EOS 情境，可選章、重播、切換 1×、2×、4× 或自動播放。原始九場展示仍由 EOS Dashboard 提供。
- **歷史成績**可回看最近 100 局結算、原始分級、技能與事件數。設定與成績只存在目前瀏覽器的 localStorage。不同主機名稱、連接埠、瀏覽器設定檔各自獨立。
- **遊戲設定**提供音量、特效、HUD、改鍵、施法與提示選項。**關於專題**說明系統分工。

完整規則與設定檔請見 [GAME_DESIGN.md](GAME_DESIGN.md)。

## 驗證

從 repository 根目錄執行。已有虛擬環境時可替換 Python 路徑。

```bash
source game/.runtime/venv/bin/activate
python -m unittest discover -s game/tests -v
python -m pip install playwright
python -m playwright install chromium --only-shell
python -m unittest game.tests.browser -v
```

瀏覽器測試會啟動獨立服務，包含一次真實 180 秒考核。Linux 缺少瀏覽器系統函式庫時可使用 Playwright 的 `install-deps chromium`。遊戲本身不需要 Playwright。

原始專題回歸測試依照 EOS README 執行。測試會建立自己的模擬情境，請勿對正在展示的服務執行重設。

```bash
make -C rpi
python -m unittest discover -s tests -v
python tests/run_browser.py browser_presentation.py browser_controller.py browser_views.py
```

## 已知限制

- 以桌面鍵鼠、單一遊戲分頁設計，建議至少 1280×720。原生 Windows 缺 POSIX 執行環境，請用 WSL2。未在實體 Windows 或 Raspberry Pi 上驗收。
- 網路中斷時瀏覽器自動重連。正式時間持續流逝，若遊戲服務或 Core 故障則需重新開局。沒有整局存檔。
- NPC 路徑採原始 250 ms 步進與畫面插值。人群重疊、轉送或換路瞬間可能有視覺差異。遊戲判定以伺服器為準。
- 有效按鈴、留觀與搶占次數受當局負載、角色資格與玩家行動影響。固定 Seed 可重播事件安排，無法固定玩家介入後的結果。
