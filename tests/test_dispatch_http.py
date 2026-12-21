import json
from pathlib import Path
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from open_dispatch import local_chat,Halt


class LocalHTTP(unittest.TestCase):
    def test_local_transport(self):
        events=[]
        class Server(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                obj=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                events.append((self.path,obj))
                if obj["model"]=="redirect":
                    self.send_response(302)
                    self.send_header("Location","/forbidden")
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"model":"local-qa","choices":[{"finish_reason":"stop",
                     "message":{"content":"完成"}}],"usage":{"total_tokens":23}}).encode())
        with ThreadingHTTPServer(("127.0.0.1",0),Server) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                tag="local:"+str(server.server_port)+":"
                def run(name):return local_chat(tag+name,"hello",lambda _:None,threading.Event())
                answer,info=run("local-qa")
                self.assertEqual(info["totalTokens"],23)
                self.assertEqual(answer,"完成")
                self.assertRaises(Halt,run,"different")
                self.assertRaises(Halt,run,"redirect")
                self.assertEqual([path for path,_ in events],["/v1/chat/completions"]*3)
            finally:server.shutdown()
