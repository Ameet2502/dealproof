"""Talks to any AI model with an OpenAI-style address: Gemini, Groq, OpenAI,
OpenRouter, Mistral, or your own machine through Ollama. Switch by editing .env."""
import json
import re
import threading
import time

import httpx

from .config import env


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, providers, rpm=10, timeout=120, transport=None):
        self.providers, self.gap = providers, 60 / max(rpm, 1)
        self.client = httpx.Client(timeout=timeout, transport=transport)
        self.lock, self.next_at = threading.Lock(), 0.0
        self.calls = self.tokens = 0

    @property
    def name(self):
        return self.providers[0]["model"]

    def _wait(self):
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_at)
            self.next_at = start + self.gap
        time.sleep(max(0, start - now))

    def json(self, system, user, tries=4):
        """Ask for JSON. Tries each provider in turn, backing off when rate limited."""
        problem = "no provider"
        for p in self.providers:
            for attempt in range(tries):
                self._wait()
                try:
                    r = self.client.post(
                        p["base_url"].rstrip("/") + "/chat/completions",
                        headers={"Authorization": f"Bearer {p['key']}"} if p["key"] else {},
                        json={"model": p["model"], "temperature": 0,
                              "messages": [{"role": "system", "content": system},
                                           {"role": "user", "content": user}],
                              "response_format": {"type": "json_object"}})
                except httpx.HTTPError as exc:
                    problem = f"{p['model']}: {type(exc).__name__}"
                    time.sleep(min(2 ** attempt, 20))
                    continue
                if r.status_code == 429 or r.status_code >= 500:
                    problem = f"{p['model']}: HTTP {r.status_code}"
                    try:
                        pause = float(r.headers.get("retry-after", ""))
                    except ValueError:
                        pause = 2 ** (attempt + 1)
                    time.sleep(min(pause, 60))
                    continue
                if r.status_code != 200:
                    problem = f"{p['model']}: HTTP {r.status_code}"
                    break  # wrong key or model name: retrying won't help
                try:
                    body = r.json()
                    self.calls += 1
                    self.tokens += (body.get("usage") or {}).get("total_tokens", 0)
                    return parse(body["choices"][0]["message"]["content"])
                except (ValueError, KeyError, IndexError, TypeError):
                    problem = f"{p['model']}: reply was not valid JSON"
        raise LLMError(problem)


def rows(reply, key, kind=dict):
    """A list from an AI reply, whatever shape the model sent."""
    found = reply.get(key)
    return [x for x in found if isinstance(x, kind)] if isinstance(found, list) else []


def parse(text):
    text = re.sub(r"^\s*```(?:json)?|```\s*$", "", (text or "").strip())
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0:
            raise ValueError("no JSON")
        out = json.loads(text[start:end + 1])
    if not isinstance(out, dict):
        raise ValueError("expected an object")
    return out


def from_env():
    """None when no model is set: the app then runs on built-in rules only."""
    providers = []
    for prefix in ("LLM", "LLM2", "LLM3"):
        hosted = env(f"{prefix}_BASE_URL").startswith("https://")  # needs a key. A model on your own machine does not
        if env(f"{prefix}_MODEL") and env(f"{prefix}_BASE_URL") and (env(f"{prefix}_API_KEY") or not hosted):
            providers.append({"base_url": env(f"{prefix}_BASE_URL"), "model": env(f"{prefix}_MODEL"),
                              "key": env(f"{prefix}_API_KEY")})
    return LLM(providers, rpm=int(env("LLM_RPM", "10"))) if providers else None
