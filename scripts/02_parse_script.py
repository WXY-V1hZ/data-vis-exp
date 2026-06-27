"""
02_parse_script.py
==================
Step 2: Parse raw extracted text into structured JSON.

Reads from: data/raw_texts/<play_id>_<title>.txt
Writes to:  data/parsed/<play_id>_<title>.json

Output JSON schema:
{
  "play_id": "01001001",
  "title": "空城计",
  "source_name": "",
  "characters": [
    {"name": "诸葛亮", "type": "老生", "subtype": "", "source_text": "诸葛亮：老生"}
  ],
  "acts": [
    {
      "act": 1,
      "name": "第一场",
      "segments": [
        {"type": "stage_direction", "text": "二童儿同上，诸葛亮上。", "raw": "..."},
        {"type": "dialogue", "speaker": "诸葛亮", "mode": "念", "text": "兵扎祁山地，要擒司马懿。", "raw": "..."}
      ]
    }
  ],
  "summary": "...",
  "source_url": "..."
}
"""

import re
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw_texts"
OUTPUT_DIR = PROJECT_ROOT / "data" / "parsed"


# ─── Role type normalization ─────────────────────────────────────
# Maps raw role labels to 生/旦/净/丑 and records the subtype.

ROLE_NORMALIZE = {
    # 大类
    "生": ("生", ""), "旦": ("旦", ""), "净": ("净", ""), "丑": ("丑", ""),
    # 生行
    "老生": ("生", "老生"), "小生": ("生", "小生"), "武生": ("生", "武生"),
    "红生": ("生", "红生"), "娃娃生": ("生", "娃娃生"),
    "外": ("生", "外"), "末": ("生", "末"),
    # 旦行
    "青衣": ("旦", "青衣"), "花旦": ("旦", "花旦"), "武旦": ("旦", "武旦"),
    "老旦": ("旦", "老旦"), "刀马旦": ("旦", "刀马旦"),
    "闺门旦": ("旦", "闺门旦"), "贴": ("旦", "贴"),
    # 净行
    "正净": ("净", "正净"), "副净": ("净", "副净"),
    "武净": ("净", "武净"), "架子花": ("净", "架子花"),
    "油花脸": ("净", "油花脸"),
    # 丑行
    "文丑": ("丑", "文丑"), "武丑": ("丑", "武丑"),
    "方巾丑": ("丑", "方巾丑"), "彩旦": ("丑", "彩旦"),
}


def normalize_role(role_text: str) -> tuple[str, str]:
    """Normalize a role label to (main_category, subtype).

    Examples:
        "老生" -> ("生", "老生")
        "旦"   -> ("旦", "")
        "外"   -> ("生", "外")
        "彩旦" -> ("丑", "彩旦")   # 彩旦实际归丑行
    """
    result = ROLE_NORMALIZE.get(role_text)
    if result:
        return result
    # Try to guess from the raw text
    if role_text in ("生", "旦", "净", "丑"):
        return (role_text, "")
    if "生" in role_text:
        return ("生", role_text)
    if "旦" in role_text:
        return ("旦", role_text)
    if "净" in role_text or "花" in role_text:
        return ("净", role_text)
    if "丑" in role_text:
        return ("丑", role_text)
    return ("未知", role_text)


# ─── Regex patterns ──────────────────────────────────────────────

# Scene header: 【第一场】, 【第二场】, 【第一本】, 【第二幕】
RE_SCENE = re.compile(r"^【[第][一二三四五六七八九十百零\d]+[场本幕]】$")

# Title line in 《》
RE_TITLE_BRACKET = re.compile(r"《([^》]+)》")

# Character section header
RE_CHAR_SECTION = re.compile(r"^主要角色")

# Character entry: "诸葛亮：老生" or "诸葛亮:老生"
RE_CHAR_ENTRY = re.compile(r"^(\S{2,4})[：:]\s*(\S+)")

# Speaker followed by whitespace then (mode) or 【mode】
# e.g. "诸葛亮　　（念）" or "诸葛亮　　【西皮原板】" or "蔿贾　　（点绛唇）"
RE_SPEAKER_MODE = re.compile(
    r"^([一-鿿·]{2,6})"     # speaker name (2-6 Chinese chars)
    r"[　 ]+"                          # whitespace (full-width or half)
    r"[（【]"                          # opening bracket
    r"([^）】]*)"                      # mode text
    r"[）】]"                          # closing bracket
)

