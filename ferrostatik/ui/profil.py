"""Profil deneme penceresi: aday profiller tahmini doluluk, sehim ve agirlik farkiyla listelenir."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHeaderView, QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..model import profil
from ..rapor import yaz
from ..solver.kesit import kesit


class ProfilSec(QDialog):
    """exec() sonrasi: ids (degisecek cubuklar) ve ad (yeni profil; None: Tekla'daki)."""

    def __init__(self, ust, proje, i, T=None, S=None, cd=None):
        super().__init__(ust)
        M, h = proje.model, proje.ham
        self.h, self.M, c = h, M, M.cubuklar[i]
        self.eski, self.ad, self.ids = {**h.secs[c.profil], "p": c.profil}, None, []
        self.T, self.S, self.cd = T or {}, S or {}, cd
        self.setWindowTitle(f"Profili değiştir – {c.ad or 'Adsız'} {c.profil}")
        self.resize(640, 560)
        v = QVBoxLayout(self)
        ayni = [d.id for d in M.cubuklar.values() if (d.ad, d.profil, d.tur) == (c.ad, c.profil, c.tur)]
        asan = [d for d in ayni if d in self.T and (self.T[d].oran or 0) > 1]
        f = QFormLayout()
        self.kap = QComboBox()
        self.kap.addItem(f"Aynı ad ve profildeki hepsi ({len(ayni)} adet)", ayni)
        if asan and len(asan) < len(ayni):
            self.kap.addItem(f"Yalnız sınırı aşanlar ({len(asan)} adet)", asan)
        self.kap.addItem("Yalnız bu çubuk", [i])
        self.kap.currentIndexChanged.connect(self._doldur)
        f.addRow("Değişecek", self.kap)
        self.yazi = QLineEdit()
        self.yazi.setPlaceholderText({"C": "Örnek: C200x80x20x2.5 (yükseklik x genişlik x dudak x kalınlık)", "ZZ": "Örnek: Z200x70x20x2 (yükseklik x genişlik x dudak x kalınlık)", "M": "Örnek: P100*100*5", "L": "Örnek: L80*80*8", "U": "Örnek: UPN160", "RO": "Örnek: PD60*4", "RU": "Örnek: D24"}.get(self.eski["type"], "Örnek: HEA260"))
        self.yazi.textEdited.connect(self._yazildi)
        f.addRow("Listede yoksa yazın", self.yazi)
        v.addLayout(f)
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Profil", "kg/m", "Doluluk (tahmin)", "Sehim (tahmin)", "Fark kg"])
        self.t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.t.verticalHeader().hide()
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        v.addWidget(self.t)
        n = QLabel("Tahmin, kuvvetler aynı kalırsa çıkacak değerdir; kesin sonuç analizden sonra görünür. Tekla modeli değişmez."
                   + (f"<br>Tekla'daki profil: <b>{c.asil}</b>" if c.tekla else ""))
        n.setWordWrap(True)
        v.addWidget(n)
        d = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        d.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        self.tamam = d.addButton("Değiştir ve analiz et", QDialogButtonBox.ButtonRole.AcceptRole)
        if any(M.cubuklar[j].tekla for j in ayni):
            g = d.addButton("Tekla'daki profile dön", QDialogButtonBox.ButtonRole.ResetRole)
            g.clicked.connect(self._don)
        d.accepted.connect(self._sec)
        d.rejected.connect(self.reject)
        v.addWidget(d)
        self.L = profil.adaylar(self.eski, h)
        self.ozel = None
        self.t.itemSelectionChanged.connect(lambda: self.tamam.setEnabled(self._secili() is not None))
        self.t.cellDoubleClicked.connect(lambda *_: self._sec())
        self._doldur()

    def _satirlar(self):
        return ([self.ozel] if self.ozel else []) + [s for s in self.L if not self.ozel or s["p"] != self.ozel["p"]]

    def _doldur(self):
        ids, L = self.kap.currentData(), self._satirlar()
        boy = sum(self.M.cubuklar[j].L for j in ids) / 1e3
        # her belirleyici durum icin en zorlanan cubuk yeter
        en = {}
        for j in ids:
            x = self.T.get(j)
            if x is not None and x.oran is not None and x.oran > en.get(x.neden, (0.0, ""))[0]:
                en[x.neden] = (x.oran, j)
        se = max((self.S[j].oran for j in ids if j in self.S), default=None)
        g0, I0 = profil.kg_m(self.eski), kesit(self.eski).Iy
        self.t.setRowCount(len(L))
        for r, s in enumerate(L):
            ayni, g = s["p"] == self.eski["p"], profil.kg_m(s)
            o = [self.T[j].oran if ayni else profil.tahmin(self.eski, s, self.M.cubuklar[j], self.T[j], self.cd) for _, j in en.values()]
            o = max(o) if o and None not in o else None
            q = None if se is None else se * I0 / kesit(s).Iy
            for k, m in enumerate((s["p"] + ("  (şu an)" if ayni else ""), yaz(g, 2), "–" if o is None else yaz(o), "–" if q is None else yaz(q), "" if ayni else f"{(g - g0) * boy:+.0f}")):
                w = QTableWidgetItem(m)
                w.setData(Qt.ItemDataRole.UserRole, s["p"])
                a = o if k == 2 else q if k == 3 else None
                if a is not None and a > 0.8:
                    w.setBackground(QColor("#f6c9c6" if a > 1 else "#f8dcbb" if a > 0.95 else "#f7eebc"))
                    w.setForeground(QColor("#20262e"))
                self.t.setItem(r, k, w)
        self.t.clearSelection()
        k = 0 if self.ozel else next((r for r, s in enumerate(L) if s["p"] == self.eski["p"]), -1)
        if k >= 0:
            self.t.scrollToItem(self.t.item(k, 0), QAbstractItemView.ScrollHint.PositionAtCenter)
            if self.ozel:
                self.t.selectRow(0)
        self.tamam.setEnabled(self._secili() is not None)

    def _yazildi(self, m):
        s = profil.coz(m, self.h) if m.strip() else None
        self.ozel = s if s and s["type"] == self.eski["type"] and s["p"] != self.eski["p"] else None
        self.yazi.setStyleSheet("" if self.ozel or not m.strip() else "color:#b4530a")
        self._doldur()

    def _secili(self):
        r = self.t.selectionModel().selectedRows()
        ad = self.t.item(r[0].row(), 0).data(Qt.ItemDataRole.UserRole) if r else None
        return ad if ad != self.eski["p"] else None

    def _sec(self):
        ad = self._secili()
        if ad:
            self.ad, self.ids = ad, self.kap.currentData()
            self.accept()

    def _don(self):
        self.ad, self.ids = None, [j for j in self.kap.currentData() if self.M.cubuklar[j].tekla]
        self.accept()
