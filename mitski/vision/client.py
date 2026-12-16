import asyncio
import re
import time

import aiohttp

from mitski.core import logs
from mitski.llm.client import drop_unfinished

log = logs.get("vision")

NOT_SUPPORTED = re.compile(
    r"image input is not supported|mmproj|multimodal|vision.*not|not.*vision|does not support image", re.I
)
TIMEOUT = aiohttp.ClientTimeout(total=120)
SHARED_TIMEOUT = aiohttp.ClientTimeout(total=45)


class VisionUnsupported(RuntimeError):
    pass


class VisionClient:
    def __init__(self, app):
        cfg = app.cfg
        self.app = app
        self.url = str(cfg.VISION_URL or "").rstrip("/") or cfg.llm_url
        self.same_server = self.url == cfg.llm_url
        self.model = str(cfg.VISION_MODEL or "").strip() or (str(cfg.LLM_MODEL or "") if self.same_server else "")
        self.key = cfg.VISION_KEY or (cfg.get("LLM_KEY") if self.same_server else "")
        self.lock = app.gpu if self.same_server else asyncio.Semaphore(2)
        self.timeout = SHARED_TIMEOUT if self.same_server else TIMEOUT
        self.extra = {}

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    async def supports_images(self):
        try:
            async with self.app.http.get(f"{self.url}/props", timeout=aiohttp.ClientTimeout(total=5)) as r:
                if r.status != 200:
                    return True
                modalities = (await r.json(content_type=None)).get("modalities") or {}
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return True
        return "vision" not in modalities or bool(modalities["vision"])

    def _payload(self, prompt, image_b64, max_tokens):
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                    ],
                }
            ],
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        if self.same_server:
            payload.update(self.extra)
        if self.model:
            payload["model"] = self.model
        return payload

    async def describe(self, prompt, image_b64, max_tokens=None):
        max_tokens = max_tokens or self.app.cfg.VISION_TOKENS
        payload = self._payload(prompt, image_b64, max_tokens)
        shared = self.same_server
        behind = self.lock.holder_job if shared and self.lock.locked() else ""
        start = time.monotonic()
        async with self.lock:
            sent = time.monotonic()
            slot = None
            if shared:
                self.lock.holder_job = "vision"
                slot = self.app.llm.claim_slot(payload.get("id_slot"), True)
                if slot is not None:
                    payload["id_slot"] = slot
            try:
                status, body, data = await self._post(payload)
                if status == 400 and shared and self.extra:
                    log.info("server refused %s, going without them: %s", sorted(self.extra), body[:200])
                    for k in self.extra:
                        payload.pop(k, None)
                    self.extra = {}
                    status, body, data = await self._post(payload)
            finally:
                if shared:
                    self.app.llm.free_slot(slot)
                    self.lock.holder_job = ""
        if shared:
            usage = (data or {}).get("usage") or {}
            timings = {"prompt_n": usage.get("prompt_tokens") or 0, "predicted_n": usage.get("completion_tokens") or 0}
            self.app.llm.gpu_use.add(
                "vision", sent - start, time.monotonic() - sent, {"timings": timings}, False, behind
            )
        if status != 200:
            if status in (400, 404, 415, 422, 500, 501) and NOT_SUPPORTED.search(body):
                raise VisionUnsupported(body.strip()[:120])
            raise RuntimeError(f"vision server {status}: {body}")
        choice = (data.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content") or ""
        if choice.get("finish_reason") == "length":
            log.info("a description ran into VISION_TOKENS (%d), keeping its whole sentences", max_tokens)
            text = drop_unfinished(text)
        logs.trace(
            log, f"looking at an image | {time.monotonic() - sent:.1f}s", prompt=prompt, answer=text or "(nothing)"
        )
        return text

    async def _post(self, payload):
        url = f"{self.url}/v1/chat/completions"
        async with self.app.http.post(url, json=payload, headers=self.headers, timeout=self.timeout) as r:
            if r.status == 200:
                return 200, "", await r.json(content_type=None)
            return r.status, (await r.text())[:300], {}
