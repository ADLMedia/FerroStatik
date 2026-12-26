"""Iki baglanti, ayni araclar: kurulu `claude` komutu (abonelik) ya da Anthropic API anahtari.

Ikisi de `sor(metin)` ile calisir (arka plan is parcaciginda) ve `yaz(parca)`, `arac(ad, girdi) -> (metin, hata)` geri cagrilarini kullanir.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .araclar import ADLAR, ARACLAR, ISTEM, Hata, denetle

MODEL = "claude-opus-5-6"
TUR_SINIRI = 25                                              # tek soruda en cok arac turu


class Kesildi(Exception):
    """Kullanici durdurdu."""


def _calistir(arac, ad, girdi):
    try:
        if ad not in ADLAR:
            raise Hata(f"Bilinmeyen araç: {ad}")
        denetle(ADLAR[ad], girdi)
    except Hata as x:
        return str(x), True
    return arac(ad, girdi)


# ---- API anahtari
class Api:
    def __init__(self, yaz, arac, anahtar=None, istemci=None):
        if istemci is None:
            try:
                import anthropic
            except ImportError:
                raise RuntimeError("API anahtarıyla bağlanmak için “anthropic” paketi gerekir:\npip install anthropic") from None
            istemci = anthropic.Anthropic(api_key=anahtar) if anahtar else anthropic.Anthropic()
        self.c, self.yaz, self.arac = istemci, yaz, arac
        self.L, self.dur, self.kullanim = [], threading.Event(), {"girdi": 0, "onbellek": 0, "cikti": 0}

    def kes(self):
        self.dur.set()

    def kapat(self):
        self.kes()

    def _tur(self):
        with self.c.beta.messages.stream(model=MODEL, max_tokens=32000, system=ISTEM, messages=self.L, tools=[{**a, "eager_input_streaming": True} for a in ARACLAR],
                                         thinking={"type": "adaptive"}, output_config={"effort": "medium"}, cache_control={"type": "ephemeral"},
                                         betas=["server-side-fallback-2026-07-01"], fallbacks="default") as s:
            for e in s:
                if self.dur.is_set():
                    raise Kesildi
                if e.type == "text":
                    self.yaz(e.text)
            return s.get_final_message()

    def sor(self, metin):
        self.dur.clear()
        bas = len(self.L)
        self.L.append({"role": "user", "content": metin})
        try:
            self._dongu()
        except BaseException:
            del self.L[bas:]                                 # yarim kalan tur gecmiste kalmasin
            raise

    def _dongu(self):
        bozuk = 0
        for _ in range(TUR_SINIRI):
            try:
                r = self._tur()
            except ValueError:                               # SDK'nin hic okuyamadigi arac girdisi; API hatalari ValueError degildir
                bozuk += 1
                if bozuk > 2:
                    raise
                continue
            bozuk = 0
            u = r.usage
            self.kullanim["girdi"] += (u.input_tokens or 0) + (u.cache_creation_input_tokens or 0)
            self.kullanim["onbellek"] += u.cache_read_input_tokens or 0
            self.kullanim["cikti"] += u.output_tokens or 0
            if r.stop_reason == "refusal":
                raise RuntimeError("Claude bu isteği yanıtlamadı.")
            if r.stop_reason not in ("end_turn", "tool_use", "stop_sequence", "pause_turn"):
                raise RuntimeError("Cevap çok uzadı ve yarım kaldı." if r.stop_reason == "max_tokens" else f"Cevap tamamlanamadı ({r.stop_reason}).")
            self.L.append({"role": "assistant", "content": yanki(r.content)})
            if r.stop_reason == "pause_turn":
                continue
            K = [b for b in r.content if b.type == "tool_use"]
            if r.stop_reason != "tool_use" or not K:
                return
            C = []
            for b in K:
                if self.dur.is_set():
                    raise Kesildi
                m, h = _calistir(self.arac, b.name, b.input)
                C.append({"type": "tool_result", "tool_use_id": b.id, "content": m, "is_error": h})
            self.L.append({"role": "user", "content": C})
        raise RuntimeError("Çok fazla araç çağrıldı; soruyu daraltın.")


def yanki(icerik):
    """Yedek modele gecilen cevapta, gecisten onceki dusunme ve arac bloklari geri gonderilmez."""
    son = max((k for k, b in enumerate(icerik) if b.type == "fallback"), default=-1)
    return [b for k, b in enumerate(icerik) if k > son or b.type in ("text", "fallback")]


# ---- abonelik
class Sunucu:
    """Araclari yalniz bu bilgisayardaki `claude` surecine sunan MCP sunucusu (127.0.0.1, rastgele kapi ve anahtar)."""

    def __init__(self, arac):
        self.jeton = secrets.token_urlsafe(32)
        dis = self

        class Istek(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def _cevap(self, kod, v=None):
                b = b"" if v is None else json.dumps(v, ensure_ascii=False).encode("utf-8")
                self.send_response(kod)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self._cevap(405)

            do_DELETE = do_GET

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n < 1_000_000:
                    self.close_connection = True
                    return self._cevap(413)
                b = self.rfile.read(n)
                if self.headers.get("Origin") or not hmac.compare_digest((self.headers.get("Authorization") or "").encode(), f"Bearer {dis.jeton}".encode()):
                    return self._cevap(401)
                try:
                    q = json.loads(b)
                    ad, no, p = q["method"], q.get("id"), q.get("params") or {}
                except (ValueError, KeyError, TypeError, AttributeError):
                    return self._cevap(400)
                if no is None:
                    return self._cevap(202)
                if ad == "initialize":
                    r = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "ferrostatik", "version": "1"}}
                elif ad == "ping":
                    r = {}
                elif ad == "tools/list":
                    r = {"tools": [{"name": a["name"], "description": a["description"], "inputSchema": a["input_schema"]} for a in ARACLAR]}
                elif ad == "tools/call":
                    m, h = _calistir(arac, p.get("name"), p.get("arguments") or {})
                    r = {"content": [{"type": "text", "text": m}], "isError": h}
                else:
                    return self._cevap(200, {"jsonrpc": "2.0", "id": no, "error": {"code": -32601, "message": "yok"}})
                self._cevap(200, {"jsonrpc": "2.0", "id": no, "result": r})

        class Dinle(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *_):                      # `claude` kapaninca kopan baglanti hata degildir
                pass
        self.h = Dinle(("127.0.0.1", 0), Istek)
        threading.Thread(target=self.h.serve_forever, daemon=True).start()

    @property
    def ayar(self):
        return {"mcpServers": {"ferrostatik": {"type": "http", "url": f"http://127.0.0.1:{self.h.server_address[1]}/mcp", "headers": {"Authorization": f"Bearer {self.jeton}"}}}}

    def kapat(self):
        self.h.shutdown()
        self.h.server_close()


def claude_yolu():
    y = shutil.which("claude")
    if not y:
        k = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
        y = str(k) if k.exists() else None
    return y


class Abonelik:
    """Degistirilmemis `claude` komutu; giris bilgisi okunmaz. Dosya ve komut araclari kapalidir, yalniz programin araclari acilir."""

    def __init__(self, yaz, arac, komut=None):
        self.komut = komut or claude_yolu()
        if not self.komut:
            raise RuntimeError("Claude Code bulunamadı. Kurup bir kez giriş yapın ya da API anahtarı seçin.")
        self.yaz, self.p, self.kesildi, self.calisiyor, self.kullanim = yaz, None, False, False, {"girdi": 0, "onbellek": 0, "cikti": 0}
        self.s = Sunucu(arac)
        self.d = tempfile.TemporaryDirectory(prefix="ferrostatik-", ignore_cleanup_errors=True)   # bos klasor: baska projenin ayarlari okunmasin

    def _ac(self):
        y = Path(self.d.name) / "mcp.json"
        y.write_text(json.dumps(self.s.ayar), encoding="utf-8")
        e = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDECODE"))}   # anahtar varsa bile abonelik kullanilsin
        e["MCP_TOOL_TIMEOUT"] = "900000"                     # onay beklerken kesilmesin
        k = [self.komut] if isinstance(self.komut, str) else list(self.komut)
        self.p = subprocess.Popen([*k, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--model", "opus", "--system-prompt", ISTEM,
                                   "--tools", "", "--strict-mcp-config", "--mcp-config", str(y), "--allowedTools", "mcp__ferrostatik", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.d.name, env=e, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.err = []
        self.oku = threading.Thread(target=lambda p=self.p, L=self.err: L.extend(p.stderr), daemon=True)
        self.oku.start()

    def sor(self, metin):
        self.kesildi, self.calisiyor = False, True
        try:
            self._sor(metin)
        finally:
            self.calisiyor = False

    def _sor(self, metin):
        if self.p is None or self.p.poll() is not None:
            self._ac()
        try:
            self.p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": metin}}, ensure_ascii=False) + "\n")
            self.p.stdin.flush()
        except OSError:
            pass                                             # nedeni asagida stderr'den yazilir
        for s in self.p.stdout:
            try:
                q = json.loads(s)
            except ValueError:
                continue
            if q.get("type") == "stream_event":
                d = q["event"].get("delta") or {}
                if d.get("type") == "text_delta":
                    self.yaz(d["text"])
            elif q.get("type") == "result":
                u = q.get("usage") or {}
                self.kullanim["girdi"] += (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                self.kullanim["onbellek"] += u.get("cache_read_input_tokens") or 0
                self.kullanim["cikti"] += u.get("output_tokens") or 0
                if q.get("is_error"):
                    raise RuntimeError(str(q.get("result") or "Claude hata verdi."))
                return
        self._birak()
        if self.kesildi:
            raise Kesildi
        raise RuntimeError("Claude Code beklenmedik şekilde kapandı.\n" + "".join(self.err)[-600:])

    def _birak(self):
        p, self.p = self.p, None
        if p:
            p.wait(10)
            self.oku.join(5)
            for f in (p.stdin, p.stdout, p.stderr):
                try:
                    f.close()
                except OSError:                              # kapanmis surece yarim kalan yazi
                    pass

    def kes(self):
        self.kesildi = True
        p = self.p
        if p and p.poll() is None:
            p.kill()

    def kapat(self):
        self.kes()
        if not self.calisiyor:                               # calisiyorsa sor() kendisi birakir
            self._birak()
        self.s.kapat()
        self.d.cleanup()
