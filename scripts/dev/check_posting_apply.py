"""Verify the Jobs row action on localhost. Pass --captures to refresh the Jobs marketing images."""
import argparse
import os
import shutil
import subprocess
import time
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2] / "jobify"
URL = "http://127.0.0.1:4187"
HIDE_HELP = 'button[aria-label="Help"] { visibility: hidden !important; }'


def capture(page, name, mobile):
    clip = {"x": 0 if mobile else 232, "y": 0, "width": 360 if mobile else 1208, "height": 640 if mobile else 790}
    png = page.screenshot(clip=clip, animations="disabled", style=HIDE_HELP)
    target = ROOT / "public/assets/product" / (name + ("-m" if mobile else "") + ".webp")
    Image.open(BytesIO(png)).convert("RGB").save(target, "WEBP", quality=86, method=6)


def check(browser, mobile, captures):
    context = browser.new_context(viewport={"width": 360 if mobile else 1440, "height": 640 if mobile else 790},
                                  device_scale_factor=2 if mobile else 1)
    if not captures:
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(URL + "/") else route.abort())
    page = context.new_page()
    writes, errors = [], []
    page.on("request", lambda req: writes.append(req.url) if req.method == "POST" and "/api/apply" in req.url else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL + "/demo/jobs")
    buttons = page.locator("button.posting-apply.ready")
    expect(buttons.first).to_be_visible()
    page.evaluate("document.fonts.ready")
    if captures:
        capture(page, "jobs", mobile)
        page.get_by_role("button", name="Filters", exact=True).click()
        expect(page.get_by_role("dialog")).to_be_visible()
        page.wait_for_timeout(320)
        capture(page, "jobs-filters", mobile)
        page.keyboard.press("Escape")
        page.goto(URL + "/demo/jobs?job=job_1")
        expect(page.get_by_role("dialog")).to_be_visible()
        page.wait_for_timeout(500)
        capture(page, "job-detail", mobile)
        page.goto(URL + "/demo/jobs")
    buttons.first.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".posting-launch")).to_have_count(1)
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_text("Demo sent", exact=True)).to_be_visible()
    page.emulate_media(reduced_motion="reduce")
    buttons.first.click()
    assert page.locator(".posting-launch").evaluate("(el) => getComputedStyle(el, '::after').display") == "none"
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert not writes and not errors, (writes, errors)
    context.close()


def check_live_states(browser):
    """Use the real row component and hook with an in-memory service, without student data or an employer."""
    with TemporaryDirectory(dir=ROOT, prefix="posting-check-") as folder:
        path = Path(folder)
        (path / "index.html").write_text('<div id="root"></div><script type="module" src="./app.jsx"></script>')
        (path / "app.jsx").write_text("""
import React from 'react';
import {createRoot} from 'react-dom/client';
import {MemoryRouter} from 'react-router-dom';
import {PostingApply,usePostingApply} from '../src/app/PostingApply.jsx';
import {applyService} from '../src/services/applyService.js';
const jobs = [{id:"1",title:"Designer",company:"Example",url:"https://careers.example.org/1"}, {id:"2",title:"Engineer",company:"Example",url:"https://careers.example.org/2"}];
window.fixture = {sends:0, records:{}, hold: false};
applyService.applyForJob = async ({jobId}) => {
  window.fixture.sends++;
  const d = {id:Number(jobId)+10,jobId,status:"reading",updatedAt:"2026-01-01T00:00:00Z"};
  window.fixture.records[jobId] = {...d};
  await new Promise(r => setTimeout(r, 80));
  return d;
};
applyService.postingStatus = async () => {
  const items = Object.values(window.fixture.records).map(d => ({...d}));
  if (window.fixture.hold && items.some(d => d.jobId === "1")) {
    window.fixture.hold = false;
    await new Promise(resolve => { window.fixture.release = resolve; });
  }
  return {items};
};
function Rows(){
  const flow=usePostingApply({enabled:true,demo:false,owner:"fixture",visible:["1","2"],toast:()=>{}});
  return jobs.map(job=><PostingApply key={job.id} job={job} flow={flow} />);
}
createRoot(document.getElementById('root')).render(<MemoryRouter><Rows/></MemoryRouter>);
""", encoding="utf-8")
        page = browser.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(URL + "/") else route.abort())
        page.goto(URL + "/" + path.name + "/")
        first = page.get_by_role("button", name="Apply for Designer", exact=False)
        expect(first).to_be_visible()
        page.evaluate("window.fixture.hold = true")
        first.evaluate("(b) => { b.click(); b.click(); }")
        expect(page.get_by_role("link", name="Preparing · Designer at Example")).to_have_attribute("href", "/app/apply/11")
        page.wait_for_function("typeof window.fixture.release === 'function'")
        page.get_by_role("button", name="Apply for Engineer", exact=False).click()
        page.evaluate("""() => {
          window.fixture.records[1].status = 'awaiting_answers';
          window.fixture.records[2].status = 'submitted';
        }""")
        expect(page.get_by_role("link", name="Answer · Designer at Example")).to_be_visible(timeout=10000)
        expect(page.get_by_role("link", name="Applied · Engineer at Example")).to_have_attribute("href", "/app/apply/12")
        page.evaluate("""async () => {
          window.fixture.release();
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        }""")
        expect(page.get_by_role("link", name="Answer · Designer at Example")).to_be_visible()
        assert page.evaluate("window.fixture.sends") == 2
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", action="store_true")
    args = parser.parse_args()
    with subprocess.Popen([shutil.which("node"), "node_modules/vite/bin/vite.js", "--host", "127.0.0.1",
                           "--port", "4187", "--strictPort"], cwd=ROOT, stdout=subprocess.DEVNULL) as server:
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Vite exited before the check.")
                try:
                    with urlopen(URL, timeout=1):
                        break
                except OSError:
                    time.sleep(.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("JG_CHROMIUM") or None)
                for mobile in (False, True):
                    check(browser, mobile, args.captures)
                check_live_states(browser)
                browser.close()
            print("Desktop and mobile Apply, keyboard, reduced motion demo isolation, duplicate clicks and live row states passed.")
        finally:
            server.terminate()


if __name__ == "__main__":
    main()
