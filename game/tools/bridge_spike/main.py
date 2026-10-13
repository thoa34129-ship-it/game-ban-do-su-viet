"""Bridge spike gate (design §B19 step 5a, plan.md FEAT-004 item 6).

Runs in the browser from the same bando.tmpl as the game, served by FastAPI at /play/app/. Uses a copy of
game/net/js.py (copied next to this file by build_spike.py). Every check result is POSTed as an analytics event
name "session_start" with payload {spike:1, check:n, ok, detail, browser, mode}; the coder reads them from
backend/bando.db. Checks 1-4 run in both BRIDGE_CALL_MODEs ("direct" then "eval"); results are reported with
the first mode that works.

  1  GET /api/content/bundle through request/poll/part: full bundle, content_version re-computed matches
  2  ~300 KB ASCII-escaped JSON with "Hoàng Sa" round-trips through storageSet/storageGet (staged)
  3  one POST /api/analytics/events with 40 events of ~900 B payloads + checksums (~40 KB body, staged)
  4  type()/repr() of raw return values (direct call and window.eval)
  5  Surface((2560, 2768)) fill + 300 frames of viewport blits; on failure (1920, 2076) (K=120)
  6  the app booted under FastAPI (no COOP/COEP headers); reports crossOriginIsolated/SharedArrayBuffer
"""

import asyncio
import hashlib
import json
import sys
import time
import uuid

import importlib.util
import traceback

import pygame

IS_WEB = sys.platform == "emscripten"
if IS_WEB:
    import platform


