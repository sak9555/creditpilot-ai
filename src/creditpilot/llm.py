"""Local model client (Ollama, standard library only). Default for the project: open-weight models, no data leaves the machine.
Install Ollama, then e.g.  ollama pull qwen2.5:3b   (fits 8 GB RAM)."""
import json, urllib.request


class OllamaClient:
    hosted = False
    needs_nudge = True  # small local models sometimes stop early

    def __init__(self, model="qwen2.5:3b", host="http://localhost:11434", timeout=240):
        self.model, self.host, self.timeout, self.total_tokens = model, host.rstrip("/"), timeout, 0

    def chat(self, messages, tools):
        body = {"model": self.model, "messages": messages, "tools": tools, "stream": False, "options": {"temperature": 0}}
        req = urllib.request.Request(self.host + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            d = json.loads(r.read().decode())
        self.total_tokens += d.get("prompt_eval_count", 0) + d.get("eval_count", 0)
        return d["message"]
