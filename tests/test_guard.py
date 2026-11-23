import unittest
from sli.guard import Guard
class GuardTests(unittest.TestCase):
    def test_progress_does_not_extend_wall_time_lease(self):
        g=Guard(idle=10,stall=20,lease=60)
        for now in (0,15,30,45):self.assertIsNone(g.observe(now,True,True,now))
        self.assertIn('lease',g.observe(60,True,True,60))
    def test_input_or_gpu_activity_cannot_hide_no_completed_work(self):
        g=Guard(stall=20)
        self.assertIsNone(g.observe(0,True,True,17))
        self.assertIn('deadline',g.observe(20,True,True,17))
    def test_idle_server_is_released_and_new_lease_resets(self):
        g=Guard(idle=10)
        g.observe(0,True,False,1)
        self.assertIn('No active',g.observe(10,True,False,1))
        self.assertIsNone(g.observe(11,False,False,1))
        self.assertIsNone(g.observe(20,True,True,2))
    def test_tool_completion_resets_stall_deadline(self):
        g=Guard(stall=20)
        g.observe(0,True,True,1)
        self.assertIsNone(g.observe(19,True,True,2))
        self.assertIsNone(g.observe(30,True,True,2))
        self.assertIn('deadline',g.observe(39,True,True,2))
    def test_server_restarts_do_not_renew_compute_allowance(self):
        g=Guard(lease=30)
        g.observe(0,True,True,1)
        g.observe(10,False,False,1)
        g.observe(20,True,True,2)
        g.observe(30,False,False,2)
        g.observe(40,True,True,3)
        self.assertIn('lease',g.observe(50,True,True,4))
