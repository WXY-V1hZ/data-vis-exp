"""
04_preintegration_analysis.py
=============================
Generate analysis artifacts for tasks 1-4, stopping before the final
interactive visual analytics integration.

Reads from: data/parsed/*.json
Writes to:  data/analysis/01_roles/
            data/analysis/02_networks/
            data/analysis/03_themes/
            data/analysis/04_narrative/
            data/analysis/_preintegration_manifest.json
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Iterable

from analysis_utils import (
    build_cooccurrence_network,
    discover_all_speakers,
    get_network_characters,
    load_all_plays,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANALYSIS_DIR = PROJECT_ROOT / "data" / "analysis"


ROLE_ORDER = ["生", "旦", "净", "丑", "未知"]

ROLE_RULES = {
    "旦": {
        "老旦": ["太君", "老夫人", "母", "婆", "妈妈", "乳娘", "老旦"],
        "青衣": ["夫人", "娘子", "妻", "妃", "后", "王后", "太后"],
        "花旦": ["小姐", "姑娘", "丫鬟", "侍女", "宫女", "小旦"],
        "武旦": ["女将", "穆桂英", "樊梨花"],
    },
    "净": {
        "花脸": ["张飞", "李逵", "包拯", "包公", "曹操", "窦尔敦", "项羽"],
        "武净": ["番王", "大王", "寨主", "元帅", "将军", "先锋"],
    },
    "丑": {
        "文丑": ["店家", "酒保", "小二", "家院", "院子", "门子", "书童", "报子", "旗牌"],
        "武丑": ["衙役", "皂隶", "禁子", "牢头", "差役", "公差", "校尉"],
        "彩旦": ["媒婆", "婆子"],
    },
    "生": {
        "老生": ["老爷", "老丈", "父", "伯", "叔", "丞相", "太守", "大人", "员外", "先生"],
        "小生": ["公子", "书生", "相公", "秀才", "郎", "少爷", "儿"],
        "武生": ["武生", "将", "校", "军", "兵", "卒", "探子", "中军"],
    },
}

GENRE_RULES = {
    "历史军事": ["三国", "汉", "唐", "宋", "明", "秦", "楚", "战", "兵", "军", "将", "阵", "关", "城", "国", "王", "帝", "曹", "刘", "诸葛", "岳", "杨家"],
    "家庭伦理": ["母", "父", "子", "女", "夫", "妻", "家", "孝", "教子", "探母", "认亲", "嫁", "婚", "婆媳"],
    "公案司法": ["包公", "案", "审", "断", "判", "冤", "狱", "牢", "衙", "刑", "告状", "伸冤"],
    "爱情婚姻": ["情", "姻", "鸳鸯", "佳人", "小姐", "公子", "夫妻", "赠", "拜月", "私订"],
    "神怪宗教": ["神", "仙", "鬼", "妖", "佛", "道", "观音", "天宫", "地府", "阴司", "梦"],
    "义侠复仇": ["义", "侠", "仇", "报仇", "救", "劫", "盗", "山寨", "英雄", "豪杰"],
}

THEME_RULES = {
    "忠义家国": ["忠", "义", "国", "朝", "君", "臣", "报国", "奸", "贼", "叛", "保驾", "社稷"],
    "家庭伦理": ["父", "母", "儿", "女", "夫", "妻", "孝", "家", "教子", "认亲", "兄", "弟", "婆"],
    "爱情婚姻": ["情", "爱", "姻", "婚", "嫁", "佳人", "小姐", "公子", "鸳鸯", "夫妻", "私订"],
    "公案法理": ["案", "审", "断", "冤", "罪", "牢", "狱", "衙", "刑", "包公", "告状"],
    "战争谋略": ["战", "兵", "军", "将", "阵", "计", "城", "杀", "败", "马", "帅", "先锋"],
    "身份流转": ["改扮", "私访", "逃", "离", "寻", "赶考", "投亲", "落难", "卖身", "认亲"],
    "神怪因果": ["神", "仙", "鬼", "妖", "佛", "道", "梦", "阴司", "地府", "报应", "因果"],
    "清官忠奸": ["清官", "包公", "奸臣", "忠臣", "陷害", "奏", "参", "赦", "斩"],
}

TENSION_KEYWORDS = ["杀", "斩", "打", "战", "兵", "军", "追", "拿", "捉", "逃", "哭", "恨", "怒", "急", "冤", "仇", "死", "败", "惊", "险"]
RESOLUTION_KEYWORDS = ["喜", "笑", "谢", "拜", "团圆", "相认", "赦", "封", "赏", "归", "还", "救", "明白", "真情"]
ACTION_KEYWORDS = ["上", "下", "同上", "同下", "打", "杀", "追", "走", "跑", "跪", "拜", "哭", "笑", "起", "擒"]


def ensure_dirs() -> None:
    for subdir in ["01_roles", "02_networks", "03_themes", "04_narrative"]:
        (ANALYSIS_DIR / subdir).mkdir(parents=True, exist_ok=True)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        keys: list[str] = []
        seen = set()
        for row in rows:
            for key in row:
                if key not in seen:
                    seen.add(key)
                    keys.append(key)
        fieldnames = keys
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def source_code(play: dict) -> str:
    play_id = play.get("play_id", "")
    return f"{play_id[:2]}000000" if len(play_id) >= 2 else "unknown"


def source_label(play: dict) -> str:
    return play.get("source_name") or source_code(play)


def iter_segments(play: dict) -> Iterable[dict]:
    for act in play.get("acts", []):
        for seg in act.get("segments", []):
            yield seg


def iter_dialogues(play: dict) -> Iterable[dict]:
    for seg in iter_segments(play):
        if seg.get("type") == "dialogue" and seg.get("speaker"):
            yield seg


def segment_text(seg: dict) -> str:
    return "".join([seg.get("text", ""), seg.get("continuation", "") or "", seg.get("raw", "") or ""])


def play_text(play: dict, include_raw: bool = False) -> str:
    parts = [play.get("title", ""), play.get("summary", "")]
    for seg in iter_segments(play):
        if include_raw:
            parts.append(segment_text(seg))
        else:
            parts.append(seg.get("text", ""))
            parts.append(seg.get("continuation", "") or "")
    return "\n".join(part for part in parts if part)


def keyword_count(text: str, keywords: list[str]) -> int:
    return sum(text.count(keyword) for keyword in keywords)


def keyword_hits(text: str, keywords: list[str]) -> dict[str, int]:
    return {keyword: text.count(keyword) for keyword in keywords if text.count(keyword) > 0}


def classify_by_rules(text: str, rules: dict[str, list[str]]) -> tuple[str, dict[str, int]]:
    scores = {label: keyword_count(text, kws) for label, kws in rules.items()}
    best_label, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score <= 0:
        return "其他", scores
    return best_label, scores


def build_name_role_prior(plays: list[dict]) -> dict[str, dict]:
    counts: dict[str, Counter] = defaultdict(Counter)
    subtype_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for play in plays:
        for char in play.get("characters", []):
            name = char.get("name", "")
            role = char.get("type") or "未知"
            if name and role in ROLE_ORDER:
                counts[name][role] += 1
                subtype = char.get("subtype", "")
                if subtype:
                    subtype_counts[(name, role)][subtype] += 1

    prior = {}
    for name, counter in counts.items():
        total = sum(counter.values())
        role, count = counter.most_common(1)[0]
        subtype = ""
        subtype_counter = subtype_counts.get((name, role))
        if subtype_counter:
            subtype = subtype_counter.most_common(1)[0][0]
        prior[name] = {
            "role_type": role,
            "subtype": subtype,
            "support": total,
            "confidence": count / total if total else 0,
        }
    return prior


def infer_role_from_name(name: str, prior: dict[str, dict]) -> dict:
    if name in prior and prior[name]["role_type"] != "未知":
        p = prior[name]
        confidence = min(0.95, 0.62 + 0.07 * math.log1p(p["support"]) + 0.2 * p["confidence"])
        return {
            "role_type": p["role_type"],
            "subtype": p["subtype"],
            "confidence": round(confidence, 3),
            "method": "cross_play_name_prior",
            "evidence": f"同名角色在已标注角色表中出现{p['support']}次",
        }

    best = {"role_type": "未知", "subtype": "", "confidence": 0.25, "method": "fallback", "evidence": "无稳定规则命中"}
    for role, subtype_rules in ROLE_RULES.items():
        for subtype, keywords in subtype_rules.items():
            hits = [kw for kw in keywords if kw in name]
            if hits:
                base = 0.68 if len(hits) == 1 else 0.78
                return {
                    "role_type": role,
                    "subtype": subtype,
                    "confidence": round(min(0.9, base + 0.03 * len(name)), 3),
                    "method": "name_keyword_rule",
                    "evidence": "、".join(hits[:5]),
                }
    return best


def analyze_roles(plays: list[dict]) -> dict:
    name_prior = build_name_role_prior(plays)
    rows = []
    source_role_counts: dict[str, Counter] = defaultdict(Counter)
    feature_by_role: dict[str, Counter] = defaultdict(Counter)
    subtype_by_role: dict[str, Counter] = defaultdict(Counter)
    inference_counter = Counter()

    for play in plays:
        network_chars = get_network_characters(play, min_lines=2)
        speaker_counts = Counter(network_chars["speaker_counts"])
        known_by_name = {char.get("name", ""): char for char in play.get("characters", [])}

        for char in network_chars["characters"]:
            name = char.get("name", "")
            known = known_by_name.get(name)
            line_count = speaker_counts.get(name, 0)
            if known and known.get("type"):
                role_type = known.get("type") or "未知"
                subtype = known.get("subtype") or ""
                confidence = 1.0
                method = "source_annotation"
                evidence = known.get("source_text", "")
                source = "annotated"
            else:
                inferred = infer_role_from_name(name, name_prior)
                role_type = inferred["role_type"]
                subtype = inferred["subtype"]
                confidence = inferred["confidence"]
                method = inferred["method"]
                evidence = inferred["evidence"]
                source = "inferred"

            inference_counter[source] += 1
            source_role_counts[source_label(play)][role_type] += 1
            if subtype:
                subtype_by_role[role_type][subtype] += 1
            for token in [name[-1:] if name else "", name[-2:] if len(name) >= 2 else ""]:
                if token:
                    feature_by_role[role_type][token] += 1

            rows.append({
                "play_id": play.get("play_id", ""),
                "title": play.get("title", ""),
                "source_code": source_code(play),
                "source_name": source_label(play),
                "character": name,
                "line_count": line_count,
                "role_type": role_type,
                "subtype": subtype,
                "role_source": source,
                "confidence": confidence,
                "method": method,
                "evidence": evidence,
            })

    source_rows = []
    for src, counter in sorted(source_role_counts.items()):
        total = sum(counter.values())
        row = {"source_name": src, "total_characters": total}
        for role in ROLE_ORDER:
            row[f"{role}_count"] = counter.get(role, 0)
            row[f"{role}_ratio"] = round(counter.get(role, 0) / total, 4) if total else 0
        source_rows.append(row)

    role_patterns = {
        role: {
            "top_name_suffixes": feature_by_role[role].most_common(20),
            "top_subtypes": subtype_by_role[role].most_common(20),
        }
        for role in ROLE_ORDER
    }
    summary = {
        "total_character_records": len(rows),
        "annotated_records": inference_counter["annotated"],
        "inferred_records": inference_counter["inferred"],
        "role_distribution": Counter(row["role_type"] for row in rows),
        "method_distribution": Counter(row["method"] for row in rows),
        "source_proxy_note": "当前数据未提供统一创作年代；此处使用数据来源批次作为跨时期/跨来源比较代理。",
    }
    summary = json.loads(json.dumps(summary, ensure_ascii=False, default=dict))

    out_dir = ANALYSIS_DIR / "01_roles"
    write_csv(out_dir / "character_roles.csv", rows)
    write_csv(out_dir / "role_distribution_by_source.csv", source_rows)
    write_json(out_dir / "role_feature_patterns.json", role_patterns)
    write_json(out_dir / "role_summary.json", summary)
    return {
        "rows": len(rows),
        "files": [
            str(out_dir / "character_roles.csv"),
            str(out_dir / "role_distribution_by_source.csv"),
            str(out_dir / "role_feature_patterns.json"),
            str(out_dir / "role_summary.json"),
        ],
    }


def network_metrics(graph: dict) -> dict:
    nodes = [node["name"] for node in graph.get("nodes", [])]
    links = graph.get("links", [])
    n = len(nodes)
    m = len(links)
    degree = Counter()
    weighted_degree = Counter()
    adjacency: dict[str, set[str]] = {node: set() for node in nodes}
    role_by_node = {node["name"]: node.get("role", "") for node in graph.get("nodes", [])}

    for link in links:
        src = link["source"]
        tgt = link["target"]
        weight = link.get("value", 1)
        degree[src] += 1
        degree[tgt] += 1
        weighted_degree[src] += weight
        weighted_degree[tgt] += weight
        adjacency.setdefault(src, set()).add(tgt)
        adjacency.setdefault(tgt, set()).add(src)

    density = (2 * m / (n * (n - 1))) if n > 1 else 0
    avg_degree = (sum(degree.values()) / n) if n else 0
    avg_weighted_degree = (sum(weighted_degree.values()) / n) if n else 0
    max_degree = max(degree.values()) if degree else 0
    centralization = 0
    if n > 2:
        centralization = sum(max_degree - degree[node] for node in nodes) / ((n - 1) * (n - 2))

    visited = set()
    component_sizes = []
    for node in nodes:
        if node in visited:
            continue
        q = deque([node])
        visited.add(node)
        size = 0
        while q:
            cur = q.popleft()
            size += 1
            for nxt in adjacency.get(cur, set()):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        component_sizes.append(size)

    top_node = ""
    top_weight = 0
    if weighted_degree:
        top_node, top_weight = weighted_degree.most_common(1)[0]

    cross_role_edges = 0
    known_role_edges = 0
    for link in links:
        a = role_by_node.get(link["source"], "")
        b = role_by_node.get(link["target"], "")
        if a and b:
            known_role_edges += 1
            if a != b:
                cross_role_edges += 1

    return {
        "num_nodes": n,
        "num_edges": m,
        "density": round(density, 4),
        "avg_degree": round(avg_degree, 4),
        "avg_weighted_degree": round(avg_weighted_degree, 4),
        "degree_centralization": round(centralization, 4),
        "num_components": len(component_sizes),
        "largest_component_ratio": round((max(component_sizes) / n) if n else 0, 4),
        "top_character": top_node,
        "top_character_weight": top_weight,
        "cross_role_edge_ratio": round(cross_role_edges / known_role_edges, 4) if known_role_edges else 0,
    }


def infer_genre(play: dict) -> tuple[str, dict[str, int]]:
    weighted_text = "\n".join([
        play.get("title", "") * 4,
        play.get("summary", "") * 3,
        play_text(play, include_raw=False),
    ])
    return classify_by_rules(weighted_text, GENRE_RULES)


def analyze_networks(plays: list[dict]) -> dict:
    rows = []
    genre_acc: dict[str, list[dict]] = defaultdict(list)
    sample_networks: dict[str, list[dict]] = defaultdict(list)
    all_networks = {}

    for play in plays:
        genre, genre_scores = infer_genre(play)
        graph = build_cooccurrence_network(play, min_lines=2)
        metrics = network_metrics(graph)
        row = {
            "play_id": play.get("play_id", ""),
            "title": play.get("title", ""),
            "source_name": source_label(play),
            "genre": genre,
            "genre_scores": json.dumps(genre_scores, ensure_ascii=False),
            **metrics,
        }
        rows.append(row)
        genre_acc[genre].append(metrics)
        all_networks[play.get("play_id", "")] = {
            "title": play.get("title", ""),
            "genre": genre,
            "graph": graph,
        }

    genre_rows = []
    numeric_fields = [
        "num_nodes", "num_edges", "density", "avg_degree", "avg_weighted_degree",
        "degree_centralization", "num_components", "largest_component_ratio", "cross_role_edge_ratio",
    ]
    for genre, items in sorted(genre_acc.items()):
        out = {"genre": genre, "num_plays": len(items)}
        for field in numeric_fields:
            values = [item[field] for item in items]
            out[f"avg_{field}"] = round(statistics.mean(values), 4) if values else 0
            out[f"median_{field}"] = round(statistics.median(values), 4) if values else 0
        genre_rows.append(out)

    for genre in genre_acc:
        candidates = [row for row in rows if row["genre"] == genre]
        candidates = sorted(candidates, key=lambda item: (item["num_nodes"], item["num_edges"]), reverse=True)[:3]
        for row in candidates:
            sample_networks[genre].append(all_networks[row["play_id"]])

    out_dir = ANALYSIS_DIR / "02_networks"
    write_csv(out_dir / "play_network_metrics.csv", rows)
    write_csv(out_dir / "genre_network_metrics.csv", genre_rows)
    write_json(out_dir / "sample_networks.json", sample_networks)
    write_json(out_dir / "all_networks_echarts.json", all_networks)
    return {
        "rows": len(rows),
        "files": [
            str(out_dir / "play_network_metrics.csv"),
            str(out_dir / "genre_network_metrics.csv"),
            str(out_dir / "sample_networks.json"),
            str(out_dir / "all_networks_echarts.json"),
        ],
    }


def theme_scores(play: dict) -> tuple[dict[str, float], dict[str, dict[str, int]]]:
    weighted_text = "\n".join([
        play.get("title", "") * 5,
        play.get("summary", "") * 4,
        play_text(play, include_raw=False),
    ])
    length_norm = max(len(weighted_text) / 1000, 1)
    scores = {}
    evidence = {}
    for theme, keywords in THEME_RULES.items():
        hits = keyword_hits(weighted_text, keywords)
        evidence[theme] = dict(sorted(hits.items(), key=lambda item: item[1], reverse=True)[:10])
        raw = sum(hits.values())
        coverage_bonus = len(hits) * 0.35
        scores[theme] = round((raw + coverage_bonus) / length_norm, 4)
    return scores, evidence


def analyze_themes(plays: list[dict]) -> dict:
    rows = []
    cooccurrence = Counter()
    pattern_counter = Counter()
    theme_distribution = Counter()

    for play in plays:
        genre, _ = infer_genre(play)
        scores, evidence = theme_scores(play)
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        active = [(theme, score) for theme, score in ranked if score > 0][:3]
        if not active:
            active = ranked[:1]
        active_themes = [theme for theme, _ in active]
        pattern = "+".join(active_themes)
        pattern_counter[pattern] += 1
        theme_distribution.update(active_themes)
        for i, a in enumerate(active_themes):
            for b in active_themes[i + 1:]:
                cooccurrence[tuple(sorted([a, b]))] += 1

        rows.append({
            "play_id": play.get("play_id", ""),
            "title": play.get("title", ""),
            "source_name": source_label(play),
            "genre": genre,
            "theme_1": active_themes[0] if len(active_themes) > 0 else "",
            "theme_1_score": active[0][1] if len(active) > 0 else 0,
            "theme_2": active_themes[1] if len(active_themes) > 1 else "",
            "theme_2_score": active[1][1] if len(active) > 1 else 0,
            "theme_3": active_themes[2] if len(active_themes) > 2 else "",
            "theme_3_score": active[2][1] if len(active) > 2 else 0,
            "theme_pattern": pattern,
            "all_theme_scores": json.dumps(scores, ensure_ascii=False),
            "evidence_keywords": json.dumps({theme: evidence[theme] for theme in active_themes}, ensure_ascii=False),
        })

    co_rows = [
        {"theme_a": a, "theme_b": b, "count": count}
        for (a, b), count in cooccurrence.most_common()
    ]
    pattern_rows = [
        {"theme_pattern": pattern, "count": count, "ratio": round(count / len(plays), 4)}
        for pattern, count in pattern_counter.most_common()
    ]

    summary = {
        "theme_keywords": THEME_RULES,
        "theme_distribution": dict(theme_distribution.most_common()),
        "top_theme_patterns": pattern_rows[:30],
        "method_note": "采用领域关键词词典和标题/简介加权计分，适合可解释的初筛；后续可在交互系统中接入人工校正或更强的主题模型。",
    }

    out_dir = ANALYSIS_DIR / "03_themes"
    write_csv(out_dir / "play_themes.csv", rows)
    write_csv(out_dir / "theme_cooccurrence.csv", co_rows)
    write_csv(out_dir / "theme_patterns.csv", pattern_rows)
    write_json(out_dir / "theme_summary.json", summary)
    return {
        "rows": len(rows),
        "files": [
            str(out_dir / "play_themes.csv"),
            str(out_dir / "theme_cooccurrence.csv"),
            str(out_dir / "theme_patterns.csv"),
            str(out_dir / "theme_summary.json"),
        ],
    }


def split_bins(items: list[dict], bins: int = 20) -> list[list[dict]]:
    if not items:
        return [[] for _ in range(bins)]
    result = []
    n = len(items)
    for idx in range(bins):
        start = math.floor(idx * n / bins)
        end = math.floor((idx + 1) * n / bins)
        result.append(items[start:end])
    return result


def bin_narrative_features(bin_items: list[dict], previous_speakers: set[str]) -> dict:
    dialogues = [seg for seg in bin_items if seg.get("type") == "dialogue"]
    stage_dirs = [seg for seg in bin_items if seg.get("type") in ("stage_direction", "mixed")]
    text = "\n".join(segment_text(seg) for seg in bin_items)
    speakers = [seg.get("speaker", "") for seg in dialogues if seg.get("speaker")]
    unique_speakers = set(speakers)
    switches = sum(1 for i in range(1, len(speakers)) if speakers[i] != speakers[i - 1])
    new_speakers = unique_speakers - previous_speakers

    song_count = sum(1 for seg in dialogues if "唱" in seg.get("mode", ""))
    tension = keyword_count(text, TENSION_KEYWORDS)
    resolution = keyword_count(text, RESOLUTION_KEYWORDS)
    action = keyword_count(text, ACTION_KEYWORDS)
    total = max(len(bin_items), 1)
    text_len = max(len(text), 1)

    return {
        "segments": len(bin_items),
        "dialogues": len(dialogues),
        "stage_directions": len(stage_dirs),
        "songs": song_count,
        "unique_speakers": len(unique_speakers),
        "speaker_switches": switches,
        "new_speakers": len(new_speakers),
        "tension_hits": tension,
        "resolution_hits": resolution,
        "action_hits": action,
        "dialogue_density": len(dialogues) / total,
        "stage_density": len(stage_dirs) / total,
        "song_density": song_count / max(len(dialogues), 1),
        "speaker_switch_rate": switches / max(len(dialogues), 1),
        "tension_rate": tension / (text_len / 100),
        "resolution_rate": resolution / (text_len / 100),
        "action_rate": action / (text_len / 100),
    }


def normalize_series(values: list[float]) -> list[float]:
    if not values:
        return []
    lo = min(values)
    hi = max(values)
    if hi == lo:
        return [0.5 if hi > 0 else 0 for _ in values]
    return [(value - lo) / (hi - lo) for value in values]


def classify_narrative(intensity: list[float]) -> tuple[str, list[int]]:
    if not intensity:
        return "empty", []
    peaks = []
    avg = statistics.mean(intensity)
    for idx, value in enumerate(intensity):
        left = intensity[idx - 1] if idx > 0 else -1
        right = intensity[idx + 1] if idx < len(intensity) - 1 else -1
        if value >= left and value >= right and value >= avg:
            peaks.append(idx)

    peak_idx = max(range(len(intensity)), key=lambda i: intensity[i])
    variance = statistics.pvariance(intensity) if len(intensity) > 1 else 0
    if variance < 0.015:
        pattern = "平稳推进型"
    elif len(peaks) >= 4:
        pattern = "多峰折返型"
    elif peak_idx <= len(intensity) * 0.35:
        pattern = "前置冲突型"
    elif peak_idx >= len(intensity) * 0.7:
        pattern = "后置高潮型"
    else:
        pattern = "中段转折型"
    return pattern, peaks


def analyze_narrative(plays: list[dict]) -> dict:
    rows = []
    profiles = {}
    pattern_counter = Counter()
    genre_pattern = Counter()

    for play in plays:
        genre, _ = infer_genre(play)
        segments = list(iter_segments(play))
        bins = split_bins(segments, bins=20)
        previous_speakers: set[str] = set()
        features = []
        for idx, bin_items in enumerate(bins):
            feat = bin_narrative_features(bin_items, previous_speakers)
            feat["bin"] = idx
            previous_speakers.update(seg.get("speaker", "") for seg in bin_items if seg.get("speaker"))
            features.append(feat)

        norm_dialogue = normalize_series([feat["dialogue_density"] for feat in features])
        norm_switch = normalize_series([feat["speaker_switch_rate"] for feat in features])
        norm_tension = normalize_series([feat["tension_rate"] + feat["action_rate"] for feat in features])
        norm_song = normalize_series([feat["song_density"] for feat in features])
        intensity = [
            round(0.25 * norm_dialogue[i] + 0.25 * norm_switch[i] + 0.35 * norm_tension[i] + 0.15 * norm_song[i], 4)
            for i in range(len(features))
        ]
        for idx, feat in enumerate(features):
            feat["intensity"] = intensity[idx]
            feat["phase"] = ["起", "承", "转", "合"][min(3, idx // 5)]

        pattern, peaks = classify_narrative(intensity)
        pattern_counter[pattern] += 1
        genre_pattern[(genre, pattern)] += 1
        phase_avgs = {}
        for phase in ["起", "承", "转", "合"]:
            values = [feat["intensity"] for feat in features if feat["phase"] == phase]
            phase_avgs[phase] = round(statistics.mean(values), 4) if values else 0

        rows.append({
            "play_id": play.get("play_id", ""),
            "title": play.get("title", ""),
            "source_name": source_label(play),
            "genre": genre,
            "narrative_pattern": pattern,
            "peak_bins": json.dumps(peaks, ensure_ascii=False),
            "peak_position": round((max(range(len(intensity)), key=lambda i: intensity[i]) + 0.5) / len(intensity), 4) if intensity else 0,
            "avg_intensity": round(statistics.mean(intensity), 4) if intensity else 0,
            "intensity_variance": round(statistics.pvariance(intensity), 4) if len(intensity) > 1 else 0,
            "phase_start": phase_avgs["起"],
            "phase_develop": phase_avgs["承"],
            "phase_turn": phase_avgs["转"],
            "phase_close": phase_avgs["合"],
            "num_segments": len(segments),
            "num_dialogues": sum(1 for seg in segments if seg.get("type") == "dialogue"),
            "num_stage_directions": sum(1 for seg in segments if seg.get("type") in ("stage_direction", "mixed")),
        })
        profiles[play.get("play_id", "")] = {
            "title": play.get("title", ""),
            "genre": genre,
            "pattern": pattern,
            "phase_averages": phase_avgs,
            "timeline": features,
        }

    pattern_rows = [
        {"narrative_pattern": pattern, "count": count, "ratio": round(count / len(plays), 4)}
        for pattern, count in pattern_counter.most_common()
    ]
    genre_pattern_rows = [
        {"genre": genre, "narrative_pattern": pattern, "count": count}
        for (genre, pattern), count in genre_pattern.most_common()
    ]

    out_dir = ANALYSIS_DIR / "04_narrative"
    write_csv(out_dir / "play_narrative_metrics.csv", rows)
    write_csv(out_dir / "narrative_patterns.csv", pattern_rows)
    write_csv(out_dir / "genre_narrative_patterns.csv", genre_pattern_rows)
    write_json(out_dir / "narrative_profiles.json", profiles)
    return {
        "rows": len(rows),
        "files": [
            str(out_dir / "play_narrative_metrics.csv"),
            str(out_dir / "narrative_patterns.csv"),
            str(out_dir / "genre_narrative_patterns.csv"),
            str(out_dir / "narrative_profiles.json"),
        ],
    }


def main() -> None:
    ensure_dirs()
    plays = load_all_plays()
    manifest = {
        "scope": "tasks_1_to_4_only",
        "total_plays": len(plays),
        "outputs": {},
        "notes": [
            "未执行任务五的多维联动与交互系统集成。",
            "创作年代字段暂缺，任务一的演变分析使用来源批次作为代理分组。",
        ],
    }

    print(f"Loaded {len(plays)} plays.")
    print("Task 1: role inference and source distribution...")
    manifest["outputs"]["roles"] = analyze_roles(plays)

    print("Task 2: character networks and genre comparison...")
    manifest["outputs"]["networks"] = analyze_networks(plays)

    print("Task 3: theme extraction and pattern mining...")
    manifest["outputs"]["themes"] = analyze_themes(plays)

    print("Task 4: narrative rhythm and structure profiles...")
    manifest["outputs"]["narrative"] = analyze_narrative(plays)

    manifest_path = ANALYSIS_DIR / "_preintegration_manifest.json"
    write_json(manifest_path, manifest)
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
