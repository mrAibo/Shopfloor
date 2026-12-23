#!/usr/bin/env python3
"""Retake the README dashboard screenshots on a synthetic demo state (headless Chrome).

    python tools/readme-screenshots.py [en] [ru]

Writes assets/dashboard-31-{desktop,narrow,models}.png (en) and assets/ru/... (ru); no argument means both.
Needs Chrome or Edge, and Pillow for the two cropped shots (narrow, models): `pip install pillow`.
Headless Chrome clamps windows to ~500 px, so the 480 px shot renders in an iframe and is cropped;
the models shot is cut from a tall render at the section's offset (scrolling does not reach the capture).
"""
import copy
import datetime
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANCHOR = "/*STATE-BEGIN*/window.STATE=null;/*STATE-END*/"
# (name, width, height, theme, section to cut out or None)
SHOTS = (("desktop", 1600, 2800, "light", None), ("narrow", 480, 3200, "light", None),
         ("models", 1280, 950, "light", "models"))


def _browser_check():
    spec = importlib.util.spec_from_file_location("check_dashboard_browser", ROOT / "tools" / "check-dashboard-browser.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def demo(lang, now=None):
    """Dashboard state of a half-built four-ticket bot, in English or Russian, timed relative to `now`."""
    s = copy.deepcopy(_browser_check().fixture())
    ru = lang == "ru"
    pick = lambda pair: pair[0] if ru else pair[1]
    s.update({"title": pick(("Демо: бот заявок на ремонт", "Demo: repair-request bot")),
              "slug": "repair-bot", "dir": "2026-12-16-repair-bot", "skillVersion": "2.8.0",
              "requirements": {"total": 4, "done": 2, "inTicket": 2, "inSpec": 0, "placeholder": 0,
                               "deferred": 0, "dropped": 0},
              "tests": {"passed": 41, "failed": 0}, "budgetTokens": 400000})
    ordinary, mechanical = ("обычный", "ordinary"), ("механический", "mechanical")
    tickets = (("01", ("Приём заявки в Telegram", "Telegram intake"), 1, "done", [], "bot/", "sonnet", "medium", 45, ordinary),
               ("02", ("Хранилище заявок", "Request storage"), 1, "done", [], "store/", "haiku", "high", 20, mechanical),
               ("03", ("Уведомления мастеру", "Technician alerts"), 2, "in-progress", ["01"], "notify/", "sonnet", "medium",
                50, ordinary),
               ("04", ("Проверка ввода", "Input validation"), 2, "todo", ["02"], "bot/validate/", "sonnet", "high", 70,
                ("высокий риск: ввод пользователя", "high risk: user input")))
    worktree = {"done": "released", "in-progress": "prepared"}
    s["tickets"] = []
    for i, title, wave, status, after, zone, model, effort, score, why in tickets:
        tk = {"id": i, "title": pick(title), "wave": wave, "status": status, "blockedBy": after, "zone": [zone],
              "requirements": ["R" + i], "routing": {"provider": "anthropic", "model": model, "effort": effort,
                                                     "score": score, "reason": pick(why)}}
        if status in worktree:
            tk["worktree"] = {"status": worktree[status]}
        s["tickets"].append(tk)
    texts = (("Заявку можно оставить в Telegram", "A request can be filed in Telegram"),
             ("Заявки не теряются", "Requests are never lost"),
             ("Мастер получает уведомление", "The technician gets notified"),
             ("Неверный ввод не ломает бота", "Bad input does not break the bot"))
    s["reqList"] = [{"id": "R0%d" % (n + 1), "text": pick(t), "status": ("done", "done", "in-ticket", "in-ticket")[n]}
                    for n, t in enumerate(texts)]
    s["usageEvents"] = [
        {"callId": "m1", "ticket": "01", "source": "host-reported", "input": 18400, "output": 5200, "cacheRead": 61000, "cacheWrite": 9000},
        {"callId": "m2", "ticket": "02", "source": "host-reported", "input": 9100, "output": 2600, "cacheRead": 22000, "cacheWrite": 4000}]
    now = (now or datetime.datetime.now(datetime.timezone.utc)).replace(microsecond=0)
    at = lambda minutes: (now - datetime.timedelta(minutes=minutes)).isoformat()
    s.update({"startedAt": at(95), "updatedAt": at(1)})
    for stage, minutes in zip(s["stages"], (95, 90, 80, 70, 60, 48)):
        stage["startedAt"] = at(minutes)
        if stage["status"] == "done":
            stage["finishedAt"] = at(minutes - 5)
    s["tickets"][0].update({"startedAt": at(47), "finishedAt": at(31)})
    s["tickets"][1].update({"startedAt": at(46), "finishedAt": at(38)})
    s["tickets"][2]["startedAt"] = at(29)
    return s


def shoot(browser, langs, out):
    from PIL import Image
    template = (ROOT / "skills" / "shopfloor" / "phases" / "dashboard-template.html").read_text(encoding="utf-8")
    if ANCHOR not in template:
        print("dashboard template: state anchor missing", file=sys.stderr)
        return 2
    base = [browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files",
            "--hide-scrollbars", "--virtual-time-budget=3000", "--force-device-scale-factor=1"]
    run = lambda args, **kw: subprocess.run(base + args, capture_output=True, text=True, encoding="utf-8",
                                            errors="replace", timeout=90, **kw)
    with tempfile.TemporaryDirectory(prefix="readme-shots-") as temp:
        for lang in langs:
            dest = out if lang == "en" else out / lang
            dest.mkdir(parents=True, exist_ok=True)
            state = json.dumps(demo(lang), ensure_ascii=False).replace("</", "<\\/")
            embedded = "/*STATE-BEGIN*/window.STATE=" + state + ";/*STATE-END*/"
            for name, w, h, theme, section in SHOTS:
                mark = ("setTimeout(()=>{const e=document.getElementById(%s),p=document.createElement('pre');p.id='sf-y';"
                        "p.textContent=String(Math.round(e.getBoundingClientRect().top+scrollY));document.body.appendChild(p);},300);"
                        % json.dumps(section)) if section else ""
                probe = ("<script>['quality','models','gates','feed'].forEach(id=>{UI.sec[id]=true;});"
                         "render(%s);applyTheme(%s);%s</script>" % (json.dumps(lang), json.dumps(theme), mark))
                page = Path(temp) / ("d-%s-%s.html" % (lang, name))
                page.write_text(template.replace(ANCHOR, embedded).replace("</body>", probe + "</body>"), encoding="utf-8")
                if w < 500:
                    frame = Path(temp) / ("f-%s-%s.html" % (lang, name))
                    frame.write_text('<!doctype html><meta charset="utf-8"><body style="margin:0"><iframe src="%s" '
                                     'style="border:0;width:%dpx;height:%dpx;display:block"></iframe>' % (page.name, w, h),
                                     encoding="utf-8")
                    page = frame
                png = dest / ("dashboard-31-%s.png" % name)
                raw = Path(temp) / "raw.png"
                if section:
                    tall = 7000
                    found = re.search(r'<pre id="sf-y">(\d+)</pre>', run(["--window-size=%d,%d" % (w, tall), "--dump-dom",
                                                                         page.as_uri()]).stdout)
                    if not found:
                        print("section #%s not found (%s)" % (section, lang), file=sys.stderr)
                        return 1
                    top = int(found.group(1)) - 16
                    run(["--window-size=%d,%d" % (w, tall), "--screenshot=" + str(raw), page.as_uri()])
                    box = (0, top, w, top + h)
                else:
                    run(["--window-size=%d,%d" % (max(w, 500), h), "--screenshot=" + str(raw), page.as_uri()])
                    box = (0, 0, w, h)
                if not raw.is_file() or raw.stat().st_size < 1000:
                    print("screenshot failed: %s %s" % (lang, name), file=sys.stderr)
                    return 1
                with Image.open(raw) as image:
                    image.crop(box).save(png)
                raw.unlink()
                print(png.relative_to(ROOT), w, "x", h)
    return 0


def main(argv):
    langs = [a for a in argv if a in ("en", "ru")] or ["en", "ru"]
    browser = _browser_check().chrome_browser()
    if not browser:
        print("Chrome or Edge not found", file=sys.stderr)
        return 2
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Pillow is needed to crop the shots: pip install pillow", file=sys.stderr)
        return 2
    return shoot(browser, langs, ROOT / "assets")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
