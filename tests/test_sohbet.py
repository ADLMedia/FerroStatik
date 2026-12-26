"""Claude sohbeti: araclar, iki baglanti ve onay. Ag kullanilmaz."""
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as N

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ferrostatik.model import proje
from ferrostatik.sohbet import anahtar
from ferrostatik.sohbet import araclar as ar
from ferrostatik.sohbet.baglanti import Abonelik, Api, Sunucu, yanki
from tests.test_hepsi import Yapay


def _proje(d):
    Yapay().yaz(d)
    return proje.Proje(Path(d))


class Araclar(unittest.TestCase):
    def test_denetim(self):
        S = ar.ADLAR["yuk_degistir"]
        ar.denetle(S, {"degisiklikler": [{"anahtar": "a", "deger": None}]})
        for v in ({}, {"degisiklikler": []}, {"degisiklikler": [{"anahtar": 1, "deger": 2}]}, {"degisiklikler": [{"anahtar": "a", "deger": 1, "x": 1}]}, []):
            with self.assertRaises(ar.Hata):
                ar.denetle(S, v)
        with self.assertRaises(ar.Hata):
            ar.denetle(ar.ADLAR["sonuc_tablosu"], {"satir": True})

    def test_degisim(self):
        with tempfile.TemporaryDirectory() as d:
            p = _proje(d)
            D = ar.degisim(p, [{"anahtar": "ruzgar.hiz", "deger": 28}, {"anahtar": "deprem.var", "deger": False}])
            self.assertEqual(D[0][:3], ("Rüzgâr temel hızı", "girilmedi", "28 m/s"))
            self.assertIsNone(p.yukler["ruzgar"]["vb"])       # onaydan once yazilmaz
            for a, v in (("ruzgar.hiz", 500), ("ruzgar.hiz", "28"), ("ruzgar.hiz", True), ("yok", 1), ("deprem.zemin", "ZX"), ("deprem.var", 1), ("deprem.var", None)):
                with self.assertRaises(ar.Hata, msg=(a, v)):
                    ar.degisim(p, [{"anahtar": a, "deger": v}])
            json.loads(ar.json_yaz(ar.yukler(p)))
            self.assertEqual(ar.bul(p, "ipe300 kiris", {})["adet"], 1)

    def test_model_degisim(self):
        with tempfile.TemporaryDirectory() as d:
            p = _proje(d)
            kol = next(c.id for c in p.model.cubuklar.values() if c.tur == "kolon")
            D = ar.model_degisim(p, [{"tur": "profil", "kimlik": "b", "deger": "IPE360"}, {"tur": "mesnet", "kimlik": kol, "deger": "mafsal", "hepsi": True}, {"tur": "uc", "kimlik": "b", "deger": "mafsal", "uc": 1}])
            self.assertEqual((p.model.cubuklar["b"].profil, p.model.cubuklar["b"].uc[0]), ("IPE300", "rijit"))
            self.assertIn("2 adet", D[1][0])
            for _, f in D:
                f()
            self.assertEqual(p.model.cubuklar["b"].profil, "IPE360")
            self.assertEqual(p.model.cubuklar["b"].uc[0], "mafsal")
            self.assertEqual(set(p.model.mesnetler.values()), {"mafsal"})
            ar.model_degisim(p, [{"tur": "profil", "kimlik": "b", "deger": "tekla"}])[0][1]()
            self.assertEqual(p.model.cubuklar["b"].profil, "IPE300")
            for q in ({"tur": "profil", "deger": "P100*100*5"}, {"tur": "profil", "deger": "yok1"}, {"tur": "profil", "deger": "IPE300"}, {"tur": "mesnet", "deger": "mafsal"}, {"tur": "uc", "deger": "mafsal"}, {"tur": "x", "deger": "y"}):
                with self.assertRaises(ar.Hata, msg=q):
                    ar.model_degisim(p, [{"kimlik": "b", **q}])
            with self.assertRaises(ar.Hata):
                ar.adaylar(p, "b", {})
            p.mesnet_sec([c.id for c in p.model.cubuklar.values() if c.tur == "kolon"], "ankastre")   # tek duzlemli cerceve mafsalli ayakla devrilir
            from ferrostatik import analiz as an
            from ferrostatik.tahkik import tahkik
            y = p.yukler
            y["ruzgar"]["var"] = y["deprem"]["var"] = False
            y["cati"].update(g=0, s=0, qr=0)
            y["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": 5.0, "yon": "-Z", "yer": 0.5}]
            T = tahkik(p.model, p.ham, an.analiz(p.model, p.ham, y))
            A = {q["profil"]: q["tahmini_doluluk"] for q in ar.adaylar(p, "b", T)["adaylar"]}
            self.assertLess(A["IPE360"], A["IPE300"])

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_anahtar(self):
        ad = f"FerroStatik/test{os.getpid()}"
        try:
            anahtar.yaz("deneme-ğ", ad)
            self.assertEqual(anahtar.oku(ad), "deneme-ğ")
        finally:
            anahtar.sil(ad)
        self.assertIsNone(anahtar.oku(ad))


