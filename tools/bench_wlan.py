#!/usr/bin/env python3
"""Banc d'essai du streaming de Biblio sur un réseau sans fil émulé (bibliothèque standard uniquement ; `psutil` optionnel pour la RAM).

    python3 tools/bench_wlan.py DOSSIER_BIBLIOTHEQUE [--code RACINE_DU_CODE] [--rtt 20] [--mbit 40] [--json sortie.json]

Le serveur est lancé à part (port 18900) sur DOSSIER_BIBLIOTHEQUE, qui doit contenir : `big.mp4` (vraie vidéo), `fake1.mp4`…`fake4.mp4`
(gros fichiers à en-tête MP4 valide) et `many/` (des clips). Un proxy TCP placé devant lui émule un point d'accès WLAN :
  - latence aller-retour (`--rtt`, ms) : chaque NOUVELLE connexion coûte un aller-retour d'établissement, comme en vrai ;
  - débit partagé par tous les appareils (`--mbit`, Mbit/s), comme le support radio d'un point d'accès.
Les clients se comportent comme un navigateur : la connexion est réutilisée seulement si le serveur ne la ferme pas.

Scénarios : démarrage et sauts dans la timeline, rafale de connexions, lectures simultanées avec navigation d'un autre appareil,
coût serveur de la page de lecture. Chaque scénario donne aussi la consommation du serveur (CPU, RAM, fils, octets lus sur disque)."""
import argparse
import asyncio
import http.client
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SERVER_PORT, PROXY_PORT, TOKEN = 18900, 18901, "bench-token"


# ----------------------------------------------------------------------------------------------- émulateur WLAN
class Wlan:
    """Proxy TCP : latence + débit partagé (descendant). Tourne dans son propre fil (boucle asyncio)."""

    def __init__(self, rtt_ms, mbit):
        self.delay, self.rate = rtt_ms / 2000.0, mbit * 1e6 / 8
        self.free_at = 0.0
        self.down_bytes = 0                                 # octets serveur -> clients (trafic réellement transporté par le WLAN émulé)
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
        self.ready.wait()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        server = self.loop.run_until_complete(asyncio.start_server(self._client, "127.0.0.1", PROXY_PORT, backlog=1024))
        self.ready.set()
        self.loop.run_forever()
        server.close()

    async def _client(self, reader, writer):
        await asyncio.sleep(self.delay * 2)                 # SYN, SYN-ACK : un aller-retour avant le premier octet
        try:
            up_r, up_w = await asyncio.open_connection("127.0.0.1", SERVER_PORT)
        except OSError:
            writer.close()
            return
        await asyncio.gather(self._pump(reader, up_w, False), self._pump(up_r, writer, True))

    async def _pump(self, src, dst, shared):
        queue = asyncio.Queue()

        async def read():
            try:
                while True:
                    data = await src.read(16384)
                    queue.put_nowait((time.monotonic() + self.delay, data))
                    if not data:
                        return
            except (ConnectionError, OSError):
                queue.put_nowait((time.monotonic(), b""))

        reader = asyncio.ensure_future(read())
        try:
            while True:
                due, data = await queue.get()
                wait = due - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                if not data:
                    break
                if shared:                                  # le support radio est commun à tous les appareils
                    now = time.monotonic()
                    self.free_at = max(self.free_at, now) + len(data) / self.rate
                    self.down_bytes += len(data)
                    if self.free_at - now > 0:
                        await asyncio.sleep(self.free_at - now)
                dst.write(data)
                await dst.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            reader.cancel()
            try:
                dst.close()
            except OSError:
                pass


