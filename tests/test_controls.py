import tempfile
import unittest
from pathlib import Path
from shortcutmaster.storage import Store,Shortcut,SYSTEM

class ControlsTests(unittest.TestCase):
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
