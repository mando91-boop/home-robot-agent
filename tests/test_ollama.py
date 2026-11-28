"""OllamaLLM against a stub HTTP server that answers like Ollama's /api/chat."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from home_robot_agent.llm.base import LLMError, ToolCall
from home_robot_agent.llm.ollama import OllamaLLM


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers["Content-Length"])
        self.server.requests.append((self.path, json.loads(self.rfile.read(length))))
        body = json.dumps(self.server.reply).encode("utf-8")
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class OllamaTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), _Handler)
        self.server.requests = []
        self.server.reply = {}
        self.server.status = 200
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.llm = OllamaLLM("test-model", host=f"http://127.0.0.1:{self.server.server_port}", timeout=5)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_sends_messages_and_tools_and_reads_tool_calls(self):
        self.server.reply = {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"function": {"name": "goto_zone", "arguments": {"zone": "kitchen"}}},
                    {"function": {"name": "say", "arguments": '{"text": "hello"}'}},
                ],
            }
        }
        messages = [{"role": "user", "content": "go"}]
        tools = [{"type": "function", "function": {"name": "goto_zone"}}]
        turn = self.llm.chat(messages, tools)

        self.assertEqual(
            turn.tool_calls,
            (ToolCall("goto_zone", {"zone": "kitchen"}), ToolCall("say", {"text": "hello"})),
        )
        path, sent = self.server.requests[0]
        self.assertEqual(path, "/api/chat")
        self.assertEqual(sent["model"], "test-model")
        self.assertEqual(sent["messages"], messages)
        self.assertEqual(sent["tools"], tools)
        self.assertIs(sent["stream"], False)

    def test_plain_answer_has_no_tool_calls(self):
        self.server.reply = {"message": {"role": "assistant", "content": "All done."}}
        turn = self.llm.chat([], [])
        self.assertEqual(turn.content, "All done.")
        self.assertEqual(turn.tool_calls, ())

    def test_http_error_becomes_llm_error(self):
        self.server.status = 404
        self.server.reply = {"error": "model 'test-model' not found"}
        with self.assertRaises(LLMError) as raised:
            self.llm.chat([], [])
        self.assertIn("not found", str(raised.exception))

    def test_unreachable_server_becomes_llm_error(self):
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaises(LLMError):
            self.llm.chat([], [])
        self.server = HTTPServer(("127.0.0.1", 0), _Handler)  # so tearDown has something to close
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


if __name__ == "__main__":
    unittest.main()
