"""GapGPT client: speech-to-text, order analysis (LLM) and text-to-speech.

All endpoints are OpenAI-compatible under {base_url} (https://api.gapgpt.ir/v1).
Stdlib only, so it runs on the older Python that ships with Issabel.
"""
import json
import os
import urllib.error
import urllib.request
import uuid


class GapGPTError(Exception):
    pass


SYSTEM_PROMPT = (
    "You analyse a customer's spoken order (Persian speech transcript) for a call-centre. "
    "Reply with ONE JSON object only, no other text, with these keys: "
    '"clear" (true if the transcript describes a concrete order/request, false if it is empty, '
    "noise, a greeting only, or too vague to act on), "
    '"title" (a short Persian order title, max 8 words, empty if not clear), '
    '"summary" (one or two Persian sentences, empty if not clear), '
    '"items" (list of strings, may be empty), '
    '"amount" (number if the customer states a total price, otherwise null).'
)


def parse_analysis(raw):
    """Turn the model's reply into a safe dict. Never raises: bad output => not clear."""
    result = {"clear": False, "title": "", "summary": "", "items": [], "amount": None}
    if not isinstance(raw, str):
        return result
    text = raw.strip()
    if text.startswith("```"):  # strip a markdown fence if the model added one
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        return result
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return result
    if not isinstance(data, dict):
        return result
    title = str(data.get("title") or "").strip()
    result["title"] = title[:120]
    result["summary"] = str(data.get("summary") or "").strip()[:1000]
    items = data.get("items")
    result["items"] = [str(i) for i in items][:50] if isinstance(items, list) else []
    amount = data.get("amount")
    if isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount >= 0:
        result["amount"] = amount
    # clear only if the model says so AND it produced a usable title
    result["clear"] = bool(data.get("clear")) and bool(title)
    return result


class GapGPTClient:
    def __init__(self, base_url, api_key, stt_model="gapgpt/whisper-1", llm_model="gpt-6-luna",
                 tts_model="gpt-4o-mini-tts", tts_voice="alloy", timeout=60):
        self.base = base_url.rstrip("/")
        self.key = api_key
        self.stt_model = stt_model
        self.llm_model = llm_model
        self.tts_model = tts_model
        self.tts_voice = tts_voice
        self.timeout = timeout

    @classmethod
    def from_config(cls, cfg):
        g = cfg["gapgpt"]
        return cls(g["base_url"], g["api_key"], g.get("stt_model", "gapgpt/whisper-1"),
                   g.get("llm_model", "gpt-6-luna"), g.get("tts_model", "gpt-4o-mini-tts"),
                   g.get("tts_voice", "alloy"))

    def _open(self, req):
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            raise GapGPTError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise GapGPTError("network error: %s" % e)

    def transcribe(self, audio_path, language="fa"):
        """Speech-to-text. Returns the transcript string (may be empty)."""
        boundary = uuid.uuid4().hex
        with open(audio_path, "rb") as f:
            audio = f.read()
        parts = []
        for name, value in (("model", self.stt_model), ("language", language)):
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                          % (boundary, name, value)).encode("utf-8"))
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\n"
                      "Content-Type: application/octet-stream\r\n\r\n"
                      % (boundary, os.path.basename(audio_path))).encode("utf-8"))
        parts.append(audio)
        parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
        req = urllib.request.Request(self.base + "/audio/transcriptions", data=b"".join(parts),
                                     method="POST", headers={
            "Authorization": "Bearer " + self.key,
            "Content-Type": "multipart/form-data; boundary=" + boundary})
        data = json.loads(self._open(req).decode("utf-8"))
        return (data.get("text") or "").strip()

    def analyze_order(self, transcript):
        """LLM analysis. Returns the dict from parse_analysis (clear=False on any bad output)."""
        if not transcript or len(transcript.strip()) < 3:
            return parse_analysis("")
        body = json.dumps({
            "model": self.llm_model,
            "temperature": 0,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": transcript}],
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.base + "/chat/completions", data=body, method="POST",
                                     headers={"Authorization": "Bearer " + self.key,
                                              "Content-Type": "application/json"})
        data = json.loads(self._open(req).decode("utf-8"))
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise GapGPTError("unexpected LLM response shape")
        return parse_analysis(content)

    def synthesize(self, text, out_path):
        """Text-to-speech. Writes the mp3 returned by the API to out_path."""
        body = json.dumps({"model": self.tts_model, "voice": self.tts_voice, "input": text},
                          ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.base + "/audio/speech", data=body, method="POST",
                                     headers={"Authorization": "Bearer " + self.key,
                                              "Content-Type": "application/json"})
        audio = self._open(req)
        if not audio:
            raise GapGPTError("empty TTS response")
        with open(out_path, "wb") as f:
            f.write(audio)
        return out_path
