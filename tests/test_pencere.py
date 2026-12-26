"""Ana pencere: tiklamak pencereyi buyutmez, analiz dugmesi hep gorunur."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from ferrostatik.model import paylas
from ferrostatik.ui import pencere as P
from ferrostatik.ui.sahne import bicim


class Ekran(unittest.TestCase):
    def test_boy_sabit(self):
        if QApplication.instance() is None:
            bicim()
            self.app = QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w = P.Pencere()
            w.resize(1280, 720)
            w.show()
            self.assertFalse(w.a_analiz.isEnabled())
            w.goster(w._hazirla(paylas.ac(P.ORNEK, d)))
            w.analiz_iste()
            t = time.time()
            while (w.sonuc is None or w._isler) and time.time() - t < 60:
                QCoreApplication.processEvents()
                time.sleep(0.01)
            self.assertIsNotNone(w.sonuc)
            boylar = lambda: [(q.width(), q.height()) for q in (w, w.sahne, w.dok_sonuc)]
            w.dok_sonuc.raise_()
            QCoreApplication.processEvents()
            boy = boylar()
            for q in (w.sonuclar.kesit, w.sonuclar.cubuk, w.sonuclar.mesnet):
                w.sonuclar.sekme.setCurrentWidget(q)
                w.sahne.sigdir()
                uzak, hedef = w.sahne.uzak, w.sahne.hedef.tolist()
                q.cellClicked.emit(0, 0)
                self.assertEqual(w.sahne.secim, {q.item(0, 0).data(Qt.ItemDataRole.UserRole)})
                self.assertTrue(w.secili)
                self.assertEqual((w.sahne.uzak, w.sahne.hedef.tolist()), (uzak, hedef))   # kamera yerinde kalir
                for _ in range(4):
                    QCoreApplication.processEvents()
                self.assertEqual(boylar(), boy)
            w.sahne.uzak = 1000.0                            # parca ekran disinda: kayar ama yakinlik degismez
            w.sahne.hedef = w.sahne.hedef + 1e5
            uzakta = w.sahne.hedef.tolist()
            q.cellClicked.emit(0, 0)
            self.assertEqual(w.sahne.uzak, 1000.0)
            self.assertNotEqual(w.sahne.hedef.tolist(), uzakta)
            w.a_yaklas.trigger()
            self.assertGreater(w.sahne.uzak, 1000.0)
            b = w.analiz_dugme
            self.assertTrue(b.isVisible() and b.x() + b.width() <= w.width())
            # eksik bilgi: hesap baslamaz, neyin eksik oldugu soylenir
            w.proje.yukler["ruzgar"].update(var=True, vb=None)
            M, eski = [], QMessageBox.information
            QMessageBox.information = lambda *a: M.append(a[-1])
            try:
                w.analiz_iste()
            finally:
                QMessageBox.information = eski
            self.assertTrue(M and not w._isler)
            w.close()


if __name__ == "__main__":
    unittest.main()
