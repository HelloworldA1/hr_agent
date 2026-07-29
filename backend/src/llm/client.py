import base64
import os
import time
from pathlib import Path

from openai import OpenAI

from src.utils.config_loader import load_config, LLMConfig
from src.utils.logger import get_logger

log = get_logger("llm")


class LLMClient:
    """LLM 客户端 — 使用 OpenAI 兼容接口（支持中转站）"""

    REQUEST_TIMEOUT = 180.0

    def __init__(self, config: LLMConfig = None):
        if config is None:
            config = load_config().llm
        self.config = config

        self._client = OpenAI(
            api_key=os.getenv("LLM_API_KEY"),
            base_url=os.getenv("LLM_BASE_URL"),
            timeout=self.REQUEST_TIMEOUT,
        )

    def chat(self, prompt: str, system: str = None) -> str:
        for attempt in range(self.config.max_retries):
            try:
                return self._chat_once(prompt, system)
            except Exception as e:
                if attempt == self.config.max_retries - 1:
                    raise
                wait = 2 ** attempt
                log.warning("llm_retry", attempt=attempt + 1, error=str(e), wait=wait)
                time.sleep(wait)

    def analyze_image(self, image_path: str, prompt: str, system: str = None, model: str | None = None) -> str:
        image_data = self._encode_image(image_path)
        media_type = "image/png" if image_path.endswith(".png") else "image/jpeg"

        for attempt in range(self.config.max_retries):
            try:
                return self._analyze_image_once(image_data, media_type, prompt, system, model)
            except Exception as e:
                if attempt == self.config.max_retries - 1:
                    raise
                wait = 2 ** attempt
                log.warning("llm_retry", attempt=attempt + 1, error=str(e), wait=wait)
                time.sleep(wait)

    def _chat_once(self, prompt: str, system: str = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = self._client.chat.completions.create(
            model=self.config.model,
            temperature=self.config.temperature,
            messages=messages,
        )
        return resp.choices[0].message.content

    def _analyze_image_once(
        self, image_data: str, media_type: str, prompt: str, system: str = None,
        model: str | None = None,
    ) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{media_type};base64,{image_data}"
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        )

        resp = self._client.chat.completions.create(
            model=model or self.config.vision_model,
            temperature=self.config.temperature,
            messages=messages,
        )
        return resp.choices[0].message.content

    def _encode_image(self, image_path: str) -> str:
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
