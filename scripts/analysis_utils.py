"""
analysis_utils.py
=================
Utility functions for analysis tasks — character discovery, role normalization,
speaker statistics, etc.

Depends on parsed JSON files in data/parsed/.
"""

import json
from pathlib import Path
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PARSED_DIR = PROJECT_ROOT / "data" / "parsed"

# ─── Role type map (mirrors the one in 02_parse_script.py) ─────

ROLE_NORMALIZE = {
    "生": ("生", ""), "旦": ("旦", ""), "净": ("净", ""), "丑": ("丑", ""),
    "老生": ("生", "老生"), "小生": ("生", "小生"), "武生": ("生", "武生"),
    "红生": ("生", "红生"), "娃娃生": ("生", "娃娃生"),
    "外": ("生", "外"), "末": ("生", "末"),
    "青衣": ("旦", "青衣"), "花旦": ("旦", "花旦"), "武旦": ("旦", "武旦"),
    "老旦": ("旦", "老旦"), "刀马旦": ("旦", "刀马旦"),
    "闺门旦": ("旦", "闺门旦"), "贴": ("旦", "贴"),
    "正净": ("净", "正净"), "副净": ("净", "副净"),
    "武净": ("净", "武净"), "架子花": ("净", "架子花"), "油花脸": ("净", "油花脸"),
    "文丑": ("丑", "文丑"), "武丑": ("丑", "武丑"),
    "方巾丑": ("丑", "方巾丑"), "彩旦": ("丑", "彩旦"),
}


def normalize_role(role_text: str) -> tuple[str, str]:
    result = ROLE_NORMALIZE.get(role_text)
    if result:
        return result
    if role_text in ("生", "旦", "净", "丑"):
        return (role_text, "")
    if "生" in role_text: return ("生", role_text)
    if "旦" in role_text: return ("旦", role_text)
    if "净" in role_text or "花" in role_text: return ("净", role_text)
    if "丑" in role_text: return ("丑", role_text)
    return ("未知", role_text)


# ─── Load plays ────────────────────────────────────────────────

def load_play(play_id_or_path: str | Path) -> dict:
    """Load a single parsed play by play_id or file path."""
    if isinstance(play_id_or_path, Path) or '/' in str(play_id_or_path):
        p = Path(play_id_or_path)
    else:
        matches = list(PARSED_DIR.glob(f"{play_id_or_path}_*.json"))
        if not matches:
            raise FileNotFoundError(f"No play found with id {play_id_or_path}")
        p = matches[0]
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load_all_plays() -> list[dict]:
    """Load all parsed plays (excludes _metadata files)."""
    plays = []
    for p in sorted(PARSED_DIR.glob("*.json")):
        if p.name.startswith("_"):
            continue
        plays.append(load_play(p))
    return plays


# ─── Character utilities ───────────────────────────────────────

def get_main_characters(play: dict) -> list[dict]:
    """Get the named character list from '主要角色' section."""
    return play.get("characters", [])


def discover_all_speakers(play: dict) -> Counter:
    """Discover all speakers from dialogue segments, with their line count.

    Returns Counter of {speaker_name: line_count}.
    """
    counter = Counter()
    for act in play.get("acts", []):
        for seg in act.get("segments", []):
            if seg["type"] == "dialogue" and seg.get("speaker"):
                counter[seg["speaker"]] += 1
    return counter


def get_network_characters(play: dict, min_lines: int = 2) -> dict:
    """Get characters suitable for network analysis.

    Rule:
    - Main characters from '主要角色' table → always included
    - Other speakers with >= min_lines lines → included
    - One-liner walk-ons → excluded

    Returns:
        {
            "characters": [...],
            "main_set": {...},       # set of main character names
            "extra_set": {...},      # set of extra character names
            "speaker_counts": {...}  # all speakers with counts
        }
    """
    main_chars = get_main_characters(play)
    main_names = {c["name"] for c in main_chars}
    all_speakers = discover_all_speakers(play)

    extra_names = set()
    for spk, count in all_speakers.items():
        if spk not in main_names and count >= min_lines:
            extra_names.add(spk)

    all_characters = list(main_chars)
    for name in sorted(extra_names):
        all_characters.append({
            "name": name,
            "type": "",
            "subtype": "",
            "source_text": "",
        })

    return {
        "characters": all_characters,
        "main_set": main_names,
        "extra_set": extra_names,
        "speaker_counts": dict(all_speakers),
    }


