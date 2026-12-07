"""Verify the live Web UI, desktop sharing and shutdown on Parrot."""

import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback

from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox

from mini_desktop.__main__ import application, instance_lock
from mini_desktop.controller import Controller
from mini_desktop.tests.verify import LEFT, wait_for
from mini_host import HostEngine
from mini_host.transport import discover
from mini_web.server import LOOPBACK, PORT
from .browser import Firefox

MODULES = ("system","wlan","sdr","usb","bluetooth","alerts")


def http_checks(origin):
    def request(method, path, body=None, headers=None):
        connection = http.client.HTTPConnection(LOOPBACK, PORT, timeout=3)
        try:
            connection.request(method,path,body,headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    code, headers, body = request("GET","/api/session")
    assert code == 200 and headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in headers
    valid = {"Origin":origin,"X-Mini-CSRF":json.loads(body)["token"],"Content-Type":"application/json"}
    for changed, expected in (({"Host":"untrusted.invalid"},421),({"Origin":"http://localhost:8765"},403),
                              ({"Origin":""},403),({"X-Mini-CSRF":"invalid"},403),
                              ({"Sec-Fetch-Site":"cross-site"},403),({"Content-Type":"text/plain"},415)):
        assert request("POST","/api/host",'{"action":"start"}',valid|changed)[0] == expected
    for body, expected in (("x"*129,413),('{"action":"status"}',400),('{"action":"start","action":"stop"}',400),
                           ('{"action":"start","extra":1}',400)):
        assert request("POST","/api/host",body,valid)[0] == expected
    assert request("GET","/api/host")[0] == 405
    assert request("GET","/mini_desktop/controller.py")[0] == 404
    assert request("GET","/api/state",headers={"Host":"localhost:8765"})[0] == 421
    addresses = json.loads(subprocess.check_output(["ip","-j","-4","addr","show","scope","global"]))
    for interface in addresses:
        for address in interface.get("addr_info", []):
            try:
                with socket.create_connection((address["local"],PORT),timeout=.5):
                    raise AssertionError("WebUI bound outside loopback")
            except OSError:
                pass
    print("PASS exact Host/Origin, CSRF, request schema/size, static allowlist and loopback",flush=True)


def confirm(controller):
    dialog = controller.exit_dialog
    button = next(item for item in dialog.buttons() if dialog.buttonRole(item) == QMessageBox.ButtonRole.AcceptRole)
    QTest.mouseClick(button, LEFT)


def run_browser(controller, gate, output):
    engine, window = controller.engine, controller.window
    origin = controller.web.server.origin
    browser = Firefox()
    try:
        first = browser.tab(origin)
        js = lambda expression: browser.evaluate(first,expression)
        wait = lambda expression, seconds=9: wait_for(lambda:js(expression),seconds)
        wait("document.getElementById('scene').open && document.getElementById('progress').value===4")
        wait("Number(document.getElementById('art').dataset.frames)>9")
        browser.screenshot(first,output/"intro.png")
        start = time.monotonic()
        wait("!document.getElementById('scene').open",12)
        print(f"PASS first-session intro, all real initialization steps; remaining dwell {time.monotonic()-start:.2f}s",flush=True)
        QTest.mouseClick(window.start_button, LEFT)
        wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 3)
        wait("document.getElementById('port').textContent.includes('/dev/ttyACM')")
        assert not js("document.getElementById('stop').disabled")
        serial = discover().tty
        assert list(Path("/proc/self/fd").glob("*"))
        active = [p for p in Path("/proc/self/fd").iterdir() if p.is_symlink() and os.readlink(p)==serial]
        assert len(active)==1, active
        assert js("document.getElementById('transport').textContent.includes('UNBEKANNT')")
        second = browser.tab(origin)
        browser.evaluate(second,"sessionStorage.setItem('mini05.intro','true'); if(document.getElementById('scene').open) document.getElementById('scene').close()")
        wait_for(lambda: browser.evaluate(second,"!document.getElementById('stop').disabled"))
        assert len([p for p in Path("/proc/self/fd").iterdir() if p.is_symlink() and os.readlink(p)==serial])==1
        browser.evaluate(second,"document.getElementById('stop').click()")
        wait_for(lambda: engine.snapshot()["engine_state"]=="stopped" and window.start_button.isEnabled())
        wait("!document.getElementById('start').disabled")
        browser.call("browsingContext.close",{"context":second})
        browser.call("browsingContext.activate",{"context":first})
        js("document.getElementById('start').click()")
        wait_for(lambda: engine.snapshot()["transport"]["frames_written"]>=2 and window.stop_button.isEnabled())
        print("PASS Desktop START / Web STOP / Web START, two tabs, one serial descriptor",flush=True)
        for language in ("en","pl","de"):
            js("document.querySelector('[data-language="+language+"]').click()")
            assert js("document.documentElement.lang")==language
            for name in MODULES:
                js("document.querySelector('[data-module="+name+"]').click()")
                assert js("document.querySelectorAll('th').length > 0")
            if language=="pl":
                js("document.getElementById('settings-button').click()")
                assert js("document.getElementById('settings').innerText.includes('Prędkość')")
                js("document.getElementById('settings-close').click()")
                browser.call("browsingContext.reload",{"context":first,"wait":"complete"})
                wait("document.documentElement.lang==='pl' && !document.getElementById('scene').open")
        assert js("localStorage.getItem('mini05.language')")== "de"
        print("PASS DE/EN/PL, Polish glyphs, all modules and reload persistence",flush=True)
        wait_for(lambda: len(engine.history(limit=5))==5)
        for index,name in enumerate(MODULES,1):
            if name=="alerts":
                gate.clear()
                wait_for(lambda: engine.snapshot()["usb_state"]=="lost")
                wait("document.getElementById('link').dataset.state==='lost'")
            js("document.querySelector('[data-module="+name+"]').click()")
            browser.screenshot(first,output/f"m{index}-{name}.png")
        gate.set()
        wait_for(lambda: engine.snapshot()["usb_state"]=="connected")
        wait("document.getElementById('link').dataset.state==='connected'")
        browser.resize(first,390,844)
        wait("innerWidth===390 && document.documentElement.scrollWidth<=innerWidth && document.getElementById('start').getBoundingClientRect().right<=innerWidth")
        browser.resize(first,1280,980)
        js("document.querySelector('[data-module=system]').click()")
        tick,rss=browser.resources()
        cpu=time.process_time()
        begin=time.monotonic()
        QTest.qWait(4000)
        span=time.monotonic()-begin
        after,rss=browser.resources()
        app_rss=int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")/2**20
        print(f"DASHBOARD Firefox {(after-tick)*100/span:.1f}% one core, {rss:.1f} MiB PSS; "
              f"Desktop+engine+HTTP {(time.process_time()-cpu)*100/span:.1f}% one core, {app_rss:.1f} MiB RSS",flush=True)
        js("document.getElementById('saver-button').click()")
        wait("document.getElementById('scene').open && document.getElementById('calendar').textContent.length>0")
        wait("Number(document.getElementById('art').dataset.frames)>=10")
        start_frames=int(js("document.getElementById('art').dataset.frames"))
        tick,rss=browser.resources();begin=time.monotonic()
        first_clock=js("document.getElementById('clock').textContent")
        QTest.qWait(4100)
        span=time.monotonic()-begin
        after,rss=browser.resources()
        fps=(int(js("document.getElementById('art').dataset.frames"))-start_frames)/span
        assert fps>15 and first_clock!=js("document.getElementById('clock').textContent")
        print(f"SAVER {fps:.1f} FPS, Firefox {(after-tick)*100/span:.1f}% one core, {rss:.1f} MiB PSS",flush=True)
        browser.screenshot(first,output/"screensaver.png")
        other=browser.tab("about:blank")
        browser.call("browsingContext.activate",{"context":other})
        wait("document.hidden")
        hidden=js("document.getElementById('art').dataset.frames")
        QTest.qWait(900)
        assert hidden==js("document.getElementById('art').dataset.frames")
        browser.call("browsingContext.close",{"context":other})
        browser.call("browsingContext.activate",{"context":first})
        wait("!document.hidden")
        js("document.getElementById('saver-close').click()")
        js("document.getElementById('settings-button').click(); document.getElementById('energy').click(); document.getElementById('settings-close').click()")
        js("document.getElementById('saver-button').click()")
        begin=time.monotonic();start_frames=int(js("document.getElementById('art').dataset.frames"))
        QTest.qWait(4100)
        fps=(int(js("document.getElementById('art').dataset.frames"))-start_frames)/(time.monotonic()-begin)
        assert 8<fps<22
        js("document.getElementById('saver-close').click()")
        js("document.getElementById('settings-button').click(); document.getElementById('animations').click(); document.getElementById('settings-close').click()")
        start_frames=js("document.getElementById('art').dataset.frames")
        QTest.qWait(1000)
        assert start_frames==js("document.getElementById('art').dataset.frames")
        print(f"PASS responsive layout, USB reconnection, paused background tab and stopped animations, energy mode {fps:.1f} FPS",flush=True)
    finally:
        browser.close()


