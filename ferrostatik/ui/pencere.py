from __future__ import annotations

import json
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QMarginsF, QObject, QRunnable, QSizeF, QStandardPaths, Qt, QThreadPool, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QActionGroup, QBrush, QColor, QIcon, QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFormLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
                               QToolBar, QVBoxLayout, QWidget)

from .. import __version__
from .. import analiz as an
from .. import afad, kapasite, rapor
from ..baglanti import baglantilar
from ..birlesim import birlesimler
from ..detay import detaylar
from ..civata import civatalar
from ..export import s2k
from ..solver.cerceve import Oynak, modelden
from ..model import paylas
from ..model import proje as pr
from ..tekla import servis
from ..sehim import sehimler
from ..taban import tabanlar
from ..tahkik import tahkik
from .ag import AgPencere
from .hesap import Kutu, SonucPaneli, YukPaneli, oklar, sekil_cizgi, yaz
from .profil import ProfilSec
from .sahne import RENK, Sahne, bicim
from .sohbet import Sohbet

TUR = {"kolon": "Kolon", "dikme": "Dikme (boru)", "kiris": "Kiriş", "makas": "Eğimli kiriş / makas", "asik": "Aşık", "kusak": "Cephe kuşağı", "capraz": "Çapraz", "boru": "Yatay boru", "levha": "Levha ve küçük parça"}
UC = {"rijit": "Rijit", "mafsal": "Mafsal", "mesnet": "Mesnet", "bos": "Boşta"}
SEVIYE = {"hata": ("Düzeltilmeli", QColor(228, 75, 75)), "soru": ("Bakılmalı", QColor(222, 135, 25)), "bilgi": ("Bilgi", QColor(135, 147, 165))}


class _Haber(QObject):
    bitti = Signal(object)
    hata = Signal(str)


class Is(QRunnable):
    def __init__(self, f):
        super().__init__()
        self.f, self.h = f, _Haber()

    @Slot()
    def run(self):
        try:
            r = self.f()
        except Exception as x:                               # arka plan hatasi kullaniciya gosterilir
            traceback.print_exc()
            self.h.hata.emit(str(x) or type(x).__name__)
        else:
            self.h.bitti.emit(r)


