"""Convert AI Hub '상담 음성' labels (one domain) into spelling/pronunciation views.

Reads the per-dialog JSON files and the per-utterance ``.txt`` files under
``--data-root``, keeps the dialogs whose ``dataSet.typeInfo.category`` equals
``--category`` (default 금융, the D61 folder), and writes:

* ``<out-dir>/views.jsonl``  - one record per utterance with the spelling view,
  the pronunciation view and the gold pair offsets.  This holds dataset text
  and must stay on the PC: the script refuses an ``--out-dir`` inside the
  repository.
* ``<artifact-dir>/manifest_<tag>.tsv.gz`` - dialog ID, split, JSON path
  relative to the data root, JSON sha256, utterance count and a sha256 over
  the utterance files.  IDs and hashes only, safe to commit.
* ``<artifact-dir>/convert_stats_<tag>.json`` - aggregate counts only.

Example (PowerShell)::

    python scripts/convert_aihub_counsel.py `
        --data-root "C:\\vm_originals\\AI_Hub_data\\상담 음성" `
        --out-dir "C:\\vm_originals\\aihub_counsel_out\\d61"
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pseudonym_lab.aihub_counsel import (  # noqa: E402
    TextPathResolver,
    add_utterance_stats,
    build_views,
    decode_bytes,
    dialog_entries,
    discover_dialogs,
    empty_pair_stats,
    finalize_pair_stats,
    sample_dialogs,
    sha256_bytes,
    speaker_types,
    utterance_record,
)


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def _write_gzip_tsv(path: Path, rows: list[list[str]]) -> str:
    """Write a byte-reproducible gzip (mtime 0, no file name) and return sha256."""

    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0) as handle:
        for row in rows:
            handle.write(("\t".join(row) + "\n").encode("utf-8"))
    data = buffer.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha256_bytes(data)


def convert(args: argparse.Namespace) -> dict:
    data_root: Path = args.data_root
    out_dir: Path = args.out_dir
    if not data_root.is_dir():
        raise SystemExit(f"--data-root is not a folder: {data_root}")
    if _inside(out_dir, ROOT):
        raise SystemExit(
            "--out-dir is inside the repository. The view file holds dataset text "
            "and must stay outside the repo (redistribution is not allowed)."
        )
    if _inside(data_root, ROOT):
        raise SystemExit("--data-root must not be inside the repository.")
    out_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir: Path = args.artifact_dir

    started = time.perf_counter()
    discovery = Counter()
    dialogs = discover_dialogs(data_root, args.category, discovery, args.path_filter or None)
    if not dialogs:
        raise SystemExit(
            f"No dialog JSON with category {args.category!r} under {data_root}. "
            f"Check --data-root, --category and --path-filter. Discovery counts: {dict(discovery)}"
        )
    chosen = sample_dialogs(dialogs, args.sample_per_split, args.seed)

    resolver = TextPathResolver(data_root)
    pair_stats = empty_pair_stats()
    counts = Counter()
    split_counts: dict[str, Counter] = {}
    encodings = Counter()
    placeholder_plain = Counter()
    manifest_rows: list[list[str]] = [
        ["dialog_id", "split", "json_relpath", "json_sha256", "utterances", "texts_sha256"]
    ]
    views_path = out_dir / "views.jsonl"
    with views_path.open("w", encoding="utf-8", newline="\n") as views_file:
        for number, dialog in enumerate(chosen, start=1):
            split_counter = split_counts.setdefault(dialog.split, Counter())
            split_counter["dialogs"] += 1
            json_bytes = dialog.json_path.read_bytes()
            roles = speaker_types(dialog.record)
            text_hashes: list[str] = []
            utterances = 0
            for index, entry in enumerate(dialog_entries(dialog.record) or []):
                if not isinstance(entry, dict):
                    counts["dialog_entry_not_object"] += 1
                    continue
                text_path = resolver.resolve(str(entry.get("textPath", "")), dialog.json_path)
                if text_path is None:
                    counts["text_file_missing"] += 1
                    continue
                raw_bytes = text_path.read_bytes()
                text_hashes.append(sha256_bytes(raw_bytes))
                raw, encoding = decode_bytes(raw_bytes)
                encodings[encoding] += 1
                raw = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
                if not raw:
                    counts["empty_utterances"] += 1
                    continue
                if "\n" in raw:
                    counts["multiline_utterances"] += 1
                    raw = " ".join(raw.split("\n"))
                try:
                    views = build_views(raw)
                except Exception:  # noqa: BLE001 - never stop on one odd line
                    counts["parse_errors"] += 1
                    continue
                add_utterance_stats(pair_stats, raw, views)
                for start, end in views.protected_spelling:
                    placeholder_plain[views.spelling[start:end]] += 1
                speaker = str(entry.get("speaker", ""))
                record = utterance_record(
                    dialog_id=dialog.dialog_id,
                    split=dialog.split,
                    index=index,
                    speaker=speaker,
                    speaker_type=roles.get(speaker, ""),
                    views=views,
                )
                views_file.write(json.dumps(record, ensure_ascii=False) + "\n")
                utterances += 1
                split_counter["utterances"] += 1
                split_counter["dual_pairs"] += len(views.pairs)
                split_counter["dual_pairs_with_digits"] += sum(1 for p in views.pairs if p.numeric)
            counts["utterances"] += utterances
            texts_sha = sha256_bytes("".join(h + "\n" for h in text_hashes).encode("ascii"))
            manifest_rows.append(
                [
                    dialog.dialog_id,
                    dialog.split,
                    _relative(dialog.json_path, data_root),
                    sha256_bytes(json_bytes),
                    str(utterances),
                    texts_sha,
                ]
            )
            if number % 1000 == 0:
                elapsed = time.perf_counter() - started
                print(f"[convert] {number}/{len(chosen)} dialogs, {elapsed:.0f}s", flush=True)

    tag = args.tag
    manifest_path = artifact_dir / f"manifest_{tag}.tsv.gz"
    manifest_sha = _write_gzip_tsv(manifest_path, manifest_rows)
    views_sha = sha256_bytes(views_path.read_bytes())
    stats = {
        "dataset": "AI Hub 상담 음성 (dataSetSn 100), label files only",
        "category": args.category,
        "path_filter": args.path_filter or None,
        "sample_per_split": args.sample_per_split,
        "seed": args.seed,
        "discovery": dict(sorted(discovery.items())),
        "dialogs_used": len(chosen),
        "by_split": {key: dict(value) for key, value in sorted(split_counts.items())},
        "conversion": dict(sorted(counts.items())),
        "text_encodings": dict(sorted(encodings.items())),
        "text_path_resolution": dict(sorted(resolver.methods.items())),
        "pairs": finalize_pair_stats(pair_stats),
        "manifest_file": manifest_path.name,
        "manifest_sha256": manifest_sha,
        "views_sha256": views_sha,
        "views_note": "views.jsonl stays on the PC; only its sha256 is recorded here.",
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    stats_path = artifact_dir / f"convert_stats_{tag}.json"
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "views_meta.json").write_text(
        json.dumps(
            {"tag": tag, "category": args.category, "views_sha256": views_sha,
             "manifest_sha256": manifest_sha, "dialogs": len(chosen),
             "utterances": counts["utterances"]},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"[convert] views   : {views_path}  (keep on this PC)")
    print(f"[convert] manifest: {manifest_path}")
    print(f"[convert] stats   : {stats_path}")
    pairs = stats["pairs"]
    print(
        f"[convert] dialogs {len(chosen)}, utterances {counts['utterances']}, "
        f"pairs {pairs['dual_pairs']} (with digits {pairs['dual_pairs_with_digits']})"
    )
    if args.show_placeholder_labels:
        threshold = pairs["placeholder_values"]["rare_threshold"]
        print(
            f"[convert] placeholder labels seen {threshold}+ times "
            "(console only, not written to any file):"
        )
        for token, count in placeholder_plain.most_common():
            if count < threshold:
                break
            print(f"    {count:>7}  {token}")
    return stats


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True,
                        help="상담 음성 라벨 폴더(압축 해제된 JSON/TXT가 있는 곳)")
    parser.add_argument("--out-dir", type=Path, required=True,
                        help="views.jsonl을 쓸 로컬 폴더(저장소 밖이어야 함)")
    parser.add_argument("--category", default="금융",
                        help="dataSet.typeInfo.category 값 또는 경로의 폴더 이름(예: D61)")
    parser.add_argument("--path-filter", default="",
                        help="이 이름의 폴더 아래 JSON만 읽음(예: D61). 비우면 전부 읽음")
    parser.add_argument("--sample-per-split", type=int, default=0,
                        help="split별 대화 수 표본(0 = 전부)")
    parser.add_argument("--seed", type=int, default=20261220)
    parser.add_argument("--tag", default="d61")
    parser.add_argument("--artifact-dir", type=Path, default=ROOT / "artifacts" / "aihub_counsel")
    parser.add_argument("--show-placeholder-labels", action="store_true",
                        help="자주 나오는 [...] 표기를 화면에만 출력")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    convert(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
