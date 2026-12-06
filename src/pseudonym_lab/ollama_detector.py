from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .detectors import Detector
from .llm_detector import (
    SUPPORTED_LABELS,
    align_entity_records,
    build_prompt,
    parse_entity_records,
)
from .schema import DetectedSpan, Document


class OllamaDetector(Detector):
    """Detector backed by a locally running Ollama model.

    The API is accessed through localhost only. The model returns candidate
    source strings; offsets are aligned locally and pseudonyms are generated
    by the deterministic vault.
    """

    name = "ollama"

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 180.0,
        temperature: float = 0.0,
        seed: int = 20261205,
        allowed_labels: Iterable[str] = SUPPORTED_LABELS,
        prompt_mode: str = "context",
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.temperature = temperature
        self.seed = seed
        self.allowed_labels = tuple(sorted(set(allowed_labels)))
        if prompt_mode not in {"context", "blind"}:
            raise ValueError("prompt_mode must be 'context' or 'blind'")
        self.prompt_mode = prompt_mode
        self.last_raw_output = ""

    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama returned HTTP {error.code} for model {self.model}: {body}"
            ) from error
        except URLError as error:
            raise RuntimeError(
                "Ollama is not reachable at "
                f"{self.base_url}. Start it with `ollama serve`."
            ) from error

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        system = (
            "You extract privacy-risk entities from Korean text. "
            "Return JSON only. Never create replacement values."
        )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": build_prompt(
                        document.text,
                        self.allowed_labels,
                        include_context=self.prompt_mode == "context",
                    ),
                },
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": self.temperature,
                "seed": self.seed,
            },
        }
        response = self._request(payload)
        try:
            self.last_raw_output = response["message"]["content"]
        except (KeyError, TypeError) as error:
            raise RuntimeError(f"Unexpected Ollama response: {response}") from error
        records = parse_entity_records(self.last_raw_output, self.allowed_labels)
        return align_entity_records(document.text, records, f"ollama:{self.model}")
