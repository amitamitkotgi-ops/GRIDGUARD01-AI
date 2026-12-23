"""Local verification using synthetic simulator rows and ephemeral credentials."""
import json
import os
import secrets
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

import httpx
import psutil
import uvicorn
from playwright.sync_api import sync_playwright
from websockets.sync.client import connect

base = "http://127.0.0.1:18761"
folder = Path("docs/screenshots")
db = Path("backups") / ("probe-"+secrets.token_hex(5)+".db")
key = secrets.token_hex(32)
headers = {"X-API-Key":key}
clock = time.perf_counter


def bench():
    with httpx.Client(base_url=base,headers=headers,trust_env=False,timeout=30) as client:
        def read(i):
            t = clock()
            client.get("/api/telemetry?source=simulator&limit=10").raise_for_status()
            return (clock()-t)*1000

        def post():
            return client.post("/api/telemetry",json=dict(source="simulator",equipment_id="MOTOR_001",
                device_id="SIM_PROBE",timestamp=datetime.now(timezone.utc).isoformat(),voltage_v=12,
                current_a=1.5,power_w=18,temperature_c=35,energy_wh=.025,status="normal")).raise_for_status()

        post()
        before = sum(f.stat().st_size for f in db.parent.glob(db.name+"*"))
        times = []
        with connect(base.replace("http","ws")+"/ws/telemetry?source=simulator",
                     additional_headers=headers) as ws:
            assert json.loads(ws.recv(5))["type"]=="connected"
            start = clock()
            for _ in range(30):
                t = clock()
                post()
                assert json.loads(ws.recv(5))["type"]=="telemetry"
                times.append((clock()-t)*1000)
            print("roundtrip median ms",median(times),"rate/s",30/(clock()-start))
        print("read mean ms",mean(read(i) for i in range(20)))
        with ThreadPoolExecutor(4) as pool:
            print("4 concurrent mean ms",mean(pool.map(read,range(40))))
        print("RSS MiB",psutil.Process().memory_info().rss/2**20,"growth bytes",sum(f.stat().st_size for f in db.parent.glob(db.name+"*"))-before)
        with sqlite3.connect(db) as conn:
            for table,where in [("telemetry","source='simulator' and equipment_id='MOTOR_001'"),("alerts","status='ACTIVE'")]:
                sql = f"select * from {table} where {where} order by timestamp desc limit 10"
                print(conn.execute("explain query plan "+sql).fetchall())
                t = clock()
                for _ in range(100):
                    conn.execute(sql).fetchall()
                print(table,"mean ms",10*(clock()-t))


def browser():
    folder.mkdir(exist_ok=True)
    with sync_playwright() as p:
        chrome = p.chromium.launch(channel="chrome",headless=True)
        page = chrome.new_page()
        page.on("dialog",lambda dialog:dialog.accept())
        page.set_default_timeout(8000)
        page.on("pageerror",lambda error:print("JS error",str(error)[:140]))
        page.on("console",lambda msg:print("console",msg.text[:120]) if msg.type=="error" else None)
        page.on("response",lambda res:print("HTTP",res.status,res.url) if res.status>=400 else None)
        page.on("websocket",lambda ws:print("WS",ws.url))
        home = base+"/dashboard/"
        page.goto(home)
        page.fill("#key",key)
        page.click("button")
        page.wait_for_selector("#theme-toggle")
        for width,height in [(1600,900),(1366,768),(768,1024),(390,844)]:
            page.set_viewport_size(dict(width=width,height=height))
            for name in ("dashboard","equipment","alerts","analytics","maintenance","settings"):
                url = home if name=="dashboard" else home+"pages/"+name+".html"
                assert page.goto(url).status==200
                page.wait_for_timeout(550)
                print(width,name,page.evaluate("""() => [document.documentElement.scrollWidth,
                    document.querySelectorAll('canvas').length,document.querySelectorAll('tbody tr').length,
                    document.querySelectorAll('nav a').length]"""))
                page.screenshot(path=folder/f"{width}-{name}.png")
        page.set_viewport_size(dict(width=1600,height=900))
        page.click("#btn-save-url")
        page.wait_for_selector(".toast-item")
        page.screenshot(path=folder/"notification.png")
        with page.expect_download() as download:
            page.click("#btn-export-all")
        assert "simulator" in download.value.path().read_text(encoding="utf8")
        print("CSV OK")
        page.goto(home)
        page.wait_for_timeout(700)
        for action in ["theme-toggle","btn-presentation-mode","btn-presentation-mode","btn-sim-start",
                       "btn-sim-stop","btn-mode-real","btn-mode-demo"]:
            page.click("#"+action)
            page.wait_for_timeout(600)
            print("clicked",action,page.evaluate("document.body.className"))
            if action == "btn-mode-real":
                assert page.evaluate("AppMode.getSource()") == "hardware"
            page.screenshot(path=folder/(action+page.evaluate("document.body.className")+".png"))
        stalled = []
        page.route("**/api/**",lambda route:stalled.append(route))
        page.click('nav a[href*="equipment"]')
        page.wait_for_url("**/equipment.html")
        page.wait_for_selector(".state-loading")
        page.screenshot(path=folder/"loading.png")
        page.unroute("**/api/**")
        page.reload()
        page.wait_for_selector("tbody tr")
        print("Navigation, notification and loading OK")
        page.goto(home)
        page.route("**/api/**",lambda r:r.abort())
        page.reload()
        page.wait_for_timeout(800)
        page.screenshot(path=folder/"offline.png")
        chrome.close()


if __name__=="__main__":
    os.environ.update(OPERATOR_KEY=key,DEVICE_KEY=secrets.token_hex(32),PRODUCTION="false",
                      CORS_ORIGINS=base,DATABASE_URL="sqlite:///"+db.as_posix(),DEMO_AUTO_START="false")
    server = uvicorn.Server(uvicorn.Config("backend.main:app",host="127.0.0.1",port=18761,access_log=False))
    worker = threading.Thread(target=server.run,daemon=True)
    worker.start()
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(.1)
        assert server.started
        bench()
        browser()
    finally:
        server.should_exit = True
        worker.join(15)
        assert not worker.is_alive()
