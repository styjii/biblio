#!/usr/bin/env python3
"""Banc d'essai avec un vrai navigateur (Chromium via Playwright, `pip install playwright`) derrière le WLAN émulé de bench_wlan.py.

    python3 tools/bench_browser.py DOSSIER_BIBLIOTHEQUE [--code RACINE] [--rtt 40] [--mbit 20] [--clients 3]

Mesure, pour la page de lecture réelle de `big.mp4` : délai avant la première image, temps de reprise après chaque saut dans la timeline, nombre de
ruptures de lecture (événement `waiting` après le démarrage), octets transportés ; puis les mêmes mesures avec plusieurs navigateurs en parallèle."""
import argparse
import json
import statistics
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_wlan as bw

JS_COUNT_STALLS = """
() => {
  const v = document.getElementById('player');
  window.__m = {waiting: 0};
  v.addEventListener('waiting', () => { window.__m.waiting++; });
  return true;
}
"""
JS_FIRST_FRAME = """
() => { const v = document.getElementById('player'); return !!v && v.readyState >= 3 && v.currentTime > 0.05 && !v.paused; }
"""


def play_session(base, cookie_value, seeks, hold, out, label):
    """Un « appareil » : son propre Chromium (l'API synchrone de Playwright n'est pas partageable entre threads)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
        try:
            _play(browser, base, cookie_value, seeks, hold, out, label)
        finally:
            browser.close()


def _play(browser, base, cookie_value, seeks, hold, out, label):
    ctx = browser.new_context(viewport={"width": 1000, "height": 700})
    ctx.add_cookies([{"name": cookie_value[0], "value": cookie_value[1], "url": base}])
    page = ctx.new_page()
    t0 = time.monotonic()
    page.goto(f"{base}/watch?f=big.mp4", wait_until="domcontentloaded")
    page.wait_for_selector("#player", state="attached")
    page.evaluate("() => { const v = document.getElementById('player'); v.muted = true; v.play().catch(() => {}); }")      # la lecture auto démarre seule ; muet pour que le navigateur l'autorise
    page.wait_for_function(JS_FIRST_FRAME, timeout=60000, polling=25)
    first = time.monotonic() - t0
    page.evaluate(JS_COUNT_STALLS)                      # ruptures comptées après le démarrage seulement
    page.wait_for_timeout(1500)
    resume = []
    duration = page.evaluate("document.getElementById('player').duration") or 90
    for k in range(seeks):
        target = (duration * (0.15 + 0.17 * k)) % (duration - 5)
        s0 = time.monotonic()
        page.evaluate("t => { const v = document.getElementById('player'); v.currentTime = t; }", target)
        try:
            page.wait_for_function("t => { const v = document.getElementById('player'); return !v.seeking && v.readyState >= 3 && Math.abs(v.currentTime - t) < 3; }",
                                   arg=target, timeout=30000, polling=25)
            resume.append(time.monotonic() - s0)
        except Exception:
            resume.append(30.0)
        page.wait_for_timeout(300)
    page.wait_for_timeout(int(hold * 1000))
    waiting = page.evaluate("window.__m.waiting")
    pos = page.evaluate("document.getElementById('player').currentTime")
    ctx.close()
    out[label] = {"premiere_image_s": round(first, 2), "reprise_saut_s": [round(r, 2) for r in resume], "ruptures": waiting, "position_finale_s": round(pos, 1)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("library", type=Path)
    ap.add_argument("--code", type=Path, default=bw.HERE)
    ap.add_argument("--rtt", type=float, default=40.0)
    ap.add_argument("--mbit", type=float, default=20.0)
    ap.add_argument("--clients", type=int, default=3)
    ap.add_argument("--seeks", type=int, default=5)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    srv = bw.Server(args.code, args.library)
    srv.library = args.library
    wlan = bw.Wlan(args.rtt, args.mbit)
    base = f"http://127.0.0.1:{bw.PROXY_PORT}"
    name, value = srv.cookie.split("=", 1)
    result = {"code": str(args.code), "rtt_ms": args.rtt, "mbit": args.mbit}
    try:
        # 1 navigateur seul
        out, d0 = {}, wlan.down_bytes
        with srv.watch() as w:
            play_session(base, (name, value), args.seeks, 4, out, "seul")
        out["seul"]["mo_transportes"] = round((wlan.down_bytes - d0) / 2 ** 20, 1)
        out["seul"]["serveur"] = w.report
        result["seul"] = out["seul"]
        print("seul", json.dumps(out["seul"], ensure_ascii=False), flush=True)
        # plusieurs navigateurs en même temps (mêmes conditions radio partagées)
        out, d0, threads = {}, wlan.down_bytes, []
        with srv.watch() as w:
            for i in range(args.clients):
                th = threading.Thread(target=play_session, args=(base, (name, value), args.seeks, 4, out, f"c{i}"))
                threads.append(th)
                th.start()
            for th in threads:
                th.join()
        multi = {"mo_transportes": round((wlan.down_bytes - d0) / 2 ** 20, 1), "serveur": w.report,
                 "premiere_image_s": [out[k]["premiere_image_s"] for k in sorted(out)],
                 "reprise_saut_moy_s": round(statistics.fmean(r for k in out for r in out[k]["reprise_saut_s"]), 2),
                 "reprise_saut_max_s": max(r for k in out for r in out[k]["reprise_saut_s"]),
                 "ruptures": [out[k]["ruptures"] for k in sorted(out)]}
        result["multi"] = multi
        print("multi", json.dumps(multi, ensure_ascii=False), flush=True)
    finally:
        srv.stop()
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