def compute_role_distribution(plays: list[dict] | None = None) -> dict:
    """Compute role type distribution across all (or given) plays.

    Returns: {
        "main_category": { "生": count, "旦": count, ... },
        "subtype": { "老生": count, "青衣": count, ... },
        "total_characters": int,
        "total_plays": int,
    }
    """
    if plays is None:
        plays = load_all_plays()

    main_cat = Counter()
    sub_cat = Counter()
    total_chars = 0
    total_plays = 0

    for play in plays:
        total_plays += 1
        for c in play.get("characters", []):
            total_chars += 1
            main_cat[c.get("type", "未知")] += 1
            if c.get("subtype"):
                sub_cat[c["subtype"]] += 1

    return {
        "main_category": dict(main_cat.most_common()),
        "subtype": dict(sub_cat.most_common()),
        "total_characters": total_chars,
        "total_plays": total_plays,
    }


# ─── Co-occurrence network ─────────────────────────────────────

def build_cooccurrence_network(play: dict, min_lines: int = 2) -> dict:
    """Build a character co-occurrence network from dialogue segments.

    Two characters are linked if they appear in the same scene/act
    (speaking one after the other, or within N lines of each other).

    Returns ECharts-compatible graph format:
        {
            "nodes": [{"name": "...", "category": "...", "symbolSize": N}, ...],
            "links": [{"source": "...", "target": "...", "value": N}, ...],
            "categories": [{"name": "生"}, {"name": "旦"}, ...]
        }
    """
    net = get_network_characters(play, min_lines)
    char_names = {c["name"] for c in net["characters"]}
    name_to_role = {}
    for c in play.get("characters", []):
        name_to_role[c["name"]] = c.get("type", "")

    # Build adjacency from sequential dialogue pairs
    adjacency = Counter()
    node_speaker_count = Counter()

    for act in play.get("acts", []):
        segs = act.get("segments", [])
        prev_speaker = None
        for seg in segs:
            if seg["type"] != "dialogue" or not seg.get("speaker"):
                prev_speaker = None
                continue
            speaker = seg["speaker"]
            if speaker not in char_names:
                continue
            node_speaker_count[speaker] += 1

            if prev_speaker and prev_speaker != speaker:
                edge = tuple(sorted([prev_speaker, speaker]))
                adjacency[edge] += 1
            prev_speaker = speaker

    # Build nodes
    max_count = max(node_speaker_count.values()) if node_speaker_count else 1
    categories = ["生", "旦", "净", "丑", ""]
    cat_names = {c: i for i, c in enumerate(categories)}

    nodes = []
    for name in char_names:
        count = node_speaker_count.get(name, 0)
        role = name_to_role.get(name, "")
        cat_idx = cat_names.get(role, len(categories) - 1)
        nodes.append({
            "name": name,
            "category": cat_idx,
            "symbolSize": max(10, 20 * count / max_count),
            "role": role,
        })

    # Build links
    links = []
    for (a, b), weight in adjacency.most_common():
        if a in char_names and b in char_names:
            links.append({
                "source": a,
                "target": b,
                "value": weight,
            })

    return {
        "nodes": nodes,
        "links": links,
        "categories": [{"name": c} for c in categories],
    }


# ─── Summary stats for metadata ────────────────────────────────

def enrich_metadata(entry: dict, play: dict) -> dict:
    """Add enriched stats to a metadata entry."""
    net = get_network_characters(play, min_lines=2)
    entry["num_speakers"] = len(net["speaker_counts"])
    entry["num_network_chars"] = len(net["characters"])
    entry["num_extra_chars"] = len(net["extra_set"])
    return entry
