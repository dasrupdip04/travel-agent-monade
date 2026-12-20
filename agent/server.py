import argparse, asyncio, http, os, sys
from dotenv import load_dotenv
from websockets.asyncio.server import serve
from websockets.http11 import Response
from websockets.datastructures import Headers
from google import genai
from google.genai import types
import json
from .versions import ROOT, load_version
from .call import Call

_HITS = {}
def rate_limited(ip, limit=None, window=3600.0):
    """Sliding-window cap on calls per client IP (MAX_CALLS_PER_IP_PER_HOUR, default 20; 0 = off). Loopback is exempt unless FORCE_IP_LIMIT is set (tests)."""
    limit = int(os.environ.get("MAX_CALLS_PER_IP_PER_HOUR", "20")) if limit is None else limit
    if not limit or (ip in ("127.0.0.1", "::1") and not os.environ.get("FORCE_IP_LIMIT")): return False
    import time; now = time.monotonic(); q = [t for t in _HITS.get(ip, []) if now - t < window]
    if len(q) >= limit: _HITS[ip] = q; return True
    q.append(now); _HITS[ip] = q; return False

def clean_lead(lead):
    """The lead comes from the caller's start message: treat it as data. Cap size, keep only short string/number fields."""
    if not isinstance(lead, dict): return {}
    out = {}
    for k, v in list(lead.items())[:40]:
        if isinstance(v, (str, int, float, bool)): out[str(k)[:60]] = v if not isinstance(v, str) else v[:600]
    return out

def make_handler(cfg, client, calls_dir, sem):
    async def handler(ws):
        if ws.request.path.split("?")[0] != "/call": await ws.close(1008, "use /call"); return
        try:
            first = await asyncio.wait_for(ws.recv(), 10)
            start = json.loads(first) if isinstance(first, str) else None
        except Exception: await ws.close(1008, "expected a start message"); return
        if not isinstance(start, dict) or start.get("type") != "start": await ws.close(1008, "expected a start message"); return
        try: ip = ws.remote_address[0]
        except Exception: ip = "?"
        if rate_limited(ip):
            await ws.send(json.dumps({"type": "end", "outcome": "rate_limited"})); await ws.close(); return
        start["lead"] = clean_lead(start.get("lead"))
        if sem.locked():
            await ws.send(json.dumps({"type": "end", "outcome": "busy"})); await ws.close(); return
        async with sem:
            await Call(ws, start, cfg, client, calls_dir).run()
    return handler

def process_request(connection, request):
    path = request.path.split("?")[0]
    if path in ("/", "/index.html"):
        body = open(os.path.join(ROOT, "web", "index.html"), "rb").read()
        return Response(200, "OK", Headers([("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))]), body)
    if path == "/lead.json":
        body = open(os.path.join(ROOT, "data", "lead.json"), "rb").read()
        return Response(200, "OK", Headers([("Content-Type", "application/json"), ("Content-Length", str(len(body)))]), body)
    if path == "/health": return Response(200, "OK", Headers([("Content-Type", "text/plain")]), b"ok")
    if path == "/call": return None
    return Response(404, "Not Found", Headers([("Content-Type", "text/plain")]), b"not found")

async def amain(args):
    load_dotenv(os.path.join(ROOT, ".env"))
    key = os.environ.get("GEMINI_API_KEY")
    if not key: sys.exit("GEMINI_API_KEY is not set (export it or put it in .env)")
    cfg = load_version(args.version)
    client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta"))
    sem = asyncio.Semaphore(int(os.environ.get("MAX_CONCURRENT_CALLS", "20")))
    calls_dir = os.environ.get("CALLS_DIR", os.path.join(ROOT, "calls"))
    hosts = ["127.0.0.1"]
    if os.environ.get("AGENT_HOST"): hosts = [os.environ["AGENT_HOST"]]
    else:
        try:
            import socket; socket.getaddrinfo("::1", None); hosts.append("::1")
        except Exception: pass
    async with serve(make_handler(cfg, client, calls_dir, sem), hosts, args.port, process_request=process_request, max_size=2 ** 18):
        print(f"Ria agent '{cfg['name']}' (models: {' > '.join(cfg['model_chain'])}) listening on ws://localhost:{args.port}/call  |  web caller: http://localhost:{args.port}/", flush=True)
        wrap = float(os.environ.get("WRAPUP_SECONDS", cfg.get("wrapup_seconds", 720))); cost = float(os.environ.get("MAX_CALL_COST_USD", "0") or 0)
        print(f"  effective limits: wrap-up at {wrap:.0f}s (outcome time_limit) | hard stop {cfg.get('max_call_seconds', 1200)}s (timeout) | idle caller {os.environ.get('MAX_CALLER_SILENCE_S', '90')}s (caller_silent) | cost cap {'$%.2f' % cost if cost else 'OFF'} | max concurrent {os.environ.get('MAX_CONCURRENT_CALLS', '20')} | per-IP/h {os.environ.get('MAX_CALLS_PER_IP_PER_HOUR', '20')} | quota error -> provider_quota_exhausted", flush=True)
        await asyncio.Future()

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--version", default="final"); ap.add_argument("--port", type=int, default=int(os.environ.get("AGENT_PORT", "8765")))
    try: asyncio.run(amain(ap.parse_args()))
    except KeyboardInterrupt: pass

if __name__ == "__main__": main()
