"""Claude yan sohbeti paneli."""
from __future__ import annotations

import re
import threading

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from .. import analiz as an
from .. import rapor
from ..sohbet import anahtar
from ..sohbet import araclar as ar
from ..sohbet.baglanti import Abonelik, Api, Kesildi


class _Istek:
    def __init__(self, ad, girdi):
        self.ad, self.girdi, self.olay, self.cevap = ad, girdi, threading.Event(), ("İptal edildi", True)

    def bitir(self, v, hata=False):
        if not self.olay.is_set():
            self.cevap = (ar.json_yaz(v), hata)
            self.olay.set()


class _Kopru(QObject):
    parca = Signal(int, str)
    istek = Signal(int, object)
    bitti = Signal(int, str)


class _Yazi(QTextBrowser):
    def loadResource(self, *_):                              # cevaptaki resim ve baglantilar yuklenmez
        return None


class _Giris(QPlainTextEdit):
    gonder = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.gonder.emit()
        else:
            super().keyPressEvent(e)


class Sohbet(QWidget):
    def __init__(self, pencere, kur=None):
        super().__init__()
        self.w, self.kur_, self.b = pencere, kur, None
        self._is = None
        self.no, self.mesgul, self.L, self.bekleyen, self.onay = 0, False, [], set(), None
        self.k = _Kopru()
        self.k.parca.connect(self._parca)
        self.k.istek.connect(self._istek)
        self.k.bitti.connect(self._bitti)
        y = QVBoxLayout(self)
        h = QHBoxLayout()
        self.tur = QComboBox()
        self.tur.addItem("Claude aboneliği", "abonelik")
        self.tur.addItem("API anahtarı", "api")
        self.tur.setToolTip("Abonelik: bilgisayarda kurulu Claude Code kullanılır, abonelik limitinden düşer.\nAPI anahtarı: kullanım ücreti anahtar sahibine yazılır.")
        self.tur.setCurrentIndex(max(self.tur.findData(QSettings("FerroStatik", "FerroStatik").value("sohbet", "abonelik")), 0))
        self.tur.activated.connect(self._tur)
        self.anahtar = QPushButton("Anahtar…")
        self.anahtar.clicked.connect(self._anahtar)
        self.anahtar.setVisible(self.tur.currentData() == "api")
        yeni = QPushButton("Yeni sohbet")
        yeni.clicked.connect(self.sifirla)
        for q in (self.tur, self.anahtar, yeni):
            h.addWidget(q)
        y.addLayout(h)
        self.yazi = _Yazi()
        self.yazi.setOpenLinks(False)
        y.addWidget(self.yazi, 1)
        self.kutu = QFrame()
        self.kutu.setFrameShape(QFrame.Shape.StyledPanel)
        g = QVBoxLayout(self.kutu)
        self.degisim = QLabel()
        self.degisim.setTextFormat(Qt.TextFormat.PlainText)
        self.degisim.setWordWrap(True)
        g.addWidget(self.degisim)
        h = QHBoxLayout()
        self.uygula, self.vazgec = QPushButton("Uygula"), QPushButton("Vazgeç")
        self.uygula.clicked.connect(lambda: self._onay(True))
        self.vazgec.clicked.connect(lambda: self._onay(False))
        h.addWidget(self.uygula)
        h.addWidget(self.vazgec)
        g.addLayout(h)
        self.kutu.hide()
        y.addWidget(self.kutu)
        self.giris = _Giris()
        self.giris.setPlaceholderText("Sorunuzu yazın. Örnek: Çatıya 75 kg/m² kar koy ve analiz et.")
        self.giris.setFixedHeight(70)
        self.giris.gonder.connect(self.sor)
        y.addWidget(self.giris)
        h = QHBoxLayout()
        self.alt = QLabel()
        self.alt.setStyleSheet("color:#8793a5")
        self.alt.setWordWrap(True)
        h.addWidget(self.alt, 1)
        self.dugme = QPushButton("Gönder")
        self.dugme.clicked.connect(lambda: self.durdur() if self.mesgul else self.sor())
        h.addWidget(self.dugme)
        y.addLayout(h)
        self.saat = QTimer(self, interval=80, singleShot=True)
        self.saat.timeout.connect(self._ciz)
        self._ciz()

    # ---- gorunum
    def _ciz(self):
        if not self.L:
            self.yazi.setMarkdown("Yükleri yazarak girebilir, sonuçları sorabilirsiniz. Hesabı program yapar.\n\n*Sorunuz ve sorduğunuz projenin özet bilgileri (ad, profiller, yükler, sonuçlar) Anthropic'e gönderilir. Modelin kendisi gönderilmez.*")
            return
        m = []
        for kim, t in self.L:
            if kim == "siz":
                t = "".join("\\" + c if c in "\\`*_{}[]()<>#+-.!|~" else c for c in t).replace("\n", "  \n")
            t = re.sub(r"(?<=\d)\*(?=\d)", "×", t) if kim == "claude" else t   # RHS80*80*4 egik yaziya donmesin
            m.append({"siz": f"**Siz:** {t}", "claude": t, "not": f"*{t}*"}[kim])
        self.yazi.setMarkdown("\n\n".join(m))
        c = self.yazi.verticalScrollBar()
        c.setValue(c.maximum())

    def _ekle(self, kim, t):
        self.L.append((kim, t))
        self._ciz()

    def _parca(self, no, t):
        if no != self.no:
            return
        if self.L and self.L[-1][0] == "claude":
            self.L[-1] = ("claude", self.L[-1][1] + t)
        else:
            self.L.append(("claude", t))
        if not self.saat.isActive():
            self.saat.start()

    # ---- baglanti
    def _tur(self):
        QSettings("FerroStatik", "FerroStatik").setValue("sohbet", self.tur.currentData())
        self.anahtar.setVisible(self.tur.currentData() == "api")
        self.sifirla()

    def _anahtar(self):
        a, ok = QInputDialog.getText(self, "API anahtarı", "Anahtar bu bilgisayarın Kimlik Bilgisi Yöneticisi'nde saklanır.\nBoş bırakıp onaylarsanız kayıtlı anahtar silinir.", QLineEdit.EchoMode.Password)
        if not ok:
            return
        try:
            anahtar.yaz(a.strip()) if a.strip() else anahtar.sil()
        except OSError as x:
            QMessageBox.warning(self, "Olmadı", str(x))
        self.sifirla()

    def _baglan(self):
        no = self.no
        yaz, arac = lambda t: self.k.parca.emit(no, t), lambda a, g: self._arac(no, a, g)
        if self.kur_:
            return self.kur_(yaz, arac)
        return Abonelik(yaz, arac) if self.tur.currentData() == "abonelik" else Api(yaz, arac, anahtar.oku())

    def kapat(self):
        self.no += 1                                         # eski sohbetin gec gelen isaretleri yok sayilir
        for q in list(self.bekleyen):
            q.bitir("İptal edildi", True)
        self.bekleyen.clear()
        self.onay = None
        self.kutu.hide()
        b, self.b = self.b, None
        if b:
            b.kapat()

    def son(self):
        """Program kapanirken: arka plandaki is bitmeden pencere yikilmasin."""
        self.kapat()
        if self._is:
            self._is.join(3)

    def sifirla(self):
        self.kapat()
        self.L = []
        self._mesgul(False)
        self.alt.clear()
        self._ciz()

    def durdur(self):
        self.kapat()
        self._mesgul(False)
        self._ekle("not", "Durduruldu. Sonraki soru yeni bir sohbet başlatır.")

    def _mesgul(self, v):
        self.mesgul = v
        self.dugme.setText("Durdur" if v else "Gönder")
        self.alt.setText("Claude çalışıyor…" if v else self.alt.text() if self.alt.text() != "Claude çalışıyor…" else "")

    def sor(self):
        t = self.giris.toPlainText().strip()
        if not t or self.mesgul:
            return
        try:
            self.b = self.b or self._baglan()
        except Exception as x:                               # paket ya da giris eksigi kullaniciya yazilir
            self._ekle("not", str(x))
            return
        self.giris.clear()
        self._ekle("siz", t)
        self._mesgul(True)
        no, b = self.no, self.b

        def is_():
            try:
                b.sor(t)
                h = ""
            except Kesildi:
                h = "Durduruldu."
            except Exception as x:
                h = f"Olmadı: {x}"
            self.k.bitti.emit(no, h)
        self._is = threading.Thread(target=is_, daemon=True)
        self._is.start()

    def _bitti(self, no, hata):
        if no != self.no:
            return
        self._mesgul(False)
        k = self.b.kullanim
        self.alt.setText(f"Bu sohbet: {(k['girdi'] + k['onbellek']) / 1000:.0f} bin girdi ({k['onbellek'] / 1000:.0f} bini önbellek), {k['cikti'] / 1000:.1f} bin çıktı")
        if hata:
            self._ekle("not", hata)
        self._ciz()

    # ---- araclar: istek arka plandan gelir, is ekran is parcaciginda yapilir
    def _arac(self, no, ad, girdi):
        if no != self.no:
            return "İptal edildi", True
        q = _Istek(ad, girdi)
        self.k.istek.emit(no, q)
        q.olay.wait()
        return q.cevap

    def _istek(self, no, q):
        if no != self.no:
            return q.bitir("İptal edildi", True)
        self.bekleyen.add(q)
        if self.L and self.L[-1][0] == "claude" and not self.L[-1][1].endswith("\n\n"):
            self.L[-1] = ("claude", self.L[-1][1] + "\n\n")   # arac oncesi ve sonrasi yazi bitismesin
        try:
            if self.w.proje is None:
                raise ar.Hata("Açık model yok. Kullanıcı önce “Tekla'dan çek” ya da “Aç” ile model açmalı.")
            if self.w._isler and q.ad != "analiz_calistir":
                return QTimer.singleShot(300, lambda: self._istek(no, q))
            v = getattr(self, "_a_" + q.ad)(q, **q.girdi)
            if v is not None:
                q.bitir(v)
        except ar.Hata as x:
            q.bitir(str(x), True)
        except Exception as x:
            q.bitir(f"Program hatası: {type(x).__name__}: {x}", True)
        if q.olay.is_set():
            self.bekleyen.discard(q)

    def _a_model_ozeti(self, q):
        g = {}
        for s in self.w._sorunlar:
            if not self.w.proje.tamam_mi(s):
                g[s.tur] = g.get(s.tur, 0) + 1
        return ar.ozet(self.w.proje, g, self.w.sonuc)

    def _a_yukleri_goster(self, q):
        return ar.yukler(self.w.proje)

    def _a_yuk_degistir(self, q, degisiklikler):
        if self.onay:
            raise ar.Hata("Başka bir değişiklik onay bekliyor.")
        p = self.w.proje
        D = ar.degisim(p, degisiklikler)

        def uygula():
            for *_, d, k, v in D:
                d[k] = v
            p.yuk_yaz()
            self.w.yukler.kur(p)
            self.w.eskidi()
        self._sor_onay(q, [f"{ad}: {e} → {y}" for ad, e, y, *_ in D], uygula, "; ".join(f"{ad} {y}" for ad, _, y, *_ in D))

    def _a_profil_adaylari(self, q, kimlik):
        if self.w.sonuc is None:
            raise ar.Hata("Analiz sonucu yok; önce analiz_calistir.")
        return ar.adaylar(self.w.proje, kimlik, self.w.sonuclar.T, self.w.proje.yukler["cati"].get("cd"))

    def _a_model_degistir(self, q, degisiklikler):
        if self.onay:
            raise ar.Hata("Başka bir değişiklik onay bekliyor.")
        D = ar.model_degisim(self.w.proje, degisiklikler)

        def uygula():
            for _, f in D:
                f()
            self.w._yenile(getattr(self.w, "secili", "") or "")
        self._sor_onay(q, [ad for ad, _ in D], uygula, "; ".join(ad for ad, _ in D))

    def _sor_onay(self, q, satir, uygula, ozet):
        self.onay = (q, self.w.proje, uygula, ozet)
        self.degisim.setText("Claude şunları değiştirmek istiyor:\n" + "\n".join("• " + v for v in satir))
        self.kutu.show()

    def _onay(self, evet):
        if not self.onay:
            return
        if evet and self.w._isler:                           # hesap surerken model ve yuk degismez
            self.alt.setText("Önce süren işlem bitsin, sonra Uygula'ya basın.")
            return
        (q, p, uygula, ozet), self.onay = self.onay, None
        self.kutu.hide()
        self.bekleyen.discard(q)
        if p is not self.w.proje:
            return q.bitir("Bu sırada başka model açıldı; değişiklik uygulanmadı.", True)
        if not evet:
            self._ekle("not", "Değişiklik uygulanmadı.")
            return q.bitir("Kullanıcı vazgeçti; hiçbir şey değişmedi.")
        try:
            uygula()
        except Exception as x:
            return q.bitir(f"Uygulanamadı: {x}", True)
        self._ekle("not", "Uygulandı: " + ozet)
        q.bitir("Uygulandı. Eski analiz sonuçları silindi.")

    def _a_analiz_calistir(self, q):
        p, w = self.w.proje, self.w
        if e := an.eksikler(p.yukler, p.bolgeler):
            raise ar.Hata("Analiz için eksik bilgiler: " + "; ".join(e))
        if w._isler:
            QTimer.singleShot(300, lambda n=self.no: self._istek(n, q))
            return
        w.analiz()

        def bak():
            if q.olay.is_set():
                return
            if w._isler:
                return QTimer.singleShot(150, bak)
            self.bekleyen.discard(q)
            if w.sonuc is None or w.proje is not p:
                q.bitir("Analiz tamamlanamadı; nedeni ekranda yazıyor.", True)
            else:
                q.bitir({"tablolar": ar.tablo(w._tablolar(), "", 0), "ozet": ar.duz(w.sonuclar.ozet.text())[:3000]})
        bak()

    def _a_sonuc_tablosu(self, q, tablo="", satir=10):
        if self.w.sonuc is None:
            raise ar.Hata("Analiz sonucu yok; önce analiz_calistir.")
        return ar.tablo(self.w._tablolar(), tablo, satir)

    def _a_parca_bul(self, q, aranan):
        return ar.bul(self.w.proje, aranan, self.w.sonuclar.T if self.w.sonuc else {})

    def _a_parca_bilgisi(self, q, kimlik=""):
        i = kimlik or getattr(self.w, "secili", "")
        c = self.w.proje.model.cubuklar.get(i)
        if not c:
            raise ar.Hata("Çubuk bulunamadı; kimliği parca_bul ile alın." if kimlik else "Ekranda seçili çubuk yok.")
        return {"kimlik": i, "ad": c.ad, "profil": c.profil, "malzeme": c.malzeme, "tur": c.tur, "boy_m": round(c.L / 1000, 2), "uclar": list(c.uc), "kontroller": ar.duz(self.w.sonuclar.parca(i)) or "analiz yapılmadı"}

    def _a_ekranda_goster(self, q, kimlikler):
        L = [i for i in kimlikler if i in self.w.proje.model.cubuklar]
        if not L:
            raise ar.Hata("Bu kimliklerde çubuk yok.")
        self.w.sahne.sec(L, True, None)
        self.w._bilgi(L[0])
        return f"{len(L)} çubuk ekranda seçildi."
