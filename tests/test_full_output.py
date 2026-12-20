import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
# Isolate resources/handoff before test_goal_recovery imports them: a prior run
# from the application directory could otherwise write fake tasks into the
# user's real DualDeskData/tasks directory.
os.environ["LOCALAPPDATA"]=tempfile.mkdtemp(prefix="Selkimi-full-output-test-")
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
import flash,handoff
class FullOutput(unittest.TestCase):
    def response(self,truncated=False):
        events=[{"phase":"step_end","usage":{"outputTokens":33000}},
                {"type":"final","text":"长"*80000+"END","truncated":truncated,"reason":{"kind":"completed"}}]
        return subprocess.CompletedProcess([],0,stdout="\n".join(map(json.dumps,events)).encode())
    def test_long_reply(self):
        self.assertEqual(flash.parse(self.response())[0],"长"*80000+"END")
    def test_real_interruption(self):
        with self.assertRaises(flash.InterruptedResponse):flash.parse(self.response(True))
    def test_long_plan(self):
        title="完整标题"*90
        plan=handoff.task_plan({"goal":title,"actions":[dict(title=title,check=title,file="a.py") for i in range(9)]},["a.py"],"q",True)
        self.assertEqual(plan["goal"],title)
        self.assertEqual(len(plan["actions"]),9)
        self.assertEqual(plan["actions"][-1]["check"],title)

