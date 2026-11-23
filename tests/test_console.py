import importlib.util,pathlib,subprocess,sys,tempfile,time,unittest
from sli.store import Store
spec=importlib.util.spec_from_file_location('sli_foreground_console',pathlib.Path(__file__).resolve().parents[1]/'console.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(self.tmp.name)
        sleeper=[sys.executable,'-c','import time;time.sleep(60)']
        self.session=mod.Session(self.s,sleeper,sleeper)
    def tearDown(self):
        self.session.stop('Test cleanup');self.s.db.close();self.tmp.cleanup()
    def test_stop_terminates_both_owned_processes_and_pauses(self):
        self.session.start(1);self.session.worker=self.session.launch(self.session.worker_command,'foreground-worker')
        processes=[self.session.model,self.session.worker]
        self.session.stop('Operator stop')
        self.assertTrue(all(p.poll() is not None for p in processes))
        self.assertEqual(self.s.db.execute("select value from controls where key='pause'").fetchone()[0],'1')
    def test_explicit_allowance_releases_processes(self):
        self.session.start(1);self.session.worker=self.session.launch(self.session.worker_command,'foreground-worker')
        processes=[self.session.model,self.session.worker];self.session.started-=61
        self.session.poll()
        self.assertTrue(all(p.poll() is not None for p in processes))
        self.assertIsNone(self.session.model)
    def test_backend_exit_stops_session_instead_of_retrying(self):
        self.session.model_command=[sys.executable,'-c','raise SystemExit(7)']
        self.session.start(1);self.session.model.wait(timeout=5);self.session.poll()
        self.assertIsNone(self.session.model);self.assertIsNone(self.session.worker)
        r=self.s.db.execute("select body from records where kind='console_stop'").fetchone()
        self.assertIn('code 7',r[0])
    def test_invalid_allowance_never_launches_model(self):
        for value in (-1,0,float('inf'),float('nan')):
            with self.assertRaises(ValueError):self.session.start(value)
        self.assertIsNone(self.session.model)
    def test_forced_console_death_terminates_owned_backend(self):
        import os,signal
        pidfile=pathlib.Path(self.tmp.name)/'backend.pid'
        program="import sys,time;sys.path.insert(0,sys.argv[1]);from console import Session;from sli.store import Store;from pathlib import Path;s=Session(Store(sys.argv[2]),[sys.executable,'-c','import time;time.sleep(60)']);s.start(1);Path(sys.argv[3]).write_text(str(s.model.pid));time.sleep(60)"
        owner=subprocess.Popen([sys.executable,'-c',program,str(pathlib.Path(__file__).resolve().parents[1]),self.tmp.name,str(pidfile)],stdout=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if pidfile.exists():break
                time.sleep(.02)
            self.assertTrue(pidfile.exists())
            backend=int(pidfile.read_text());owner.kill();owner.wait(timeout=5)
            for _ in range(50):
                state=pathlib.Path('/proc')/str(backend)/'stat'
                if not state.exists() or state.read_text().split()[2]=='Z':break
                time.sleep(.02)
            else:self.fail('Backend survived forced controller termination')
        finally:
            if owner.poll() is None:owner.kill();owner.wait()
