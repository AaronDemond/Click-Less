import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
import sqlite3
from unittest.mock import Mock

from shortcutmaster.storage import Application, Shortcut, Store, SYSTEM
from shortcutmaster.trainer import Foreground, Trainer
from shortcutmaster.usage import UsageMatcher

class FakeRandom:
    def __init__(self,value=0): self.value=value
    def choices(self,values,weights,k): return values[:k]
    def random(self): return self.value

class TrainerTests(unittest.TestCase):
    def test_usage_sequences_stay_in_one_app_and_support_aliases(self):
        app = replace(self.app, aliases=('alias.exe',))
        sequence = Shortcut('seq','editor',(-1,97,98),'Sequence',enabled=False)
        system = Shortcut('sys',SYSTEM,(66,),'B',enabled=False)
        matcher = UsageMatcher([sequence,system],{app.id:app})
        fg = Foreground('alias.exe',123)
        self.assertEqual(matcher.match((65,),fg,lambda:'a'),set())
        self.assertEqual(matcher.match((66,),Foreground('else.exe',456),lambda:'b'),{'sys'})
        self.assertEqual(matcher.match((66,),fg,lambda:'b'),{'sys'})
        matcher.match((65,),fg,lambda:'a')
        self.assertEqual(matcher.match((66,),fg,lambda:'b'),{'sys','seq'})

    def setUp(self):
        self.now=0.0
        self.trainer=Trainer(clock=lambda:self.now,rng=FakeRandom(),own_pid=999)
        self.app=Application('editor','Editor',r'C:\Apps\Editor.exe')
        self.apps={self.app.id:self.app, SYSTEM:Application(SYSTEM,'System Wide')}
        self.shortcut=Shortcut('s','editor',(17,83),'Save')
        self.fg=Foreground(self.app.executable,123)
        self.trainer.tick(self.fg,[self.shortcut],self.apps)
    def prompt(self,shortcut=None,foreground=None):
        self.now=15
        return self.trainer.tick(foreground or self.fg,[shortcut or self.shortcut],self.apps)
    def test_eligible_application_prompts(self):
        self.assertEqual(self.prompt().shortcut,self.shortcut)
    def test_automatic_practice_uses_priority(self):
        rows=[replace(self.shortcut,priority=5),
              replace(self.shortcut,id='other',priority=10)]
        self.trainer.rng.choices=Mock(return_value=rows[1:])
        self.now=15
        self.assertEqual(self.trainer.tick(self.fg,rows,self.apps).shortcut,rows[1])
        self.trainer.rng.choices.assert_called_once_with(rows,weights=[1,3.25],k=1)
    def test_training_weights_repeats_and_skip(self):
        low=replace(self.shortcut,priority=5)
        high=replace(self.shortcut,id='other',priority=10)
        rows=[low,high]
        choose=self.trainer.choose_training_shortcut
        draw=self.trainer.rng.choices=Mock(return_value=[low])
        choose(rows)
        draw.assert_called_with(rows,weights=[1,3.25],k=1)
        choose(rows,high.id)
        draw.assert_called_with(rows,weights=[1,2.25],k=1)
        choose(rows,high.id,skipped=True)
        draw.assert_called_with(rows,weights=[1,0],k=1)
        equal=[low,replace(high,priority=low.priority)]
        choose(equal,low.id)
        draw.assert_called_with(equal,weights=[0,1],k=1)
        self.assertEqual(choose([high],high.id),high)
    def test_matching_chord_counts_once(self):
        self.prompt(); self.now=20
        self.assertEqual(self.trainer.key_pressed((83,17),self.fg),'s')
        self.assertIsNone(self.trainer.key_pressed((17,83),self.fg))
    def test_wrong_chord_does_not_count(self):
        self.prompt(); self.assertIsNone(self.trainer.key_pressed((17,67),self.fg))
    def test_extra_modifier_does_not_count(self):
        self.prompt(); self.assertIsNone(self.trainer.key_pressed((17,16,83),self.fg))
    def test_wrong_app_does_not_count(self):
        self.prompt(); self.assertIsNone(self.trainer.key_pressed((17,83),Foreground('other.exe',321)))
    def test_app_itself_does_not_count(self):
        self.prompt(); self.assertIsNone(self.trainer.key_pressed((17,83),Foreground(self.app.executable,999)))
    def test_expiry_at_30_seconds(self):
        self.prompt(); self.now=45
        self.assertIsNone(self.trainer.key_pressed((17,83),self.fg)); self.assertIsNone(self.trainer.pending)
    def test_pre_prompt_events_do_not_count(self):
        self.prompt(); self.assertIsNone(self.trainer.key_pressed((17,83),self.fg,observed_at=14.9))
    def test_disabled_muted_and_zero_never_prompt(self):
        for changes in ({'enabled':False},{'muted':True}):
            with self.subTest(changes=changes):
                self.setUp(); self.assertIsNone(self.prompt(replace(self.shortcut,**changes)))
    def test_chance_per_interval(self):
        self.trainer.rng=FakeRandom(.6)
        self.assertIsNone(self.prompt())
        self.trainer.settings["chance"]=.8
        self.now=315
        self.assertIsNotNone(self.trainer.tick(self.fg,[self.shortcut],self.apps))
    def test_foreground_change_cancels(self):
        self.prompt(); self.now=16
        self.trainer.tick(Foreground('other.exe',321),[self.shortcut],self.apps)
        self.assertIsNone(self.trainer.pending)
    def test_deleted_or_muted_pending_cancels(self):
        self.prompt(); self.now=16
        self.trainer.tick(self.fg,[replace(self.shortcut,muted=True)],self.apps)
        self.assertIsNone(self.trainer.pending)
    def test_idle_does_not_prompt(self):
        self.assertIsNone(self.prompt(foreground=replace(self.fg,idle_seconds=61)))
    def test_next_interval(self):
        self.prompt(); self.now=20; self.trainer.key_pressed((17,83),self.fg)
        self.now=314; self.assertIsNone(self.trainer.tick(self.fg,[self.shortcut],self.apps))
        self.now=315; self.assertIsNotNone(self.trainer.tick(self.fg,[self.shortcut],self.apps))
    def test_paused_does_not_prompt(self):
        self.trainer.paused=True; self.assertIsNone(self.prompt())
    def test_system_wide_applies_to_other_apps(self):
        self.assertIsNotNone(self.prompt(replace(self.shortcut,app_id=SYSTEM)))
    def test_app_must_be_stable_for_five_seconds(self):
        self.trainer.settings["interval"]=5/60
        self.now=15
        other=Foreground('other.exe',321)
        self.assertIsNone(self.trainer.tick(other,[replace(self.shortcut,app_id=SYSTEM)],self.apps))
        self.now=20
        self.assertIsNotNone(self.trainer.tick(other,[replace(self.shortcut,app_id=SYSTEM)],self.apps))

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.path=Path(self.temp.name)/'test.sqlite3'
        self.store=Store(self.path)
    def tearDown(self):
        self.store.close(); self.temp.cleanup()
    def test_defaults_disabled_with_zero_real_uses(self):
        self.assertEqual(len(self.store.shortcuts()),5)
        self.assertTrue(all(not s.enabled and s.uses==0 for s in self.store.shortcuts()))
    def test_reset_legacy_counts_only_once(self):
        original=self.store.shortcuts()
        with self.store.db:
            self.store.db.execute("DELETE FROM metadata WHERE key='organic_usage_v1'")
            self.store.db.execute("UPDATE shortcuts SET uses=7")
        self.store.close()
        self.store=Store(self.path)
        self.assertEqual(self.store.shortcuts(),original)
        self.store.increment(original[0].id)
        self.store.close()
        self.store=Store(self.path)
        self.assertEqual(self.store.shortcuts()[0].uses,1)
    def test_priority_migration_and_restart(self):
        original=self.store.shortcuts()
        self.store.db.execute("ALTER TABLE shortcuts DROP COLUMN priority")
        self.store.close()
        self.store=Store(self.path)
        self.assertEqual(self.store.shortcuts(),original)
        self.assertTrue(all(s.priority==5 for s in original))
        updated=replace(original[0],priority=10)
        self.store.save(updated)
        self.store.close()
        self.store=Store(self.path)
        self.assertEqual(self.store.shortcuts(),[updated,*original[1:]])
    def test_invalid_priority_rejected(self):
        for value in (0,11,1.5,True):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.store.save(replace(self.store.shortcuts()[0],priority=value))
    def test_duplicates_rejected_regardless_of_key_order(self):
        first=self.store.shortcuts()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save(replace(first,id='other',keys=tuple(reversed(first.keys)),action='Other'))
    def test_exact_action_conflicts_on_add_edit_and_move(self):
        original=self.store.shortcuts()
        first,second=original[:2]
        with self.assertRaisesRegex(sqlite3.IntegrityError,'action description'):
            self.store.save(Shortcut('new',SYSTEM,(112,),f' {first.action} ','Another category'))
        with self.assertRaisesRegex(sqlite3.IntegrityError,'action description'):
            self.store.save(replace(second,action=first.action))
        self.assertEqual(self.store.shortcuts(),original)
        self.store.upsert_apps([Application('editor','Editor')])
        other=Shortcut('new','editor',(112,),first.action)
        self.store.save(other)
        with self.assertRaisesRegex(sqlite3.IntegrityError,'action description'):
            self.store.save(replace(other,app_id=SYSTEM))
        self.store.save(replace(first,category='New category'))
        self.store.save(replace(other,app_id=SYSTEM,action=first.action.lower()))
        self.assertEqual(self.store.shortcuts()[-1].action,'copy')
    def test_existing_repeated_actions_survive_upgrade(self):
        first,second=self.store.shortcuts()[:2]
        with self.store.db:
            self.store.db.execute('UPDATE shortcuts SET action=? WHERE id=?',(first.action,second.id))
        self.store.close()
        self.store=Store(self.path)
        self.store.save(replace(first,favorite=True))
        self.assertEqual(sum(s.action==first.action for s in self.store.shortcuts()),2)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save(Shortcut('new',SYSTEM,(112,),first.action))
        self.store.save(second)
        self.assertEqual(sum(s.action==first.action for s in self.store.shortcuts()),1)
    def test_same_chord_permitted_in_different_apps(self):
        self.store.upsert_apps([Application('editor','Editor','editor.exe')])
        self.store.save(replace(self.store.shortcuts()[0],id='other',app_id='editor'))
        self.assertEqual(len(self.store.shortcuts()),6)
    def test_empty_fields_rejected(self):
        for changes in ({'action':' '},{'keys':()}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.store.save(replace(self.store.shortcuts()[0],**changes))
    def test_deleting_all_defaults_is_persistent(self):
        for s in self.store.shortcuts(): self.store.delete(s.id)
        self.store.close(); self.store=Store(self.path)
        self.assertEqual(self.store.shortcuts(),[])

if __name__=='__main__': unittest.main()
