"""Yuk girisi, analiz ve sonuc panelleri."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QPushButton, QScrollArea, QSlider, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .. import analiz as an
from .. import kompozit, rapor, taban
from ..civata import FUB
from ..codes import tr

KG = an.KG


def sayi(m):
    m = m.strip().replace(" ", "")
    if not m:
        return None
    if "," in m:
        m = m.replace(".", "").replace(",", ".")
    return float(m)


yaz = rapor.yaz


class Kutu(QLineEdit):
    """Bos birakilabilen sayi kutusu."""
    degisti = Signal(object)

    def __init__(self, deger, ipucu="", basamak=3, eksi=False):
        super().__init__(yaz(deger, basamak))
        self.setPlaceholderText("girilmedi")
        self.setToolTip(ipucu)
        self.eksi = eksi
        self.setMaximumWidth(110)
        self.editingFinished.connect(self._bak)
        self._son = self.text()

    def _bak(self):
        if self.text() == self._son:
            return
        try:
            v = sayi(self.text())
            if v is not None and (v < 0 and not self.eksi or abs(v) > 1e7 or v != v):
                raise ValueError
        except ValueError:
            self.setText(self._son)
            return
        self._son = self.text()
        self.degisti.emit(v)


class YukPaneli(QScrollArea):
    degisti = Signal()
    hazir = Signal(bool)             # analiz icin eksik bilgi kalmadi
    kapasite = Signal(str, str)      # doseme bolgesi: ad, baslik
    afad = Signal()
    afad_yer = Signal()
    goster = Signal(str)             # yuk durumu ya da ''

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setMinimumWidth(360)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.proje = None
        self._doldur()

    def kur(self, proje):
        self.proje = proje
        self._doldur()

    def _doldur(self):
        w = QWidget()
        y = QVBoxLayout(w)
        self.setWidget(w)
        if self.proje is None:
            y.addWidget(QLabel("Önce bir model açın."))
            y.addStretch()
            return
        Y, B = self.proje.yukler, self.proje.bolgeler
        a = QLabel("Bilmediğiniz kutuyu boş bırakın; program değer uydurmaz. Yük yoksa 0 yazın.")
        a.setWordWrap(True)
        a.setStyleSheet("color:#5d6a7c")
        y.addWidget(a)

        def grup(ad, var=None):
            g = QGroupBox(ad)
            f = QFormLayout(g)
            y.addWidget(g)
            if var is not None:
                g.setCheckable(True)
                g.setChecked(var["var"])
                g.toggled.connect(lambda v: self._yaz(var, "var", v))
            return f

        def kutu(f, ad, d, k, carpan=1.0, birim="", ipucu="", n=3):
            q = Kutu(None if d.get(k) is None else d[k] / carpan, ipucu, n)
            q.degisti.connect(lambda v: self._yaz(d, k, None if v is None else v * carpan))
            h = QHBoxLayout()
            h.addWidget(q)
            h.addWidget(QLabel(birim))
            h.addStretch()
            f.addRow(ad, h)

        def secim(f, ad, d, k, L, ipucu=""):
            q = QComboBox()
            q.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            q.setMinimumContentsLength(16)
            q.addItem("seçilmedi", None)
            for m, v in L:
                q.addItem(m, v)
            q.setCurrentIndex(max(q.findData(d.get(k)), 0))
            q.setToolTip(ipucu)
            q.activated.connect(lambda _: self._yaz(d, k, q.currentData()))
            f.addRow(ad, q)
        kg = lambda f, ad, d, k, ip="": kutu(f, ad, d, k, KG, "kg/m²", ip, 1)
        for b in B:
            if b.tur == "cati":
                f = grup(f"Çatı  ({b.alan:.0f} m²)")
                kg(f, "Kaplama ağırlığı", Y["cati"], "g", "Sandviç panel, trapez, tesisat, tavan. Çelik ağırlığı hariç; onu program ekler.")
                kg(f, "Kar", Y["cati"], "s", "Çatıya düşen kar yükü (yatay m²).")
                kg(f, "Çatı hareketli", Y["cati"], "qr", "Bakım/onarım yükü (yatay m²).")
                c = QCheckBox("Kaplama aşıkları yanal tutuyor")
                c.setToolTip("Trapez sac veya sandviç panel aşığa sık vidalıysa işaretleyin. Emin değilseniz boş bırakın; hesap güvenli tarafta kalır.")
                c.setChecked(bool(Y["cati"].get("tutulu")))
                c.toggled.connect(lambda v: self._yaz(Y["cati"], "tutulu", v))
                f.addRow(c)
                c = QCheckBox("Kaplama makası yandan tutuyor")
                c.setToolTip("Panel veya trapez sac aşıklara sık vidalıysa, aşıkların makası yandan itmesini kaplama karşılar. Panelin taşıması gereken kuvvet Özet'te yazar; üretici değeriyle doğrulanmalıdır.")
                c.setChecked(bool(Y["cati"].get("panel")))
                c.toggled.connect(lambda v: self._yaz(Y["cati"], "panel", v))
                f.addRow(c)
                kutu(f, "Kaplamanın dönme rijitliği", Y["cati"], "cd", 1, "Nm/m/rad", "İnce C ve Z aşıkta rüzgâr emmesi için, isteğe bağlı. Trapez sac en az 0,66 mm ise: 130 × metredeki vida sayısı (TS EN 1993-1-3, 10.1.5.2). Sandviç panelde üreticiden alın. Boşsa 0 sayılır (güvenli taraf).", 0)
            elif b.tur == "kat":
                d = Y["kat"].setdefault(b.ad, {"g": None, "q": None, "diyafram": False})
                f = grup(f"{b.baslik}  ({b.alan:.0f} m²)")
                kg(f, "Döşeme ağırlığı", d, "g", "Beton, sac, kaplama. Çelik ağırlığı hariç.")
                kg(f, "Hareketli yük", d, "q", "Eşya, insan, depo malzemesi.")
                q = QPushButton("En çok ne taşır?")
                q.setToolTip("Hareketli yükü artırarak kesitlerin sınırını bulur. Diğer yükler girilmiş olmalı.")
                q.clicked.connect(lambda _=False, b=b: self.kapasite.emit(b.ad, b.baslik))
                f.addRow(q)
                c = QCheckBox("Betonlu döşeme (katı tek parça hareket eder)")
                c.setChecked(bool(d.get("diyafram")))
                c.toggled.connect(lambda v, d=d: self._yaz(d, "diyafram", v))
                f.addRow(c)
                k = d["kompozit"] = {**kompozit.bos(), **(d.get("kompozit") or {})}
                f = grup(f"{b.baslik}: stud'lu (kompozit) hesap", k)
                mm = lambda ad, a, ip: kutu(f, ad, k, a, 1, "mm", ip, 0)
                mm("Döşeme toplam kalınlığı", "h", "Trapez sacın altından beton üstüne.")
                mm("Sac hadve yüksekliği", "hr", "Trapez sacın derinliği. Düz betonarme döşemede 0.")
                secim(f, "Beton", k, "fck", [(f"C{v}", float(v)) for v in (20, 25, 30, 35, 40)])
                mm("Stud çapı", "d", "Örnek: 19")
                mm("Stud boyu", "hs", "Kaynaktan sonraki boy.")
                mm("Stud aralığı", "ara", "Kiriş boyunca iki stud arası.")
                secim(f, "Yan yana stud", k, "sira", [("1", 1), ("2", 2), ("3", 3)])
                kutu(f, "Stud çekme dayanımı", k, "fu", 1, "N/mm²", "Stud'ın belgesinde yazar; yaygın değer 450.", 0)
                c = QCheckBox("Beton dökülürken altına dikme konacak")
                c.setChecked(bool(k["dikme"]))
                c.toggled.connect(lambda v, k=k: self._yaz(k, "dikme", v))
                f.addRow(c)
                c = QCheckBox("Stud'lar onaylı projede var, olduğu gibi say")
                c.setToolTip("Ölçüler yönetmeliğin detay koşullarını tutmasa da stud'lar gerçek etkileşimiyle hesaba katılır; tutmayan koşullar kirişin bilgisinde ve Özet'te yazar.")
                c.setChecked(bool(k["onayli"]))
                c.toggled.connect(lambda v, k=k: self._yaz(k, "onayli", v))
                f.addRow(c)
        r = Y["ruzgar"]
        f = grup("Rüzgâr", r)
        kutu(f, "Temel hız", r, "vb", 1, "m/s", "Yönetmelik en az 28 m/s ister.", 1)
        secim(f, "Arazi", r, "arazi", [(k, k) for k in tr.ARAZI], "TS EN 1991-1-4 Çizelge 4.1")
        for b in B:
            if b.tur == "cephe":
                c = QCheckBox(f"{b.baslik} kaplı ({b.alan:.0f} m²)")
                c.setChecked(r["cephe"].get(b.ad[5:], True))
                c.toggled.connect(lambda v, k=b.ad[5:]: self._yaz(r["cephe"], k, v))
                f.addRow(c)
        d = Y["deprem"]
        f = grup("Deprem", d)
        q = QPushButton("Koordinattan bul (AFAD)…")
        q.setToolTip("Arsanın koordinatını AFAD sitesine sorar; SS ve S1'i DD-2 ve DD-3 için doldurur. İnternet gerekir.")
        q.clicked.connect(self.afad_yer.emit)
        f.addRow(q)
        q = QPushButton("AFAD raporundan doldur…")
        q.setToolTip("tdth.afad.gov.tr sitesinden indirdiğiniz PDF raporu okur. DD-2 ve DD-3 raporlarını birlikte seçebilirsiniz.")
        q.clicked.connect(self.afad.emit)
        f.addRow(q)
        kutu(f, "SS", d, "ss", ipucu="AFAD Türkiye Deprem Tehlike Haritası (tdth.afad.gov.tr), DD-2")
        kutu(f, "S1", d, "s1", ipucu="AFAD Türkiye Deprem Tehlike Haritası (tdth.afad.gov.tr), DD-2")
        secim(f, "Zemin sınıfı", d, "zemin", [(z, z) for z in tr.ZEMIN], "Zemin etüdü raporunda yazar. ZF için sahaya özel çalışma gerekir.")
        ip = "Taşıyıcı sisteme göre TBDY 2018 Tablo 4.1. Statik projede yazar; bilmiyorsanız statikçiye sorun."
        for k in ("Rx", "Ry", "Dx", "Dy"):
            kutu(f, f"{k[0]}  ({k[1].upper()} yönü)", d, k, ipucu=ip)
        secim(f, "Önem katsayısı I", d, "I", [("1,0", 1.0), ("1,2", 1.2), ("1,5", 1.5)], "TBDY 2018 Tablo 3.1")
        secim(f, "Kullanım (kütle)", d, "n", [(f"{k}  (n={yaz(v)})", v) for k, v in tr.KUTLE_N.items()], "TBDY 2018 Tablo 4.3")
        for k, ad in (("ss3", "SS (DD-3)"), ("s13", "S1 (DD-3)")):
            kutu(f, ad, d, k, ipucu="Yalnız kat ötelemesi için, isteğe bağlı. AFAD haritasında deprem düzeyi DD-3 seçilince çıkar. Boşsa güvenli tarafta kalınır.")
        q = Y.setdefault("capraz", {"cekme": False})
        f = grup("Çaprazlar")
        c = QCheckBox("X çaprazlar yalnız çekmeye çalışır")
        c.setToolTip("Lama, çubuk veya ince korniyer çaprazda işaretleyin. Basınç alan çapraz sayılmaz, yükün tamamı karşı çapraza kalır. Yalnız ortada kesişen (X) çaprazlara uygulanır.")
        c.setChecked(bool(q["cekme"]))
        c.toggled.connect(lambda v, q=q: self._yaz(q, "cekme", v))
        f.addRow(c)
        f = grup("Birleşimler")
        secim(f, "Cıvata sınıfı", Y["civata"], "sinif", [(k, k) for k in FUB], "Bütün cıvatalar için. Cıvatanın başında yazar (8.8 gibi). Seçilmezse cıvata kontrolü yapılmaz.")
        c = QCheckBox("Dişler kesme düzleminin dışında")
        c.setToolTip("Dişsiz gövde iki parçanın birleştiği yüzeyi geçiyorsa işaretleyin. Yalnız 8.8 ve 10.9 cıvatada geçerlidir.")
        c.setChecked(bool(Y["civata"].get("dis_disarida")))
        c.toggled.connect(lambda v: self._yaz(Y["civata"], "dis_disarida", v))
        f.addRow(c)
        q = Y.setdefault("taban", {})
        for k in taban.bos():
            q.setdefault(k, None)
        f = grup("Kolon ayakları ve temel")
        secim(f, "Beton sınıfı", q, "fck", [(f"C{k}", k) for k in (20, 25, 30, 35, 40, 45, 50)], "Temel veya kolon ayağı betonu. Seçilmezse taban plakası ve ankraja bakılmaz.")
        secim(f, "Ankraj çeliği", q, "celik", [(k, k) for k in FUB], "Seçilmezse Tekla'daki malzeme kullanılır.")
        ip = "Taban plakasının oturduğu beton ayağın ölçüsü. Boşsa modeldeki beton kullanılır; o da yoksa kenar etkisi hesaba katılmaz."
        kutu(f, "Beton ayak X", q, "ayak_x", 1, "mm", ip, 0)
        kutu(f, "Beton ayak Y", q, "ayak_y", 1, "mm", ip, 0)
        kutu(f, "Harç kalınlığı", q, "harc", 1, "mm", "Plaka ile beton arasındaki harç. Boşsa 30 mm alınır.", 0)
        ip = "Üç temel kutusu birlikte doldurulursa gereken kare temel boyutu bulunur."
        kutu(f, "Zemin tasarım dayanımı qt", q, "qt", 1, "kN/m²", "Zemin raporundaki tasarım taşıma gücü. Emniyet gerilmesi değildir. " + ip, 0)
        kutu(f, "Temel kalınlığı", q, "t", 1, "mm", ip, 0)
        kutu(f, "Temel alt kotu derinliği", q, "derin", 1, "mm", "Taban plakası altından temel altına. " + ip, 0)
        f = grup("Elle eklenen yükler")
        self.ek = QListWidget()
        self.ek.setMaximumHeight(90)
        self._ek_doldur()
        f.addRow(self.ek)
        s = QPushButton("Seçileni sil")
        s.clicked.connect(self._ek_sil)
        f.addRow(s)
        f.addRow(QLabel("Eklemek için parçayı seçip “Yük ekle”ye basın."))
        h = QHBoxLayout()
        h.addWidget(QLabel("Yükleri 3B'de göster"))
        self.durum = QComboBox()
        self.durum.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.durum.setMinimumContentsLength(12)
        self.durum.addItem("Kapalı", "")
        for k, ad in an.DURUM.items():
            self.durum.addItem(ad, k)
        self.durum.activated.connect(lambda _: self.goster.emit(self.durum.currentData()))
        h.addWidget(self.durum, 1)
        y.addLayout(h)
        self.eksik = QLabel()
        self.eksik.setWordWrap(True)
        y.addWidget(self.eksik)
        y.addStretch()
        self._eksik_yaz()

    def _eksik_yaz(self):
        e = an.eksikler(self.proje.yukler, self.proje.bolgeler)
        self.eksik.setText("<b>Girilmesi gerekenler</b><br>• " + "<br>• ".join(e) if e else "Bilgiler tamam.")
        self.eksik.setStyleSheet("color:#b4530a" if e else "color:#1d7a46")
        self.hazir.emit(not e)

    def _yaz(self, d, k, v):
        d[k] = v
        if k == "q":
            d.pop("geri", None)                              # elle girilen yuk artik "bulunan sinir" degildir
        self.kaydet()

    def kaydet(self):
        self.proje.yuk_yaz()
        self._eksik_yaz()
        self.degisti.emit()

    def _ek_doldur(self):
        self.ek.clear()
        for e in self.proje.yukler["ek"]:
            c = self.proje.model.cubuklar.get(e["cubuk"])
            v = e["deger"] / 9.81 * 1000
            self.ek.addItem(f"{e['durum']}: {v:.0f} {'kg/m' if e['tur'] == 'yayili' else 'kg'} {e['yon']} – {c.ad + ' ' + c.profil if c else 'silinmiş parça'}")

    def _ek_sil(self):
        k = self.ek.currentRow()
        if k >= 0:
            del self.proje.yukler["ek"][k]
            self._ek_doldur()
            self.kaydet()

    def ekle(self, cubuk):
        c = self.proje.model.cubuklar[cubuk]
        q = QDialog(self)
        q.setWindowTitle(f"Yük ekle – {c.ad} {c.profil}")
        f = QFormLayout(q)
        dur, tur, yon = QComboBox(), QComboBox(), QComboBox()
        for k in ("G", "Q", "Qr", "S", "W+X", "W-X", "W+Y", "W-Y"):
            dur.addItem(an.DURUM[k].replace(" (kendi ağırlığı dahil)", ""), k)
        tur.addItem("Boyunca yayılı (kg/m)", "yayili")
        tur.addItem("Tek noktada (kg)", "tekil")
        for ad, k in (("Aşağı", "-Z"), ("Yukarı", "+Z"), ("+X", "+X"), ("−X", "-X"), ("+Y", "+Y"), ("−Y", "-Y")):
            yon.addItem(ad, k)
        deger, yer = Kutu(None), Kutu(c.L / 2000)
        yer.setToolTip(f"1. uçtan uzaklık (m). Boy {c.L / 1000:.2f} m")
        for ad, w in (("Tür", dur), ("Şekil", tur), ("Değer", deger), ("Yön", yon), ("Yeri (m)", yer)):
            f.addRow(ad, w)
        yer.setEnabled(False)
        tur.activated.connect(lambda i: yer.setEnabled(i == 1))
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        b.accepted.connect(q.accept)
        b.rejected.connect(q.reject)
        f.addRow(b)
        if not q.exec():
            return
        try:
            v, x = sayi(deger.text()), sayi(yer.text()) or 0.0
        except ValueError:
            return
        if v:
            self.proje.yukler["ek"].append({"cubuk": cubuk, "durum": dur.currentData(), "tur": tur.currentData(), "yon": yon.currentData(),
                                            "deger": v * KG, "yer": min(max(x * 1000 / c.L, 0.0), 1.0)})
            self._ek_doldur()
            self.kaydet()


class _Sayi(QTableWidgetItem):
    def __init__(self, v, n=1):
        super().__init__(yaz(v, n) if v >= 0.05 else "–")
        self.v = v
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, o):
        return bool(self.v < getattr(o, "v", 0))             # numpy bool donerse Qt siralamada coker


def _tablo(basliklar):
    t = QTableWidget(0, len(basliklar))
    t.setHorizontalHeaderLabels(basliklar)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.verticalHeader().hide()
    return t


class SonucPaneli(QWidget):
    gorunum = Signal(object, float, bool)                    # (tur, anahtar) | None, kac kat (0: otomatik), yuk goster
    sec = Signal(str)
    profil = Signal(str)                                     # satira cift tiklama

    def __init__(self):
        super().__init__()
        y = QVBoxLayout(self)
        y.setContentsMargins(4, 4, 4, 4)
        h = QHBoxLayout()
        h.addWidget(QLabel("Şekil değiştirme"))
        self.durum = QComboBox()
        self.durum.setMinimumWidth(280)
        self.durum.activated.connect(self._ver)
        h.addWidget(self.durum)
        h.addWidget(QLabel("Büyütme"))
        self.olcek = QSlider(Qt.Orientation.Horizontal)
        self.olcek.setRange(0, 300)                          # logaritmik: 1 ... 1000 kat
        self.olcek.setMaximumWidth(180)
        self.olcek.valueChanged.connect(lambda v: self._elle(_yuvarla(10 ** (v / 100))))
        h.addWidget(self.olcek)
        self.kat = QSpinBox()
        self.kat.setRange(1, 1000)
        self.kat.setSuffix(" kat")
        self.kat.setKeyboardTracking(False)
        self.kat.setToolTip("Şeklin kaç kat büyütülerek çizildiği. 1 kat = gerçek hareket.")
        self.kat.valueChanged.connect(self._elle)
        h.addWidget(self.kat)
        self.oto = QPushButton("Otomatik")
        self.oto.setToolTip("Modelin boyuna uygun büyütmeyi program seçer")
        self.oto.clicked.connect(lambda: self._elle(0))
        h.addWidget(self.oto)
        self.gercek = QPushButton("Gerçek (1 kat)")
        self.gercek.clicked.connect(lambda: self._elle(1))
        h.addWidget(self.gercek)
        self._kat = 0                                        # 0: otomatik
        self.kat_yaz(None)
        h.addStretch()
        y.addLayout(h)
        self.sekme = QTabWidget()
        y.addWidget(self.sekme)
        self.ozet = QLabel("Henüz analiz yapılmadı. Sağdaki “Yükler” bölümünü doldurup üstteki “▶ Analiz et”e basın.")
        self.ozet.setWordWrap(True)
        self.ozet.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.ozet.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        k = QScrollArea()
        k.setWidgetResizable(True)
        k.setWidget(self.ozet)
        self.sekme.addTab(k, "Özet")
        self.kesit = _tablo(["Parça", "Profil", "Doluluk", "Belirleyen", "Birleşim", "Narinlik λ", "Eksenel kN", "My kNm", "Mz kNm", "Adet"])
        self.sekme.addTab(self.kesit, "Kesit kontrolü")
        self.ek_tablo = {}
        for ad in ("Sehim", "Cıvata", "Alın levhası", "Guse levhaları", "Deprem detayı", "Kolon ayağı", "Kat ötelemesi"):
            w = QWidget()
            g = QVBoxLayout(w)
            g.setContentsMargins(0, 0, 0, 0)
            t, n = _tablo([]), QLabel()
            n.setWordWrap(True)
            n.setAlignment(Qt.AlignmentFlag.AlignTop)
            k = QScrollArea()                                # uzun aciklama tabloyu ortmesin
            k.setWidgetResizable(True)
            k.setFrameShape(QScrollArea.Shape.NoFrame)
            k.setFixedHeight(54)
            k.setWidget(n)
            t.setMinimumHeight(110)
            g.addWidget(t, 1)
            g.addWidget(k)
            self.sekme.addTab(w, ad)
            self.ek_tablo[ad] = (t, n)
        self.cubuk = _tablo(["Parça", "Profil", "Çekme kN", "Basınç kN", "Kesme kN", "My kNm", "Mz kNm", "My'yi veren birleşim"])
        self.mesnet = _tablo(["Kolon", "Profil", "X m", "Y m", "Basınç kN", "Çekme kN", "Kesme kN", "Moment kNm"])
        self.mod = _tablo(["Mod", "Periyot s", "X kütle %", "Y kütle %"])
        for t, ad in ((self.cubuk, "Çubuk kuvvetleri"), (self.mesnet, "Mesnet tepkileri"), (self.mod, "Deprem modları")):
            self.sekme.addTab(t, ad)
        for t in (self.kesit, self.cubuk, self.mesnet, *(q[0] for q in self.ek_tablo.values())):
            t.cellClicked.connect(lambda r, _, t=t: self.sec.emit(t.item(r, 0).data(Qt.ItemDataRole.UserRole) or ""))
            t.cellDoubleClicked.connect(lambda r, _, t=t: self.profil.emit(t.item(r, 0).data(Qt.ItemDataRole.UserRole) or ""))
            t.setToolTip("Çift tıklayınca profili değiştirip deneyebilirsiniz.")
        self.bosalt()

    def bosalt(self, metin=None):
        self.s, self.T = None, {}
        self.durum.clear()
        self.durum.addItem("Kapalı", None)
        for t in (self.kesit, self.cubuk, self.mesnet, self.mod):
            t.setRowCount(0)
        for t, n in self.ek_tablo.values():
            t.setRowCount(0)
            n.clear()
        self.S, self.civ, self.bir, self.tab, self.bag, self.det = {}, [], [], [], [], []
        self.setEnabled(False)
        if metin:
            self.ozet.setText(metin)

    def _elle(self, kat):
        if kat != self._kat or not kat:
            self._kat = int(kat)
            self._ver()

    def kat_yaz(self, kat):
        """Cizilen buyutmeyi kutuya ve cubuga yazar; None: sekil kapali."""
        for w in (self.olcek, self.kat, self.oto, self.gercek):
            w.setEnabled(kat is not None)
            w.blockSignals(True)
        if kat:
            self.kat.setValue(int(kat))
            if _yuvarla(10 ** (self.olcek.value() / 100)) != int(kat):
                self.olcek.setValue(round(100 * float(np.log10(kat))))
        self.olcek.setToolTip("" if kat is not None else "Önce soldan bir şekil değiştirme durumu seçin")
        for w in (self.olcek, self.kat, self.oto, self.gercek):
            w.blockSignals(False)

    def _ver(self, *_):
        self.gorunum.emit(self.durum.currentData(), float(self._kat), True)

    def kur(self, s, proje):
        M = proje.model
        self.s = s
        self.setEnabled(True)
        self.durum.clear()
        self.durum.addItem("Kapalı", None)
        for a in s.durum_u:
            self.durum.addItem(an.DURUM[a], ("durum", a))
        if s.deprem:
            for q in (0, 1):
                self.durum.addItem(f"Deprem {'XY'[q]} yönü", ("deprem", q))
        for k, (ad, _, e) in enumerate(s.birlesim):
            if not e:
                self.durum.addItem(ad, ("birlesim", k))
        self.zarf = an.cubuk_zarfi(s)
        t = self.cubuk
        t.setSortingEnabled(False)
        t.setRowCount(len(self.zarf))
        for r, (i, z) in enumerate(self.zarf.items()):
            c = M.cubuklar[i]
            o = QTableWidgetItem(c.ad)
            o.setData(Qt.ItemDataRole.UserRole, i)
            t.setItem(r, 0, o)
            t.setItem(r, 1, QTableWidgetItem(c.profil))
            for k, a in enumerate(("cekme", "basinc", "V", "My", "Mz")):
                t.setItem(r, 2 + k, _Sayi(z[a][0]))
            t.setItem(r, 7, QTableWidgetItem(z["My"][1]))
        t.setSortingEnabled(True)
        t.sortByColumn(5, Qt.SortOrder.DescendingOrder)
        t.setColumnWidth(0, 170)
        t.setColumnWidth(1, 130)
        t.setColumnWidth(7, 260)
        yer = {n: c for c in sorted(M.cubuklar.values(), key=lambda c: c.tur == "kolon") for _, n in c.dugum if n in s.R}   # kolon varsa o yazilsin
        z = an.mesnet_zarfi(s)
        t = self.mesnet
        t.setSortingEnabled(False)
        t.setRowCount(len(z))
        for r, (n, v) in enumerate(z.items()):
            c = yer.get(n)
            o = QTableWidgetItem(c.ad if c else "Mesnet")
            o.setData(Qt.ItemDataRole.UserRole, c.id if c else "")
            t.setItem(r, 0, o)
            t.setItem(r, 1, QTableWidgetItem(c.profil if c else ""))
            t.setItem(r, 2, _Sayi(M.dugumler[n][0] / 1000, 2))
            t.setItem(r, 3, _Sayi(M.dugumler[n][1] / 1000, 2))
            for k, a in enumerate(("basinc", "cekme", "V", "M")):
                t.setItem(r, 4 + k, _Sayi(v[a][0]))
        t.setSortingEnabled(True)
        t.sortByColumn(4, Qt.SortOrder.DescendingOrder)
        d = s.deprem
        if d:
            k = np.argsort(-d["oran"].sum(0))[:20]
            self.mod.setRowCount(len(k))
            for r, q in enumerate(k):
                self.mod.setItem(r, 0, QTableWidgetItem(str(r + 1)))
                for a, v in enumerate((d["T"][q], d["oran"][0, q] * 100, d["oran"][1, q] * 100)):
                    self.mod.setItem(r, 1 + a, _Sayi(v, 3 if a == 0 else 1))
        self.ozet.setText(self._ozet(s, M))
        self.sekme.setCurrentIndex(0)

    def ek_kur(self, L, S, civ, bir=(), tab=(), bag=(), det=()):
        """Sehim, civata ve oteleme sekmeleri; L: rapor.Tablo listesi."""
        self.S, self.civ, self.bir, self.tab, self.bag, self.det = S, civ, bir, tab, bag, det
        for q in L:
            if q.ad not in self.ek_tablo:
                continue
            t, n = self.ek_tablo[q.ad]
            t.setColumnCount(len(q.kolon))
            t.setHorizontalHeaderLabels(q.kolon)
            t.setRowCount(len(q.satir))
            o_ = q.kolon.index("Oran") if "Oran" in q.kolon else len(q.kolon) - 1
            for r, (o, i, h) in enumerate(q.satir):
                for k, m in enumerate(h):
                    w = QTableWidgetItem(m)
                    if k == 0:
                        w.setData(Qt.ItemDataRole.UserRole, i)
                    if k == o_ and o > 0.8:
                        w.setBackground(QColor("#f6c9c6" if o > 1 else "#f8dcbb" if o > 0.95 else "#f7eebc"))
                        w.setForeground(QColor("#20262e"))
                    t.setItem(r, k, w)
            t.resizeColumnsToContents()
            n.setText(q.not_)

    def tahkik_kur(self, T, M):
        """Her profil + tur + ad icin en zorlanan cubuk bir satir; parcaya tiklaninca ayrintisi sagda."""
        self.T = T
        g = {}
        for i, x in T.items():
            c = M.cubuklar[i]
            g.setdefault((c.ad, c.profil, c.tur), []).append((-1.0 if x.oran is None else x.oran, i, x))
        t = self.kesit
        t.setSortingEnabled(False)
        t.setRowCount(len(g))
        for r, ((ad, profil, _), v) in enumerate(g.items()):
            o, i, x = max(v, key=lambda q: q[0])
            a = QTableWidgetItem(ad or "Adsız")
            a.setData(Qt.ItemDataRole.UserRole, i)
            t.setItem(r, 0, a)
            t.setItem(r, 1, QTableWidgetItem(profil))
            n = _Sayi(max(o, 0), 2)
            n.v = o
            if o < 0:
                n.setText("–")
            elif o < 0.05:
                n.setText("< 0,05")
            if o > 0.8:
                n.setBackground(QColor("#f6c9c6" if o > 1 else "#f8dcbb" if o > 0.95 else "#f7eebc"))
                n.setForeground(QColor("#20262e"))
            t.setItem(r, 2, n)
            t.setItem(r, 3, QTableWidgetItem(x.neden))
            t.setItem(r, 4, QTableWidgetItem(x.birlesim))
            for k, (d, b) in enumerate(((x.lam, 0), (abs(x.N), 1), (x.My, 1), (x.Mz, 1))):
                h = _Sayi(d, b)
                if k == 1 and abs(x.N) >= 0.05:
                    h.setText(yaz(abs(x.N), 1) + (" basınç" if x.N > 0 else " çekme"))
                t.setItem(r, 5 + k, h)
            asan = sum(q[0] > 1 for q in v)
            n = _Sayi(len(v), 0)
            n.setText(f"{len(v)}" + (f"  ({asan} aşıyor)" if asan else ""))
            t.setItem(r, 9, n)
        t.setSortingEnabled(True)
        t.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        for k, b in enumerate((170, 130, 70, 190, 230, 75, 110, 70, 70, 120)):
            t.setColumnWidth(k, b)
        self.ozet.setText(self._tahkik_ozet(T, M) + self._ozet(self.s, M))

    def _tahkik_ozet(self, T, M):
        if not T:
            return ""
        v = [x for x in T.values() if x.oran is not None]
        a = sum(x.oran > 1 for x in v)
        m = f"<b>Kesit kontrolü</b> (Çelik Yapılar Yönetmeliği, YDKT): {len(v)} çubuğa bakıldı, " + (f"<b style='color:#c0392b'>{a} tanesi sınırı aşıyor</b>" if a else "hepsi sınırın altında")
        nD, en = rapor.uyari_D(T)
        if nD:
            m += (f"<br>• <b style='color:#b4530a'>{nD} kolon, kiriş veya makas D ile büyütülmüş depremde sınırı aşıyor</b> (en büyük {yaz(en)}). TBDY 9.7.2; "
                  "yalnız düşey çapraz bağlanan çerçevelerin kolon ve kirişlerinde bakılır.")
        n = {}
        for x in T.values():
            if x.oran is None:
                n[x.neden] = n.get(x.neden, 0) + 1
        for k, s in sorted(n.items(), key=lambda q: -q[1]):
            m += f"<br>• Bakılmayan {s} çubuk: {k}"
        m += ("<br>• Rijitlikler 0,80 ile azaltıldı, ön kusur için düşey yükün binde 2'si yatay verildi (genel analiz yöntemi, K = 1). Burkulma boyları modeldeki bağlantılardan bulundu; yanlış olanı parçaya tıklayıp düzeltin."
              "<br>• Kiriş ucundaki guseler (haunch) rijitlik ve dayanıma katıldı. Delik kaybı, burulma, çatı kaplamasının diyafram etkisi ve I dışındaki profillerde moment dağılımının olumlu etkisi (Cb) hesaba katılmadı. Boru ve kutularda et kalınlığı 0,93 ile çarpıldı.")
        return m + "<br><br>"

    def _ozet(self, s, M):
        t = lambda kn: yaz(kn / 9.81, 1)
        m = [f"<b>Denge kontrolü tamam:</b> verilen yük ile mesnet tepkisi aynı (fark %{s.denge * 100:.4f})."]
        m.append("<b>Toplam yükler</b> (ton): " + ", ".join(
            f"{an.DURUM[a]} {t(abs(v[2]))}" if a in ("G", "Q", "Qr", "S") else f"{an.DURUM[a]} yatay {t(float(np.hypot(v[0], v[1])))}, düşey {t(abs(v[2]))}{' yukarı' if v[2] > 0 else ''}"
            for a, v in s.durum_yuk.items() if a != "Wi"))
        r = s.Y.bilgi.get("ruzgar")
        if r:
            m.append(f"<b>Rüzgâr basıncı</b> qp = {yaz(r['qp'])} kN/m² ({r['qp'] / KG:.0f} kg/m²), yükseklik {yaz(r['H'], 1)} m, çatı eğimi {yaz(r['egim'], 1)}°")
        d = s.deprem
        if d:
            m.append(f"<b>Deprem</b>: hesaba giren ağırlık {t(d['W_kN'])} ton, SDS = {yaz(d['SDS'], 3)}, SD1 = {yaz(d['SD1'], 3)}<br>" + "<br>".join(
                f"{a} yönü: periyot {yaz(q['Tp'], 3)} s, taban kesme kuvveti {t(q['beta'] * q['Vt'])} ton (ağırlığın %{q['beta'] * q['Vt'] / d['W_kN'] * 100:.0f}'i), kütle katılımı %{q['katilim'] * 100:.0f}"
                for a, q in zip("XY", d["yon"])))
        m.append(f"<b>İkinci mertebe etkisi</b>: en ağır düşey yükte yatay hareketi {yaz(s.pdelta, 2)} katına çıkarıyor. Hesaba katıldı.")
        m.append("<b>Bilmeniz gerekenler</b><br>• " + "<br>• ".join(s.varsayim))
        return "<br><br>".join(m)

    def parca(self, i):
        z = self.zarf.get(i) if self.s else None
        if not z:
            return ""
        x, on = self.T.get(i), ""
        if x and x.oran is None:
            on = f"<br><br><b>Kesit kontrolü yapılmadı</b><br>{x.neden}"
        elif x:
            r = "#c0392b" if x.oran > 1 else "#b4730a" if x.oran > 0.8 else "#1d7a46"
            on = (f"<br><br><b>Doluluk: <span style='color:{r}'>{yaz(x.oran)}</span></b> (1,00 sınır)<br>{x.neden}  <span style='color:#8793a5'>{x.birlesim}</span><br>"
                  f"Burkulma boyları: Ly {yaz(x.boy[0] / 1000)} m, Lz {yaz(x.boy[1] / 1000)} m, yanal {yaz(x.boy[2] / 1000)} m; λ = {x.lam:.0f}"
                  + (f"<br>Moment dağılımı katsayısı Cb = {yaz(x.Cb)}" if x.Cb > 1.005 else ""))
            if x.D > x.oran + 0.005:
                on += f"<br>D ile büyütülmüş depremde: {yaz(x.D)}"
            on += "".join(f"<br>⚠ {n}" for n in x.notlar)
        q = self.S.get(i)
        if q:
            on += f"<br><br><b>Sehim: {yaz(q.oran)}</b> – {yaz(q.mm, 1)} mm, sınır {yaz(q.L / q.sinir, 1)} mm ({q.birlesim}, açıklık {yaz(q.L / 1000)} m)"
        for q in self.civ:
            if q.cubuk == i:
                on += f"<br><b>Cıvata {q.uc + 1}. uç: {yaz(q.oran)}</b> – {q.adet}M{q.cap:.0f}, {q.neden.lower()}"
        for q in self.bir:
            if q.cubuk == i:
                on += f"<br><b>Alın levhası {q.uc + 1}. uç: {yaz(q.oran)}</b> – {q.civata}, {q.neden[0].lower() + q.neden[1:]}, dayanım {yaz(q.Md, 0)} kNm" + "".join(f"<br>⚠ {n}" for n in q.notlar if "kaynağa" in n)
        for q in self.bag:
            if q.cubuk == i:
                on += f"<br><b>Guse levhası {q.uc + 1}. uç: {yaz(q.oran)}</b> – {q.levha}, {q.neden[0].lower() + q.neden[1:]}, dayanım {yaz(q.dayanim, 0)} kN" + (
                    f"<br>⚠ Guse, kaynak girilmemiş bir kenarıyla {q.kenar[0]} parçasına değiyor. Kaynak oranı {yaz(q.kenar[1])}; o kenar da kaynaklanırsa {yaz(q.kenar[2])}." if q.kenar else "") + "".join(f"<br>⚠ {n}" for n in q.notlar)
        for q in self.tab:
            if q.cubuk == i:
                on += f"<br><b>Kolon ayağı: {yaz(q.oran)}</b> – {q.levha}, {q.ankraj}, {q.neden[0].lower() + q.neden[1:]}" + (f"<br>Ankraj çekmesi {yaz(q.T, 0)} kN; donatıyla taşınırsa gereken alan {yaz(q.As, 0)} mm²" if q.As else "") + "".join(f"<br>⚠ {n}" for n in q.notlar)
        k = [q for q in self.det if q.cubuk == i and q.oran > 1]
        if k:
            on += "<br><br><b>Deprem detayı</b>" + "".join(dict.fromkeys(f"<br>⚠ {q.kural}: {q.deger}, sınır {q.sinir} (TBDY {q.madde})" for q in k))
        ad = {"cekme": ("Çekme", "kN"), "basinc": ("Basınç", "kN"), "V": ("Kesme", "kN"), "My": ("Moment My", "kNm"), "Mz": ("Moment Mz", "kNm")}
        return on + "<br><br><b>En büyük kuvvetler</b><br>" + "<br>".join(f"{ad[a][0]}: {yaz(v, 1)} {ad[a][1]}  <span style='color:#8793a5'>{b}</span>" for a, (v, b) in z.items() if v >= 0.05)


def oklar(C, W, F, boy=1300.0):
    """Yuk oklari cizgi olarak: (P, renk, en buyuk kN/m)."""
    P, K = [], []
    en = 0.0
    if W is not None:
        g = np.linalg.norm(W, axis=1)
        en = float(g.max())
        A = C.X[[e[0] for e in C.el]]
        for q in np.flatnonzero(g > en * 0.01) if en else ():
            n = max(int(C.L[q] / 1200), 1)
            yon = W[q] / g[q]
            t = max(g[q] / en, 0.12) * boy
            for k in range(n):
                p = A[q] + C.R3[q][0] * C.L[q] * (k + 0.5) / n
                _ok(P, p, yon, t)
        K += [(0.86, 0.16, 0.16, 1.0)] * len(P)
    if F is not None:
        f = np.asarray(F).reshape(-1, 6)[:, :3]
        g = np.linalg.norm(f, axis=1)
        for q in np.flatnonzero(g > 1):
            _ok(P, C.X[q], f[q] / g[q], boy * 1.4)
        K += [(0.55, 0.10, 0.62, 1.0)] * (len(P) - len(K))
    return np.array(P, np.float32).reshape(-1, 3), np.array(K, np.float32).reshape(-1, 4), en


def _ok(P, uc, yon, boy):
    yan = np.cross(yon, [0, 0, 1.0] if abs(yon[2]) < 0.9 else [1.0, 0, 0])
    yan /= np.linalg.norm(yan)
    bas = uc - yon * boy
    P += [bas, uc, uc, uc - yon * boy * .25 + yan * boy * .1, uc, uc - yon * boy * .25 - yan * boy * .1]


def _yuvarla(v):
    """Okunur buyutme degeri: 1, 1.5, 2, 3, 5, 7, 10, 15 ... (en az 1)."""
    if v <= 1:
        return 1
    u = 10 ** int(np.floor(np.log10(v)))
    return max(1, int(round(min((1, 1.5, 2, 3, 5, 7, 10), key=lambda q: abs(np.log(q * u / v))) * u)))


def sekil_cizgi(s, tur, anahtar, kat, yaricap):
    """Sekil degistirmis model: (P, renk, en buyuk mm, kat, noktalarin mm degeri). kat 0: otomatik.
    Titresim modunun gercek mm'si yoktur; 20 kat uygun gorunecek sekilde olceklenir."""
    C, w = s.C, None
    if tur == "durum":
        u, w = s.durum_u[anahtar], s.Y.W.get(anahtar)
    elif tur == "birlesim":
        u = s.u[:, anahtar]
        w = sum((v * s.Y.W[a] for a, v in s.birlesim[anahtar][1].items() if a in s.Y.W), np.zeros((len(C.el), 3)))
    else:
        u = s.deprem["sekil"][anahtar]
    d = an.sekil(s, u, w) if tur != "deprem" else an.sekil(s, u)
    b = np.linalg.norm(d, axis=2)
    en = float(b.max()) or 1.0
    if tur not in ("durum", "birlesim"):
        d = d * (yaricap * 0.002 / en)
        b, en = b * (yaricap * 0.002 / en), yaricap * 0.002
    kat = int(kat) or min(_yuvarla(yaricap * 0.04 / en), 1000)
    x = np.linspace(0, 1, d.shape[1])[None, :, None]
    i, j = np.array([e[0] for e in C.el]), np.array([e[1] for e in C.el])
    P = C.X[i][:, None] * (1 - x) + C.X[j][:, None] * x + d * kat
    o = b / en
    R = np.stack([np.interp(o, (0, .33, .66, 1), q) for q in ((.16, .10, .95, .86), (.42, .66, .68, .13), (.86, .35, .10, .13))] + [np.ones_like(o)], -1)
    ic = lambda a: np.stack([a[:, :-1], a[:, 1:]], 2).reshape(-1, a.shape[-1])
    return ic(P).astype(np.float32), ic(R).astype(np.float32), en, kat, ic(b[:, :, None])[:, 0]
