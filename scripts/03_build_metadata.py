"""
03_build_metadata.py
====================
Step 3: Aggregate all parsed JSON into a master metadata table and summary stats.

Reads from: data/parsed/*.json
Reads also: 京剧剧本/数据说明.xlsx (source name mapping)
Writes to:  data/parsed/_plays_metadata.json   (full metadata array)
            data/parsed/_plays_metadata.csv     (tabular form)
            data/parsed/_dataset_summary.txt    (human-readable stats)
"""

import json
import csv
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PARSED_DIR = PROJECT_ROOT / "data" / "parsed"
SCRIPTS_DIR = PROJECT_ROOT / "京剧剧本"


def load_source_map() -> dict[str, str]:
    """Load source code -> source name mapping from 数据说明.xlsx."""
    source_map = {}
    xlsx_path = SCRIPTS_DIR / "数据说明.xlsx"
    if not xlsx_path.exists():
        print("  [WARN] 数据说明.xlsx not found; source names will be codes.")
        return source_map

    try:
        with zipfile.ZipFile(xlsx_path) as z:
            ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            ss_xml = ET.fromstring(z.read("xl/sharedStrings.xml"))
            strings = [
                si.find("s:t", ns).text or ""
                for si in ss_xml.findall("s:si", ns)
            ]

            sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
            for row in sheet.findall(".//s:row", ns):
                cells = row.findall("s:c", ns)
                if len(cells) < 2:
                    continue

                # Column A (index 0): source name
                # Column B (index 1): source code (int or str)
                name_cell = cells[0].find("s:v", ns)
                code_cell = cells[1].find("s:v", ns)

                if name_cell is None or name_cell.text is None:
                    continue
                if code_cell is None or code_cell.text is None:
                    continue

                # Source name
                name_idx = name_cell.text
                src_name = strings[int(name_idx)] if name_idx.isdigit() else ""

                # Source code (integer or string reference)
                code_text = code_cell.text.strip()
                try:
                    code_int = int(code_text)
                    src_code = f"{code_int:08d}"
                except ValueError:
                    # Try as shared string index
                    if code_text.isdigit():
                        src_code = strings[int(code_text)]
                    else:
                        src_code = code_text

                source_map[src_code] = src_name

        print(f"  Loaded {len(source_map)} source name mappings.")
    except Exception as e:
        print(f"  [WARN] Could not parse xlsx source map: {e}")

    return source_map


def compute_play_stats(play: dict) -> dict:
    """Compute summary statistics for one parsed play."""
    chars = play.get("characters", [])
    acts = play.get("acts", [])

    total_segments = 0
    dialogue_count = 0
    stage_dir_count = 0
    song_count = 0
    speakers = set()

    for act in acts:
        for seg in act.get("segments", []):
            total_segments += 1
            seg_type = seg.get("type", "")
            if seg_type == "dialogue":
                dialogue_count += 1
                mode = seg.get("mode", "")
                if "唱" in mode:
                    song_count += 1
                if seg.get("speaker"):
                    speakers.add(seg["speaker"])
            elif seg_type in ("stage_direction", "mixed"):
                stage_dir_count += 1

    return {
        "num_characters_raw": len(chars),
        "num_acts": len(acts),
        "num_segments": total_segments,
        "num_dialogues": dialogue_count,
        "num_songs": song_count,
        "num_stage_directions": stage_dir_count,
        "num_unique_speakers": len(speakers),
        "has_summary": bool(play.get("summary", "").strip()),
    }


def main():
    json_files = sorted(PARSED_DIR.glob("*.json"))
    json_files = [f for f in json_files if not f.name.startswith("_")]

    if not json_files:
        print(f"No parsed JSON files found in {PARSED_DIR}")
        print("Run scripts/02_parse_script.py first.")
        sys.exit(1)

    print(f"Found {len(json_files)} parsed plays.")
    source_map = load_source_map()

    # Source distribution
    source_counter = Counter()
    all_plays = []

    for jf in json_files:
        try:
            with open(jf, "r", encoding="utf-8") as f:
                play = json.load(f)
        except Exception as e:
            print(f"  [ERROR] Cannot read {jf.name}: {e}")
            continue

        # Extract source code: first 2 digits of play_id → 8-digit code
        play_id = play.get("play_id", jf.stem.split("_")[0])
        prefix_2 = play_id[:2] if len(play_id) >= 2 and play_id[:2].isdigit() else None

        # Match against source_map keys by 2-digit prefix
        source_name = ""
        if prefix_2:
            for s_code, s_name in source_map.items():
                if s_code.startswith(prefix_2):
                    source_name = s_name
                    break

        label = source_name if source_name else (prefix_2 + "000000" if prefix_2 else "unknown")

        stats = compute_play_stats(play)

        entry = {
            "play_id": play_id,
            "title": play.get("title", ""),
            "source_name": source_name,
            "filename": jf.name,
            **stats,
        }
        all_plays.append(entry)

        source_counter[label] += 1

    # ── Write full metadata ──
    meta_json_path = PARSED_DIR / "_plays_metadata.json"
    with open(meta_json_path, "w", encoding="utf-8") as f:
        json.dump(all_plays, f, ensure_ascii=False, indent=2)
    print(f"\nMetadata JSON: {meta_json_path} ({len(all_plays)} plays)")

    # ── Write tabular CSV ──
    if all_plays:
        meta_csv_path = PARSED_DIR / "_plays_metadata.csv"
        fieldnames = list(all_plays[0].keys())
        with open(meta_csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_plays)
        print(f"Metadata CSV:  {meta_csv_path}")

    # ── Write summary report ──
    total_segments = sum(p["num_segments"] for p in all_plays)
    total_songs = sum(p["num_songs"] for p in all_plays)
    total_dialogues = sum(p["num_dialogues"] for p in all_plays)

    summary_lines = [
        "=" * 60,
        "  Dataset Summary — 京剧剧本可视化分析",
        "=" * 60,
        f"  Total plays:             {len(all_plays)}",
        f"  Total sources:           {len(source_counter)}",
        f"  Total segments:          {total_segments}",
        f"  Total dialogues:         {total_dialogues}",
        f"  Total songs (唱段):      {total_songs}",
        f"  Avg segments/play:       {total_segments / max(len(all_plays), 1):.1f}",
        f"  Avg acts/play:           {sum(p['num_acts'] for p in all_plays) / max(len(all_plays), 1):.1f}",
        "",
        "  Source distribution:",
    ]

    for name, count in source_counter.most_common():
        summary_lines.append(f"    {name:20s}  {count:4d} plays")

    summary_lines.append("=" * 60)

    summary_path = PARSED_DIR / "_dataset_summary.txt"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("\n".join(summary_lines))

    print("\n".join(summary_lines))


if __name__ == "__main__":
    main()