def main(output):
    output.mkdir(parents=True,exist_ok=True)
    app=application()
    lock=instance_lock()
    assert lock.tryLock(0)
    gate=threading.Event()
    gate.set()
    engine=HostEngine(discover_device=lambda: discover() if gate.is_set() else None)
    opens, errors = [], []
    with tempfile.TemporaryDirectory() as folder:
        config=QSettings(str(Path(folder)/"settings.ini"),QSettings.Format.IniFormat)
        controller=Controller(app,engine=engine,settings=config,browser_open=lambda url: not opens.append(url.toString()))

        def verify():
            try:
                wait_for(lambda: controller.window is not None)
                controller.intro.hide()
                controller.show_main()
                window=controller.window
                with socket.socket() as conflict:
                    conflict.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                    conflict.bind((LOOPBACK,PORT));conflict.listen()
                    QTest.mouseClick(window.web_button,LEFT)
                    assert controller.web.server is None and controller.notice is not None and str(PORT) in controller.notice.text()
                    controller.notice.reject()
                QTest.mouseClick(window.web_button,LEFT)
                server=controller.web.server
                assert server.server_address==(LOOPBACK,PORT)
                assert window.web_address.text()==server.origin
                QTest.mouseClick(window.web_button,LEFT)
                assert controller.web.server is server and opens==[server.origin,server.origin]
                print("PASS conflict handling, WEB UI, address and singleton start",flush=True)
                http_checks(server.origin)
                run_browser(controller,gate,output)
                assert window.isVisible() and engine.snapshot()["usb_state"]=="connected"
                QTest.mouseClick(window.exit_button,LEFT)
                confirm(controller)
            except Exception:
                errors.append(traceback.format_exc())
                controller.begin_shutdown()

        QTimer.singleShot(0,verify)
        try:
            assert app.exec()==0
            assert not errors,"\n".join(errors)
            assert controller.shutdown_complete and controller.web.server is None and controller.web.thread is None
            assert engine.snapshot()["engine_state"]=="stopped"
            assert not any(t.name in {"mini05-web","mini-host-engine","mini04-stop"} for t in threading.enumerate())
            with socket.socket() as listener:
                listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                listener.bind((LOOPBACK,PORT))
            print("PASS browser exit preserves desktop and sender; desktop exit releases HTTP and serial",flush=True)
        finally:
            lock.unlock()


if __name__=="__main__":
    main(Path(sys.argv[1]))