def _cevap(neden, *icerik):
    return N(stop_reason=neden, content=list(icerik), usage=N(input_tokens=10, cache_creation_input_tokens=0, cache_read_input_tokens=5, output_tokens=3))


class _Akis:
    def __init__(self, r):
        self.r = r

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __iter__(self):
        return iter([N(type="text", text=b.text) for b in self.r.content if b.type == "text"])

    def get_final_message(self):
        return self.r


class ApiDongusu(unittest.TestCase):
    def kur(self, *C):
        C, self.istek, self.yazi, self.cagri = list(C), [], [], []

        def stream(**k):
            self.istek.append({**k, "messages": list(k["messages"])})
            return _Akis(C.pop(0))
        return Api(self.yazi.append, lambda a, g: self.cagri.append((a, g)) or ("sonuç", False), istemci=N(beta=N(messages=N(stream=stream))))

    def test_arac_dongusu(self):
        b = self.kur(_cevap("tool_use", N(type="text", text="Bakıyorum. "), N(type="tool_use", id="1", name="model_ozeti", input={}), N(type="tool_use", id="2", name="sonuc_tablosu", input={"satir": "x"})),
                     _cevap("end_turn", N(type="text", text="Tamam.")))
        b.sor("Durum ne?")
        self.assertEqual("".join(self.yazi), "Bakıyorum. Tamam.")
        self.assertEqual(self.cagri, [("model_ozeti", {})])    # bozuk girdi calistirilmaz
        s = self.istek[1]["messages"][2]["content"]
        self.assertEqual([(q["tool_use_id"], q["is_error"]) for q in s], [("1", False), ("2", True)])
        self.assertEqual(len(b.L), 4)
        self.assertEqual(b.kullanim, {"girdi": 20, "onbellek": 10, "cikti": 6})

    def test_yarim_cevapta_arac_calismaz(self):
        for neden in ("max_tokens", "refusal", "schema_enforcement_failed"):
            b = self.kur(_cevap(neden, N(type="tool_use", id="1", name="model_ozeti", input={})))
            with self.assertRaises(RuntimeError):
                b.sor("x")
            self.assertEqual((self.cagri, b.L), ([], []))

    def test_yedek_model_yankisi(self):
        a, b, c, d = N(type="thinking"), N(type="text"), N(type="fallback"), N(type="tool_use")
        self.assertEqual(yanki([a, b, d, c, d]), [b, c, d])
        self.assertEqual(yanki([a, b, d]), [a, b, d])


