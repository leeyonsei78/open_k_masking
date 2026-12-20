"""AI Hub '상담 음성' (dataSetSn 100) label converter and numeric-span evaluation.

The finance domain (category 금융, folder D61) transcribes every number twice,
as ``(철자)/(발음)``: the first parenthesis holds the spelling form
(``(010-1234)``, ``(3만 원)``) and the second the pronunciation form
(``(공일공 일이삼사)``, ``(삼만 원)``).  That makes each dual-transcribed pair
a free gold span for the question this repository asks: does a detector still
find a number once an ASR engine writes it as Korean numeral words?

This module turns one utterance into two views:

* spelling view - every pair replaced by its first parenthesis (digits), and
* pronunciation view - every pair replaced by its second parenthesis
  (Korean numerals), the way an STT engine would write it,

and records the position of every pair in both views (the gold spans).  The
dataset's own de-identification placeholders (``[...]`` and ``&...&``) are
kept as opaque protected tokens: they are not gold, and a mask that touches
one is counted separately instead of as a false positive.

Redistribution of the dataset is not allowed.  Nothing in this module writes
utterance text anywhere except the local view file that the converter script
places outside the repository; the evaluation helpers return counts only.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from .schema import DetectedSpan

# ---------------------------------------------------------------------------
# Parsing one utterance
# ---------------------------------------------------------------------------

#: ``(철자)/(발음)``.  Neither side may contain a parenthesis, so a nested or
#: unbalanced group is left in the text and counted instead of mis-parsed.
DUAL_RE = re.compile(r"\(([^()\n]*)\)[ \t]*/[ \t]*\(([^()\n]*)\)")
#: The dataset's de-identification placeholders.
PLACEHOLDER_RE = re.compile(r"\[[^\[\]\n]{1,40}\]|&[^&\n]{1,40}&")
#: Single parenthesis groups that are not part of a dual pair.
SINGLE_PAREN_RE = re.compile(r"\([^()\n]*\)")
#: Transcription noise markers such as ``b/`` or ``n/`` (counted, not removed).
NOISE_MARKER_RE = re.compile(r"(?<![A-Za-z0-9])[a-z]/")

_HANGUL_ONLY = re.compile(r"[가-힣]+")
_HANGUL_SPACE = re.compile(r"[가-힣 ]+")
_DIGIT = re.compile(r"[0-9]")

DIGIT_BUCKETS: tuple[str, ...] = ("1-2", "3-4", "5-8", "9+")
TYPE_GUESSES: tuple[str, ...] = (
    "phone_like",
    "long_number",
    "money",
    "percent",
    "age",
    "date_time",
    "count",
    "other",
)
IDENTIFIER_LIKE_TYPES = frozenset({"phone_like", "long_number"})
BUSINESS_LIKE_TYPES = frozenset({"money", "percent", "age", "date_time", "count"})


def digit_bucket(digit_count: int) -> str:
    if digit_count <= 2:
        return "1-2"
    if digit_count <= 4:
        return "3-4"
    if digit_count <= 8:
        return "5-8"
    return "9+"


def _compact(text: str) -> str:
    return "".join(text.split())


_MONEY_STARTS = ("원", "만원", "천원", "백원", "억", "만", "천")
_PERCENT_STARTS = ("%", "퍼센트", "프로")
_AGE_STARTS = ("세", "살")
_DATE_STARTS = ("년", "월", "일", "시", "분", "초", "개월", "주")
_COUNT_STARTS = ("개", "번", "회", "건", "명", "차", "통", "장", "가지")


def guess_numeric_type(spelling: str, following: str = "") -> str:
    """Coarse type of a dual-transcribed number from its shape and next words.

    ``spelling`` is the first parenthesis; ``following`` is the text that
    comes right after the pair in the spelling view.  The guess is only used
    to split metrics, never to decide what should be masked.
    """

    digits = re.sub(r"[^0-9]", "", spelling)
    compact = _compact(spelling)
    # Unit written inside the parenthesis (``3만원``) or right after the pair.
    inner_unit = re.sub(r"[0-9.,\-:/ ]", "", compact)
    after = _compact(following)[:4]
    cue = inner_unit or after

    if re.fullmatch(r"0\d{1,2}-?\d{3,4}-?\d{4}", compact) or (
        len(digits) in (9, 10, 11) and digits.startswith("0") and not inner_unit
    ):
        return "phone_like"
    if cue.startswith(_PERCENT_STARTS) or "%" in compact:
        return "percent"
    if cue.startswith(_MONEY_STARTS):
        return "money"
    if cue.startswith(_AGE_STARTS):
        return "age"
    if cue.startswith(_DATE_STARTS) or re.search(r"\d:\d", compact) or re.fullmatch(
        r"(19|20)\d{2}[./-]\d{1,2}([./-]\d{1,2})?", compact
    ):
        return "date_time"
    if cue.startswith(_COUNT_STARTS):
        return "count"
    if len(digits) >= 9:
        return "long_number"
    return "other"


def second_paren_class(pronunciation: str) -> str:
    if not pronunciation:
        return "empty"
    if _DIGIT.search(pronunciation):
        return "has_digits"
    if _HANGUL_ONLY.fullmatch(pronunciation):
        return "hangul_only"
    if _HANGUL_SPACE.fullmatch(pronunciation):
        return "hangul_space"
    return "other"


@dataclass(frozen=True)
class GoldPair:
    """One ``(철자)/(발음)`` pair located in both views."""

    spell_start: int
    spell_end: int
    pron_start: int
    pron_end: int
    digit_count: int
    bucket: str
    type_guess: str
    pron_class: str
    has_zero_word: bool

    @property
    def numeric(self) -> bool:
        return self.digit_count > 0


@dataclass(frozen=True)
class UtteranceViews:
    spelling: str
    pronunciation: str
    pairs: tuple[GoldPair, ...]
    protected_spelling: tuple[tuple[int, int], ...]
    protected_pronunciation: tuple[tuple[int, int], ...]
    counts: Mapping[str, int] = field(default_factory=dict)


def build_views(raw: str) -> UtteranceViews:
    """Split one raw utterance into spelling and pronunciation views."""

    spelling: list[str] = []
    pronunciation: list[str] = []
    spell_len = 0
    pron_len = 0
    cursor = 0
    pending: list[tuple[int, int, int, int, str, str]] = []
    remainder_parts: list[str] = []
    for match in DUAL_RE.finditer(raw):
        between = raw[cursor : match.start()]
        remainder_parts.append(between)
        spelling.append(between)
        pronunciation.append(between)
        spell_len += len(between)
        pron_len += len(between)
        first, second = match.group(1), match.group(2)
        pending.append((spell_len, spell_len + len(first), pron_len, pron_len + len(second), first, second))
        spelling.append(first)
        pronunciation.append(second)
        spell_len += len(first)
        pron_len += len(second)
        cursor = match.end()
    tail = raw[cursor:]
    remainder_parts.append(tail)
    spelling.append(tail)
    pronunciation.append(tail)
    spelling_text = "".join(spelling)
    pronunciation_text = "".join(pronunciation)

    pairs = []
    for spell_start, spell_end, pron_start, pron_end, first, second in pending:
        digits = len(re.sub(r"[^0-9]", "", first))
        following = spelling_text[spell_end : spell_end + 8]
        pairs.append(
            GoldPair(
                spell_start=spell_start,
                spell_end=spell_end,
                pron_start=pron_start,
                pron_end=pron_end,
                digit_count=digits,
                bucket=digit_bucket(digits) if digits else "none",
                type_guess=guess_numeric_type(first, following) if digits else "non_numeric",
                pron_class=second_paren_class(second),
                has_zero_word=("공" in second or "영" in second),
            )
        )

    remainder = "".join(remainder_parts)
    single_parens = SINGLE_PAREN_RE.findall(remainder)
    leftover = SINGLE_PAREN_RE.sub("", remainder)
    counts = {
        "dual_pairs": len(pairs),
        "single_paren_groups": len(single_parens),
        "unbalanced_paren_chars": leftover.count("(") + leftover.count(")"),
        "noise_markers": len(NOISE_MARKER_RE.findall(remainder)),
    }
    return UtteranceViews(
        spelling=spelling_text,
        pronunciation=pronunciation_text,
        pairs=tuple(pairs),
        protected_spelling=tuple((m.start(), m.end()) for m in PLACEHOLDER_RE.finditer(spelling_text)),
        protected_pronunciation=tuple(
            (m.start(), m.end()) for m in PLACEHOLDER_RE.finditer(pronunciation_text)
        ),
        counts=counts,
    )


def placeholder_kind(token: str) -> str:
    return "bracket" if token.startswith("[") else "ampersand"


# ---------------------------------------------------------------------------
# Finding dialogs on disk
# ---------------------------------------------------------------------------


def read_text_file(path: Path) -> tuple[str, str]:
    """Read a label file, returning (text, encoding used)."""

    return decode_bytes(path.read_bytes())


def decode_bytes(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), "utf-8-replace"


def split_of(path: Path) -> str:
    lowered = [part.lower() for part in path.parts]
    for part in lowered:
        if "train" in part or "학습" in part or "훈련" in part:
            return "train"
        if "valid" in part or "검증" in part or part in {"val", "dev"}:
            return "valid"
        if "test" in part or "시험" in part:
            return "test"
    return "unknown"


def dialog_entries(record: Mapping[str, Any]) -> list | None:
    """The utterance list: ``dataSet.dialogs`` (real release) or top-level ``dialogs``."""

    data_set = record.get("dataSet")
    if isinstance(data_set, Mapping) and isinstance(data_set.get("dialogs"), list):
        return data_set["dialogs"]
    if isinstance(record.get("dialogs"), list):
        return record["dialogs"]
    return None


def dialog_category(record: Mapping[str, Any]) -> str | None:
    data_set = record.get("dataSet")
    if not isinstance(data_set, Mapping):
        return None
    type_info = data_set.get("typeInfo")
    if not isinstance(type_info, Mapping):
        return None
    category = type_info.get("category")
    return str(category).strip() if category is not None else None


def matches_category(record: Mapping[str, Any], json_path: Path, category: str) -> bool:
    found = dialog_category(record)
    if found is not None and found == category:
        return True
    return category in json_path.parts


class TextPathResolver:
    """Resolve a JSON ``textPath`` to a file under the data root.

    The path written in the JSON may be absolute, relative to the JSON file,
    relative to any folder between the JSON file and the data root (the real
    release keeps ``D61/...`` paths relative to its ``[라벨]..._label_N``
    folder), or carry folders that the release renamed.  The resolver tries
    the stored path, with leading folders dropped one at a time, against the
    JSON's folder and each of its ancestors up to the data root.  It remembers
    the rule that worked, and falls back to a file-name index built once over
    the data root.
    """

    def __init__(self, data_root: Path) -> None:
        self.data_root = data_root
        self._root_resolved = data_root.resolve()
        self._rule: tuple[int, int] | None = None
        self._index: dict[str, list[Path]] | None = None
        self.methods: Counter[str] = Counter()
        self._bases_for: tuple[Path, list[Path]] | None = None

    def _bases(self, json_path: Path) -> list[Path]:
        # Utterances of one dialog share the JSON, so compute its folders once.
        if self._bases_for is not None and self._bases_for[0] == json_path:
            return self._bases_for[1]
        bases = [json_path.parent]
        for parent in json_path.parent.parents:
            try:
                parent.resolve().relative_to(self._root_resolved)
            except ValueError:
                break
            bases.append(parent)
        self._bases_for = (json_path, bases)
        return bases

    @staticmethod
    def _candidate(bases: Sequence[Path], up: int, drop: int, parts: Sequence[str]) -> Path | None:
        if up >= len(bases) or drop >= len(parts):
            return None
        return bases[up].joinpath(*parts[drop:])

    def resolve(self, text_path: str, json_path: Path) -> Path | None:
        normalized = str(text_path).replace("\\", "/").strip()
        if not normalized:
            self.methods["empty"] += 1
            return None
        direct = Path(normalized)
        if direct.is_absolute() and direct.is_file():
            self.methods["absolute"] += 1
            return direct
        parts = [p for p in PurePosixPath(normalized).parts if p not in ("/", ".", "")]
        if parts and re.fullmatch(r"[A-Za-z]:", parts[0]):
            parts = parts[1:]
        if not parts:
            self.methods["unresolved"] += 1
            return None
        bases = self._bases(json_path)
        if self._rule is not None:
            candidate = self._candidate(bases, *self._rule, parts)
            if candidate is not None and candidate.is_file():
                self.methods[f"up{self._rule[0]}:drop{self._rule[1]}"] += 1
                return candidate
        for drop in range(len(parts)):
            for up in range(len(bases)):
                candidate = self._candidate(bases, up, drop, parts)
                if candidate is not None and candidate.is_file():
                    self._rule = (up, drop)
                    self.methods[f"up{up}:drop{drop}"] += 1
                    return candidate
        if self._index is None:
            self._index = {}
            for path in self.data_root.rglob("*.txt"):
                self._index.setdefault(path.name, []).append(path)
        options = self._index.get(parts[-1], [])
        if not options:
            self.methods["unresolved"] += 1
            return None

        def score(path: Path) -> int:
            tail = 0
            for left, right in zip(reversed(path.parts), reversed(parts)):
                if left != right:
                    break
                tail += 1
            return tail

        best = max(options, key=lambda path: (score(path), -len(str(path))))
        self.methods["name_index" if len(options) == 1 else "name_index_ambiguous"] += 1
        return best


def iter_label_json(data_root: Path, path_filter: str | None = None) -> Iterator[Path]:
    """Every ``.json`` under the root; with ``path_filter`` only those with a
    folder of exactly that name (e.g. ``D61``) between the root and the file."""

    for path in sorted(data_root.rglob("*.json")):
        if path_filter and path_filter not in path.relative_to(data_root).parts[:-1]:
            continue
        yield path


@dataclass
class DialogRef:
    dialog_id: str
    split: str
    json_path: Path
    record: dict[str, Any]


def discover_dialogs(
    data_root: Path,
    category: str,
    stats: Counter[str],
    path_filter: str | None = None,
) -> list[DialogRef]:
    found: list[DialogRef] = []
    for json_path in iter_label_json(data_root, path_filter):
        stats["json_files_seen"] += 1
        try:
            text, encoding = read_text_file(json_path)
            record = json.loads(text)
        except (OSError, json.JSONDecodeError):
            stats["json_unreadable"] += 1
            continue
        if encoding != "utf-8-sig":
            stats[f"json_encoding_{encoding}"] += 1
        if not isinstance(record, dict) or dialog_entries(record) is None:
            stats["json_not_dialog"] += 1
            continue
        stats["json_dialogs_nested" if isinstance(record.get("dataSet"), Mapping)
              and isinstance(record["dataSet"].get("dialogs"), list) else "json_dialogs_top_level"] += 1
        if not matches_category(record, json_path, category):
            stats["json_other_category"] += 1
            continue
        found.append(
            DialogRef(
                dialog_id=json_path.stem,
                split=split_of(json_path.relative_to(data_root)),
                json_path=json_path,
                record=record,
            )
        )
    stats["dialogs_in_category"] = len(found)
    return found


def sample_dialogs(dialogs: Sequence[DialogRef], per_split: int, seed: int) -> list[DialogRef]:
    """Deterministic per-split sample; ``per_split <= 0`` keeps everything."""

    by_split: dict[str, list[DialogRef]] = {}
    for dialog in dialogs:
        by_split.setdefault(dialog.split, []).append(dialog)
    chosen: list[DialogRef] = []
    for split in sorted(by_split):
        group = sorted(by_split[split], key=lambda item: (item.dialog_id, str(item.json_path)))
        if per_split > 0 and len(group) > per_split:
            rng = random.Random(f"{seed}:{split}")
            group = sorted(rng.sample(group, per_split), key=lambda item: item.dialog_id)
        chosen.extend(group)
    return chosen


def speaker_types(record: Mapping[str, Any]) -> dict[str, str]:
    """Speaker id -> type, from ``dataSet.typeInfo.speakers`` or ``dataSet.speakers``."""

    data_set = record.get("dataSet")
    speakers = None
    if isinstance(data_set, Mapping):
        type_info = data_set.get("typeInfo")
        if isinstance(type_info, Mapping) and isinstance(type_info.get("speakers"), list):
            speakers = type_info["speakers"]
        elif isinstance(data_set.get("speakers"), list):
            speakers = data_set["speakers"]
    result: dict[str, str] = {}
    if isinstance(speakers, list):
        for speaker in speakers:
            if isinstance(speaker, Mapping) and "id" in speaker:
                result[str(speaker["id"])] = str(speaker.get("type", ""))
    return result


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Conversion statistics (aggregates only)
# ---------------------------------------------------------------------------


def empty_pair_stats() -> dict[str, Any]:
    return {
        "dual_pairs": 0,
        "dual_pairs_with_digits": 0,
        "dual_pairs_without_digits": 0,
        "second_paren_class": Counter(),
        "second_paren_zero_word": 0,
        "digit_bucket": Counter(),
        "type_guess": Counter(),
        "bucket_by_type": Counter(),
        "single_paren_groups": 0,
        "unbalanced_paren_chars": 0,
        "noise_markers": 0,
        "placeholders": Counter(),
        "placeholder_distinct": Counter(),
    }


def add_utterance_stats(stats: dict[str, Any], raw: str, views: UtteranceViews) -> None:
    stats["dual_pairs"] += len(views.pairs)
    for pair in views.pairs:
        if pair.numeric:
            stats["dual_pairs_with_digits"] += 1
            stats["digit_bucket"][pair.bucket] += 1
            stats["type_guess"][pair.type_guess] += 1
            stats["bucket_by_type"][f"{pair.bucket}|{pair.type_guess}"] += 1
        else:
            stats["dual_pairs_without_digits"] += 1
        stats["second_paren_class"][pair.pron_class] += 1
        stats["second_paren_zero_word"] += int(pair.has_zero_word)
    for key in ("single_paren_groups", "unbalanced_paren_chars", "noise_markers"):
        stats[key] += views.counts.get(key, 0)
    for start, end in views.protected_spelling:
        token = views.spelling[start:end]
        stats["placeholders"][placeholder_kind(token)] += 1
        # Distinct values are hashed so the count can be reported without
        # writing the label text; the converter prints the plain labels to
        # the console only.
        stats["placeholder_distinct"][sha256_bytes(token.encode("utf-8"))[:12]] += 1


def finalize_pair_stats(stats: Mapping[str, Any], *, rare_threshold: int = 20) -> dict[str, Any]:
    distinct = stats["placeholder_distinct"]
    frequent = {key: value for key, value in distinct.items() if value >= rare_threshold}
    return {
        "dual_pairs": stats["dual_pairs"],
        "dual_pairs_with_digits": stats["dual_pairs_with_digits"],
        "dual_pairs_without_digits": stats["dual_pairs_without_digits"],
        "second_paren_class": dict(sorted(stats["second_paren_class"].items())),
        "second_paren_zero_word": stats["second_paren_zero_word"],
        "digit_bucket": {bucket: stats["digit_bucket"].get(bucket, 0) for bucket in DIGIT_BUCKETS},
        "type_guess": {name: stats["type_guess"].get(name, 0) for name in TYPE_GUESSES},
        "bucket_by_type": dict(sorted(stats["bucket_by_type"].items())),
        "single_paren_groups": stats["single_paren_groups"],
        "unbalanced_paren_chars": stats["unbalanced_paren_chars"],
        "noise_markers": stats["noise_markers"],
        "placeholders": dict(sorted(stats["placeholders"].items())),
        "placeholder_values": {
            "distinct": len(distinct),
            "frequent_values": len(frequent),
            "frequent_occurrences": sum(frequent.values()),
            "rare_occurrences": sum(distinct.values()) - sum(frequent.values()),
            "rare_threshold": rare_threshold,
        },
    }


def utterance_record(
    *,
    dialog_id: str,
    split: str,
    index: int,
    speaker: str,
    speaker_type: str,
    views: UtteranceViews,
) -> dict[str, Any]:
    """The local (never committed) view record for one utterance."""

    return {
        "dialog_id": dialog_id,
        "split": split,
        "utt_index": index,
        "speaker": speaker,
        "speaker_type": speaker_type,
        "spelling": views.spelling,
        "pronunciation": views.pronunciation,
        "pairs": [asdict(pair) for pair in views.pairs],
        "protected_spelling": [list(item) for item in views.protected_spelling],
        "protected_pronunciation": [list(item) for item in views.protected_pronunciation],
    }


# ---------------------------------------------------------------------------
# Evaluation (aggregates only)
# ---------------------------------------------------------------------------

VIEWS: tuple[str, ...] = ("pronunciation", "spelling")


def gold_range(pair: Mapping[str, Any], view: str) -> tuple[int, int]:
    if view == "spelling":
        return int(pair["spell_start"]), int(pair["spell_end"])
    return int(pair["pron_start"]), int(pair["pron_end"])


def protected_ranges(record: Mapping[str, Any], view: str) -> list[tuple[int, int]]:
    key = "protected_spelling" if view == "spelling" else "protected_pronunciation"
    return [(int(start), int(end)) for start, end in record.get(key, [])]


def _overlaps(start: int, end: int, ranges: Iterable[tuple[int, int]]) -> bool:
    return any(start < other_end and other_start < end for other_start, other_end in ranges)


def coverage(text: str, start: int, end: int, spans: Sequence[DetectedSpan]) -> str:
    """'full', 'partial' or 'none' masking of the non-space characters in range."""

    positions = [index for index in range(start, end) if not text[index].isspace()]
    if not positions:
        return "empty"
    covered = 0
    for index in positions:
        if any(span.start <= index < span.end for span in spans):
            covered += 1
    if covered == len(positions):
        return "full"
    if covered:
        return "partial"
    return "none"


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


class ViewScorer:
    """Accumulates numeric-span residual and over-masking counts for one run."""

    def __init__(self) -> None:
        self.by_bucket: dict[str, Counter[str]] = {bucket: Counter() for bucket in DIGIT_BUCKETS}
        self.by_type: dict[str, Counter[str]] = {name: Counter() for name in TYPE_GUESSES}
        self.by_bucket_type: dict[str, Counter[str]] = {}
        self.non_numeric = Counter()
        self.detections = Counter()
        self.detection_labels_outside = Counter()
        self.detection_labels_on_gold = Counter()
        self.chars_masked_outside = 0
        self.utterances = 0
        self.errors = 0

    def add(self, record: Mapping[str, Any], view: str, spans: Sequence[DetectedSpan]) -> None:
        text = record[view]
        self.utterances += 1
        gold: list[tuple[int, int]] = []
        for pair in record.get("pairs", []):
            start, end = gold_range(pair, view)
            gold.append((start, end))
            status = coverage(text, start, end, spans)
            if status == "empty":
                continue
            if int(pair["digit_count"]) <= 0:
                self.non_numeric["n"] += 1
                self.non_numeric[status] += 1
                continue
            bucket = pair["bucket"]
            type_guess = pair["type_guess"]
            self.by_bucket.setdefault(bucket, Counter())
            self.by_type.setdefault(type_guess, Counter())
            for counter in (
                self.by_bucket[bucket],
                self.by_type[type_guess],
                self.by_bucket_type.setdefault(f"{bucket}|{type_guess}", Counter()),
            ):
                counter["n"] += 1
                counter[status] += 1
                if pair.get("has_zero_word"):
                    counter["zero_word_n"] += 1
                    counter[f"zero_word_{status}"] += 1
        protected = protected_ranges(record, view)
        for span in spans:
            self.detections["total"] += 1
            if _overlaps(span.start, span.end, gold):
                self.detections["on_gold"] += 1
                self.detection_labels_on_gold[span.label] += 1
            elif _overlaps(span.start, span.end, protected):
                self.detections["on_placeholder"] += 1
            else:
                self.detections["outside_gold"] += 1
                self.detection_labels_outside[span.label] += 1
                self.chars_masked_outside += sum(
                    1 for character in text[span.start : span.end] if not character.isspace()
                )

    @staticmethod
    def _summarize(counter: Mapping[str, int]) -> dict[str, Any]:
        n = counter.get("n", 0)
        full = counter.get("full", 0)
        partial = counter.get("partial", 0)
        none = counter.get("none", 0)
        result = {
            "n": n,
            "full": full,
            "partial": partial,
            "none": none,
            "residual_rate": _rate(partial + none, n),
            "untouched_rate": _rate(none, n),
            "masked_any_rate": _rate(full + partial, n),
        }
        zero_n = counter.get("zero_word_n", 0)
        if zero_n:
            result["zero_word_n"] = zero_n
            result["zero_word_residual_rate"] = _rate(
                counter.get("zero_word_partial", 0) + counter.get("zero_word_none", 0), zero_n
            )
        return result

    def result(self) -> dict[str, Any]:
        identifier = Counter()
        business = Counter()
        short = Counter()
        for type_guess, counter in self.by_type.items():
            if type_guess in IDENTIFIER_LIKE_TYPES:
                identifier.update(counter)
            elif type_guess in BUSINESS_LIKE_TYPES:
                business.update(counter)
        for key, counter in self.by_bucket_type.items():
            bucket, type_guess = key.split("|", 1)
            if bucket == "1-2" and type_guess not in IDENTIFIER_LIKE_TYPES:
                short.update(counter)
        per_1k = 1000 / self.utterances if self.utterances else 0.0
        return {
            "utterances": self.utterances,
            "detector_errors": self.errors,
            "summary": {
                "identifier_like": self._summarize(identifier),
                "business_like": self._summarize(business),
                "short_1_2_digits_non_identifier": self._summarize(short),
                "detections_outside_gold": self.detections.get("outside_gold", 0),
                "detections_outside_gold_per_1k_utterances": round(
                    self.detections.get("outside_gold", 0) * per_1k, 3
                ),
            },
            "by_digit_bucket": {key: self._summarize(value) for key, value in self.by_bucket.items()},
            "by_type_guess": {key: self._summarize(value) for key, value in self.by_type.items()},
            "by_bucket_and_type": {
                key: self._summarize(value) for key, value in sorted(self.by_bucket_type.items())
            },
            "non_numeric_pairs": self._summarize(self.non_numeric),
            "detections": {
                "total": self.detections.get("total", 0),
                "on_gold": self.detections.get("on_gold", 0),
                "on_placeholder_excluded": self.detections.get("on_placeholder", 0),
                "outside_gold": self.detections.get("outside_gold", 0),
                "non_space_chars_masked_outside_gold": self.chars_masked_outside,
                "labels_on_gold": dict(sorted(self.detection_labels_on_gold.items())),
                "labels_outside_gold": dict(sorted(self.detection_labels_outside.items())),
            },
        }


def split_dialog_spans(
    offsets: Sequence[tuple[int, int]],
    spans: Sequence[DetectedSpan],
    texts: Sequence[str],
) -> list[list[DetectedSpan]]:
    """Map spans found on a joined dialog back to its utterances.

    ``offsets`` holds each utterance's (start, end) in the joined text.  A
    span that crosses an utterance boundary is clipped into each utterance.
    """

    result: list[list[DetectedSpan]] = [[] for _ in offsets]
    for span in spans:
        for index, (start, end) in enumerate(offsets):
            clip_start = max(span.start, start)
            clip_end = min(span.end, end)
            if clip_start >= clip_end:
                continue
            local_start = clip_start - start
            local_end = clip_end - start
            result[index].append(
                DetectedSpan(
                    label=span.label,
                    start=local_start,
                    end=local_end,
                    text=texts[index][local_start:local_end],
                    detector=span.detector,
                    confidence=span.confidence,
                )
            )
    return result


def join_dialog(texts: Sequence[str]) -> tuple[str, list[tuple[int, int]]]:
    offsets = []
    position = 0
    for text in texts:
        offsets.append((position, position + len(text)))
        position += len(text) + 1
    return "\n".join(texts), offsets