def _load_js():
    # Copy of game/net/js.py. Loaded by path: pygbag sets sys.modules["js"] = window.globalThis, so a plain
    # "import js" would return the JS global object instead of this file.
    spec = importlib.util.spec_from_file_location("bando_bridge_js", "js.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


js = _load_js()
SESSION_ID = str(uuid.uuid4())
lines = []
screen = None
font = None


def log(text):
    print("[spike]", text)
    if IS_WEB:
        try:
            platform.window.console.log("[spike] " + str(text)[:400])
        except Exception:
            pass
    lines.append(str(text)[:150])
    del lines[:-24]


async def frame():
    screen.fill((27, 42, 58))
    for i, text in enumerate(lines):
        screen.blit(font.render(text, True, (255, 255, 255)), (16, 12 + i * 28))
    pygame.display.flip()
    await asyncio.sleep(0)  # exactly one yield per frame


def browser():
    try:
        return str(platform.window.navigator.userAgent)[-120:]
    except Exception as exc:
        return "unknown: %r" % exc


async def request(method, path, body=None, timeout=15.0):
    """(status, body_text, error) through the bridge in the current js.BRIDGE_CALL_MODE."""
    body_s = json.dumps(body, ensure_ascii=True, separators=(",", ":")) if body is not None else ""
    rid = js.call("request", method, path, js.send_payload(body_s), str(int(timeout * 1000)))
    deadline = time.monotonic() + timeout + 2
    while True:
        raw = js.read_result(rid)
        if raw is not None:
            outer = json.loads(raw)
            if "error" in outer:
                return 0, "", outer["error"]
            return int(outer["status"]), outer.get("body", ""), None
        if time.monotonic() > deadline:
            js.call("release", rid)
            return 0, "", "timeout"
        await frame()


def bundle_hash(bundle):
    canonical = json.dumps({k: v for k, v in bundle.items() if k != "content_version"},
                           ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


async def check1():
    status, body, err = await request("GET", "/api/content/bundle")
    if status != 200:
        return False, "status=%s err=%s" % (status, err)
    bundle = json.loads(body)
    ok = bundle_hash(bundle) == bundle["content_version"] and len(bundle["chapters"]) == 3
    names = [loc["name"] for loc in bundle["chapters"][0]["locations"]][:2]
    return ok, "len=%d cv=%s recomputed=%s chapters=%d first=%s" % (
        len(body), bundle["content_version"], bundle_hash(bundle), len(bundle["chapters"]), json.dumps(names, ensure_ascii=True))


async def check2():
    doc = {"label": "Hoàng Sa", "pad": "Quần đảo Hoàng Sa " * 13000}
    text = json.dumps(doc, ensure_ascii=True)
    ok_set = js.call("storageSet", "spike:test", js.send_payload(text)) == "1"
    back = js.read_result(js.call("storageGet", "spike:test")) or ""
    js.call("storageRemove", "spike:test")
    decoded = json.loads(back) if back else {}
    ok = ok_set and back == text and decoded.get("label") == "Hoàng Sa"
    return ok, "set=%s sent=%d back=%d equal=%s label_ok=%s" % (ok_set, len(text), len(back), back == text, decoded.get("label") == "Hoàng Sa")


async def check3(mode):
    events = []
    for i in range(40):
        data = ("Hoàng Sa Trường Sa %02d " % i) * 40
        data = data[:880]
        events.append({"name": "session_start", "ts": int(time.time() * 1000), "chapter_id": None,
                       "payload": {"spike": 1, "check": 3, "mode": mode, "part": i, "data": data,
                                   "sha": hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]}})
    body = {"session_id": SESSION_ID, "events": events}
    size = len(json.dumps(body, ensure_ascii=True, separators=(",", ":")))
    status, text, err = await request("POST", "/api/analytics/events", body)
    accepted = None
    if text:
        try:
            accepted = json.loads(text).get("accepted")
        except ValueError:
            accepted = None
    return status == 202 and accepted == 40, "body=%d B status=%s accepted=%s err=%s resp=%s" % (size, status, accepted, err, text[:120])


def check4(mode):
    w = platform.window
    out = []
    try:
        raws = {}
        if mode == "direct":
            b = w.BandoBridge
            raws["version"] = b.version
            rid = b.request("GET", "/api/health", "", "8000")
            raws["request"] = rid
            raws["poll"] = b.poll(str(rid))
            raws["storageSet"] = b.storageSet("spike:t4", "x")
            raws["storageRemove"] = b.storageRemove("spike:t4")
            b.release(str(rid))
        else:
            raws["version"] = w.eval("BandoBridge.version")
            rid = w.eval('BandoBridge.request("GET","/api/health","","8000")')
            raws["request"] = rid
            raws["poll"] = w.eval("BandoBridge.poll(%s)" % json.dumps(str(rid)))
            raws["storageSet"] = w.eval('BandoBridge.storageSet("spike:t4","x")')
            raws["storageRemove"] = w.eval('BandoBridge.storageRemove("spike:t4")')
            w.eval("BandoBridge.release(%s)" % json.dumps(str(rid)))
        for k, v in raws.items():
            out.append("%s:%s:%s" % (k, type(v).__name__, repr(v)[:24]))
        ok = str(raws["version"]) == "2" and str(raws["request"]).isdigit() and str(raws["storageSet"]) == "1"
        return ok, " ".join(out)
    except Exception as exc:
        return False, "exception %r; %s" % (exc, " ".join(out))


async def check5():
    results = []
    for size in ((2560, 2768), (1920, 2076)):
        try:
            t0 = time.monotonic()
            world = pygame.Surface(size)
            world.fill((40, 90, 130))
            pygame.draw.circle(world, (200, 180, 120), (size[0] // 2, size[1] // 2), 400)
            for i in range(300):
                x = (i * 7) % (size[0] - 1280)
                y = (i * 5) % (size[1] - 720)
                screen.blit(world, (0, 0), pygame.Rect(x, y, 1280, 720))
                pygame.display.flip()
                await asyncio.sleep(0)
            dt = time.monotonic() - t0
            results.append("%dx%d ok %.1fs (%.0f fps)" % (size[0], size[1], dt, 300 / max(dt, 1e-6)))
            del world
            return True, size, "; ".join(results)
        except Exception as exc:
            results.append("%dx%d failed %r" % (size[0], size[1], exc))
    return False, None, "; ".join(results)


def check6():
    w = platform.window
    try:
        coi = str(w.eval("String(window.crossOriginIsolated)"))
        sab = str(w.eval("typeof SharedArrayBuffer"))
    except Exception as exc:
        coi, sab = "?", "error %r" % exc
    return True, "booted under FastAPI; crossOriginIsolated=%s SharedArrayBuffer=%s" % (coi, sab)


async def report(results, report_mode):
    """POST result rows (one request). Returns (status, err)."""
    js.BRIDGE_CALL_MODE = report_mode
    ua = browser()
    events = []
    for check, ok, detail, mode in results:
        events.append({"name": "session_start", "ts": int(time.time() * 1000), "chapter_id": None,
                       "payload": {"spike": 1, "check": check, "ok": bool(ok), "detail": str(detail)[:400],
                                   "browser": ua, "mode": mode}})
    status, text, err = await request("POST", "/api/analytics/events", {"session_id": SESSION_ID, "events": events})
    log("report %d rows -> %s %s %s" % (len(events), status, err, text[:80]))
    return status, err


async def run_mode(mode):
    js.BRIDGE_CALL_MODE = mode
    out = []
    try:
        status, body, err = await request("GET", "/api/auth/me")  # issues the bando_csrf cookie
        log("%s me -> %s %s %s" % (mode, status, err, body[:60]))
    except Exception as exc:
        log("%s me exception %r" % (mode, exc))
        return [(n, False, "bridge unusable in %s mode: %r" % (mode, exc), mode) for n in (1, 2, 3, 4)]
    for n, fn in ((1, check1), (2, check2), (3, lambda: check3(mode))):
        try:
            ok, detail = await fn()
        except Exception as exc:
            ok, detail = False, "exception %r" % exc
        log("%s check %d %s %s" % (mode, n, ok, detail[:100]))
        out.append((n, ok, detail, mode))
        await frame()
    ok, detail = check4(mode)
    log("%s check 4 %s %s" % (mode, ok, detail[:100]))
    out.append((4, ok, detail, mode))
    return out


async def main():
    global screen, font
    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    font = pygame.font.Font(None, 26)
    log("bridge spike start, web=%s" % IS_WEB)
    await frame()
    if not IS_WEB:
        log("not in a browser: nothing to check")
        return
    results = []
    for mode in ("direct", "eval"):
        results.extend(await run_mode(mode))
    ok6, detail6 = check6()
    results.append((6, ok6, detail6, "-"))
    good_modes = [m for m in ("direct", "eval") if any(r[3] == m and r[1] for r in results if r[0] == 1)]
    report_mode = good_modes[0] if good_modes else "direct"
    status, err = await report(results, report_mode)
    if status != 202 and report_mode == "direct":
        await report(results, "eval")
    ok5, size, detail5 = await check5()
    log("check 5 %s %s" % (ok5, detail5))
    await report([(5, ok5, "size=%s %s" % (size, detail5), "-"), (7, True, "done", "-")], report_mode)
    while True:
        await frame()


async def guarded():
    try:
        await main()
    except Exception:
        for line in traceback.format_exc().splitlines():
            log(line)
        raise


asyncio.run(guarded())
