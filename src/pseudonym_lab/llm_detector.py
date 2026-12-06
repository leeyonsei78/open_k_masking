from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .detectors import Detector
from .schema import DetectedSpan, Document


SUPPORTED_LABELS = frozenset(
    {
        "PERSON",
        "PHONE",
        "EMAIL",
        "DATE",
        "PATIENT_ID",
        "RESIDENT_ID",
        "ACCOUNT_NUMBER",
        "BIRTH_DATE",
        "ADDRESS",
        "HOSPITAL",
        "LOCATION",
        "OCCUPATION",
        "DISEASE",
        "EVENT",
    }
)


def build_prompt(
    text: str,
    allowed_labels: Iterable[str] = SUPPORTED_LABELS,
    *,
    include_context: bool = True,
) -> str:
    labels = ", ".join(sorted(set(allowed_labels)))
    if include_context:
        instruction = (
            "직접식별자뿐 아니라 날짜, 장소, 직업, 병원, 질환, 사건처럼 "
            "문맥상 식별위험이 있는 항목도 포함한다."
        )
    else:
        instruction = (
            "문맥상 준식별자는 무시하고 이름, 연락처, 이메일, 환자번호, "
            "주소, 생년월일, 주민번호, 계좌번호처럼 직접식별자만 찾는다."
        )
    return f"""다음 한국어 비정형 임상 텍스트에서 개인정보 또는 재식별에 사용될 수 있는
개체를 찾아라. {instruction}

허용 label은 다음뿐이다: {labels}

원문에 실제로 존재하는 정확한 문자열만 반환하라. 가명이나 설명을 만들지 말라.
반환 형식은 반드시 JSON 객체 하나이며, 다른 설명·Markdown·코드블록은 쓰지 말라.

{{"entities": [{{"label": "PERSON", "text": "원문에 있는 문자열"}}]}}

텍스트:
{text}
"""


def _decode_json_object(raw_output: str) -> Any:
    """Decode the first JSON object/array from a possibly noisy model output."""

    cleaned = raw_output.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    decoder = json.JSONDecoder()
    for index, character in enumerate(cleaned):
        if character not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned[index:])
            return value
        except json.JSONDecodeError:
            continue
    raise ValueError("No JSON object or array found in model output")


def parse_entity_records(
    raw_output: str,
    allowed_labels: Iterable[str] = SUPPORTED_LABELS,
) -> tuple[dict[str, str], ...]:
    """Parse and validate model records without trusting model offsets."""

    allowed = {label.upper() for label in allowed_labels}
    payload = _decode_json_object(raw_output)
    records = payload.get("entities", []) if isinstance(payload, Mapping) else payload
    if not isinstance(records, list):
        raise ValueError("JSON payload must contain an 'entities' list")

    parsed: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for record in records:
        if not isinstance(record, Mapping):
            continue
        label = str(record.get("label", "")).strip().upper()
        value = str(record.get("text", record.get("value", ""))).strip()
        if not label or not value or label not in allowed:
            continue
        key = (label, value)
        if key not in seen:
            parsed.append({"label": label, "text": value})
            seen.add(key)
    return tuple(parsed)


def align_entity_records(
    text: str,
    records: Sequence[Mapping[str, str]],
    detector_name: str = "qwen-local",
) -> tuple[DetectedSpan, ...]:
    """Align model-returned strings to exact source offsets.

    The model is never trusted to invent character offsets. If it returns a
    string that does not occur verbatim in the source, the record is omitted
    and can be sent to a fail-closed review queue later.
    """

    used: set[tuple[int, int]] = set()
    spans: list[DetectedSpan] = []
    for record in records:
        value = record["text"]
        label = record["label"]
        for match in re.finditer(re.escape(value), text):
            location = (match.start(), match.end())
            if location in used:
                continue
            used.add(location)
            spans.append(
                DetectedSpan(
                    label=label,
                    start=match.start(),
                    end=match.end(),
                    text=value,
                    detector=detector_name,
                    confidence=1.0,
                )
            )
            break
    return tuple(sorted(spans, key=lambda span: (span.start, span.end)))


class QwenLocalDetector(Detector):
    """Local Qwen instruction model used only as a detector/risk classifier.

    The class imports torch/transformers lazily so the deterministic baseline
    remains runnable without downloading a model. It returns source-aligned
    spans; pseudonym generation stays in ``PseudonymVault``.
    """

    name = "qwen-local"

    def __init__(
        self,
        model_name: str = "Qwen/Qwen2.5-3B-Instruct",
        *,
        max_new_tokens: int = 512,
        load_in_4bit: bool = False,
        device_map: str | None = "auto",
    ) -> None:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as error:
            raise RuntimeError(
                "Install local dependencies with: pip install -e \".[local]\""
            ) from error

        self.model_name = model_name
        self.max_new_tokens = max_new_tokens
        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)

        model_kwargs: dict[str, Any] = {}
        if device_map is not None:
            model_kwargs["device_map"] = device_map
        model_kwargs["torch_dtype"] = (
            torch.float16 if torch.cuda.is_available() else torch.float32
        )
        if load_in_4bit:
            if not torch.cuda.is_available():
                raise RuntimeError("4-bit loading requires a CUDA-enabled torch build")
            from transformers import BitsAndBytesConfig

            model_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
            )

        self.model = AutoModelForCausalLM.from_pretrained(model_name, **model_kwargs)
        self.last_raw_output = ""

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        messages = [
            {
                "role": "system",
                "content": "You extract source-aligned privacy-risk entities. Output JSON only.",
            },
            {"role": "user", "content": build_prompt(document.text)},
        ]
        inputs = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
        )
        device = next(self.model.parameters()).device
        inputs = inputs.to(device)
        with self._torch.inference_mode():
            generated = self.model.generate(
                inputs,
                do_sample=False,
                max_new_tokens=self.max_new_tokens,
            )
        new_tokens = generated[0, inputs.shape[-1] :]
        self.last_raw_output = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
        records = parse_entity_records(self.last_raw_output)
        return align_entity_records(document.text, records, self.name)