class Pencere(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"FerroStatik {__version__}")
        self.resize(1500, 900)
        self.proje = self.oturum = self.sonuc = self._cerceve = None
        self._isler, self._sorunlar = set(), []
        self.sahne = Sahne(self)
        self.setCentralWidget(self.sahne)
        self.sahne.secildi.connect(self.secim)
        self.sahne.cift.connect(lambda i: QTimer.singleShot(0, lambda: self.profil_degis(i)))   # fare olayi bitsin
        self._arac()
        self._sol()
        self._sag()
        self._alt()
        self.ilerleme = QProgressBar()
        self.ilerleme.setRange(0, 0)
        self.ilerleme.setFixedWidth(160)
        self.ilerleme.hide()
        self.statusBar().addPermanentWidget(self.ilerleme)
        self.statusBar().addPermanentWidget(QLabel("Ön hesap aracıdır. Resmi hesap ve onay statik sorumlusuna aittir."))
        self.statusBar().showMessage("Başlamak için “Tekla'dan çek” düğmesine basın.")

    def _arac(self):
        t = QToolBar("Araçlar")
        t.setMovable(False)
        self.addToolBar(t)
        self.a_cek = t.addAction("Tekla'dan çek", self.cek)
        self.a_ac = t.addAction("Aç", self.ac)
        self.a_ac.setToolTip("Son projeler ve .fstatik dosyaları")
        self.a_kaydet = t.addAction("Dosyaya kaydet", self.dosyaya)
        self.a_kaydet.setToolTip("Model, seçimler ve yükler tek dosyaya yazılır; FerroStatik olan herkes açabilir.")
        self.a_kaydet.setEnabled(False)
        self.a_analiz = QAction("▶  Analiz et", self)
        self.a_analiz.setShortcut("F5")
        self.a_analiz.setToolTip("Girilen yüklerle hesabı yapar (F5)")
        self.a_analiz.triggered.connect(self.analiz_iste)
        self.a_analiz.setEnabled(False)
        t.addAction(self.a_analiz)
        self.analiz_dugme = t.widgetForAction(self.a_analiz)
        self.analiz_dugme.setStyleSheet("QToolButton { background:#1f8a4c; color:white; font-weight:bold; padding:5px 14px; margin:0 6px; border-radius:4px; }"
                                        "QToolButton:hover { background:#27a35b; } QToolButton:disabled { background:#4a5058; color:#a0a6ae; }")
        t.addSeparator()
        g = QActionGroup(self)
        self.a_gor = {}
        for ad, k in (("Katı", "kati"), ("Hesap modeli", "hesap"), ("İkisi birden", "ikisi")):
            a = self.a_gor[k] = QAction(ad, self, checkable=True)
            a.setChecked(k == "kati")
            a.triggered.connect(lambda _=False, k=k: self.gorunum(k))
            g.addAction(a)
            t.addAction(a)
        t.addSeparator()
        for ad, y, p in (("3B", -60, 22), ("Üst", -90, 89.9), ("Ön", -90, 0), ("Yan", 0, 0)):
            t.addAction(ad, lambda y=y, p=p: self.sahne.bak(y, p))
        t.addAction("Sığdır", self.sahne.sigdir)
        self.a_yaklas = t.addAction("Seçilene yaklaş", self.sahne.yaklas)
        self.a_yaklas.setToolTip("Seçili parçayı ya da bakılacak yeri büyütür. Geri dönmek için “Sığdır”.")
        self.a_yaklas.setEnabled(False)
        t.addSeparator()
        self.a_grid = t.addAction("Zemin gridi", self._grid)
        self.a_grid.setCheckable(True)
        self.a_grid.setChecked(True)
        self.a_zor = t.addAction("Zorlanma renkleri", self.zorlanma)
        self.a_zor.setCheckable(True)
        self.a_zor.setEnabled(False)
        self.a_zor.setToolTip("Çubukları doluluk oranına göre boyar")
        self.a_sec = t.addAction("Seçileni Tekla'da göster", self.teklada)
        self.a_sec.setEnabled(False)
        self.a_sap = t.addAction("SAP2000'e aktar", self.sap)
        self.a_sap.setEnabled(False)
        self.a_pdf = t.addAction("PDF rapor", self.pdf)
        self.a_csv = t.addAction("Excel'e aktar", self.excel)
        for a in (self.a_pdf, self.a_csv):
            a.setEnabled(False)

    def _dok(self, ad, w, yer, kaydir=False):
        """kaydir: icerik uzayinca pencere buyumesin, bolum kendi icinde kaysin."""
        d = QDockWidget(ad, self)
        if kaydir:
            k = QScrollArea()
            k.setWidgetResizable(True)
            k.setFrameShape(QScrollArea.Shape.NoFrame)
            k.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            k.setWidget(w)
            w = k
        d.setWidget(w)
        d.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.addDockWidget(yer, d)
        return d

    def _sol(self):
        w = QWidget()
        y = QVBoxLayout(w)
        self.ozet = QLabel("Model yok")
        self.ozet.setWordWrap(True)
        y.addWidget(self.ozet)
        y.addWidget(QLabel("<b>Göster</b>"))
        self.kutu = {}
        for k, ad in TUR.items():
            c = QCheckBox(ad)
            c.setChecked(True)
            r = [int(v * 255) for v in RENK[k]]
            c.setStyleSheet(f"QCheckBox {{ border-left: 10px solid rgb({r[0]},{r[1]},{r[2]}); padding-left: 6px; }}")
            c.toggled.connect(self.filtre)
            self.kutu[k] = c
            y.addWidget(c)
        ac = QLabel("<br>Fare: sol tuş döndürür, sağ tuş kaydırır, tekerlek yaklaştırır. Çift tık parçaya gider.<br><br>"
                    "Hesap modelinde: ○ mafsal, ■ ankastre mesnet, ▲ mafsallı mesnet, kırmızı çizgi eksen kaçıklığı.")
        ac.setWordWrap(True)
        y.addWidget(ac)
        y.addStretch()
        d = self._dok("Model", w, Qt.DockWidgetArea.LeftDockWidgetArea, True)
        d.widget().setMinimumWidth(250)

    def _sag(self):
        w = QWidget()
        y = QVBoxLayout(w)
        self.bilgi = QLabel("Bir parçaya tıklayın.")
        self.bilgi.setWordWrap(True)
        self.bilgi.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        y.addWidget(self.bilgi)
        f = QFormLayout()
        self.uc = [QComboBox(), QComboBox()]
        self.neden = [QLabel(), QLabel()]
        for k in (0, 1):
            self.uc[k].activated.connect(lambda _, k=k: self.uc_degis(k))
            self.neden[k].setWordWrap(True)
            self.neden[k].setStyleSheet("color:#8793a5")
            f.addRow(("Alt / 1. uç" if k == 0 else "Üst / 2. uç"), self.uc[k])
            f.addRow("", self.neden[k])
        self.mesnet = QComboBox()
        self.mesnet.addItem("Ankastre", "ankastre")
        self.mesnet.addItem("Mafsallı", "mafsal")
        self.mesnet.activated.connect(self.mesnet_degis)
        f.addRow("Mesnet", self.mesnet)
        self.boy = {}
        for k, ad, ip in (("y", "Burkulma Ly (m)", "Kuvvetli eksen etrafında burkulma boyu"), ("z", "Burkulma Lz (m)", "Zayıf eksen etrafında burkulma boyu"),
                          ("b", "Yanal boy Lb (m)", "Basınç başlığının yana tutulmadığı boy")):
            q = self.boy[k] = Kutu(None, ip + ". Boş bırakırsanız program modelden bulur.")
            q.setPlaceholderText("otomatik")
            q.degisti.connect(lambda v, k=k: self.boy_degis(k, v))
            f.addRow(ad, q)
        self.form = QWidget()
        self.form.setLayout(f)
        self.form.hide()
        y.addWidget(self.form)
        self.profil_dugme = QPushButton("Profili değiştir…")
        self.profil_dugme.setToolTip("Başka bir profil dener. Tekla modeli değişmez. Çubuğa ya da sonuç satırına çift tıklamak da aynı işi yapar.")
        self.profil_dugme.clicked.connect(lambda: self.profil_degis(self.secili))
        self.profil_dugme.hide()
        y.addWidget(self.profil_dugme)
        self.ag_dugme = QPushButton("Levha ağıyla çöz…")
        self.ag_dugme.setToolTip("Bu çubuğun alın levhası, gusesi ya da taban plakası sonlu elemanla çözülür ve formül sonucuyla karşılaştırılır.")
        self.ag_dugme.clicked.connect(lambda: self.levha_agi(self.secili))
        self.ag_dugme.hide()
        y.addWidget(self.ag_dugme)
        self.yuk_ekle = QPushButton("Yük ekle")
        self.yuk_ekle.clicked.connect(lambda: self.yukler.ekle(self.secili))
        self.yuk_ekle.hide()
        y.addWidget(self.yuk_ekle)
        y.addStretch()
        d = self._dok("Seçilen parça", w, Qt.DockWidgetArea.RightDockWidgetArea, True)
        self.yukler = YukPaneli()
        self.yukler.hazir.connect(self._analiz_ipucu)
        self.yukler.degisti.connect(self.eskidi)
        self.yukler.kapasite.connect(self.kapasite)
        self.yukler.afad.connect(self.afad)
        self.yukler.afad_yer.connect(self.afad_yer)
        self.yukler.goster.connect(self.yuk_goster)
        e = self._dok("Yükler", self.yukler, Qt.DockWidgetArea.RightDockWidgetArea)
        self.tabifyDockWidget(e, d)
        self.sohbet = Sohbet(self)
        self.dok_sohbet = self._dok("Claude", self.sohbet, Qt.DockWidgetArea.RightDockWidgetArea)
        self.tabifyDockWidget(d, self.dok_sohbet)
        self.dok_parca = d
        e.raise_()
        self.dok_yuk = e

    def _alt(self):
        self.tablo = QTableWidget(0, 4)
        self.tablo.setHorizontalHeaderLabels(["Durum", "Konu", "Açıklama", "Baktım"])
        self.tablo.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tablo.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tablo.verticalHeader().hide()
        self.tablo.horizontalHeader().setStretchLastSection(False)
        self.tablo.horizontalHeader().setSectionResizeMode(2, self.tablo.horizontalHeader().ResizeMode.Stretch)
        self.tablo.setColumnWidth(0, 110)
        self.tablo.setColumnWidth(1, 190)
        self.tablo.cellClicked.connect(self.sorun_git)
        self.tablo.itemChanged.connect(self.sorun_tamam)
        self.dok_sorun = self._dok("Bakılacaklar", self.tablo, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.sonuclar = SonucPaneli()
        self.sonuclar.gorunum.connect(self.sekil_goster)
        self.sonuclar.sec.connect(self.sonuc_git)
        self.sonuclar.profil.connect(lambda i: QTimer.singleShot(0, lambda: self.profil_degis(i)))
        self.dok_sonuc = self._dok("Sonuçlar", self.sonuclar, Qt.DockWidgetArea.BottomDockWidgetArea)

    def closeEvent(self, e):
        self.sohbet.son()
        super().closeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if self.dok_sonuc not in self.tabifiedDockWidgets(self.dok_sorun):   # pencere gorunmeden yapilinca Qt altta fazladan bir sekme cubugu birakiyor
            self.tabifyDockWidget(self.dok_sorun, self.dok_sonuc)
            self.dok_sorun.raise_()
            self.resizeDocks([self.dok_sorun], [230], Qt.Orientation.Vertical)

    # ---- arka plan
    def calis(self, f, bitti, mesaj):
        i = Is(f)
        i.setAutoDelete(False)
        self._isler.add(i)
        self.statusBar().showMessage(mesaj)
        self.ilerleme.show()
        for a in (self.a_cek, self.a_ac, self.a_kaydet, self.a_analiz, self.yukler):
            a.setEnabled(False)

        def son():
            self._isler.discard(i)
            self.ilerleme.hide()
            self.statusBar().clearMessage()
            for a in (self.a_cek, self.a_ac, self.yukler):
                a.setEnabled(True)
            for a in (self.a_kaydet, self.a_analiz):
                a.setEnabled(self.proje is not None)

        def tamam(r):
            son()
            bitti(r)

        def hata(m):
            son()
            QMessageBox.warning(self, "Olmadı", m)
        i.h.bitti.connect(tamam)
        i.h.hata.connect(hata)
        QThreadPool.globalInstance().start(i)

    # ---- acma / cekme
    def cek(self):
        self.calis(servis.oturumlar, self._oturum_sec, "Açık Tekla modelleri aranıyor…")

    def _oturum_sec(self, L):
        if not L:
            QMessageBox.information(self, "Model bulunamadı", "Bağlanılabilen açık bir Tekla modeli yok. Tekla'da modeli açıp tekrar deneyin.")
            return
        k = self._liste("Hangi model çekilsin?", [f"{o['ad'].removesuffix('.db1')}   (Tekla {o['surum']})\n{o['yol']}" + ("" if o["kanal"] else "\n⚠ Tekla bu pencerede bağlantı vermiyor") for o in L])
        if k is None:
            return
        o = L[k]
        if not o["kanal"]:
            QMessageBox.information(self, "Bu modele bağlanılamıyor", f"{o['ad']} açık ama Tekla bu pencerede dış programlara bağlantı açmamış.\n\n"
                                    "Çözüm: Modeli kaydedip bu Tekla penceresini kapatın, Tekla'yı yeniden başlatıp modeli açın. "
                                    "Birden çok Tekla açacaksanız birinin modeli tam açılmadan diğerini başlatmayın.\n\n"
                                    "Ya da modeli, listede uyarısız görünen Tekla penceresinde açın.")
            return
        d = pr.klasor(o["yol"])
        d.mkdir(parents=True, exist_ok=True)

        def is_():
            servis.cek(o, d / "model.yeni.jsonl")
            pr.oku(d / "model.yeni.jsonl")                   # eksikse eski dosya bozulmasin
            (d / "model.yeni.jsonl").replace(d / "model.jsonl")
            return self._hazirla(d, o)
        self.calis(is_, self.goster, f"{o['ad']} çekiliyor… Tekla'da model değiştirmeyin.")

    @staticmethod
    def _hazirla(d, o=None):
        p = pr.Proje(d)
        p.bolgeler                                           # arka planda hesaplansin, pencere donmasin
        return p, p.ucgenler(), o

    def _liste(self, baslik, satirlar, ek=None):
        """Secilen sira, vazgecilirse None; ek dugmesine basilirsa -1."""
        q = QDialog(self)
        q.setWindowTitle(baslik)
        q.resize(620, 280)
        y = QVBoxLayout(q)
        l = QListWidget()
        for s in satirlar:
            l.addItem(QListWidgetItem(s))
        l.setCurrentRow(0)
        l.itemDoubleClicked.connect(q.accept)
        y.addWidget(l)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        b.accepted.connect(q.accept)
        b.rejected.connect(q.reject)
        if ek:
            b.addButton(ek, QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(lambda: q.done(2))
        y.addWidget(b)
        s = q.exec()
        if s == 2:
            return -1
        return l.currentRow() if s and l.currentRow() >= 0 else None

    def ac(self):
        L = sorted(pr.DEPO.glob("*/model.jsonl"), key=lambda p: -p.stat().st_mtime)
        k = self._liste("Son projeler", [p.parent.name.rsplit("_", 1)[0] for p in L] + ["Örnek hangar (denemek için, gerçek proje değildir)"], "Dosyadan aç (.fstatik)…")
        if k == -1:
            self.dosyadan()
        elif k == len(L):
            self.dosya_ac(ORNEK)
        elif k is not None:
            self.calis(lambda: self._hazirla(L[k].parent), self.goster, "Proje açılıyor…")

    def dosyaya(self):
        p = self.proje
        yol, _ = QFileDialog.getSaveFileName(self, "Projeyi dosyaya kaydet", str(_masaustu() / (p.ham.info["name"].removesuffix(".db1") + paylas.UZANTI)), "FerroStatik projesi (*.fstatik)")
        if yol:
            self.calis(lambda: paylas.kaydet(p, yol, __version__), lambda _: self.statusBar().showMessage("Kaydedildi: " + yol, 15000), "Kaydediliyor…")

    def dosyadan(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Proje dosyası aç", str(_masaustu()), "FerroStatik projesi (*.fstatik *.ferro)")
        if yol:
            self.dosya_ac(yol)

    def dosya_ac(self, yol):
        def bitti(r):
            self.goster(r)
            if not an.eksikler(self.proje.yukler, self.proje.bolgeler):   # yukler tamamsa sonuc da hemen gorunsun
                self.analiz()
        self.calis(lambda: self._hazirla(paylas.ac(yol)), bitti, "Proje dosyası açılıyor…")

    def goster(self, r):
        self.sohbet.sifirla()                                # yeni model: eski projenin bilgileri tasinmasin
        self.proje, u, self.oturum = r
        i = self.proje.ham.info
        self.setWindowTitle(f"FerroStatik – {i['name'].removesuffix('.db1')}")
        self.a_kaydet.setEnabled(True)
        self.a_analiz.setEnabled(True)
        self.sahne.yukle(self.proje, u)
        self._cerceve = None
        self.eskidi()
        self.yukler.kur(self.proje)
        self.secim("")
        self._doldur()
        n = len(self.proje.eski_karar)
        ek = f" Sildiğiniz {n} parçaya ait seçim kullanılmadı." if n else ""
        if i.get("skipped"):
            QMessageBox.warning(self, "Eksik çekildi", f"Tekla'dan {i['skipped']} nesne okunamadı. Model eksik olabilir.")
        self.statusBar().showMessage("Model hazır." + ek, 15000)

    def _doldur(self):
        o = self.proje.model.ozet()
        kg = sum(r["w"] for r in self.proje.ham.parts.values())
        self.ozet.setText(f"<b>{self.proje.ham.info['name'].removesuffix('.db1')}</b><br>{len(self.proje.ham.parts)} parça, {kg / 1000:.1f} ton<br>"
                          f"{o['cubuk']} çubuk, {o['dugum']} düğüm<br>{o['mesnet']} mesnet, {o['birlesim']} birleşim<br>")
        for k, c in self.kutu.items():
            n = o["tur"].get(k, 0)
            c.setText(TUR[k] + (f"  ({n})" if k != "levha" else ""))
        self.tablo.blockSignals(True)
        self._sorunlar = self.proje.model.sorunlar
        self.tablo.setRowCount(len(self._sorunlar))
        for r, s in enumerate(self._sorunlar):
            ad, renk = SEVIYE[s.seviye]
            for k, m in enumerate((ad, s.tur, s.metin)):
                h = QTableWidgetItem(m)
                if k == 0:
                    h.setForeground(QBrush(renk))
                self.tablo.setItem(r, k, h)
            h = QTableWidgetItem()
            h.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            h.setCheckState(Qt.CheckState.Checked if self.proje.tamam_mi(s) else Qt.CheckState.Unchecked)
            self.tablo.setItem(r, 3, h)
        self.tablo.blockSignals(False)
        self._sorun_baslik()

    def _sorun_baslik(self):
        n = sum(not self.proje.tamam_mi(s) for s in self._sorunlar)
        self.dok_sorun.setWindowTitle(f"Bakılacaklar ({n})" if n else "Bakılacaklar (hepsi tamam)")

    # ---- etkilesim
    def gorunum(self, k):
        self.sahne.gorunum = k
        self.sahne.update()

    def filtre(self):
        self.sahne.gizli = {k for k, c in self.kutu.items() if not c.isChecked()}
        if self.proje:
            self.sahne.tazele()

    def secim(self, i):
        self.sahne.sec([i] if i else [])
        self._bilgi(i)

    def _bilgi(self, i):
        self.a_sec.setEnabled(bool(i and self.oturum))
        self.a_yaklas.setEnabled(bool(i))
        self.secili = i
        self.form.hide()
        self.yuk_ekle.hide()
        self.profil_dugme.hide()
        self.ag_dugme.hide()
        if not i:
            self.bilgi.setText("Bir parçaya tıklayın.")
            return
        r, M = self.proje.ham.parts[i], self.proje.model
        c = M.cubuklar.get(i)
        s = f"<b>{_k(r['n']) or 'Adsız'}</b><br>{_k(r['p'])}, {_k(r['m'])}<br>Boy {r['len']:.0f} mm, {r['w']:.1f} kg<br>"
        if not c:
            m = M.cubuklar.get(r["main"])
            self.bilgi.setText(s + (f"<br>{M.haric[i]}; hesaba katılmadı." if i in M.haric else "<br>Bağlantı parçası; çubuk olarak hesaba girmez.")
                               + (f"<br>Ait olduğu parça: {_k(m.ad)} {_k(m.profil)}" if m else ""))
            return
        J = [j for j in M.birlesimler if i in j.cubuklar]
        self.bilgi.setText(s + (f"<b style='color:#b4530a'>Hesapta denenen profil: {_k(c.profil)}</b> (Tekla'da değişmedi)<br>" if c.tekla else "") + f"<br>Tür: {TUR[c.tur]}<br>{len(J)} birleşim, {max(len(c.dugum) - 1, 0)} hesap elemanı" + self.sonuclar.parca(i))
        self.form.show()
        self.yuk_ekle.show()
        self.profil_dugme.show()
        self.ag_dugme.setVisible(bool(self._aglar(i)))
        for k in (0, 1):
            q = self.uc[k]
            q.clear()
            if c.uc[k] in ("rijit", "mafsal"):
                q.addItem("Rijit", "rijit")
                q.addItem("Mafsal", "mafsal")
                q.setCurrentIndex(c.uc[k] == "mafsal")
                q.setEnabled(True)
            else:
                q.addItem(UC[c.uc[k]])
                q.setEnabled(False)
            self.neden[k].setText(c.uc_neden[k])
        for k, q in self.boy.items():
            v = self.proje.kararlar["boy"].get(i, {}).get(k)
            q.setText("" if not v else yaz(v / 1000, 3))
            q._son = q.text()
        n = self.proje.mesnet_dugumu(i)
        self.mesnet.setEnabled(n is not None)
        self.mesnet.setCurrentIndex(-1 if n is None else self.mesnet.findData(M.mesnetler[n]))

    def uc_degis(self, k):
        i = self.secili
        self.proje.uc_sec(i, k, self.uc[k].currentData())
        self._yenile(i)

    def mesnet_degis(self):
        i = self.secili
        self.proje.mesnet_sec(i, self.mesnet.currentData())
        self._yenile(i)

    def profil_degis(self, i):
        p = self.proje
        if p is None or i not in p.model.cubuklar or not self.isEnabled() or QApplication.activeModalWidget():
            return
        if self._isler:
            self.statusBar().showMessage("Önce süren işlem bitsin, sonra yeniden deneyin.", 6000)
            return
        if i in p.model.bagsiz:
            self.statusBar().showMessage("Bu çubuk mesnete bağlı olmadığı için hesaba girmiyor.", 6000)
            return
        d = ProfilSec(self, p, i, self.sonuclar.T if self.sonuc else None, self.sonuclar.S if self.sonuc else None, p.yukler["cati"].get("cd"))
        if not d.exec() or p is not self.proje:
            return
        p.profil_sec(d.ids, d.ad)
        self._yenile(i)
        if not an.eksikler(p.yukler, p.bolgeler):
            self.analiz()

    def _aglar(self, i):
        """Cubugun levha agiyla cozulebilen birlesimleri: [(ad, girdi)]."""
        s = self.sonuclar
        if self.sonuc is None:
            return []
        return ([(f"Alın levhası, {q.uc + 1}. uç ({q.levha}, {q.civata})", q.ag) for q in s.bir if q.cubuk == i and q.ag] + [(f"Guse, {q.uc + 1}. uç ({q.levha})", q.ag) for q in s.bag if q.cubuk == i and q.ag]
                + [(f"Taban plakası ({q.levha}, {q.ankraj})", q.ag) for q in s.tab if q.cubuk == i and q.ag])

    def levha_agi(self, i):
        L = self._aglar(i)
        if not L:
            return
        if self._isler:
            self.statusBar().showMessage("Önce süren işlem bitsin, sonra yeniden deneyin.", 6000)
            return
        c = self.proje.model.cubuklar[i]
        AgPencere(self, f"{c.ad or 'Adsız'} {c.profil}", L, self.calis).exec()

    def boy_degis(self, k, v):
        i, p, s = self.secili, self.proje, self.sonuc
        p.boy_sec(i, k, v * 1000 if v else None)
        if s is None or s.t2 is None:
            return

        def bitti(T):
            if s is self.sonuc:
                self._tahkik(T)
                self._bilgi(self.secili)
        self.calis(lambda: tahkik(p.model, p.ham, s, p.kararlar["boy"]), bitti, "Kesitler yeniden kontrol ediliyor…")

    def _tahkik(self, T):
        self.sonuclar.tahkik_kur(T, self.proje.model)
        self.a_zor.setEnabled(bool(T))
        self._oranlar = {i: x.oran for i, x in T.items()}
        self.zorlanma()

    def _grid(self):
        self.sahne.grid = self.a_grid.isChecked()
        self.sahne.update()

    def zorlanma(self):
        self.sahne.oran = self._oranlar if self.a_zor.isChecked() and self.a_zor.isEnabled() else None
        self.sahne.tazele()

    def _yenile(self, i):
        self._cerceve = None
        self.eskidi()
        self.sahne.tazele()
        self._doldur()
        self._bilgi(i)

    def sorun_git(self, r, k):
        if k == 3:
            return
        s = self._sorunlar[r]
        self.sahne.sec(s.parcalar, False, s.yer if len(s.parcalar) == 1 else None)
        self.sahne.ortala()
        self._bilgi(s.parcalar[0] if s.parcalar else "")
        self.a_yaklas.setEnabled(True)

    def sorun_tamam(self, h):
        if h.column() == 3 and self.proje:
            self.proje.tamamla(self._sorunlar[h.row()], h.checkState() == Qt.CheckState.Checked)
            self._sorun_baslik()

    # ---- hesap
    def eskidi(self):
        """Yuk ya da model degisti: eski sonuc ekranda kalmasin."""
        if self.sonuc is not None:
            self.sonuclar.bosalt("Yük veya model değişti, eski sonuçlar silindi. Yeniden “Analiz et”e basın.")
        self.sonuc = None
        for a in (self.a_sap, self.a_pdf, self.a_csv):
            a.setEnabled(False)
        self.a_zor.setChecked(False)
        self.a_zor.setEnabled(False)
        self.sahne.oran = None
        self.sahne.katman(None, None, [])
        q = getattr(self.yukler, "durum", None)
        if q and self.yukler.proje is self.proje and self.proje is not None and q.currentData():
            self.yuk_goster(q.currentData())

    def _gor(self, k):
        self.a_gor[k].setChecked(True)
        self.gorunum(k)

    def yuk_goster(self, durum):
        if not durum:
            self.sahne.katman(None, self.sahne.sekil, [])
            return
        p, C = self.proje, self._cerceve

        def is_():
            c = C or modelden(p.model, p.ham)[0]
            y = json.loads(json.dumps(p.yukler))             # girilmemis degerler 0 sayilir (yalniz gosterim)
            if y["ruzgar"]["vb"] is None or y["ruzgar"]["arazi"] is None:
                y["ruzgar"]["var"] = False
            return c, an.yukle(p.model, p.ham, c, p.bolgeler, y)

        def bitti(r):
            if p is not self.proje:
                return
            self._cerceve, Y = r
            P, K, en = oklar(self._cerceve, Y.W.get(durum), Y.F.get(durum))
            top = self._cerceve.yuk(Y.W.get(durum), Y.F.get(durum)) if len(P) else None
            self.sahne.katman((P, K) if len(P) else None, None, [an.DURUM[durum]] + (
                [f"En büyük: {en / an.KG:.0f} kg/m", f"Toplam düşey: {abs(top[2::6].sum()) / 9810:.1f} ton"] if len(P) else ["Bu türde yük girilmemiş."]))
            self._gor("hesap")
        self.calis(is_, bitti, "Yükler dağıtılıyor…")

    def _analiz_ipucu(self, hazir):
        self.a_analiz.setToolTip("Girilen yüklerle hesabı yapar (F5)" if hazir else "Önce eksik yük bilgilerini girin; basınca listesi gösterilir (F5)")

    def analiz_iste(self):
        """Ustteki dugme: eksik bilgi varsa nerede oldugunu gosterir."""
        if self.proje is None or self._isler:
            return
        e = an.eksikler(self.proje.yukler, self.proje.bolgeler)
        if not e:
            self.analiz()
            return
        self.dok_yuk.raise_()
        QMessageBox.information(self, "Eksik bilgi var", "Analizden önce sağdaki “Yükler” bölümünde şunları girin:\n\n• " + "\n• ".join(e))

    def analiz(self):
        p = self.proje
        y = json.loads(json.dumps(p.yukler))

        def is_():
            try:
                s = an.analiz(p.model, p.ham, y, B=p.bolgeler)
                T = tahkik(p.model, p.ham, s, p.kararlar["boy"]) if s.t2 else {}
                sn, dis = y["civata"].get("sinif"), y["civata"].get("dis_disarida")
                bir = birlesimler(p.model, p.ham, s, sn, dis)
                return s, T, sehimler(p.model, p.ham, s), civatalar(p.model, p.ham, s, sn, dis), bir, tabanlar(p.model, p.ham, s, y.get("taban")), baglantilar(p.model, p.ham, s, T, sn), detaylar(p.model, p.ham, s, T, bir[0], y["deprem"], sn)
            except Oynak as x:
                return x

        def bitti(s):
            if isinstance(s, Oynak):
                X = p.model.dugumler
                c = next((c for c in p.model.cubuklar.values() if any(n == s.dugum for _, n in c.dugum)), None)
                self._gor("hesap")
                self.sahne.sec([c.id] if c else [], True, X[s.dugum])
                if c:
                    self._bilgi(c.id)
                QMessageBox.warning(self, "Analiz yapılamadı", f"{s}\n\nYer ekranda gösterildi. Çubuk uçlarının rijit/mafsal seçimine ve mesnetlere bakın.")
                return
            if p is not self.proje or y != json.loads(json.dumps(p.yukler)):
                self.statusBar().showMessage("Analiz sırasında yük değişti; yeniden “Analiz et”e basın.", 8000)
                return
            s, T, S, civ, bir, tab, bag, det = s
            self.sonuc = s
            self.sonuclar.kur(s, p)
            self.civ, self.bir, self.tab, self.bag, self.det = civ, bir, tab, bag, det
            self.sonuclar.ek_kur(rapor.tablolar(p, s, T, S, civ, bir, tab, bag, det), S, civ[0], bir[0], tab[0], bag[0], det[0])
            self.a_zor.setChecked(True)
            self._tahkik(T)
            for a in (self.a_sap, self.a_pdf, self.a_csv):
                a.setEnabled(True)
            self.dok_sonuc.raise_()
            self._bilgi(self.secili)
            if T:
                self._gor("kati")
                self.sonuclar.sekme.setCurrentWidget(self.sonuclar.kesit)
            else:
                self.sonuclar.durum.setCurrentIndex(1)
                self.sekil_goster(self.sonuclar.durum.currentData())
        self.calis(is_, bitti, "Analiz yapılıyor…")

    def kapasite(self, kat, baslik):
        p = self.proje
        y = json.loads(json.dumps(p.yukler))
        z = json.loads(json.dumps(y))
        z["kat"][kat]["q"] = 0.0
        e = an.eksikler(z, p.bolgeler)
        if e:
            QMessageBox.warning(self, "Eksik bilgi", "Önce şunları girin:\n• " + "\n• ".join(e))
            return

        def bitti(r):
            if p is self.proje:
                self._kapasite_goster(p, kat, baslik, r)
        self.calis(lambda: kapasite.bul(p.model, p.ham, y, p.bolgeler, kat, p.kararlar["boy"]), bitti, "Hareketli yük artırılarak sınır aranıyor; birkaç analiz yapılır, bir iki dakika sürebilir…")

    def _kapasite_goster(self, p, kat, baslik, r):
        d = QDialog(self)
        d.setWindowTitle("En çok ne taşır?")
        d.resize(620, 460)
        v = QVBoxLayout(d)
        bas = "Sınır kesin bulunamadı." if r.q is None else f"Denenen en büyük yükte de ({r.q} kg/m²) sınırı yeni aşan yok." if r.ust else f"{baslik}: en çok {r.q} kg/m² hareketli yük"
        m = f"<h3>{bas}</h3>"
        if r.bastan:
            m += f"<p style='color:#c0392b'>{len(r.bastan)} çubuk bu katta hareketli yük yokken de sınırı aşıyor; sınır aranırken bunlar sayılmadı.</p>"
        m += "<p>Yalnız kesit dayanımına göredir. Sehim, cıvata, kat ötelemesi, D ile büyütülmüş deprem, temel ve döşemenin kendisi dahil değildir.</p>"
        n = QLabel(m)
        n.setWordWrap(True)
        v.addWidget(n)
        t = QTableWidget(len(r.satir), 4)
        t.setHorizontalHeaderLabels(["Parça", "Profil", "Yük sıfırken doluluk", "Yaklaşık sınır kg/m²"])
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.verticalHeader().hide()
        for i, (ad, pr_, o, q, asan) in enumerate(r.satir):
            for k, h in enumerate((ad, pr_, yaz(o) + (f" ({asan} aşıyor)" if asan else ""), "Belirlemiyor" if q is None else str(q))):
                t.setItem(i, k, QTableWidgetItem(h))
        t.resizeColumnsToContents()
        v.addWidget(t)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        b.rejected.connect(d.reject)
        if r.q:
            g = b.addButton("Bu yükü gir ve analiz et", QDialogButtonBox.ButtonRole.AcceptRole)
            g.clicked.connect(d.accept)
        v.addWidget(b)
        if d.exec() and p is self.proje:
            p.yukler["kat"][kat].update(q=r.q * an.KG, geri=True)
            p.yuk_yaz()
            self.yukler.kur(p)
            self.eskidi()
            self.analiz()

    def afad(self):
        L = QFileDialog.getOpenFileNames(self, "AFAD deprem raporu (DD-2 ve istenirse DD-3)", str(Path.home() / "Downloads"), "PDF (*.pdf)")[0]
        if not L:
            return
        R, hata = {}, []
        for yol in L:
            try:
                r = afad.oku(afad.pdf_metni(yol))
                if r["duzey"] not in (2, 3):
                    hata.append(f"{Path(yol).name}: DD-{r['duzey']} bu programda kullanılmıyor.")
                elif R.get(r["duzey"], r) != r:
                    raise afad.Okunamadi(f"DD-{r['duzey']} için iki farklı rapor seçildi.")
                else:
                    R[r["duzey"]] = r
            except afad.Okunamadi as x:
                hata.append(f"{Path(yol).name}: {x}")
        if hata or not R:
            QMessageBox.warning(self, "Rapor okunamadı", "\n".join(hata) + "\n\nHiçbir değer değiştirilmedi. SS ve S1'i elle girebilirsiniz.")
            return
        self._afad_yaz(R, "AFAD raporu")

    def _afad_yaz(self, R, baslik, ek=""):
        m = "\n".join(f"DD-{k}: SS {yaz(r['ss'], 3)}, S1 {yaz(r['s1'], 3)}" + (f" (rapordaki zemin {r['zemin']})" if r.get("zemin") else "") for k, r in sorted(R.items()))
        d = self.proje.yukler["deprem"]
        if d.get("ss") is not None and 2 in R:
            m += f"\n\nŞu an girili olan (DD-2): SS {yaz(d['ss'], 3)}, S1 {yaz(d['s1'], 3)}"
        if QMessageBox.question(self, baslik, ek + m + "\n\nBu değerler girilsin mi? Zemin sınıfı değiştirilmez.") != QMessageBox.StandardButton.Yes:
            return
        for k, (a, b) in ((2, ("ss", "s1")), (3, ("ss3", "s13"))):
            if k in R:
                d.update({a: R[k]["ss"], b: R[k]["s1"]})
        self.proje.yuk_yaz()
        self.yukler.kur(self.proje)
        self.eskidi()

    def afad_yer(self):
        m, tamam = QInputDialog.getText(self, "Koordinattan SS ve S1", "Arsanın koordinatı (enlem, boylam):\n\nGoogle Haritalar'da arsaya sağ tıklayınca en üstte çıkan sayıya basın,\nkopyalanır; buraya yapıştırın. Örnek: 39.9208, 32.8541\n\nYalnız bu koordinat AFAD sitesine (tdth.afad.gov.tr) gönderilir.")
        if not tamam or not m.strip():
            return
        try:
            e, b = afad.koordinat(m)
        except afad.Okunamadi as x:
            QMessageBox.warning(self, "Koordinat", str(x))
            return
        p = self.proje

        def bitti(R):
            if p is self.proje:
                self._afad_yaz(R, "AFAD değerleri", f"Enlem {e}, boylam {b}\n\n")
        self.calis(lambda: afad.sorgula(e, b), bitti, "AFAD sitesine soruluyor…")

    def sekil_goster(self, v, kat=0, _=True):
        if v is None or self.sonuc is None:
            self.sahne.katman(None, None, [])
            self.sonuclar.kat_yaz(None)
            return
        P, K, en, kat, mm = sekil_cizgi(self.sonuc, *v, kat, self.sahne.yaricap)
        self.sonuclar.kat_yaz(kat)
        gercek = v[0] in ("durum", "birlesim")
        self.sahne.katman(None, (P, K), [self.sonuclar.durum.currentText()] + (
            [f"En büyük hareket: {yaz(en, 1)} mm", "Şekil gerçek ölçekte çizildi" if kat == 1 else f"Şekil {kat} kat büyütülerek çizildi", "Fareyi çubuğun üstüne getirin: o noktanın hareketi"]
            if gercek else ["Titreşim şekli: yalnız biçimi gösterir, mm değeri yoktur"]), (P, mm) if gercek else None)
        self._gor("hesap")

    def sonuc_git(self, i):
        if i:
            self.sahne.sec([i])
            self.sahne.ortala()
            self._bilgi(i)
            self.dok_parca.raise_()

    def sap(self):
        yol, _ = QFileDialog.getSaveFileName(self, "SAP2000 dosyası", str(_masaustu() / (self.proje.ham.info["name"].removesuffix(".db1") + ".s2k")), "SAP2000 metin dosyası (*.s2k)")
        if yol:
            s, M = self.sonuc, self.proje.model
            self.calis(lambda: s2k.yaz(yol, M, s.C, s.Y, s.birlesim, s.deprem), lambda _: self.statusBar().showMessage("SAP2000 dosyası yazıldı: " + yol, 15000), "Yazılıyor…")

    def _tablolar(self):
        s, p, q = self.sonuc, self.proje, self.sonuclar
        return [*rapor.tablolar(p, s, q.T, q.S, self.civ, self.bir, self.tab, self.bag, self.det), rapor.mesnet(s, p.model)]

    def _kaydet_yeri(self, baslik, ek, tur):
        return QFileDialog.getSaveFileName(self, baslik, str(_masaustu() / (self.proje.ham.info["name"].removesuffix(".db1") + ek)), tur)[0]

    def pdf(self):
        yol = self._kaydet_yeri("PDF rapor", " - on hesap.pdf", "PDF (*.pdf)")
        if yol:
            self._yazdir(lambda: self.pdf_yaz(yol), yol)

    def excel(self):
        yol = self._kaydet_yeri("Tabloları kaydet", " - tablolar.csv", "Excel'in açtığı tablo (*.csv)")
        if yol:
            self._yazdir(lambda: rapor.csv_yaz(yol, self._tablolar()), yol)

    def _yazdir(self, f, yol):
        try:
            f()
        except OSError:
            QMessageBox.warning(self, "Kaydedilemedi", "Dosya yazılamadı. Başka bir programda açıksa kapatıp yeniden deneyin.")
            return
        self.statusBar().showMessage("Kaydedildi: " + yol, 15000)

    def pdf_yaz(self, yol):
        self.sahne.makeCurrent()
        d = QTextDocument()
        d.addResource(QTextDocument.ResourceType.ImageResource, QUrl("model.png"), self.sahne.resim())
        d.setHtml(rapor.html_rapor(self.proje, self.sonuc, self.sonuclar.T, self._tablolar(), ["model.png"], __version__))
        y = QPdfWriter(str(yol))
        y.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        y.setPageOrientation(QPageLayout.Orientation.Landscape)
        y.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)
        y.setTitle("FerroStatik - statik ön hesap")
        y.setResolution(150)
        d.documentLayout().setPaintDevice(y)
        d.setPageSize(QSizeF(y.width(), y.height()))
        d.print_(y)
        if not Path(yol).exists() or Path(yol).stat().st_size < 1000:
            raise OSError("PDF yazilamadi")

    def teklada(self):
        ids, o = list(self.sahne.secim), self.oturum
        self.calis(lambda: servis.sec(o, ids), lambda _: self.statusBar().showMessage("Parça Tekla'da seçildi.", 6000), "Tekla'da seçiliyor…")


def _masaustu():
    """OneDrive'a tasinmis masaustu de dogru bulunur."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation) or Path.home())


def _k(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;")


ORNEK = servis.KOK / "sample_data" / "ornek_hangar.fstatik"


def _simge():
    y = servis.KOK / "kurulum" / "ferrostatik.ico"
    return QIcon(str(y))


def kontrol(dizin, cikti):
    """Paket denetimi: kopru, cozucu ve 3B gorunum derlenmis programda calisiyor mu? Sonucu json + png yazar."""
    from ..solver.cerceve import modelden
    p = Pencere()
    p.show()
    gecici = None
    if Path(dizin).is_file():                                # .fstatik: gecici klasorde acilir, proje listesine girmez
        gecici = tempfile.TemporaryDirectory()
        dizin = paylas.ac(dizin, gecici.name)
    p.goster(p._hazirla(Path(dizin)))
    p.gorunum("ikisi")
    son = time.time() + 2
    while time.time() < son:
        QApplication.processEvents()
    g = p.sahne.grabFramebuffer()
    g.save(str(Path(cikti).with_suffix(".png")))
    renk = len({g.pixel(x, y) for x in range(0, g.width(), 7) for y in range(0, g.height(), 7)})
    C, F = modelden(p.proje.model, p.proje.ham)
    _, R = C.coz(F)
    ms = {d // 6 for d in C.sabit}
    # analiz denemesi: ornek yuklerle, yalniz bellekte (projeye yazilmaz)
    y, B = an.bos_yuk(), p.proje.bolgeler
    y["cati"] = {"g": 0.5, "s": 0.5, "qr": 0}
    y["kat"] = {b.ad: {"g": 3.0, "q": 2.0, "diyafram": True} for b in B if b.tur == "kat"}
    y["ruzgar"].update(vb=28, arazi=list(an.tr.ARAZI)[2])
    y["deprem"].update(ss=0.5, s1=0.15, zemin="ZC", Rx=4, Ry=4, Dx=2, Dy=2, I=1.0, n=0.3)
    t = time.time()
    s = an.analiz(p.proje.model, p.proje.ham, y, B=B)
    p.sonuc = s
    p.sonuclar.kur(s, p.proje)
    T = tahkik(p.proje.model, p.proje.ham, s)
    p._tahkik(T)
    s2k.yaz(Path(cikti).with_suffix(".s2k"), p.proje.model, s.C, s.Y, s.birlesim, s.deprem)
    hesap = {"sure": time.time() - t, "denge": s.denge, "birlesim": len(s.birlesim), "T": [d["Tp"] for d in s.deprem["yon"]], "satir": p.sonuclar.cubuk.rowCount(), "tahkik": sum(x.oran is not None for x in T.values())}
    Path(cikti).write_text(json.dumps({"hesap": hesap, "surum": __version__, "paket": bool(getattr(sys, "frozen", False)), "ozet": p.proje.model.ozet(), "renk": renk,
                                       "yuk_kN": -F[2::6].sum() / 1e3, "tepki_kN": sum(R[6 * n + 2, 0] for n in ms) / 1e3,
                                       "kopru": {v: servis.kopru(v).exists() for v in ("19.0", "2023.0", "2025.0", "2026.0")}, "tekla": servis.oturumlar()}, ensure_ascii=False), encoding="utf-8")


def main():
    bicim()
    if sys.argv[1:] == ["--version"]:
        print("FerroStatik", __version__)
        return 0
    a = QApplication(sys.argv)
    a.setWindowIcon(_simge())
    if len(sys.argv) == 4 and sys.argv[1] == "--kontrol":
        try:
            kontrol(sys.argv[2], sys.argv[3])
        except Exception:                                    # pencere acip beklemesin, hatayi dosyaya yazsin
            Path(sys.argv[3]).write_text(json.dumps({"hata": traceback.format_exc()}), encoding="utf-8")
            return 1
        return 0
    a.setApplicationName("FerroStatik")
    p = Pencere()
    p.show()
    if len(sys.argv) > 1:
        d = Path(sys.argv[1])
        if d.is_file():
            p.dosya_ac(d)
            return a.exec()
        p.calis(lambda: p._hazirla(d), p.goster, "Proje açılıyor…")
    return a.exec()
