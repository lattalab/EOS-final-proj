"""Playwright acceptance against the normal launcher and the real monotonic clock."""

import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


class Browser(unittest.TestCase):
    def setUp(self):
        self.process = subprocess.Popen(
            [sys.executable, "-m", "game.app"],
            cwd=ROOT,
            env=dict(os.environ, GAME_MAX_ACTIVE="2") if self._testMethodName == "test_independent_players" else None,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self.stop)
        url = self.process.stdout.readline().split("http://")[1].split()[0]
        self.port = int(url.split(":")[-1])
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.browser = self.pw.chromium.launch()
        self.addCleanup(self.browser.close)
        self.url = "http://" + url
        mobile = self._testMethodName.startswith("test_touch")
        self.page = p = self.browser.new_page(
            viewport={"width": 844, "height": 390} if mobile else {"width": 1366, "height": 768},
            has_touch=mobile, is_mobile=mobile,
        )
        self.errors = []
        p.on("pageerror", lambda e: self.errors.append(str(e)))
        p.on(
            "console",
            lambda e: self.errors.append(e.text) if e.type == "error" else None,
        )
        p.set_default_timeout(7000)
        self.observer = """const Original=WebSocket;
            window.WebSocket=class extends Original {
              constructor(...args) {
                super(...args);window.channel=this;
                this.addEventListener('message',e=>{
                  let data=JSON.parse(e.data);
                  if(data.mode) window.state=data;
                  if(data.locked) window.lastLock=data.locked;
                  if(data.board) window.board=data.board;
                });
              }
            }"""
        p.add_init_script(self.observer)
        p.goto(self.url)
        self.wait("window.state?.mode==='menu'")

    def stop(self):
        self.process.terminate()
        self.process.wait(8)
        self.process.stdout.close()
        if hasattr(self, "port"):
            with socket.socket() as sock:
                self.assertNotEqual(sock.connect_ex(("127.0.0.1", self.port)), 0)

    def click(self, action):
        self.page.locator(f'[data-do="{action}"]:visible').first.click()

    def wait(self, condition, timeout=7000):
        # Playwright's wait_for_function uses in-page eval on reload, blocked by CSP.
        deadline = time.monotonic() + timeout / 1000
        while not self.page.evaluate("Boolean(" + condition + ")"):
            if time.monotonic() > deadline:
                self.fail("Timed out waiting for " + condition)
            self.page.wait_for_timeout(120 if timeout > 20000 else 45)

    def snap(self, name):
        if os.getenv("GAME_CAPTURE"):
            directory = ROOT / "game/.test_artifacts"
            directory.mkdir(exist_ok=True)
            # Compositing a full PNG on a shared host can outlast the input timeout.
            self.page.screenshot(path=directory / f"{name}.png", timeout=30000)

    def test_real_round(self):
        p = self.page
        self.assertTrue(
            p.evaluate("""async () => { const el = document.querySelector("#portrait .king");
          const url = getComputedStyle(el).backgroundImage.split('"')[1]; const img=new Image();
          img.src=url; await img.decode(); return img.naturalWidth===1672 && img.naturalHeight===941; }""")
        )
        self.snap("menu")
        self.click("exam")
        self.assertEqual(p.locator("#seed").count(), 0)
        self.click("power-curse")
        expect(p.locator(".quote p").first).to_contain_text("巡房")
        self.click("power-summon")
        self.snap("opening")
        start = time.monotonic()
        self.click("begin")
        self.wait("state.mode==='exam' && state.t>0.5")
        seed = p.evaluate("state.seed")
        self.assertTrue(0 < seed <= 2147483647)
        p.keyboard.press("Escape")
        self.wait("state.paused")
        frozen = p.evaluate("[state.t,board.simulation.clock_ms,state.powerAt]")
        p.wait_for_timeout(500)
        self.assertEqual(frozen, p.evaluate("[state.t,board.simulation.clock_ms,state.powerAt]"))
        p.keyboard.press("Escape")
        self.wait("!state.paused")
        self.assertEqual(p.locator("#line").evaluate("el => getComputedStyle(el).pointerEvents"), "none")
        self.snap("exam")
        expect(p.locator("#load")).to_contain_text("人")
        expect(p.locator("#led")).to_have_class(p.evaluate("board.resource_load.state"))
        self.assertFalse(self.errors, self.errors[:3])
        self.wait("state.t>=22", 30000)
        box = p.locator("#floor").bounding_box()
        p.mouse.click(
            box["x"] + box["width"] * 0.12,
            box["y"] + box["height"] * 0.34,
            button="right",
        )
        self.wait("state.pos[1]<36", 12000)
        p.mouse.move(box["x"] + box["width"] * 0.08, box["y"] + box["height"] * 0.23)
        p.keyboard.press("r")
        p.keyboard.press("w")
        p.keyboard.press("q")
        p.keyboard.down("Space")
        self.wait("state.used.attack>=4")
        p.keyboard.up("Space")
        p.evaluate("channel.close()")
        self.wait("channel.readyState===1 && state.t>=28", 10000)
        self.wait("state.lastPower===1", 10000)
        expect(p.locator("#power")).to_contain_text("上次新增 1 輛救護車")
        self.snap("rush")
        self.wait("state.phantom", 140000)
        self.snap("final")
        self.wait("state.ended", 40000)
        print(
            "Round seconds",
            time.monotonic() - start,
            p.evaluate("state.stats"),
            flush=True,
        )
        self.assertEqual(p.evaluate("state.t"), 180)
        print("Score", p.evaluate("state.score"))
        self.assertEqual(
            p.evaluate("state.score"),
            p.evaluate("Object.values(state.points).reduce((s,r)=>s+r.base+r.bonus,0)"),
        )
        self.assertNotEqual(p.evaluate("state.used.zone"), 0)
        self.assertEqual(p.evaluate("state.stats.ambulance"), 9)
        self.assertEqual(p.evaluate("state.successes"), 5)
        self.assertEqual(p.evaluate("state.stats.summoned.length"), 5)
        expect(p.locator("#finale")).to_be_visible()
        self.wait("document.querySelector('#panel').open", 9000)
        expect(p.locator("#panel")).to_contain_text("考核結算")
        expect(p.locator("#panel")).to_contain_text("不同命中人數")
        expect(p.locator("#panel")).to_contain_text("技能傷害占比")
        self.assertTrue(p.evaluate("state.performance.walked>0 && state.performance.skill<=state.performance.damage"))
        self.assertEqual(p.evaluate("state.performance"), p.evaluate(
            "JSON.parse(localStorage['reaper.v1.records'])[0].performance"))
        self.snap("result")
        self.click("hospital")
        expect(p.locator("#panel")).to_contain_text("平均資源占用")
        expect(p.locator(".impact.paired")).to_be_visible(timeout=60000)
        expect(p.locator(".timeline i")).to_have_count(360)
        self.assertTrue(p.evaluate("""() => [...document.querySelectorAll('.timeline i')].every(el =>
            getComputedStyle(el).backgroundColor === getComputedStyle(el).color &&
            el.getBoundingClientRect().height >= 12 && el.getBoundingClientRect().width > 0)"""))
        self.assertEqual(p.evaluate("JSON.parse(localStorage['reaper.v1.records'])[0].comparison.ambulance"), 4)
        self.assertNotRegex(p.locator(".impact").inner_text(), "NaN|Infinity|undefined")
        self.snap("hospital")
        p.set_viewport_size({"width": 1280, "height": 720})
        p.locator(".impact summary").click()
        self.assertTrue(p.evaluate("document.querySelector('#panel').scrollWidth <= document.querySelector('#panel').clientWidth"))
        self.snap("metrics")
        self.click("performance")
        expect(p.locator("#panel")).to_contain_text("普攻命中率")
        self.assertTrue(
            p.evaluate(
                "document.querySelector('#panel').scrollWidth <= document.querySelector('#panel').clientWidth"
            )
        )
        self.click("begin")
        self.wait("!state.ended && state.t<3")
        self.assertEqual(p.evaluate("state.used.attack"), 0)
        self.assertNotEqual(p.evaluate("state.seed"), seed)
        self.assertEqual(p.evaluate("state.score"), 0)
        p.keyboard.press("Escape")
        self.click("exit")
        self.click("home")
        self.wait("state.mode==='menu'")
        self.click("history")
        expect(p.locator("#panel")).to_contain_text("個人最佳")
        self.assertNotIn(str(seed), p.locator("#panel").inner_text())
        self.click("record-0")
        expect(p.locator("#panel")).to_contain_text("命運召喚")
        # Reopen the actual completed report on a phone, with a fresh session.
        storage = p.context.storage_state()
        phone = self.browser.new_page(viewport={"width":667, "height":375},
                                      is_mobile=True, has_touch=True,
                                      storage_state={"cookies":[], "origins":storage["origins"]})
        phone.goto(self.url)
        expect(phone.locator("#connection")).to_be_hidden()
        for action in ("history", "record-0", "hospital"):
            phone.locator(f'[data-do="{action}"]:visible').first.tap()
            self.assertTrue(phone.locator("#panel").evaluate("el=>el.scrollWidth<=el.clientWidth"), action)
        expect(phone.locator(".impact.paired")).to_be_visible()
        phone.locator(".impact summary").tap()
        self.assertTrue(phone.locator("#panel").evaluate("el=>el.scrollWidth<=el.clientWidth"))
        phone.close()
        self.assertFalse(self.errors, self.errors[:3])

    def test_harvest_on_map(self):
        """Replay real Core frames through the client, including the trolley rider."""
        from game.adapter.hospital import Hospital, board
        from game.core.engine import Engine

        h = Hospital()
        self.addCleanup(h.close)
        game = Engine("exam", 43, h, power=None)
        game.advance(4.75)
        patient = next(p for p in h.state["patients"] if p["status"] == "surgery")
        code = patient["code"]
        self.assertTrue(game.hit(patient["id"], 150))
        # Replay owns the timeline. Mouse movement must not solicit an unrelated
        # menu frame from the launcher's idle session.
        self.page.evaluate("() => { channel.send = () => {}; }")

        def show(at):
            game.advance(at)
            packet = dict(game.snapshot(), board=board(h.state), id="harvest")
            self.page.evaluate("""packet => channel.dispatchEvent(
                new MessageEvent('message', {data: JSON.stringify(packet)}))""", packet)

        actor = self.page.locator(f'[data-case-actor="{code}"]:visible')
        show(19.75)
        self.assertEqual(game.outcomes[0][2], "bonus")
        expect(actor).to_have_count(1)
        actor.click()
        expect(self.page.locator("#unfollow")).to_contain_text(code)
        show(20)
        expect(self.page.locator("#details")).to_contain_text("已收割 · 醫療照常進行")
        expect(self.page.locator("#details")).not_to_contain_text("HP 100")
        self.click("overview")
        show(36)
        expect(actor).to_have_attribute("data-rider", code)
        show(45)
        expect(actor).to_have_count(1)
        expect(actor).to_have_attribute("data-stage", "recovery")
        show(157)
        self.assertIn(patient["id"], game.director.metrics.discharged)
        expect(actor).to_have_count(0)
        self.assertFalse(self.errors, self.errors[:3])

    def test_hospital_report_handles_missing_samples_and_zero_baselines(self):
        results = self.page.evaluate("""async () => {
          const {hospitalPage} = await import('/ui/report.js');
          const s = {stats:{discharged:1, utilization:{beds:45}}};
          const panel = document.createElement('section');
          panel.innerHTML = hospitalPage(s, {}, false);
          const missing = panel.querySelectorAll('.timeline,.paired').length;
          s.comparison = {discharged:0, timeline:'G', duration:{}, utilization:{beds:40}};
          panel.innerHTML = hospitalPage(s, {}, false);
          const differences = [...panel.querySelectorAll('.metric:not(.head)')]
            .map(el => el.lastElementChild.textContent);
          document.body.append(panel);
          const height = panel.querySelector('.timeline i').getBoundingClientRect().height;
          panel.remove();
          return [missing, differences[0], differences.includes('+5 百分點'), panel.textContent, height];
        }""")
        self.assertEqual(results[:3], [0, "+1", True])
        self.assertNotRegex(results[3], "NaN|Infinity|undefined")
        self.assertGreaterEqual(results[4], 12)

    def test_independent_players(self):
        a = self.page
        b = self.browser.new_page()
        b.add_init_script(self.observer)
        b.goto(self.url)
        expect(b.locator("#connection")).to_be_hidden()
        self.click("exam")
        self.click("power-disturb")
        self.click("begin")
        self.wait("state.mode==='exam'")
        for action in ("exam", "power-summon", "begin"):
            b.locator(f'[data-do="{action}"]:visible').first.click()
        expect(b.locator("#power")).to_contain_text("命運召喚")
        b.keyboard.press("Escape")
        expect(b.locator("#panel")).to_contain_text("已暫停")
        b.wait_for_timeout(600)
        self.assertTrue(b.evaluate("state.paused"))
        signature = "[state.id,state.seed,state.t,state.score,state.power,board.simulation.clock_ms,board.patients]"
        frozen = b.evaluate(signature)
        self.assertNotEqual(a.evaluate("state.id"), frozen[0])
        self.assertNotEqual(a.evaluate("state.seed"), frozen[1])
        a.evaluate("""other=>channel.send(JSON.stringify({id:other,action:"pause",value:true}))""",frozen[0])
        a.evaluate("""()=>channel.send(JSON.stringify({id:state.id,action:"move",point:[13,31]}))""")
        self.wait("state.pos[1]<33", 12000)
        a.keyboard.press("w")
        a.keyboard.press("r")
        a.keyboard.press("q")
        a.keyboard.down("Space")
        self.wait("state.used.attack>=2")
        a.keyboard.up("Space")
        self.assertFalse(a.evaluate("state.paused"))
        self.assertEqual(a.evaluate("state.power"),"disturb")
        self.assertEqual(b.evaluate(signature),frozen)
        self.assertEqual(b.evaluate("state.used.sweep"),0)
        busy = self.browser.new_page()
        busy.goto(self.url)
        expect(busy.locator("#connection")).to_contain_text("忙碌")
        busy.close()
        a.evaluate("channel.close()")
        self.wait("channel.readyState===1 && state.t>4")
        self.assertEqual(b.evaluate(signature),frozen)
        self.click("menu")
        self.click("exit")
        self.click("home")
        self.wait("state.mode==='menu'")
        self.assertEqual(b.evaluate(signature),frozen)
        b.keyboard.press("Escape")
        b.wait_for_timeout(900)
        self.assertGreater(b.evaluate("state.t"),frozen[2])
        b.close()
        self.assertFalse(self.errors,self.errors[:3])

    def touch_driver(self):
        p = self.page
        cdp = p.context.new_cdp_session(p)
        points = {}
        origins = {}

        def finger(i, selector=None, dx=0, dy=0, cancel=False):
            if cancel:
                points.clear()
                kind = "touchCancel"
            elif selector:
                # Measure once on contact. Drag distances are relative to that
                # point, independent of button press effects and layout work.
                if i not in points:
                    origins[i] = p.locator(selector).bounding_box()
                box = origins[i]
                kind = "touchMove" if i in points else "touchStart"
                points[i] = dict(id=i, x=box["x"]+box["width"]/2+dx, y=box["y"]+box["height"]/2+dy)
            else:
                points.pop(i)
                kind = "touchEnd"
            cdp.send("Input.dispatchTouchEvent", dict(type=kind, touchPoints=list(points.values())))

        def skill(name):
            return f'[data-do="skill-{name}"]'

        return finger, skill

    def test_touch(self):
        p = self.page
        finger, skill = self.touch_driver()
        self.snap("mobile-menu")
        self.click("about")
        for width, height in ((844,390), (390,844), (667,375)):
            p.set_viewport_size(dict(width=width, height=height))
            self.assertTrue(p.locator("#panel").evaluate("e=>e.scrollWidth<=e.clientWidth"))
            expect(p.locator(".features b")).to_have_count(6)
            self.assertEqual(self.columns(".features"), 1 if width < 600 else 2)
            self.assertEqual(self.columns(".architecture"), 1)
            self.assertEqual(self.columns(".credits"), 1)
        self.click("back")
        self.click("training")
        self.click("tutorial")
        self.wait("state.mode==='tutorial'")
        expect(p.locator("#storybar")).to_contain_text("搖桿")
        expect(p.locator("#storybar .art.king")).to_be_visible()
        attack_button = p.locator(skill("attack")).element_handle()
        finger(1, "#stick", -35)
        self.wait("state.step===0 && state.lesson.ready")
        finger(1)
        self.click("lesson-lessonNext")
        self.wait("state.step===1")
        expect(p.locator("#storybar")).to_contain_text("最近")
        self.assertTrue(attack_button.evaluate("el => el.isConnected"))
        self.click("skip")
        self.wait("state.mode==='practice'")
        self.click("menu")
        self.click("exit")
        self.wait("state.mode==='menu'")
        self.click("training")
        self.click("practice")
        self.wait("state.mode==='practice'")
        self.snap("mobile")
        for w,h in [(667,375),(740,360),(844,390)]:
            p.set_viewport_size(dict(width=w,height=h))
            self.assertTrue(p.evaluate("""() => ['#stick','#abilities','#viewport','header'].every(sel=>{
              const e=document.querySelector(sel), r=e.getBoundingClientRect();
              return r.left>=0 && r.top>=0 && r.right<=innerWidth+1 && r.bottom<=innerHeight+1 &&
                e.scrollWidth<=e.clientWidth+5;
            })"""))
            self.assertTrue(p.evaluate("""() => {
              const [q,w,e,r,a]=['sweep','empower','blink','zone','attack'].map(
                n=>document.querySelector('[data-do=skill-'+n+']').getBoundingClientRect());
              return q.top===w.top && e.top===r.top && q.left===e.left && w.left===r.left &&
                q.right<w.left && q.bottom<e.top && r.bottom<a.top && a.width>q.width &&
                document.querySelector('#stick').getBoundingClientRect().right<q.left;
            }"""))
        self.wait("state.touch && state.preview===2")
        expect(p.locator("#controls")).to_contain_text("T2")
        p.locator(skill("blink")).tap()
        expect(p.locator("#toast")).to_contain_text("拖曳瞄準")
        self.assertEqual(p.evaluate("state.used.blink"), 0)
        p.locator('[data-case-actor="T1"]').tap()
        expect(p.locator("#unfollow")).to_be_visible()
        p.locator("#unfollow").tap()
        p.locator(skill("attack")).tap()
        self.wait("state.used.attack===1 && !!window.lastLock")
        self.assertEqual(p.evaluate("lastLock[1]"), [19,49])
        expect(p.locator("#controls")).to_contain_text("HIT")
        self.assertEqual(p.evaluate("lastLock[3]"), 360)
        self.wait("state.t>=state.cd.attack")
        finger(1, skill("attack"))
        finger(1, skill("attack"), -36)
        finger(1)
        self.wait("state.used.attack===2")
        self.assertEqual(p.evaluate("lastLock[1]"), [19,49])
        self.wait("state.t>=state.cd.attack")
        finger(1,"#stick",35)
        self.wait("state.pos[0]>18.5")
        finger(2,skill("attack"))
        finger(2,skill("attack"),-30)
        self.wait("state.used.attack>=4")
        self.assertEqual(p.evaluate("lastLock[3]"), 360)
        finger(1,cancel=True)
        p.wait_for_timeout(350)
        before = p.evaluate("[state.pos,state.used.attack]")
        p.wait_for_timeout(1600)
        self.assertEqual(before,p.evaluate("[state.pos,state.used.attack]"))
        self.assertGreater(before[0][0],18.5)
        for name in ["sweep","empower","zone"]:
            p.locator(skill(name)).tap()
            self.wait(f"state.used.{name}===1")
        e = skill("blink")
        finger(1,e)
        finger(1,e,-54,-5)
        self.wait("!!state.landing && state.canBlink")
        finger(1,e)
        finger(1)
        self.wait("!state.landing")
        self.assertEqual(p.evaluate("state.used.blink"),0)
        finger(1,e)
        finger(1,e,-68,0)
        self.wait("!!state.landing && state.canBlink")
        destination = p.evaluate("state.landing")
        finger(1)
        self.wait("state.used.blink===1")
        self.assertEqual(destination,p.evaluate("state.pos"))
        self.wait("state.t>=state.cd.blink")
        p.locator(e).tap()
        self.wait("state.used.blink===2")
        self.assertGreater(p.evaluate("state.pos[0]"), destination[0])
        self.assertEqual(p.evaluate("[scrollX,scrollY]"),[0,0])
        self.click("menu")
        self.wait("state.paused")
        self.click("settings")
        p.select_option('[data-pref=mode]',"desktop")
        expect(p.locator("#stick")).to_be_hidden()
        p.select_option('[data-pref=mode]',"touch")
        self.click("back")
        self.wait("!state.paused")
        p.set_viewport_size({"width":390,"height":844})
        expect(p.locator("#rotate")).to_be_visible()
        p.set_viewport_size({"width":844,"height":390})
        self.assertEqual(p.evaluate("state.used.blink"),2)
        self.click("menu")
        self.click("exit")
        self.wait("state.mode==='menu'")
        self.click("brief")
        self.click("chapter-6")
        self.wait("state.chapter===6")
        self.snap("mobile-story")
        self.click("home")
        self.wait("state.mode==='menu'")
        self.click("exam")
        self.click("power-summon")
        self.click("begin")
        self.wait("state.mode==='exam'")
        expect(p.locator("#timer-power")).to_contain_text("命運召喚")
        self.snap("mobile-exam")
        self.assertFalse(self.errors,self.errors[:3])

    def columns(self, selector):
        return self.page.locator(selector).evaluate(
            "el => new Set([...el.children].map(child => child.offsetLeft)).size"
        )

    def test_controls(self):
        p = self.page
        self.assertTrue(
            p.evaluate("""async () => { const el = document.querySelector("#portrait .king");
          const url = getComputedStyle(el).backgroundImage.split('"')[1]; const img=new Image();
          img.src=url; await img.decode(); return img.naturalWidth===1672 && img.naturalHeight===941; }""")
        )
        self.snap("menu")
        self.click("exam")
        self.click("power-disturb")
        expect(p.locator("#panel .quote p")).to_be_visible()
        p.locator("#panel .quote").click()
        expect(p.locator("#panel .quote p")).to_contain_text("每四十秒")
        expect(p.locator("#panel [data-do=voice]")).to_have_count(0)
        self.snap("opening")
        self.click("back")
        self.click("about")
        expect(p.locator(".about section")).to_have_count(4)
        expect(p.locator(".features b")).to_have_count(6)
        expect(p.locator(".architecture div")).to_have_count(4)
        self.assertEqual(self.columns(".features"), 3)
        self.assertEqual(self.columns(".architecture"), 7)
        self.assertEqual(self.columns(".credits"), 2)
        expect(p.locator(".about")).to_contain_text("從課堂專題到遊戲")
        expect(p.locator(".about")).to_contain_text("動態提升優先權")
        expect(p.locator(".features")).to_contain_text("避免同一資源被重複分配")
        self.assertTrue(p.locator("#panel").evaluate("el => el.scrollWidth <= el.clientWidth"))
        self.assertEqual(p.locator(".architecture span").all_text_contents(),
                         ["HTTP / WebSocket", "TCP Socket", "GPIO"])
        self.assertEqual([title.removeprefix("✦　") for title in p.locator(".features b").all_text_contents()],
                         ["Priority Scheduling", "Aging & Starvation", "Preemption & Resume",
                          "Synchronization & Resource Protection", "Multithreading", "Timer & I/O"])
        expect(p.locator(".about")).to_contain_text("三人團隊")
        expect(p.locator(".about")).to_contain_text("個人延伸開發")
        expect(p.locator(".about")).to_contain_text("並非實際醫療系統")
        self.click("back")
        expect(p.locator("#panel")).to_be_hidden()
        self.click("training")
        self.click("practice")
        self.wait("state.mode==='practice'")
        self.snap("practice")
        box = p.locator("#floor").bounding_box()
        p.mouse.move(box["x"] + box["width"] * 0.13, box["y"] + box["height"] * 0.49)
        self.wait("state.preview===1")
        p.locator('[data-case-actor="T1"]').click()
        expect(p.locator("#unfollow")).to_be_visible()
        self.assertEqual(p.evaluate("state.used.attack"), 0)
        self.click("overview")
        p.keyboard.down("Space")
        self.wait("state.used.attack===2")
        p.evaluate("window.dispatchEvent(new Event('blur'))")
        p.wait_for_timeout(3200)
        p.keyboard.up("Space")
        self.assertEqual(p.evaluate("state.used.attack"), 2)
        self.assertEqual(p.evaluate("scrollY"), 0)
        p.keyboard.press("Escape")
        self.click("settings")
        self.snap("settings")
        expect(p.locator("#panel [data-pref=voice], #panel [data-pref=mute]")).to_have_count(0)
        self.click("bind-attack")
        p.keyboard.press("q")
        expect(p.locator("#warning")).to_contain_text("已被使用")
        p.keyboard.press("Tab")
        expect(p.locator("#warning")).to_contain_text("保留")
        p.keyboard.press("a")
        self.click("bind-blink")
        p.keyboard.press("x")
        p.locator("[data-pref=normal]").check()
        self.click("back")
        self.wait("!state.paused")
        expect(p.locator("#abilities")).to_contain_text("A")
        expect(p.locator("#controls")).to_contain_text("A 揮刀")
        p.keyboard.press("Space")
        p.wait_for_timeout(200)
        self.assertEqual(p.evaluate("state.used.attack"), 2)
        p.keyboard.press("a")
        self.wait("state.used.attack===3")
        p.keyboard.press("x")
        p.locator('[data-case-actor="T1"]').click()
        self.wait("state.used.blink===1")
        expect(p.locator("#unfollow")).to_be_hidden()
        self.assertEqual(p.evaluate("state.used.attack"), 3)
        p.keyboard.press("x")
        p.keyboard.press("Escape")
        expect(p.locator("#panel")).to_be_hidden()
        p.locator("[data-tool=instant]").check()
        self.wait("state.tools.instant")
        p.keyboard.down("q")
        p.keyboard.down("q")
        p.keyboard.up("q")
        self.wait("state.used.sweep===1")
        self.click("lab-disturb")
        self.wait("state.mode==='lab' && state.power==='disturb'")
        self.assertEqual(p.evaluate("state.score"), 0)
        self.click("practice")
        self.wait("state.mode==='practice' && !state.power")
        self.assertFalse(p.evaluate("state.tools.instant"))
        self.click("menu")
        self.click("exit")
        self.wait("state.mode==='menu'")
        p.reload()
        self.wait("window.state?.mode==='menu'")
        self.click("training")
        self.click("tutorial")
        self.wait("state.mode==='tutorial'")
        box = p.locator("#floor").bounding_box()
        p.mouse.click(
            box["x"] + box["width"] * 0.16,
            box["y"] + box["height"] * 0.49,
            button="right",
        )
        self.wait("state.step===0 && state.lesson.ready")
        self.click("lesson-lessonNext")
        self.wait("state.step===1")
        expect(p.locator("#storybar")).to_contain_text("A 揮刀")
        self.snap("tutorial")
        self.click("skip")
        self.wait("state.mode==='practice'")
        self.assertEqual(p.evaluate("state.tools.instant"), False)
        self.click("menu")
        self.click("settings")
        self.click("keys")
        expect(p.locator("[data-do=bind-attack]")).to_have_text("Space")
        self.click("reset")
        self.click("back")
        self.assertEqual(
            p.evaluate("JSON.parse(localStorage['reaper.v1.settings']).keys.blink"),
            "KeyE",
        )
        self.assertFalse(self.errors, self.errors[:3])

    def test_guided_combat(self):
        self.guided_combat(False)

    def test_touch_guided_combat(self):
        self.guided_combat(True)

    def guided_combat(self, mobile):
        p = self.page
        if mobile:
            finger, skill = self.touch_driver()
            p.set_viewport_size(dict(width=667, height=375))

        def use(action):
            if mobile:
                p.locator(skill(action)).tap()
            else:
                p.keyboard.press(dict(attack="Space", sweep="q", empower="w", blink="e", zone="r")[action])

        self.click("training")
        self.click("tutorial")
        self.wait("state.mode==='tutorial'")

        def point(x, y=49, move=False):
            box = p.locator("#floor").bounding_box()
            pos = box["x"] + box["width"] * x / 100, box["y"] + box["height"] * y / 100
            if move:
                p.mouse.click(*pos, button="right")
            else:
                p.mouse.move(*pos)

        def swing(x=20):
            self.wait("state.t>=state.cd.attack")
            if not mobile:
                point(x)
            hits = p.evaluate("state.hits")
            use("attack")
            self.wait(f"state.hits>{hits}")

        def proceed():
            step = p.evaluate("state.step")
            self.wait("state.lesson.ready")
            self.assertEqual(step, p.evaluate("state.step"))
            self.click("lesson-lessonNext")
            self.wait(f"state.step==={step+1}" if step < 12 else "state.mode==='practice'")

        if mobile:
            finger(1, "#stick", -35)
            self.wait("state.lesson.ready && state.touch")
            finger(1)
        else:
            point(14, move=True)
        proceed()
        swing()
        proceed()
        for _ in range(3):
            swing()
        proceed()
        swing()
        expect(p.locator("#controls")).to_contain_text("×0.9")
        swing()
        proceed()
        if mobile:
            self.wait("state.preview===2")
            finger(1, "#stick", -35)
            self.wait("state.preview===1")
            finger(1)
        swing(12)
        self.assertEqual(p.evaluate("state.damage[1]"), 25)
        proceed()
        use("sweep")
        proceed()
        use("empower")
        swing()
        proceed()
        if mobile:
            finger(1, skill("blink"))
            finger(1, skill("blink"), 0, -60)
            self.wait("state.canBlink && state.landing[1]<42")
            finger(1)
        else:
            point(18,31)
            use("blink")
        expect(p.locator("#energy")).to_contain_text("幽冥加速")
        expect(p.locator("#energy")).to_contain_text("閃現疲勞")
        proceed()
        use("zone")
        swing()
        proceed()
        swing()
        use("sweep")
        use("empower")
        swing()
        expect(p.locator("#storybar")).to_contain_text("105")
        proceed()
        use("zone")
        use("empower")
        swing()
        swing()
        self.wait("!!state.active[2]")
        self.wait("state.shields[2]>state.t")
        expect(p.locator("#storybar")).to_contain_text("25 秒")
        proceed()
        proceed()
        if mobile:
            finger(1, "#stick", 0, -35)
            self.wait("state.phantom && state.pos[1]<42")
            finger(1)
        else:
            point(18, 30, move=True)
        proceed()
        self.assertFalse(self.errors, self.errors[:3])

    def test_story(self):
        p = self.page
        p.set_viewport_size({"width": 1280, "height": 720})
        self.click("brief")
        self.click("chapter-3")
        self.wait("state.chapter===3 && state.brief.ready")
        self.click("next")
        self.wait("document.querySelector('#viewport').classList.contains('case-zoom')")
        self.click("brief")
        self.click("chapter-1")
        self.wait("state.chapter===1 && !document.querySelector('#floor').style.transform")
        expect(p.locator("#unfollow")).to_be_hidden()
        for i in range(1, 9):
            self.wait(f"state.chapter==={i} && state.brief.index===0 && state.brief.ready")
            self.assertEqual(p.evaluate("board.presentation.stage"), i)
            self.assertFalse(p.evaluate("!!state.brief.focus.code"))
            t = p.evaluate("board.simulation.clock_ms")
            box = p.locator("#storybar .quote p")
            expect(box).to_be_visible()
            expect(p.locator("#storybar .art.king")).to_be_visible()
            box.click()
            expect(box.locator("span")).to_have_count(0)
            self.assertTrue(p.evaluate("""() => {
              const bar = document.querySelector('#storybar').getBoundingClientRect();
              return bar.bottom <= innerHeight && bar.top >= document.querySelector('#viewport')
                .getBoundingClientRect().bottom && document.body.scrollWidth <= innerWidth;
            }"""))
            p.wait_for_timeout(300)
            self.assertEqual(p.evaluate("board.simulation.clock_ms"), t)
            self.click("next")
            self.wait("state.brief.index===1 && state.brief.ready")
            self.assertFalse(p.evaluate("state.brief.error"))
            if i == 1:
                viewport = p.locator("#viewport")
                overview = "!document.querySelector('#floor').style.transform"
                expect(p.locator("#unfollow")).to_be_hidden()
                self.assertTrue(p.evaluate(overview))
                code = p.evaluate("state.brief.focus.code")
                actor = p.locator(f'[data-case-actor="{code}"]:visible')
                self.assertTrue(actor.evaluate("el=>el.classList.contains('case-highlight')"))
                actor.click()
                expect(p.locator("#unfollow")).to_contain_text(code)
                self.click("next")
                self.wait("state.brief.index===2 && state.brief.ready")
                expect(p.locator("#unfollow")).to_contain_text(code)
                self.assertTrue(viewport.evaluate("el=>el.classList.contains('case-zoom')"))
                self.click("overview")
                self.wait(overview)
                p.select_option("#speed", "4")
                for page in range(3, 9):
                    self.click("next")
                    self.wait(f"state.brief.index==={page} && state.brief.ready", 20000)
                    self.assertFalse(p.evaluate("state.brief.error"))
                    self.assertTrue(p.evaluate(overview))
                    expect(p.locator("#unfollow")).to_be_hidden()
            if i == 3:
                self.snap("story")
                self.assertTrue(p.evaluate("!!state.brief.focus.code"))
                expect(p.locator("#unfollow")).to_be_visible()
                self.click("prev")
                self.wait("state.brief.index===0")
                self.click("next")
                self.wait("state.brief.index===1")
                uid = p.evaluate("state.id")
                self.click("replay")
                self.wait(f"state.id!=='{uid}' && state.brief.index===1 && state.brief.ready")
                p.select_option("#speed", "4")
                self.wait("board.simulation.speed===4")
                self.click("next")
                self.wait("state.brief.index===2 && state.brief.ready", 15000)
                self.assertTrue(
                    p.evaluate("board.queue.some(r=>r.level===5 && r.effective_priority===4)")
                )
                self.assertEqual(p.evaluate("state.brief.mode"), "time_skip")
                self.assertGreater(p.evaluate("state.brief.seconds"), 0)
                self.wait("!document.querySelector('#timeskip')")
                self.assertEqual(p.evaluate("state.brief.index"), 2)
                self.click("auto")
                self.click("auto")
            if i == 4:
                p.select_option("#speed", "4")
                for page in range(2, 8):
                    self.click("next")
                    self.wait(f"state.brief.index==={page} && state.brief.ready")
                box.click()
                expect(box).to_have_text("看原編號與推床。入口接駁結束的護理師接手了！他從目前位置去停放點取回同一張空推床，繼續歸還。")
                expect(p.locator("#unfollow")).to_be_visible()
            if i == 8:
                self.click("prev")
                self.wait("state.brief.index===0")
                self.click("prev")
                self.wait("state.chapter===7")
                self.click("home")
            else:
                self.click("skipChapter")
        self.wait("state.mode==='menu'")
        self.assertFalse(self.errors, self.errors[:3])
