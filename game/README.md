# ER Command: Reaper's Challenge v0.4.1

在自主運作的急診室裡接受三分鐘的單人考核。玩家操作小死神實習生，靠走位、瞄準與技能組合取得分數。遊戲重用 EOS 的 C Scheduler、醫院地圖和人物動畫。HP、危機與靈魂收割都是虛構的遊戲機制。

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
game/.runtime/venv/bin/python -m pip install -r game/requirements.txt
game/.runtime/venv/bin/python -m game.app
```

已有 EOS 虛擬環境可直接執行 `.venv/bin/python -m game.app`。以後只需執行啟動指令。

3. 用桌面瀏覽器開啟終端機顯示的網址，預設為 [http://127.0.0.1:8765](http://127.0.0.1:8765)。WSL2 可使用 Windows 瀏覽器。若連不上，確認 WSL 的 localhost 轉送可用。連接埠已占用時會自動改用空閒埠。
4. 回主選單會釋放該局的醫院程序。在終端機按 Ctrl+C 關閉遊戲服務與它管理的 Core。關閉分頁後服務仍會執行，逾重連期限會清理該局。

啟動器將 PC 版 Core 編譯至忽略的 `game/.runtime/`。每局使用獨立的本機 TCP 連接埠。每個瀏覽器設定檔使用獨立的 HttpOnly 工作階段 Cookie，同一份 Cookie 同時只允許一個控制分頁。斷線後預設保留 30 秒，連線中閒置 300 秒會逾時。無須先啟動原本的 EOS 網站或 Core。

## 手機與平板

建議橫向遊玩。設定中的操作模式可選自動、鍵鼠或觸控，存放於本機瀏覽器。左下搖桿移動，放開停止。右側上排 Q、W，下排 E、R，下方大按鈕是普攻。點按自動鎖定圓內最近的可攻擊對象，長按逐刀重新選人。金框顯示預計命中的一人。出刀後目標離開範圍或受到保護會揮空。可同時走位與連擊。

按住 E 顯示範圍，拖曳控制方向與距離。箭頭指向伺服器修正的落點，綠色可施放，紅色無效。放開施放，拉回起點取消。短按會沿目前或最近一次搖桿方向閃現，尚未移動時請拖曳瞄準。點病患追蹤，點「資訊」展開醫院統計或訓練設定。右上選單可暫停。

## 鍵鼠預設操作

| 操作 | 效果 |
| --- | --- |
| 滑鼠左鍵 | 選取、聚焦及追蹤人物。點空地或全景按鈕解除 |
| 滑鼠右鍵 | 依醫院走道移動 |
| 游標 | 決定揮刀方向及閃現目標 |
| Space | 近距離單體普攻，金框標示候選目標，長按依伺服器冷卻時間連擊 |
| Q | 幽冥斬，360° 範圍傷害 |
| W | 冥界祝福，強化下一次命中 |
| E | 幽冥閃現，可穿牆瞬移到合法落點，落地加速後短暫疲勞 |
| R | 死亡領域，八秒內強化普攻 |
| Esc | 暫停或繼續，正式考核也會同步停止醫院時鐘 |

普攻 CD 0.8 秒，揮空縮至 0.4 秒。Q、W、E、R 的 CD 依序為 4、6、5、30 秒，消耗 15、10、10、40 EP。起始及上限 100 EP，每秒恢復 2.5。R 可重複使用，領域內普攻 CD 0.4 秒。

在「遊戲設定」的操作區點選按鍵，再按英文字母、主鍵盤數字或 Space。使用實體位置 `KeyboardEvent.code`，不支援組合鍵、重複綁定或改綁 Esc 與滑鼠。可單獨恢復按鍵，也可重設全部設定。切換視窗、開啟設定或切換模式時會停止連擊。

連續用一般普攻打同一人，傷害從 100% 逐刀降到 90%、80%、70%、60%、50%，最低五成。用一般普攻命中另一人就恢復。揮空、等待、移動都不會重置。Q 和 W、R 強化攻擊保留完整威力，不增減連擊紀錄。試試普攻 → Q → W → 普攻，套用分級與 HP 上限前共 105 傷害。

急救、手術、交接、預留或轉送中的病患也能受到傷害。SOS 評估中、獲救後 25 秒、已收割及已離院者不能攻擊。收割後病患仍照常就醫，轉送途中會顯示在推床上，醫院按正常流程釋放資源。HP 歸零後若醫院忙碌，最多等 15 秒重試，未成立就回滿 HP，不計分。

E 落地後可立即移動及攻擊。第一秒移速 150%，接著半秒線性降至 75%，再用 1.5 秒恢復正常。最後 30 秒覺醒時基礎速度從醫護的 70% 升至 100%，可穿牆但仍受地圖邊界、EP、冷卻與保護限制。

閃現預設快速施法。開啟一般施法後，先按閃現鍵預覽，再按左鍵確認。此時不會切換追蹤人物。右鍵或 Esc 取消。其他技能按下即施放。點選下方技能按鈕也可施放。

## 遊戲模式

- **開始考核**先選一種自動發動的權能。開局先模擬 80 秒醫院運作，補足 15 名在院病患後才開始倒數。靠近合法目標，長按普攻可逐刀重新選人。HP 歸零即請求緊急評估，任務成立後 15 秒內未完成可獲得收割獎勵。最後 30 秒解除移動牆壁限制。結束動畫約五秒，死神表現顯示命中率、不同命中人數、實際技能傷害占比、技能次數及步行和閃現距離。切換醫院表現可看同種子對照。正式局結束後，系統會在本機用同一種子重跑無干擾的醫院。對照完成時會自動更新畫面和歷史成績。若提前離開、重開或模擬失敗，仍可查看單場統計。
- **冥界訓練場**提供大王帶領的十三步操作練習與不限時假人練習。完成指定操作後按下一步，可返回、重練或跳過。救援示範使用假人，不占醫院名額。可跳過教學、調整假人分級、EP、技能 CD 與覺醒。權能實測另外啟動獨立醫院，三分鐘後回到假人練習，可提前返回。訓練不保存成績。
- **死神大王的簡報**有八章，台詞及完成條件可在 `game/config/story.json` 修改。第一章維持全院視角，事件會標示人物與路線。點人物可手動追蹤，按「全景」返回。預設由玩家逐步前進。點擊下方對話框可立即讀完本句。純等待步驟會在背景推進醫院模擬，到達指定條件後停住。可選章、重播、跳過、切換 1×、2×、4× 或自動播放。上一步及重播會從原情境重新模擬。原始九場展示仍可由 EOS Dashboard 進入。
- **歷史成績**保存最近 100 局及個人最佳。**遊戲設定**提供改鍵、音效、施法、HUD 和特效選項。成績及設定存在瀏覽器 localStorage，不同瀏覽器、主機名稱或連接埠各自獨立。
- **關於專題**介紹原始 EOS Scheduler 與遊戲層的分工。

### 被動權能

| 權能 | 作用 |
| --- | --- |
| 冥界騷動 | 每 40 秒請求最多三次合法 SOS，目標不足時只建立可用的任務 |
| 命運召喚 | 每 30 秒額外召喚一輛救護車，全局增加 5 輛 |
| 冥界詛咒 | 每十五秒，使最多三位留觀病患提前產生巡房需求，增加護理師的工作量。 |

完整規則與設定檔請見 [GAME_DESIGN.md](GAME_DESIGN.md)。

## Docker 與 Web 服務

從 repository 根目錄使用 Docker BuildKit。建置需連網下載 Python 基礎映像、C 編譯器和 Python 套件。遊戲直接依賴列於 `game/requirements.txt`，建置時只複製必要的 Core 原始碼、地圖與遊戲檔案，透過 `game/Dockerfile.dockerignore` 限制建置內容。

```bash
docker build -f game/Dockerfile -t er-reaper:v0.4.1 .
docker run --rm -d --name er-reaper --read-only --cap-drop=ALL --security-opt=no-new-privileges -p 127.0.0.1:8765:8765 er-reaper:v0.4.1
curl --fail http://127.0.0.1:8765/healthz
docker stop -t 20 er-reaper
```

健康檢查成功後打開 http://127.0.0.1:8765/ 。最後一行是停止指令，請在遊玩結束後執行。容器以 UID 10001 執行，只有遊戲 Web 服務在容器內監聽 8765。不要額外發布 Core 連接埠，或在宿主機直接使用容器專用的 `--container`。SIGTERM 會觸發關閉與子程序清理。

### 更新現有 Render Web Service

保留原有 Docker 服務、Singapore 區域與 Free 方案。確認連結 `lattalab/EOS-final-proj` 的 `game/reaper-challenge`，Root Directory 留空，Dockerfile 為 `game/Dockerfile`，Build Context 為 repository 根目錄。Health Check Path 可用 `/healthz`。

1. 在 Environment 核對 `GAME_PUBLIC_ORIGIN`。已填入正確的公開 HTTPS 網址即可保留。未設定時使用 Render 提供的 `RENDER_EXTERNAL_URL`，只接受確切的 HTTPS 子網域 `*.onrender.com`，不接受設定值帶萬用字元。自訂網域需明確填入 `GAME_PUBLIC_ORIGIN`，不要附帶路徑或查詢參數。僅允許該公開來源及本機，不開放所有 Host。
2. 保留平台提供的 `PORT`。容器在 `0.0.0.0` 監聽該埠，未指定時為 8765。Core 永遠只監聽容器內回送位址。公開網站自動使用同源 WSS。
3. 如果關閉 Auto-Deploy，在服務的 Deploys 頁面選 **Manual Deploy → Deploy latest commit**。等待狀態變為 Live，核對 Git Commit。部署會中止現有考核，瀏覽器需重新整理。
4. 使用 Dashboard 實際顯示的網址檢查 `/healthz`，再開首頁，確認 HTML 的 `application-version` 為 `0.4.1`。試開訓練、重整頁面、回主選單，確認連線與操作。

[Render Free](https://render.com/docs/free) 在 15 分鐘沒有入站流量後休眠，冷啟動需等待。每個 workspace 每月共用 750 小時。[Free Web Service](https://render.com/docs/compute-plans) 配置 0.1 CPU、512 MB。流量取決於 workspace 方案，請在 Dashboard 查看 [outbound bandwidth](https://render.com/docs/outbound-bandwidth) 使用量。不要用定時請求阻止休眠。資源受限時，開場及結算對照可能較慢。

### Cloudflare Tunnel 與手機連線

原版 EOS 的 Gateway 專供原始網站使用。遊戲使用獨立的同源入口。下列操作會對外開放服務，開始前請確認 8765 空閒且願意讓取得網址的人連線。現有服務若佔用該埠請先停止。請勿將私密資料填入遊戲。

1. 在第一個終端機執行 `cloudflared tunnel --url http://127.0.0.1:8765`，保留該程序。複製它輸出的完整 HTTPS 網址。此刻遊戲尚未啟動。
2. 在第二個終端機設定確切來源並啟動，將範例網址換成剛取得的網址，勿含路徑。選擇以下其中一種啟動方式。