class Mcp(unittest.TestCase):
    def test_sunucu(self):
        s = Sunucu(lambda a, g: (f"{a} çalıştı", False))
        try:
            a = s.ayar["mcpServers"]["ferrostatik"]

            def iste(v, **b):
                q = urllib.request.Request(a["url"], json.dumps(v).encode(), {**a["headers"], "Content-Type": "application/json", **b})
                with urllib.request.urlopen(q, timeout=5) as r:
                    m = r.read()
                    return r.status, json.loads(m) if m else None
            self.assertIn("tools", iste({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})[1]["result"]["capabilities"])
            self.assertEqual(iste({"jsonrpc": "2.0", "method": "notifications/initialized"}), (202, None))
            self.assertEqual(len(iste({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})[1]["result"]["tools"]), len(ar.ARACLAR))
            r = iste({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "model_ozeti", "arguments": {}}})[1]["result"]
            self.assertEqual((r["content"][0]["text"], r["isError"]), ("model_ozeti çalıştı", False))
            self.assertTrue(iste({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "sil"}})[1]["result"]["isError"])
            for b in ({"Authorization": "Bearer x"}, {"Origin": "http://kotu.example"}):
                with self.assertRaises(urllib.error.HTTPError) as x:
                    iste({"jsonrpc": "2.0", "id": 5, "method": "tools/list"}, **b)
                self.assertEqual(x.exception.code, 401)
                x.exception.close()
        finally:
            s.kapat()

    def test_abonelik_sureci(self):
        """Sahte `claude`: ortam ve secenekler denetlenir, konusma ayni surecte surer."""
        with tempfile.TemporaryDirectory() as d:
            y = Path(d) / "sahte.py"
            y.write_text("""import json,os,sys
sys.stdout.reconfigure(encoding='utf-8'); sys.stdin.reconfigure(encoding='utf-8')
a=sys.argv; assert a[a.index('--tools')+1]=='' and '--strict-mcp-config' in a and 'ANTHROPIC_API_KEY' not in os.environ
for n,s in enumerate(sys.stdin):
    m=json.loads(s)['message']['content']
    if m=='kapan': sys.exit(3)
    print(json.dumps({'type':'stream_event','event':{'type':'content_block_delta','delta':{'type':'text_delta','text':f'{n}:{m}'}}}),flush=True)
    print(json.dumps({'type':'result','is_error':False,'usage':{'input_tokens':1,'output_tokens':2}}),flush=True)
""", encoding="utf-8")
            os.environ["ANTHROPIC_API_KEY"] = "x"
            Y = []
            b = Abonelik(Y.append, None, [sys.executable, str(y)])
            try:
                b.sor("ğ")
                b.sor("iki")
                self.assertEqual(Y, ["0:ğ", "1:iki"])
                self.assertEqual(b.kullanim["cikti"], 4)
                with self.assertRaises(RuntimeError):
                    b.sor("kapan")
            finally:
                del os.environ["ANTHROPIC_API_KEY"]
                b.kapat()


class Panel(unittest.TestCase):
    """Onay: arac istegi arka plandan gelir, kullanici basmadan hicbir sey degismez."""

    def test_onay(self):
        import shiboken6
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtWidgets import QApplication

        from ferrostatik.ui.sohbet import Sohbet
        QApplication.instance() or QApplication([])

        def bekle(k):
            t = time.time()
            while not k() and time.time() - t < 10:
                QCoreApplication.processEvents()
                time.sleep(0.005)
            self.assertTrue(k())
        with tempfile.TemporaryDirectory() as d:
            p, C = _proje(d), []
            w = N(proje=p, _isler=set(), sonuc=None, eskidi=lambda: C.append("eskidi"), yukler=N(kur=lambda p: None))

            class Sahte:
                kullanim = {"girdi": 0, "onbellek": 0, "cikti": 0}

                def __init__(self, yaz, arac):
                    self.yaz, self.arac = yaz, arac

                def sor(self, t):
                    self.yaz("**Bakıyorum**")
                    C.append(self.arac("yuk_degistir", {"degisiklikler": [{"anahtar": "ruzgar.hiz", "deger": 28}]}))

                def kapat(self):
                    pass
            s = Sohbet(w, Sahte)
            for evet in (False, True):
                s.giris.setPlainText("rüzgâr <b>28</b>")
                s.sor()
                bekle(lambda: s.onay is not None)
                self.assertIsNone(p.yukler["ruzgar"]["vb"])
                self.assertIn("girilmedi → 28 m/s", s.degisim.text())
                s._onay(evet)
                bekle(lambda: not s.mesgul)
            self.assertEqual(p.yukler["ruzgar"]["vb"], 28)
            self.assertEqual([c if isinstance(c, str) else c[1] for c in C], [False, "eskidi", False])
            self.assertIn("<b>28</b>", s.yazi.toPlainText())   # kullanicinin yazisi bicim sayilmaz
            s.giris.setPlainText("x")
            s.sor()
            bekle(lambda: s.onay is not None)
            s.durdur()                                       # bekleyen arac serbest kalir
            bekle(lambda: C[-1][1] is True)
            self.assertIsNone(s.onay)
            s.son()
            self.assertFalse(s._is.is_alive())
            QCoreApplication.processEvents()
            shiboken6.delete(s)                              # pencere QApplication'dan once yikilsin


if __name__ == "__main__":
    unittest.main()
