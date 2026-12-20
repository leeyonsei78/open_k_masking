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
        "dual_pairs_spaced_slash": sum(
            1 for match in DUAL_RE.finditer(raw) if ")/(" not in match.group(0)
        ),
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
    the data root, used only when exactly one file has that name.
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
        if len(options) > 1:
            # The file named in the JSON is missing and several other files
            # share its name.  Taking any of them would read another
            # utterance twice (this added 20 duplicate utterances to the
            # first full D61 run), so the entry counts as missing.
            self.methods["name_index_ambiguous_rejected"] += 1
            return None
        self.methods["name_index"] += 1
        return options[0]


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
        "dual_pairs_spaced_slash": 0,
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
    for key in ("dual_pairs_spaced_slash", "single_paren_groups", "unbalanced_paren_chars", "noise_markers"):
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
        "dual_pairs_spaced_slash": stats["dual_pairs_spaced_slash"],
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


def coverage_detail(
    text: str, start: int, end: int, spans: Sequence[DetectedSpan]
) -> tuple[str, str]:
    """Masking status of the non-space characters in range, and for a partial
    mask where the unmasked characters sit: ``head``, ``tail``, ``both_ends``
    or ``middle``."""

    positions = [index for index in range(start, end) if not text[index].isspace()]
    if not positions:
        return "empty", ""
    flags = [any(span.start <= index < span.end for span in spans) for index in positions]
    covered = sum(flags)
    if covered == len(flags):
        return "full", ""
    if not covered:
        return "none", ""
    head = not flags[0]
    tail = not flags[-1]
    if head and tail:
        where = "both_ends"
    elif head:
        where = "head"
    elif tail:
        where = "tail"
    else:
        where = "middle"
    return "partial", where


def coverage(text: str, start: int, end: int, spans: Sequence[DetectedSpan]) -> str:
    """'full', 'partial' or 'none' masking of the non-space characters in range."""

    return coverage_detail(text, start, end, spans)[0]


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


DIALOG_COUNT_KEYS: tuple[str, ...] = (
    "utterances",
    "identifier_n",
    "identifier_residual",
    "bracket_n",
    "bracket_residual",
    "business_n",
    "business_masked",
    "short_n",
    "short_masked",
    "outside_gold",
)