```bash
export GAME_PUBLIC_ORIGIN=https://your-assigned-name.trycloudflare.com
docker run --rm --name er-reaper --read-only --cap-drop=ALL --security-opt=no-new-privileges -e GAME_PUBLIC_ORIGIN -p 127.0.0.1:8765:8765 er-reaper:v0.4.1
```

或在設定同一環境變數後執行 `game/.runtime/venv/bin/python -m game.app`。確認本機啟動訊息顯示的埠與 Tunnel 一致。

3. 手機與其他電腦打開該 HTTPS 網址，遊戲自動使用同主機的 WSS。每個瀏覽器需允許 Cookie。可先從手機檢查網址下的 `/healthz`。若顯示 Invalid host header，請確認來源及轉送的 Host 完全一致。
4. 先在第一個終端機按 Ctrl+C 關閉 Tunnel，再停止遊戲。容器可使用 `docker stop -t 20 er-reaper`。結束後執行 `unset GAME_PUBLIC_ORIGIN`。

[Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) 適合臨時測試，網址可能改變。換網址後需重設公開來源並重啟，瀏覽器的舊成績也會留在舊來源。長期服務建議以固定網域、受管理的 Tunnel 或 HTTPS 反向代理轉送 HTTP 與 [WebSocket](https://developers.cloudflare.com/network/websockets/)，保留原始 Host 和 Origin，允許 Upgrade，設定足夠的長連線逾時及入口限流。憑證與密鑰應由主機或平台管理。公開前請在實際網路驗收、更新依賴、限制存取對象並監控資源。

### 容量與隔離

可透過啟動環境變數調整正整數上限，Docker 使用 `-e 名稱=數值`。

| 名稱 | 預設 | 用途 |
|---|---:|---|
| GAME_MAX_ACTIVE | 1 | 同時使用醫院的名額。考核、對照、權能試驗與簡報共用，主選單及假人練習不占用 |
| GAME_MAX_SESSIONS | 2 | 連線與保留重連名額合計，包含主選單 |
| GAME_IDLE_SECONDS | 300 | 無玩家訊息逾時 |
| GAME_RECONNECT_SECONDS | 30 | 離線保留秒數 |
| GAME_HTTP_RATE | 160 | 全服務 HTTP 請求每秒補充額度，健康檢查除外 |
| GAME_MESSAGE_RATE | 120 | 每位玩家 WebSocket 每秒訊息額度 |
| GAME_MESSAGE_BYTES | 2048 | 單則 WebSocket 輸入上限 |

採用單一 ASGI worker。每位玩家有伺服器簽發的 HttpOnly、SameSite Cookie，公開 HTTPS 入口另設 Secure。伺服器驗證 Origin、回合 ID、行動及資源限制。工作階段、密鑰與 Core 都在本機記憶體，重新啟動會中止未完成的遊戲，請重新整理頁面。歷史紀錄在玩家瀏覽器，無須持久化磁碟。若流量超過可用名額，請稍後重新整理。不同玩家請使用不同瀏覽器設定檔或不同裝置。

選用能長時間運行、支援 WebSocket、子程序與本機 TCP 的 Linux VM 或容器主機。非 Free 主機可從 2 vCPU、1 GiB 記憶體起步，設定 GAME_MAX_ACTIVE=2 驗證兩局獨立考核，再依實機負載調整。這是預留餘量的部署建議。每個醫院使用一個 C 程序，結算先關閉原局再重跑對照，其他玩家在線時會縮小推進批次。目前只測兩名同時遊玩，請勿直接擴充至多 worker 或多副本，這會分散工作階段與簽章金鑰。靜態網站託管無法單獨運行此後端。

## 驗證

從 repository 根目錄執行。已有虛擬環境時可替換 Python 路徑。

```bash
source game/.runtime/venv/bin/activate
python -m unittest discover -s game/tests -v
python -m pip install playwright
python -m playwright install chromium --only-shell
python -m unittest game.tests.browser -v
python -m game.tests.population balance
python -m game.tests.profile_round disturb 9
python -m game.tests.profile_round summon 9
python -m game.tests.profile_round --render summon
python -m game.tests.profile_round --render summon --touch
```

瀏覽器測試會啟動獨立服務，以鍵鼠和 Chromium 觸控模擬走完十三步教學，另含一次真實 180 秒考核及同 Seed 對照。Linux 缺少瀏覽器系統函式庫時可使用 Playwright 的 `install-deps chromium`。遊戲本身不需要 Playwright。

原始專題回歸測試依照 EOS README 執行。測試會建立自己的模擬情境，請勿對正在展示的服務執行重設。

```bash
python -m pip install -r server/requirements.txt
make -C rpi
python -m unittest discover -s tests -v
python tests/run_browser.py
```

## 已知限制

- 桌面建議至少 1280×720，手機建議橫向。觸控已用 Chromium 模擬，尚未以實體手機驗收。原生 Windows 缺 POSIX 執行環境，請用 WSL2。未在實體 Windows 或 Raspberry Pi 上驗收。
- 網路中斷時瀏覽器自動重連。未暫停的考核時間持續流逝，若遊戲服務或 Core 故障則需重新開局。沒有整局存檔。
- NPC 路徑採原始 250 ms 步進與畫面插值。人群重疊、轉送或換路瞬間可能有視覺差異。遊戲判定以伺服器為準。
- 有效按鈴、留觀與搶占次數受當局負載、角色資格與玩家行動影響。固定 Seed 可重播事件安排，無法固定玩家介入後的結果。
- 原始 Core 目前沒有能同步候診病患位置、SOS 與醫護路徑的自主移動指令。候診座位與移動沿用原版。
- 原始 Core 上限為九名護理師。開局和命運召喚情境可能長時間亮紅燈。效能測試指令會各自啟動單一 Core，建議依序執行。
- 正式考核每次隨機開局。開發用的固定 Seed 只在測試與簡報中指定。以高負載環境遊玩時若連擊停止，請重新按下普攻鍵。伺服器收不到持續按住的訊號時會主動停止連擊。