# ----------------------------------------------------------------------------------------------- serveur
class Server:
    def __init__(self, code, library):
        self.tmp = tempfile.mkdtemp(prefix="biblio-bench-")
        env_file = Path(self.tmp, "bench.env")
        env_file.write_text(f"BIBLIO_TOKEN={TOKEN}\nBIBLIO_PASSWORD=bench\n", encoding="utf-8")
        env_file.chmod(0o600)
        env = dict(os.environ, XDG_CACHE_HOME=self.tmp + "/cache", XDG_CONFIG_HOME=self.tmp + "/cfg", HOME=self.tmp)
        self.proc = subprocess.Popen([sys.executable, "server.py", str(library), "-p", str(SERVER_PORT), "-e", str(env_file)],
                                     cwd=code, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                c = http.client.HTTPConnection("127.0.0.1", SERVER_PORT, timeout=1)
                c.request("GET", "/")
                c.getresponse().read()
                c.close()
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        c = http.client.HTTPConnection("127.0.0.1", SERVER_PORT)
        c.request("GET", f"/?token={TOKEN}")
        self.cookie = c.getresponse().getheader("Set-Cookie", "").split(";")[0]
        c.close()
        time.sleep(1.0)                                     # index initial
        try:
            import psutil
            self.ps = psutil.Process(self.proc.pid)
        except ImportError:
            self.ps = None

    def stop(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)

    def sample(self):
        if not self.ps:
            return None
        cpu = self.ps.cpu_times()
        io = self.ps.io_counters() if hasattr(self.ps, "io_counters") else None
        return {"cpu": cpu.user + cpu.system, "rss": self.ps.memory_info().rss, "threads": self.ps.num_threads(),
                "read": io.read_bytes if io else 0, "t": time.monotonic()}

    def watch(self):
        """Contexte : mesure CPU moyen, RAM maximale, fils maximum pendant un scénario."""
        server = self

        class Watch:
            def __enter__(self):
                self.a, self.peak_rss, self.peak_threads, self.stop = server.sample(), 0, 0, False
                if self.a:
                    self.th = threading.Thread(target=self._poll, daemon=True)
                    self.th.start()
                return self

            def _poll(self):
                while not self.stop:
                    s = server.sample()
                    self.peak_rss, self.peak_threads = max(self.peak_rss, s["rss"]), max(self.peak_threads, s["threads"])
                    time.sleep(0.1)

            def __exit__(self, *exc):
                self.stop = True
                b = server.sample()
                self.report = ({"cpu_pct": round(100 * (b["cpu"] - self.a["cpu"]) / max(b["t"] - self.a["t"], 1e-6), 1),
                                "rss_max_mb": round(self.peak_rss / 2 ** 20, 1), "threads_max": self.peak_threads,
                                "disk_read_mb": round((b["read"] - self.a["read"]) / 2 ** 20, 1)} if self.a else {})
        return Watch()


# ----------------------------------------------------------------------------------------------- client « navigateur »
class Browser:
    def __init__(self, port, cookie):
        self.port, self.cookie, self.conn, self.connects = port, cookie, None, 0

    def get(self, path, headers=None, limit=None):
        """-> (délai avant le premier octet, durée totale, octets lus, statut). `limit` : arrête la lecture après ce nombre d'octets."""
        h = {"Cookie": self.cookie, "Accept-Encoding": "gzip, deflate", **(headers or {})}      # comme un navigateur
        t0 = time.monotonic()
        for attempt in (0, 1):
            if self.conn is None:
                self.conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
                self.connects += 1
            try:
                self.conn.request("GET", path, headers=h)
                resp = self.conn.getresponse()
                break
            except (http.client.HTTPException, OSError):
                self.conn = None
                if attempt:
                    raise
        first, got = time.monotonic() - t0, 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            got += len(chunk)
            if limit and got >= limit:
                self.conn.close()                           # la lecture est abandonnée (saut dans la timeline) : connexion perdue
                self.conn = None
                return first, time.monotonic() - t0, got, resp.status
        if resp.will_close:
            self.conn.close()
            self.conn = None
        return first, time.monotonic() - t0, got, resp.status


def pct(values, p):
    values = sorted(values)
    return round(values[min(len(values) - 1, int(len(values) * p))] * 1000, 1) if values else None


def ms(values):
    return {"n": len(values), "moy": round(statistics.fmean(values) * 1000, 1) if values else None, "p50": pct(values, 0.5),
            "p95": pct(values, 0.95), "max": round(max(values) * 1000, 1) if values else None}


# ----------------------------------------------------------------------------------------------- scénarios
def scenario_seek(srv, port):
    """Démarrage puis 25 sauts dans la timeline d'une vidéo, comme le fait un lecteur : plage ouverte « bytes=N- », on lit 256 Ko, on abandonne."""
    size = Path(srv.library, "big.mp4").stat().st_size
    b = Browser(port, srv.cookie)
    ttfb, first256 = [], []
    with srv.watch() as w:
        t0 = time.monotonic()
        b.get("/raw?f=big.mp4", {"Range": "bytes=0-"}, limit=256 * 1024)
        start = time.monotonic() - t0
        for i in range(25):
            pos = (i * 7919 * 4096) % (size - (1 << 20))
            f, t, _, _ = b.get("/raw?f=big.mp4", {"Range": f"bytes={pos}-"}, limit=256 * 1024)
            ttfb.append(f)
            first256.append(t)
    return {"demarrage_256ko_ms": round(start * 1000, 1), "saut_ttfb": ms(ttfb), "saut_256ko": ms(first256),
            "connexions_ouvertes": b.connects, "serveur": w.report}


def scenario_burst(srv, port):
    """Pendant que 4 appareils lisent des vidéos, un autre ouvre 48 connexions en même temps (page avec ses vignettes, sous-titres, /meta…)."""
    stop = threading.Event()

    def streamer(n):
        br = Browser(port, srv.cookie)
        while not stop.is_set():
            try:
                br.get(f"/raw?f=fake{n}.mp4", {"Range": "bytes=0-"}, limit=2 * 1024 * 1024)
            except OSError:
                pass

    threads = [threading.Thread(target=streamer, args=(n,), daemon=True) for n in (1, 2, 3, 4)]
    for t in threads:
        t.start()
    time.sleep(1.0)
    results, lock = [], threading.Lock()

    def one():
        br = Browser(port, srv.cookie)
        t0 = time.monotonic()
        try:
            br.get("/lock-state")
            with lock:
                results.append(time.monotonic() - t0)
        except OSError:
            with lock:
                results.append(60.0)

    with srv.watch() as w:
        burst = [threading.Thread(target=one) for _ in range(48)]
        for t in burst:
            t.start()
        for t in burst:
            t.join()
    stop.set()
    slow = sum(1 for r in results if r > 0.9)
    return {"rafale_48": ms(results), "au_dela_de_0.9s": slow, "serveur": w.report}


def scenario_mixed(srv, port, seconds=12):
    """3 appareils lisent en continu (bande passante partagée) ; un 4e navigue : accueil, dossier, page de lecture, /meta (même rythme qu'un utilisateur)."""
    stop = threading.Event()
    moved = [0, 0, 0]

    def streamer(i):
        br = Browser(port, srv.cookie)
        pos = 0
        while not stop.is_set():
            try:
                _, _, got, _ = br.get("/raw?f=fake%d.mp4" % (i + 1), {"Range": f"bytes={pos}-{pos + 1024 * 1024 - 1}"})
                moved[i] += got
                pos = (pos + got) % (250 * 1024 * 1024)
            except (OSError, http.client.HTTPException):
                pass

    threads = [threading.Thread(target=streamer, args=(i,), daemon=True) for i in range(3)]
    for t in threads:
        t.start()
    time.sleep(1.0)
    base = sum(moved)
    page, meta, sub = [], [], []
    nav = Browser(port, srv.cookie)
    with srv.watch() as w:
        t_end = time.monotonic() + seconds
        while time.monotonic() < t_end:
            page.append(nav.get("/browse?folder=many")[1])
            page.append(nav.get("/watch?f=many%2Fclip_010.mp4")[1])
            for k in range(6):
                meta.append(nav.get(f"/meta?f=many%2Fclip_{20 + k:03d}.mp4")[1])
            sub.append(nav.get("/playable?d=many")[1])
            time.sleep(0.3)
    stop.set()
    return {"debit_flux_mbit": round((sum(moved) - base) * 8 / seconds / 1e6, 1), "pages": ms(page), "meta": ms(meta),
            "playable": ms(sub), "serveur": w.report}


def scenario_watch_cost(srv, port):
    """Coût serveur de /watch pour une vidéo d'un dossier de 300 clips (sans réseau émulé : CPU pur)."""
    b = Browser(SERVER_PORT, srv.cookie)
    times = []
    with srv.watch() as w:
        for i in range(20):
            times.append(b.get(f"/watch?f=many%2Fclip_{i + 1:03d}.mp4")[1])
    return {"watch_300": ms(times), "serveur": w.report}


def scenario_thumbs(srv, port, seconds=14):
    """3 appareils lisent en continu pendant qu'un 4e ouvre un dossier de 300 vidéos : ses vignettes (ffmpeg) et durées (ffprobe) sont créées à la volée,
    6 requêtes à la fois comme un navigateur. Mesure le débit des flux et le délai d'une petite requête (/lock-state) arrivée en même temps."""
    stop = threading.Event()
    moved = [0, 0, 0]

    def streamer(i):
        br = Browser(port, srv.cookie)
        pos = 0
        while not stop.is_set():
            try:
                _, _, got, _ = br.get("/raw?f=fake%d.mp4" % (i + 1), {"Range": f"bytes={pos}-{pos + 1024 * 1024 - 1}"})
                moved[i] += got
                pos = (pos + got) % (250 * 1024 * 1024)
            except (OSError, http.client.HTTPException):
                pass

    def window(duration):
        base = sum(moved)
        t0 = time.monotonic()
        time.sleep(duration)
        return (sum(moved) - base) * 8 / (time.monotonic() - t0) / 1e6

    threads = [threading.Thread(target=streamer, args=(i,), daemon=True) for i in range(3)]
    for t in threads:
        t.start()
    time.sleep(1.0)
    alone = window(4)
    done, ping, lock = [], [], threading.Lock()
    queue = [f"many%2Fclip_{i:03d}.mp4" for i in range(1, 301)]

    def thumbs():
        br = Browser(port, srv.cookie)
        try:
            while not stop.is_set():
                with lock:
                    if not queue:
                        return
                    name = queue.pop(0)
                br.get(f"/thumb?f={name}")
                br.get(f"/meta?f={name}")
                with lock:
                    done.append(1)
        except (OSError, http.client.HTTPException):
            pass                                            # arrêt du serveur en fin de mesure

    def pinger():
        br = Browser(port, srv.cookie)
        try:
            while not stop.is_set():
                ping.append(br.get("/lock-state")[1])
                time.sleep(0.25)
        except (OSError, http.client.HTTPException):
            pass

    with srv.watch() as w:
        workers = [threading.Thread(target=thumbs, daemon=True) for _ in range(6)] + [threading.Thread(target=pinger, daemon=True)]
        for t in workers:
            t.start()
        loaded = window(seconds)
    stop.set()
    return {"flux_seuls_mbit": round(alone, 1), "flux_pendant_vignettes_mbit": round(loaded, 1), "vignettes_creees": len(done),
            "ping_serveur": ms(ping), "serveur": w.report}


SCENARIOS = {"seek": scenario_seek, "burst": scenario_burst, "mixed": scenario_mixed, "watch": scenario_watch_cost, "thumbs": scenario_thumbs}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("library", type=Path)
    ap.add_argument("--code", type=Path, default=HERE, help="racine du code à mesurer (défaut : ce dépôt)")
    ap.add_argument("--rtt", type=float, default=20.0, help="latence aller-retour du WLAN émulé, en ms")
    ap.add_argument("--mbit", type=float, default=40.0, help="débit partagé du WLAN émulé, en Mbit/s")
    ap.add_argument("--only", nargs="*", choices=sorted(SCENARIOS), default=sorted(SCENARIOS))
    ap.add_argument("--json", type=Path, help="écrit les résultats dans ce fichier")
    args = ap.parse_args()
    srv = Server(args.code, args.library)
    srv.library = args.library
    wlan = Wlan(args.rtt, args.mbit)
    srv.wlan = wlan
    out = {"code": str(args.code), "rtt_ms": args.rtt, "mbit": args.mbit}
    try:
        for name in args.only:
            out[name] = SCENARIOS[name](srv, PROXY_PORT)
            print(name, json.dumps(out[name], ensure_ascii=False), flush=True)
    finally:
        srv.stop()
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
