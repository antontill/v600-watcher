import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .filtering import eligible
from .mailer import send, test_connection
from .providers import providers

LOG = logging.getLogger(__name__)


class Watcher:
    def __init__(self, cfg, store):
        self.cfg, self.store, self.providers = cfg, store, providers(cfg)
        self.lock, self.running, self.next_run = threading.Lock(), False, None
        self.started_at, self.worker_heartbeat, self.worker_error = int(time.time()), None, ""

    def check(self):
        if not self.lock.acquire(blocking=False): return
        self.running = True; started = int(time.time()); new = []; errors = []
        try:
            for provider in self.providers:
                if not provider.enabled():
                    self.store.provider_run(started, provider.name, False)
                    continue
                seen = 0
                try:
                    for item in provider.search():
                        seen += 1
                        ok, _ = eligible(item, self.cfg.pre_tax_limit)
                        first = self.store.save(item, ok)
                        if first and ok: new.append(item)
                    self.store.provider_run(started, provider.name, True, seen)
                except Exception as exc:
                    LOG.exception("%s search failed", provider.name); errors.append(f"{provider.name}: {exc}")
                    self.store.provider_run(started, provider.name, True, seen, str(exc))
            if new:
                try:
                    if send(self.cfg, new) is False:
                        raise RuntimeError("no working email configuration")
                    self.store.mark_alerted(new)
                except Exception as exc:
                    LOG.exception("listing email failed")
                    errors.append(f"Email: {exc}")
            self.store.run(started, len(new), "; ".join(errors))
            self.worker_heartbeat, self.worker_error = int(time.time()), ""
        finally:
            self.running = False; self.next_run = int(time.time()) + self.cfg.interval_minutes * 60; self.lock.release()

    def loop(self):
        time.sleep(self.cfg.startup_delay)
        if self.cfg.send_startup_email:
            try: send(self.cfg, [], "V600 Watcher started")
            except Exception: LOG.exception("startup email failed")
        while True:
            try:
                self.check()
            except Exception as exc:
                self.worker_error = str(exc); LOG.exception("worker cycle failed")
                time.sleep(60); continue
            time.sleep(self.cfg.interval_minutes * 60)

    def health(self):
        grace = self.cfg.startup_delay + 120
        stale = self.worker_heartbeat and time.time() - self.worker_heartbeat > self.cfg.interval_minutes * 120 + 300
        ok = not self.worker_error and not stale and (self.worker_heartbeat is not None or time.time() - self.started_at < grace)
        return {"ok": bool(ok), "worker_error": self.worker_error, "last_cycle": self.worker_heartbeat}


def handler(watcher):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, data, status=200):
            body=json.dumps(data).encode(); self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if self.path == "/health":
                health=watcher.health(); return self._json(health, 200 if health["ok"] else 503)
            if self.path == "/api/listings": return self._json(watcher.store.recent())
            if self.path == "/api/status": return self._json({"running":watcher.running,"next_run":watcher.next_run,"last_run":watcher.store.last_run(),"providers":watcher.store.provider_status(),"warnings":watcher.cfg.warnings()})
            if self.path != "/": return self._json({"error":"not found"},404)
            page='''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>V600 Watcher</title><style>body{font:16px system-ui;max-width:1050px;margin:40px auto;padding:0 16px;background:#f6f7f9;color:#20242a}header{display:flex;justify-content:space-between;align-items:center;gap:12px}.card{background:white;border-radius:12px;padding:18px;margin:14px 0;box-shadow:0 2px 10px #0001}button{background:#1769e0;color:white;border:0;border-radius:8px;padding:10px 14px;margin:3px}img{width:100px;height:80px;object-fit:contain;float:right}.ok{color:#18743b}.no{color:#8a5220}small{color:#667}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:7px;border-bottom:1px solid #ddd}</style><header><div><h1>Epson V600 Watcher</h1><div id=status>Loading…</div></div><div><button onclick="run()">Search now</button><button onclick="emailTest()">Send test email</button></div></header><div id=warnings></div><section class=card><h2>Provider diagnostics</h2><table><thead><tr><th>Provider</th><th>State</th><th>Results</th><th>Detail</th></tr></thead><tbody id=providers></tbody></table></section><main id=items></main><script>const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));async function load(){let s=await(await fetch('/api/status')).json(),xs=await(await fetch('/api/listings')).json();status.textContent=s.running?'Searching now…':s.last_run?'Last search: '+new Date(s.last_run[1]*1000).toLocaleString():'No search yet';warnings.innerHTML=s.warnings.map(x=>'<div class="card no">'+esc(x)+'</div>').join('');providers.innerHTML=(s.providers||[]).map(p=>`<tr><td>${esc(p.provider)}</td><td class=${p.error||!p.enabled?'no':'ok'}>${p.error?'ERROR':p.enabled?'OK':'DISABLED'}</td><td>${p.seen}</td><td>${esc(p.error||'')}</td></tr>`).join('');items.innerHTML=xs.map(x=>`<article class=card>${x.image_url?`<img src="${esc(x.image_url)}">`:''}<b class=${x.eligible?'ok':'no'}>${x.eligible?'MATCH':'Seen / rejected'}</b> · ${esc(x.provider)}<h3><a target=_blank rel=noopener href="${esc(x.url)}">${esc(x.title)}</a></h3><div>${x.total!=null?'$'+x.total.toFixed(2)+' item + shipping':'Item + shipping total unknown'} · ${esc(x.condition)} · ${esc(x.confidence)}</div></article>`).join('')||'<div class=card>No listings seen yet.</div>'}async function run(){await fetch('/api/run',{method:'POST'});load()}async function emailTest(){let r=await fetch('/api/test-email',{method:'POST'}),d=await r.json();alert(d.ok?'Test email sent':d.error)}load();setInterval(load,30000)</script>'''
            body=page.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_POST(self):
            if self.path == "/api/run":
                threading.Thread(target=watcher.check,daemon=True).start(); return self._json({"started":True},202)
            if self.path == "/api/test-email":
                try: source=test_connection(watcher.cfg); return self._json({"ok":True,"source":source})
                except Exception as exc: return self._json({"ok":False,"error":str(exc)},400)
            return self._json({"error":"not found"},404)
        def log_message(self, fmt, *args): LOG.debug(fmt,*args)
    return Handler


def serve(cfg, store):
    watcher=Watcher(cfg,store); threading.Thread(target=watcher.loop,daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",cfg.web_port),handler(watcher)).serve_forever()