class ViewScorer:
    """Accumulates numeric-span residual and over-masking counts for one run."""

    def __init__(self) -> None:
        self.by_bucket: dict[str, Counter[str]] = {bucket: Counter() for bucket in DIGIT_BUCKETS}
        self.by_type: dict[str, Counter[str]] = {name: Counter() for name in TYPE_GUESSES}
        self.by_bucket_type: dict[str, Counter[str]] = {}
        self.non_numeric = Counter()
        self.bracket_by_bucket: dict[str, Counter[str]] = {bucket: Counter() for bucket in DIGIT_BUCKETS}
        self.detections = Counter()
        self.detection_labels_outside = Counter()
        self.detection_labels_on_gold = Counter()
        self.chars_masked_outside = 0
        self.utterances = 0
        self.errors = 0
        #: Per-dialogue counts behind the summary rates (for a dialogue-cluster
        #: bootstrap).  Keys: see :data:`DIALOG_COUNT_KEYS`.
        self.by_dialog: dict[str, Counter[str]] = {}

    def add(self, record: Mapping[str, Any], view: str, spans: Sequence[DetectedSpan]) -> None:
        text = record[view]
        self.utterances += 1
        dialog = self.by_dialog.setdefault(str(record.get("dialog_id", "")), Counter())
        dialog["utterances"] += 1
        gold: list[tuple[int, int]] = []
        for pair in record.get("pairs", []):
            start, end = gold_range(pair, view)
            gold.append((start, end))
            status, where = coverage_detail(text, start, end, spans)
            if status == "empty":
                continue
            if int(pair["digit_count"]) <= 0:
                self.non_numeric["n"] += 1
                self.non_numeric[status] += 1
                continue
            bucket = pair["bucket"]
            type_guess = pair["type_guess"]
            residual = status in ("partial", "none")
            if type_guess in IDENTIFIER_LIKE_TYPES:
                dialog["identifier_n"] += 1
                dialog["identifier_residual"] += int(residual)
            elif type_guess in BUSINESS_LIKE_TYPES:
                dialog["business_n"] += 1
                dialog["business_masked"] += int(status in ("full", "partial"))
            if bucket == "1-2" and type_guess not in IDENTIFIER_LIKE_TYPES:
                dialog["short_n"] += 1
                dialog["short_masked"] += int(status in ("full", "partial"))
            self.by_bucket.setdefault(bucket, Counter())
            self.by_type.setdefault(type_guess, Counter())
            for counter in (
                self.by_bucket[bucket],
                self.by_type[type_guess],
                self.by_bucket_type.setdefault(f"{bucket}|{type_guess}", Counter()),
            ):
                counter["n"] += 1
                counter[status] += 1
                if where:
                    counter[f"partial_{where}"] += 1
                if pair.get("has_zero_word"):
                    counter["zero_word_n"] += 1
                    counter[f"zero_word_{status}"] += 1
        for start, end, tokens in record.get("bracket_gold", {}).get(view, []):
            start, end = int(start), int(end)
            gold.append((start, end))
            status, where = coverage_detail(text, start, end, spans)
            if status == "empty":
                continue
            dialog["bracket_n"] += 1
            dialog["bracket_residual"] += int(status in ("partial", "none"))
            counter = self.bracket_by_bucket.setdefault(digit_bucket(int(tokens)), Counter())
            counter["n"] += 1
            counter[status] += 1
            if where:
                counter[f"partial_{where}"] += 1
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
                dialog["outside_gold"] += 1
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
        where = {
            key[len("partial_"):]: value
            for key, value in counter.items()
            if key.startswith("partial_") and key != "partial"
        }
        if where:
            result["partial_unmasked_at"] = dict(sorted(where.items()))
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
        bracket = Counter()
        for counter in self.bracket_by_bucket.values():
            bracket.update(counter)
        combined = Counter(identifier)
        combined.update(bracket)
        per_1k = 1000 / self.utterances if self.utterances else 0.0
        return {
            "utterances": self.utterances,
            "detector_errors": self.errors,
            "summary": {
                "identifier_like": self._summarize(identifier),
                "bracket_digit_runs": self._summarize(bracket),
                "identifier_like_with_bracket_runs": self._summarize(combined),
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
            "bracket_runs_by_length": {
                key: self._summarize(value) for key, value in self.bracket_by_bucket.items()
            },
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


# ---------------------------------------------------------------------------
# Bracketed digit words ([일], [공], [쓰리] ...)
# ---------------------------------------------------------------------------
#
# On the full D61 run (2026-12-20) the 16 bracket values seen 20+ times were
# all single digit words (sino, native and English readings).  They mark
# digits read one at a time, most likely identifiers the dataset altered.
# Treating them as opaque placeholders threw away exactly the Korean-numeral
# identifier readings this study is about, so by default a run of adjacent
# bracketed digit words now becomes a gold identifier span.

#: Single-digit readings that may appear inside brackets.
DIGIT_WORDS: frozenset[str] = frozenset(
    {
        # Sino-Korean
        "공", "영", "일", "이", "삼", "사", "오", "육", "륙", "칠", "팔", "구",
        # Native Korean, full and reduced forms
        "빵", "하나", "한", "둘", "두", "셋", "세", "석", "넷", "네", "넉",
        "다섯", "여섯", "일곱", "여덟", "아홉",
        # English readings
        "제로", "원", "투", "쓰리", "포", "파이브", "식스", "세븐", "에잇", "나인",
    }
)
BRACKET_TOKEN_RE = re.compile(r"\[([^\[\]\n]{1,40})\]")
#: What may sit between two bracketed digits of one run.
RUN_GAP_RE = re.compile(r"[ \t\-.,·]{0,3}")
#: A whole word made only of sino digit syllables (공일공, 삼사).
_SINO_DIGIT_WORD = re.compile(r"[공영일이삼사오육칠팔구]+")

BRACKET_MODES: tuple[str, ...] = ("gold", "gold_keep_brackets", "protected")


def run_length_bucket(tokens: int) -> str:
    return digit_bucket(tokens)


def digit_bracket_runs(text: str) -> list[tuple[int, int, int, str]]:
    """Runs of bracketed digit words: (start, end, token count, separator kind).

    ``start``/``end`` cover the brackets.  Separator kind is ``none`` when the
    tokens touch (``[공][일]``), ``space``, ``hyphen`` or ``mixed``.
    """

    tokens = [
        match for match in BRACKET_TOKEN_RE.finditer(text) if match.group(1).strip() in DIGIT_WORDS
    ]
    runs: list[tuple[int, int, int, str]] = []
    index = 0
    while index < len(tokens):
        first = tokens[index]
        last = first
        gaps: set[str] = set()
        index += 1
        while index < len(tokens):
            gap = text[last.end() : tokens[index].start()]
            if not RUN_GAP_RE.fullmatch(gap):
                break
            if not gap:
                gaps.add("none")
            elif gap.strip() == "":
                gaps.add("space")
            elif set(gap.replace(" ", "")) == {"-"}:
                gaps.add("hyphen")
            else:
                gaps.add("mixed")
            last = tokens[index]
            index += 1
        count = 1 + sum(1 for token in tokens if first.start() < token.start() <= last.start())
        if not gaps:
            separator = "single"
        elif len(gaps) == 1:
            separator = next(iter(gaps))
        else:
            separator = "mixed"
        runs.append((first.start(), last.end(), count, separator))
    return runs


def _neighbour_word(text: str, position: int, direction: int) -> str:
    """The whitespace-delimited word right before (-1) or after (+1) ``position``."""

    if direction < 0:
        left = text[:position].rstrip()
        match = re.search(r"(\S+)$", left)
    else:
        right = text[position:].lstrip()
        match = re.match(r"(\S+)", right)
    return match.group(1) if match else ""


class _OffsetMap:
    """Old -> new character offsets after deleting a sorted set of positions."""

    def __init__(self, removed: Sequence[int]) -> None:
        self.removed = sorted(removed)

    def __call__(self, position: int) -> int:
        # Number of removed characters strictly before ``position``.
        low, high = 0, len(self.removed)
        while low < high:
            middle = (low + high) // 2
            if self.removed[middle] < position:
                low = middle + 1
            else:
                high = middle
        return position - low


def prepare_record(
    record: Mapping[str, Any],
    mode: str = "gold",
    stats: Counter[str] | None = None,
) -> dict[str, Any]:
    """Apply the bracket mode to one view record (from ``views.jsonl``).

    * ``protected`` - the original behaviour: every ``[...]`` stays an opaque
      placeholder, excluded from the metrics.
    * ``gold`` - bracketed digit words lose their bracket characters (so a
      detector sees ``공 일 공`` as an STT engine would write it) and every
      run of them becomes a gold identifier span in ``bracket_gold``.  Other
      brackets stay protected.  Pair offsets are remapped.
    * ``gold_keep_brackets`` - the same gold spans, text left unchanged.

    ``stats`` (optional) collects aggregate counts about the runs; it never
    holds text other than the digit-word labels.
    """

    if mode not in BRACKET_MODES:
        raise ValueError(f"unknown bracket mode: {mode}")
    if mode == "protected":
        return dict(record)
    result = dict(record)
    bracket_gold: dict[str, list[list[int]]] = {}
    new_pairs = [dict(pair) for pair in record.get("pairs", [])]
    for view in VIEWS:
        text = record[view]
        runs = digit_bracket_runs(text)
        protected = [
            (start, end)
            for start, end in protected_ranges(record, view)
            if not (
                text[start:end].startswith("[")
                and text[start + 1 : end - 1].strip() in DIGIT_WORDS
            )
        ]
        pair_ranges = [gold_range(pair, view) for pair in record.get("pairs", [])]
        kept_runs: list[tuple[int, int, int]] = []
        for start, end, count, separator in runs:
            inside = any(p_start <= start and end <= p_end for p_start, p_end in pair_ranges)
            crossing = not inside and _overlaps(start, end, pair_ranges)
            if stats is not None and view == "pronunciation":
                stats["runs"] += 1
                stats["tokens"] += count
                stats[f"run_length|{count if count < 16 else '16+'}"] += 1
                stats[f"run_bucket|{run_length_bucket(count)}"] += 1
                stats[f"separator|{separator}"] += 1
                if inside:
                    stats["runs_inside_dual_pair"] += 1
                if crossing:
                    stats["runs_crossing_dual_pair"] += 1
                if _SINO_DIGIT_WORD.fullmatch(_neighbour_word(text, start, -1).strip("[]")):
                    stats["runs_with_digit_word_before"] += 1
                if _SINO_DIGIT_WORD.fullmatch(_neighbour_word(text, end, +1).strip("[]")):
                    stats["runs_with_digit_word_after"] += 1
            if inside or crossing:
                continue  # the dual pair is already gold for these digits
            kept_runs.append((start, end, count))
        if stats is not None and view == "pronunciation":
            for match in BRACKET_TOKEN_RE.finditer(text):
                inner = match.group(1).strip()
                if inner in DIGIT_WORDS:
                    stats[f"label|{inner}"] += 1
                else:
                    stats["other_bracket_tokens"] += 1

        if mode == "gold_keep_brackets":
            bracket_gold[view] = [[s, e, c] for s, e, c in kept_runs]
            result[f"protected_{view}"] = [list(item) for item in protected]
            continue

        removed: list[int] = []
        for match in BRACKET_TOKEN_RE.finditer(text):
            if match.group(1).strip() in DIGIT_WORDS:
                removed.extend((match.start(), match.end() - 1))
        mapping = _OffsetMap(removed)
        removed_set = set(removed)
        result[view] = "".join(ch for i, ch in enumerate(text) if i not in removed_set)
        bracket_gold[view] = [[mapping(s), mapping(e), c] for s, e, c in kept_runs]
        result[f"protected_{view}"] = [[mapping(s), mapping(e)] for s, e in protected]
        start_key, end_key = ("spell_start", "spell_end") if view == "spelling" else ("pron_start", "pron_end")
        for pair in new_pairs:
            pair[start_key] = mapping(int(pair[start_key]))
            pair[end_key] = mapping(int(pair[end_key]))
    result["pairs"] = new_pairs
    result["bracket_gold"] = bracket_gold
    return result


def finalize_bracket_stats(stats: Mapping[str, int]) -> dict[str, Any]:
    def group(prefix: str) -> dict[str, int]:
        return {
            key.split("|", 1)[1]: value
            for key, value in stats.items()
            if key.startswith(prefix + "|")
        }

    lengths = group("run_length")
    order = [str(n) for n in range(1, 16)] + ["16+"]
    return {
        "runs": stats.get("runs", 0),
        "digit_tokens": stats.get("tokens", 0),
        "other_bracket_tokens": stats.get("other_bracket_tokens", 0),
        "run_length": {key: lengths[key] for key in order if key in lengths},
        "run_bucket": {bucket: group("run_bucket").get(bucket, 0) for bucket in DIGIT_BUCKETS},
        "separator": group("separator"),
        "labels": dict(sorted(group("label").items(), key=lambda item: -item[1])),
        "runs_inside_dual_pair": stats.get("runs_inside_dual_pair", 0),
        "runs_crossing_dual_pair": stats.get("runs_crossing_dual_pair", 0),
        "runs_with_digit_word_before": stats.get("runs_with_digit_word_before", 0),
        "runs_with_digit_word_after": stats.get("runs_with_digit_word_after", 0),
    }
