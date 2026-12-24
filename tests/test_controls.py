import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication, QDialog, QPushButton
from shortcutmaster.ui import MainWindow
from shortcutmaster.storage import Store,Shortcut,SYSTEM
from shortcutmaster.theme import DEFAULTS

class ControlsTests(unittest.TestCase):
    def test_controls_and_layout(self):
        app=QApplication.instance() or QApplication([])
        w=MainWindow(Store(":memory:"),monitor=False,discover=False)
        self.addCleanup(w.close)
        w.show()
        app.processEvents()
        self.assertFalse(w.practice_running)
        self.assertEqual(w.toolbar_buttons[1],w.train_button)
        self.assertNotIn("Customize",[button.text() for button in w.toolbar_buttons])
        self.assertFalse(hasattr(w,"mute"))
        self.assertFalse(hasattr(w,"insights"))
        self.assertFalse(hasattr(w,"activity"))
        self.assertFalse(hasattr(w,"tip"))
        self.assertNotIn("Insights",[button.text() for button in w.toolbar_buttons])
        self.assertFalse(any("tracking" in action.text().lower() or
                             "recommendations" in action.text().lower()
                             for action in w.tray.contextMenu().actions()))
        with patch.object(w.trainer,"tick",return_value=None) as tick:
            w.tick()
            tick.assert_not_called()
            with patch.object(w,"choose_practice_apps",return_value=True):
                w.begin_button.click()
            w.tick()
            tick.assert_called_once()
            w.begin_button.click()
            self.assertFalse(w.practice_running)
        w.training_app=SYSTEM
        with patch.object(w,"training_tick") as training:
            w.tick()
            training.assert_called_once()
        w.training_app=None
        for width in [960,480,1600,800]:
            w.resize(width,650)
            app.processEvents()
            self.assertEqual(w.width(),width)
            if width < 1250:
                self.assertEqual([b.width() for b in w.toolbar_buttons],[120,72,72,76,104,82,60])
                self.assertEqual({b.height() for b in w.toolbar_buttons},{30})
            else:
                self.assertEqual({(b.width(),b.height()) for b in w.toolbar_buttons},{(136,34)})
            self.assertLessEqual(w.minimumSizeHint().width(),width)
            self.assertEqual(w.compact,width<1250)
        w.add_shortcut()
        app.processEvents()
        self.assertTrue(w.editor.isVisible())
        self.assertTrue(w.editor.isModal())
        self.assertTrue(w.app_combo.hasFocus())
        w.focus_app_search()
        w.cancel_button.click()
        self.assertFalse(w.editor.isVisible())
        def customize(dialog):
            w.theme.apply({"Accent":"#22aa88"})
            return QDialog.Rejected
        with patch.object(QDialog,"exec",customize):
            w.customize()
        self.assertNotIn("#22aa88",app.styleSheet())
        w.theme.apply({"Accent":"#22aa88"})
        button=QPushButton()
        button.setStyleSheet("color:#ff9100;")
        button.ensurePolished()
        self.assertIn("#22aa88",button.styleSheet())
        button.close()
        w.theme.apply(DEFAULTS)

    def test_migration_preserves_references(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"db"
            s=Store(path)
            s.save(Shortcut("muted",SYSTEM,(112,),"Muted",muted=True))
            s.save(Shortcut("ref",SYSTEM,(-3,120),"Reference","Improper format",muted=True,enabled=False))
            s.save_colors({"Accent":"#22aa88"})
            s.close()
            s=Store(path)
            try:
                muted=next(x for x in s.shortcuts() if x.id=="muted")
                self.assertFalse(muted.enabled or muted.muted)
                refs=s.shortcuts(include_references=True)
                self.assertTrue(next(x for x in refs if x.id=="ref").reference_only)
                self.assertEqual(s.get_colors(),{"Accent":"#22aa88"})
            finally:
                s.close()
