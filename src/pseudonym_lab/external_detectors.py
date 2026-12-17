"""CPU-only adapters for the approved Korean external baselines.

The adapters deliberately expose the repository's :class:`Detector` contract.
All offsets are Python ``str`` character offsets into the original document;
neither byte offsets nor token indices are returned.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .detectors import Detector
from .schema import DetectedSpan, Document


GOLD_LABELS: tuple[str, ...] = (
    "PERSON",
    "ADDRESS",
    "LOCATION",
    "HOSPITAL",
    "OCCUPATION",
    "DISEASE",
    "EVENT",
    "DATE",
    "BIRTH_DATE",
    "PHONE",
    "EMAIL",
    "RESIDENT_ID",
    "ACCOUNT_NUMBER",
    "PATIENT_ID",
)

# ``None`` means that an external label is intentionally unsupported.  The
# detector emits ``unmapped`` for such spans rather than dropping them.
EXTERNAL_LABEL_MAPS: dict[str, dict[str, str | None]] = {
    "spacy_ko_core_news_lg": {
        "DT": "DATE",
        "LC": "LOCATION",
        # The SCIE corpus has hospital names as its organization-like class.
        # This is a documented proxy, not a claim that all OG spans are hospitals.
        "OG": "HOSPITAL",
        "PS": "PERSON",
        "QT": None,
        "TI": None,
    },
    "hf_vmaca123_korean_pii_ner_v3": {
        "NAME": "PERSON",
        "ADDRESS": "ADDRESS",
        # The model card only provides ORG; in this corpus it is evaluated as
        # the hospital organization proxy.
        "ORG": "HOSPITAL",
    },
    "presidio_ko_hf": {
        "NAME": "PERSON",
        "ADDRESS": "ADDRESS",
        "ORG": "HOSPITAL",
        "PHONE_NUMBER": "PHONE",
        "RESIDENT_ID": "RESIDENT_ID",
        "EMAIL_ADDRESS": "EMAIL",
        # There is no CARD_NUMBER gold class in the 14-label SCIE universe.
        "CREDIT_CARD": None,
    },
}

SPACY_NER_LABELS = ("DT", "LC", "OG", "PS", "QT", "TI")
HF_NER_LABELS = ("NAME", "ADDRESS", "ORG")
PRESIDIO_REGEX_LABELS = (
    "PHONE_NUMBER",
    "RESIDENT_ID",
    "EMAIL_ADDRESS",
    "CREDIT_CARD",
)

# These are intentionally independent patterns, not copies of
# pseudonym_lab.detectors.RegexDetector.PATTERNS.  Their differences are
# documented in docs/external_baselines.md.
PRESIDIO_REGEX_PATTERNS: dict[str, str] = {
    "PHONE_NUMBER": (
        r"(?<!\d)01[016789](?:[ .-]?\d{3,4})(?:[ .-]?\d{4})(?!\d)"
    ),
    "RESIDENT_ID": r"(?<!\d)\d{6}[ -]?[1-4]\d{6}(?!\d)",
    "EMAIL_ADDRESS": (
        r"(?<![A-Za-z0-9])"
        r"[A-Za-z0-9][A-Za-z0-9._%+\-]*"
        r"@[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?)+"
        r"(?![A-Za-z0-9])"
    ),
    "CREDIT_CARD": r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)",
}


@dataclass(frozen=True)
class ExternalPrediction:
    """One raw external-model span before label mapping."""

    label: str
    start: int
    end: int
    confidence: float = 1.0


class OffsetAlignmentError(ValueError):
    """Raised when a model result cannot be aligned to the source string."""


def _aligned_prediction(
    document: Document,
    *,
    label: str,
    start: Any,
    end: Any,
    confidence: Any = 1.0,
) -> ExternalPrediction:
    """Validate offsets as source-string character offsets.

    spaCy and the Transformers token-classification pipeline both expose
    character offsets into the original Python string.  Checking the slice at
    the adapter boundary prevents a tokenizer's byte/token offset from leaking
    into the repository's character-offset interface.
    """

    if isinstance(start, bool) or isinstance(end, bool):
        raise OffsetAlignmentError("boolean offsets are invalid")
    try:
        start_int = int(start)
        end_int = int(end)
    except (TypeError, ValueError) as error:
        raise OffsetAlignmentError(f"non-numeric offsets: {start!r}, {end!r}") from error
    if not 0 <= start_int < end_int <= len(document.text):
        raise OffsetAlignmentError(
            f"offsets outside original text: {start_int}:{end_int} "
            f"for length {len(document.text)}"
        )
    return ExternalPrediction(
        label=str(label),
        start=start_int,
        end=end_int,
        confidence=float(confidence),
    )


class _MappedDetector(Detector):
    """Common label-mapping and diagnostics implementation."""

    label_map: Mapping[str, str | None] = {}

    def __init__(self, *, name: str) -> None:
        self.name = name
        self.unmapped_counts: Counter[str] = Counter()

    @property
    def supported_labels(self) -> frozenset[str]:
        return frozenset(
            value
            for value in self.label_map.values()
            if value is not None and value in GOLD_LABELS
        )

    def reset_diagnostics(self) -> None:
        self.unmapped_counts.clear()

    def map_external_label(self, external_label: str) -> str:
        mapped = self.label_map.get(external_label)
        if mapped is None or mapped not in GOLD_LABELS:
            self.unmapped_counts[external_label] += 1
            return "unmapped"
        return mapped

    def map_predictions(
        self,
        document: Document,
        predictions: Iterable[ExternalPrediction],
    ) -> tuple[DetectedSpan, ...]:
        mapped: list[DetectedSpan] = []
        for prediction in predictions:
            label = self.map_external_label(prediction.label)
            mapped.append(
                DetectedSpan(
                    label=label,
                    start=prediction.start,
                    end=prediction.end,
                    text=document.text[prediction.start : prediction.end],
                    detector=self.name,
                    confidence=prediction.confidence,
                )
            )
        return tuple(sorted(mapped, key=lambda span: (span.start, span.end, span.label)))


class SpacyKoreanNerDetector(_MappedDetector):
    """spaCy ``ko_core_news_lg`` NER adapter."""

    label_map = EXTERNAL_LABEL_MAPS["spacy_ko_core_news_lg"]

    def __init__(self, model_name: str = "ko_core_news_lg", *, nlp=None) -> None:
        super().__init__(name="spacy_ko_core_news_lg")
        self.model_name = model_name
        self.nlp = nlp
        self.ner_labels: tuple[str, ...] = ()

    def warmup(self) -> None:
        if self.nlp is None:
            import spacy

            spacy.require_cpu()
            self.nlp = spacy.load(self.model_name)
        self.ner_labels = tuple(self.nlp.get_pipe("ner").labels)

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        self.warmup()
        doc = self.nlp(document.text)
        raw = (
            _aligned_prediction(
                document,
                label=entity.label_,
                start=entity.start_char,
                end=entity.end_char,
                confidence=1.0,
            )
            for entity in doc.ents
        )
        return self.map_predictions(document, raw)


class HuggingFaceKoreanPiiDetector(_MappedDetector):
    """Transformers token-classification adapter with CPU inference."""

    label_map = EXTERNAL_LABEL_MAPS["hf_vmaca123_korean_pii_ner_v3"]
    DEFAULT_MODEL_ID = "vmaca123/korean-pii-ner-v3"
    DEFAULT_REVISION = "ebee0847b166f16041bffc9e1521d895d360d02e"

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        revision: str = DEFAULT_REVISION,
        *,
        pipeline_obj=None,
    ) -> None:
        super().__init__(name="hf_vmaca123_korean_pii_ner_v3")
        self.model_id = model_id
        self.revision = revision
        self.pipeline = pipeline_obj

    def warmup(self) -> None:
        if self.pipeline is not None:
            return
        from transformers import pipeline as make_pipeline

        self.pipeline = make_pipeline(
            "token-classification",
            model=self.model_id,
            tokenizer=self.model_id,
            revision=self.revision,
            aggregation_strategy="simple",
            device=-1,
            framework="pt",
        )

    def raw_predictions(self, document: Document) -> tuple[ExternalPrediction, ...]:
        self.warmup()
        outputs = self.pipeline(document.text)
        if isinstance(outputs, dict):
            outputs = [outputs]
        raw: list[ExternalPrediction] = []
        for output in outputs:
            external_label = output.get("entity_group", output.get("entity"))
            if not external_label or external_label == "O":
                continue
            raw.append(
                _aligned_prediction(
                    document,
                    label=str(external_label),
                    start=output.get("start"),
                    end=output.get("end"),
                    confidence=output.get("score", 1.0),
                )
            )
        return tuple(raw)

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        return self.map_predictions(document, self.raw_predictions(document))


class PresidioKoreanDetector(_MappedDetector):
    """Presidio analyzer with the approved Korean NER and independent regexes.

    The registry is explicit and contains no Presidio predefined English
    recognizers.  The NER recognizer delegates to the same pinned Korean PII
    model used by :class:`HuggingFaceKoreanPiiDetector`.
    """

    label_map = EXTERNAL_LABEL_MAPS["presidio_ko_hf"]

    def __init__(
        self,
        *,
        ner_backend: HuggingFaceKoreanPiiDetector | None = None,
        analyzer=None,
    ) -> None:
        super().__init__(name="presidio_ko_hf")
        self.ner_backend = ner_backend or HuggingFaceKoreanPiiDetector()
        self.analyzer = analyzer
        self._ner_recognizer = None

    def warmup(self) -> None:
        self.ner_backend.warmup()
        if self.analyzer is not None:
            return

        from presidio_analyzer import (
            AnalyzerEngine,
            EntityRecognizer,
            Pattern,
            PatternRecognizer,
            RecognizerResult,
        )
        from presidio_analyzer.nlp_engine import NoOpNlpEngine
        from presidio_analyzer.recognizer_registry import RecognizerRegistry

        owner = self

        class ExternalNerRecognizer(EntityRecognizer):
            def __init__(self) -> None:
                super().__init__(
                    supported_entities=sorted(owner.supported_labels | {"unmapped"}),
                    supported_language="ko",
                    name="PresidioKoreanExternalNer",
                    version="1.0.0",
                )

            def load(self) -> None:
                return None

            def analyze(self, text, entities, nlp_artifacts):
                document = Document(
                    doc_id="presidio",
                    subject_id="presidio",
                    note_type="external",
                    text=text,
                    entities=(),
                )
                results = []
                for prediction in owner.ner_backend.raw_predictions(document):
                    mapped = owner.map_external_label(prediction.label)
                    results.append(
                        RecognizerResult(
                            entity_type=mapped,
                            start=prediction.start,
                            end=prediction.end,
                            score=prediction.confidence,
                            recognition_metadata={
                                "external_label": prediction.label,
                                "recognizer_name": self.name,
                            },
                        )
                    )
                return results

        recognizers = [ExternalNerRecognizer()]
        for external_label, expression in PRESIDIO_REGEX_PATTERNS.items():
            recognizers.append(
                PatternRecognizer(
                    supported_entity=external_label,
                    supported_language="ko",
                    name=f"PresidioKoreanRegex:{external_label}",
                    patterns=[
                        Pattern(
                            name=f"independent_{external_label.lower()}",
                            regex=expression,
                            score=1.0,
                        )
                    ],
                )
            )
        registry = RecognizerRegistry(
            recognizers=recognizers,
            supported_languages=["ko"],
        )
        no_op = NoOpNlpEngine(
            [{"lang_code": "ko", "model_name": "external-korean-ner"}]
        )
        self.analyzer = AnalyzerEngine(
            registry=registry,
            nlp_engine=no_op,
            supported_languages=["ko"],
            default_score_threshold=0.0,
        )
        self._ner_recognizer = recognizers[0]

    def detect(self, document: Document) -> tuple[DetectedSpan, ...]:
        self.warmup()
        results = self.analyzer.analyze(document.text, language="ko")
        mapped: list[DetectedSpan] = []
        for result in results:
            external_label = str(result.entity_type)
            if external_label == "unmapped" or external_label in GOLD_LABELS:
                label = external_label
            else:
                label = self.map_external_label(external_label)
            mapped.append(
                DetectedSpan(
                    label=label,
                    start=result.start,
                    end=result.end,
                    text=document.text[result.start : result.end],
                    detector=self.name,
                    confidence=float(result.score),
                )
            )
        return tuple(sorted(mapped, key=lambda span: (span.start, span.end, span.label)))