# Pure stage direction lines: （...） at start of line
RE_STAGE_DIR = re.compile(r"^（([^）]*)）\s*$")

# Page header with just number: e.g. "中国京剧戏考 空城计 1"
RE_PAGE_HEADER = re.compile(r"^[一-鿿\s]+[\d]+$")


def clean_text(text: str) -> str:
    """Normalize whitespace."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def is_continuation_line(line: str) -> bool:
    """Check if a line is continuation text (indented, no speaker name).

    Continuation lines are lines with only whitespace prefix
    followed by text content, continuing the previous speaker.
    """
    stripped = line.strip()
    if not stripped:
        return False
    # Line starts with whitespace (indent) and has no speaker pattern
    if line[0] in "　 \t":
        return True
    return False


# Known source names that appear in page headers
PAGE_HEADER_SOURCES = [
    "中国京剧戏考", "国剧大成", "京剧汇编", "京剧丛刊",
    "传统剧目汇编", "中国传统戏曲剧本选集", "京剧集成",
    "京剧流派剧目荟萃", "戏考大全", "传统戏曲剧目资料汇编",
    "剧学月刊", "戏典", "京剧戏典", "修订平剧选",
]

# Patterns for internal page header/footer lines (repeated on every page)
RE_PAGE_FOOTER_URL = re.compile(r"^https?://scripts\.xikao\.com/play/\d{8}")
RE_PAINTED_PAGE_NUM = re.compile(r"^\d{1,2}$")  # standalone page number


def is_page_noise_line(line: str, known_title: str = "") -> bool:
    """Check if a line is page footer/header noise repeated on every page."""
    stripped = line.strip()
    if not stripped:
        return True

    # URL lines (footer)
    if "http://" in stripped or "https://" in stripped:
        return True
    # TCPDF footer
    if "Powered by TCPDF" in stripped:
        return True

    # Standalone page number
    if RE_PAINTED_PAGE_NUM.match(stripped):
        return True

    # Source name lines (page header): "中国京剧戏考"
    if stripped in PAGE_HEADER_SOURCES:
        return True
    # Source name + play title: "中国京剧戏考 空城计"
    for src in PAGE_HEADER_SOURCES:
        if stripped.startswith(src) and len(stripped) < 40:
            # But allow "根据《戏考》第一册整理" (starts with 根据)
            if not stripped.startswith("根据"):
                return True

    # Title line 《》 in page headers (but NOT in character section)
    if known_title and known_title in stripped and "《" in stripped:
        # Only filter if it's a short standalone title line (page header)
        if len(stripped) < 30:
            # But NOT if it's "《空城计》（一名：《抚琴退兵》）" (info header)
            if "一名" not in stripped and "又名" not in stripped:
                return True

    # Date-only lines
    if re.match(r"^\d{4}-\d{2}-\d{2}$", stripped):
        return True

    return False


def extract_title_from_text(text: str) -> str:
    """Extract play title from the header area."""
    for line in text.split("\n")[:15]:
        line = line.strip()
        # Try 《》
        m = RE_TITLE_BRACKET.search(line)
        if m:
            return m.group(1)
    return ""


def parse_characters(lines: list[str], start_idx: int) -> tuple[list[dict], int]:
    """Parse the '主要角色' section."""
    chars = []
    i = start_idx
    # Skip header line
    i += 1
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        m = RE_CHAR_ENTRY.match(line)
        if not m:
            break
        name, role_type = m.group(1), m.group(2)
        main_role, sub_role = normalize_role(role_type)
        chars.append({
            "name": name,
            "type": main_role,       # 归一化大类: 生/旦/净/丑
            "subtype": sub_role,     # 原始子类: 老生/青衣/…
            "source_text": line,
        })
        i += 1
    return chars, i


def classify_line(line: str, prev_speaker: str = "") -> dict | None:
    """Classify a single non-empty line into a structured segment.

    Returns:
      - dialogue segment
      - stage_direction segment
      - continuation segment (belongs to previous speaker)
      - narrative segment
      - None (noise)
    """
    stripped = line.strip()
    if not stripped:
        return None

    # Stage direction: （...）
    m_sd = RE_STAGE_DIR.match(stripped)
    if m_sd:
        return {"type": "stage_direction", "text": m_sd.group(1), "raw": line}

    # Speaker + mode: e.g., "诸葛亮　　（念）　　兵扎祁山地"
    m_sm = RE_SPEAKER_MODE.match(stripped)
    if m_sm:
        speaker = m_sm.group(1)
        mode = m_sm.group(2)
        # Everything after the mode bracket
        after = stripped[m_sm.end():].strip()
        # Also strip leading ：: or whitespace
        after = after.lstrip("：:　 ")
        return {
            "type": "dialogue",
            "speaker": speaker,
            "mode": mode,
            "text": after,
            "continuation": "",
            "raw": line,
        }

    # Continuation line (indented, continuing previous speaker's text)
    # Only if line starts with whitespace
    if is_continuation_line(line) and prev_speaker:
        return {
            "type": "continuation",
            "text": stripped,
            "raw": line,
        }

    # Scene header already handled before calling this

    # End markers
    if "（完）" in stripped or "(完)" in stripped or "——剧终——" in stripped:
        return {"type": "end_marker", "text": stripped, "raw": line}

    # Fallback: narrative / description
    return {"type": "narrative", "text": stripped, "raw": line}


def parse_script(text: str) -> dict:
    """Parse full script text into structured JSON."""
    text = clean_text(text)
    lines = text.split("\n")

    result = {
        "play_id": "",
        "title": "",
        "source_name": "",
        "characters": [],
        "acts": [],
        "summary": "",
        "source_url": "",
    }

    # Extract title
    result["title"] = extract_title_from_text(text)

    # ── Phase 1: scan header area (before first scene) ──
    # Find first scene header
    first_scene_idx = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if RE_SCENE.match(stripped):
            first_scene_idx = idx
            break

    header_lines = lines[:first_scene_idx] if first_scene_idx else lines

    # Parse character section within header lines
    char_section_start = None
    for idx, line in enumerate(header_lines):
        if RE_CHAR_SECTION.match(line.strip()):
            char_section_start = idx
            break

    if char_section_start is not None:
        result["characters"], _ = parse_characters(header_lines, char_section_start)

    # Collect summary from header.
    # Also track max header line index consumed (for body start with no scenes).
    # Stop once we hit dialogue or stage direction content (for plays without scene headers).
    in_summary = False
    summary_parts = []
    max_header_idx = 0
    for hl_idx, line in enumerate(header_lines):
        stripped = line.strip()
        if not stripped or is_page_noise_line(stripped):
            continue
        # Stop at first sign of dialogue/stage direction content (no scene header plays)
        if first_scene_idx is None:
            if RE_SPEAKER_MODE.match(stripped) or RE_STAGE_DIR.match(stripped):
                break
        if RE_CHAR_SECTION.match(stripped):
            in_summary = True
            max_header_idx = max(max_header_idx, hl_idx)
            continue
        if result["characters"] and any(
            stripped == c["source_text"] for c in result["characters"]
        ):
            max_header_idx = max(max_header_idx, hl_idx)
            continue
        if stripped.startswith("根据"):
            result["source_name"] = stripped
            max_header_idx = max(max_header_idx, hl_idx)
            continue
        if stripped.startswith("http"):
            result["source_url"] = stripped
            continue
        if stripped.startswith("情节") or stripped.startswith("注释"):
            in_summary = True
            max_header_idx = max(max_header_idx, hl_idx)
            continue
        # Skip title lines
        if "《" in stripped and len(stripped) < 30:
            max_header_idx = max(max_header_idx, hl_idx)
            continue
        if in_summary and stripped:
            summary_parts.append(stripped)
            max_header_idx = max(max_header_idx, hl_idx)

    result["summary"] = "\n".join(summary_parts)

    # ── Phase 2: find body start (where actual play content begins) ──
    # Body starts after summary + source attribution
    body_start = 0
    if first_scene_idx is not None:
        body_start = first_scene_idx
    else:
        # No scene headers: body starts after the last consumed header line
        body_start = max_header_idx + 1

    # ── Phase 3: parse content into segments ──
    # If there are scene headers, split by them.
    # If not, treat all body content as one continuous segment block.

    # Collect all scene boundaries
    scene_boundaries = []
    for idx, line in enumerate(lines):
        if RE_SCENE.match(line.strip()):
            scene_boundaries.append(idx)

    if scene_boundaries:
        # Parse by scenes
        act_num = 0
        for sb_idx, sb in enumerate(scene_boundaries):
            act_num += 1
            scene_name = lines[sb].strip().strip("【】")
            start = sb + 1
            # End is next scene boundary or end of file
            end = scene_boundaries[sb_idx + 1] if sb_idx + 1 < len(scene_boundaries) else len(lines)

            segments, _ = parse_segment_block(lines, start, end, result["title"])
            result["acts"].append({
                "act": act_num,
                "name": scene_name,
                "segments": segments,
            })
    else:
        # No scene headers: treat all body as one continuous segment block
        segments, _ = parse_segment_block(lines, body_start, len(lines), result["title"])
        if segments:
            result["acts"].append({
                "act": 1,
                "name": "全剧",
                "segments": segments,
            })

    return result


def parse_segment_block(
    lines: list[str], start: int, end: int, known_title: str = ""
) -> tuple[list[dict], int]:
    """Parse a range of lines into segments (dialogues, stage directions, etc.).

    Returns (segments, next_idx).
    """
    segments = []
    active_speaker = ""
    i = start

    while i < min(end, len(lines)):
        stripped = lines[i].strip()

        if not stripped:
            i += 1
            continue

        if is_page_noise_line(stripped, known_title):
            i += 1
            continue

        # Check for scene header (shouldn't be inside a block, but just in case)
        if RE_SCENE.match(stripped):
            break

        # End markers
        if "（完）" in stripped or "(完)" in stripped or "——剧终——" in stripped:
            segments.append({"type": "end_marker", "text": stripped, "raw": lines[i]})
            i += 1
            break

        seg = classify_line(lines[i], active_speaker)

        if seg is None:
            i += 1
            continue

        # Handle continuation: append text to previous dialogue
        if seg["type"] == "continuation":
            if segments and segments[-1]["type"] == "dialogue":
                prev = segments[-1]
                if prev.get("continuation"):
                    prev["continuation"] += "\n" + seg["text"]
                else:
                    prev["continuation"] = seg["text"]
            elif segments:
                if segments[-1].get("text"):
                    segments[-1]["text"] += "\n" + seg["text"]
            i += 1
            continue

        # Track active speaker for continuation detection
        if seg["type"] == "dialogue":
            active_speaker = seg["speaker"]
        elif seg["type"] == "stage_direction":
            active_speaker = ""

        segments.append(seg)
        i += 1

    return segments, i


def main():
    txt_files = sorted(RAW_DIR.glob("*.txt"))
    txt_files = [f for f in txt_files if f.name != "_metadata.csv"]

    if not txt_files:
        print(f"No text files found in {RAW_DIR}")
        print("Run scripts/01_extract_pdfs.py first.")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    success = 0
    errors = 0

    print(f"Parsing {len(txt_files)} script files...")

    for txt_path in txt_files:
        try:
            text = txt_path.read_text(encoding="utf-8")
            parsed = parse_script(text)

            # Use filename to set play_id and title fallback
            stem = txt_path.stem
            parts = stem.split("_", 1)
            if len(parts) == 2:
                parsed["play_id"] = parts[0]
                if not parsed["title"]:
                    parsed["title"] = parts[1]

            # Write JSON
            out_path = OUTPUT_DIR / f"{stem}.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(parsed, f, ensure_ascii=False, indent=2)

            success += 1
            if success % 100 == 0:
                print(f"  ... {success} scripts parsed")

        except Exception as e:
            print(f"  [ERROR] Failed to parse {txt_path.name}: {e}")
            errors += 1

    print(f"\nDone: {success} parsed, {errors} errors.")
    print(f"Output: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
