const files = {
  roleCharacters: "data/analysis/01_roles/character_roles.csv",
  roleBySource: "data/analysis/01_roles/role_distribution_by_source.csv",
  roleSummary: "data/analysis/01_roles/role_summary.json",
  networkMetrics: "data/analysis/02_networks/play_network_metrics.csv",
  genreNetwork: "data/analysis/02_networks/genre_network_metrics.csv",
  allNetworks: "data/analysis/02_networks/all_networks_echarts.json",
  playThemes: "data/analysis/03_themes/play_themes.csv",
  themeCo: "data/analysis/03_themes/theme_cooccurrence.csv",
  themePatterns: "data/analysis/03_themes/theme_patterns.csv",
  narrativeMetrics: "data/analysis/04_narrative/play_narrative_metrics.csv",
  narrativePatterns: "data/analysis/04_narrative/narrative_patterns.csv",
  genreNarrative: "data/analysis/04_narrative/genre_narrative_patterns.csv",
  narrativeProfiles: "data/analysis/04_narrative/narrative_profiles.json",
};

const palette = {
  roles: {
    生: "#c64332",
    旦: "#d7a84c",
    净: "#5f9f83",
    丑: "#4f8faf",
    未知: "#9b7b65",
    "": "#9b7b65",
  },
  themes: ["#df5943", "#d5a446", "#72a387", "#4f8faf", "#8d6fa8", "#c9845c", "#8db37d", "#bd6c7b"],
  text: "#f8ead0",
  muted: "#b99b7d",
  line: "rgba(230,179,94,.22)",
  panel: "rgba(40,18,16,.72)",
};

const state = {
  data: {},
  plays: [],
  filtered: [],
  selectedId: null,
  activeView: "overview",
  charts: {},
  lazy: {
    networks: null,
    narrativeProfiles: null,
  },
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

function toNum(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function compactNumber(value) {
  return new Intl.NumberFormat("zh-CN").format(Math.round(value || 0));
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function loadText(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`无法读取 ${path}`);
  return response.text();
}

async function loadJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`无法读取 ${path}`);
  return response.json();
}

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  const cleanText = text.replace(/^\uFEFF/, "");

  for (let i = 0; i < cleanText.length; i += 1) {
    const char = cleanText[i];
    const next = cleanText[i + 1];
    if (quoted) {
      if (char === '"' && next === '"') {
        field += '"';
        i += 1;
      } else if (char === '"') {
        quoted = false;
      } else {
        field += char;
      }
    } else if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else if (char !== "\r") {
      field += char;
    }
  }
  if (field || row.length) {
    row.push(field);
    rows.push(row);
  }
  const headers = rows.shift() || [];
  return rows
    .filter((item) => item.some((cell) => cell !== ""))
    .map((item) => Object.fromEntries(headers.map((header, index) => [header, item[index] ?? ""])));
}

async function loadCsv(path) {
  return parseCsv(await loadText(path));
}

function chart(id) {
  if (!state.charts[id]) {
    state.charts[id] = echarts.init(document.getElementById(id), null, { renderer: "canvas" });
  }
  return state.charts[id];
}

function baseChart() {
  return {
    backgroundColor: "transparent",
    textStyle: { color: palette.text, fontFamily: "Microsoft YaHei, sans-serif" },
    tooltip: {
      trigger: "item",
      backgroundColor: "rgba(32,14,12,.94)",
      borderColor: "rgba(213,164,70,.38)",
      textStyle: { color: "#ffe8bc" },
    },
    grid: { left: 48, right: 22, top: 42, bottom: 44, containLabel: true },
    xAxis: {
      axisLine: { lineStyle: { color: palette.line } },
      axisTick: { show: false },
      axisLabel: { color: palette.muted },
      splitLine: { lineStyle: { color: "rgba(230,179,94,.08)" } },
    },
    yAxis: {
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: palette.muted },
      splitLine: { lineStyle: { color: "rgba(230,179,94,.08)" } },
    },
  };
}

function optionWith(base, extra) {
  return Object.assign({}, baseChart(), base, extra);
}

function countBy(rows, key) {
  const map = new Map();
  rows.forEach((row) => {
    const value = typeof key === "function" ? key(row) : row[key];
    const label = value || "未分类";
    map.set(label, (map.get(label) || 0) + 1);
  });
  return Array.from(map.entries()).sort((a, b) => b[1] - a[1]);
}

function mean(rows, key) {
  if (!rows.length) return 0;
  return rows.reduce((sum, row) => sum + toNum(row[key]), 0) / rows.length;
}

function topCounts(rows, key, n = 8) {
  return countBy(rows, key).slice(0, n);
}

function initSelect(id, values, allLabel) {
  const el = $(id);
  el.innerHTML = `<option value="">${allLabel}</option>${values
    .filter(Boolean)
    .sort((a, b) => String(a).localeCompare(String(b), "zh-Hans-CN"))
    .map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`)
    .join("")}`;
}

function normalizeNetworkRow(row) {
  return {
    ...row,
    num_nodes: toNum(row.num_nodes),
    num_edges: toNum(row.num_edges),
    density: toNum(row.density),
    avg_degree: toNum(row.avg_degree),
    avg_weighted_degree: toNum(row.avg_weighted_degree),
    degree_centralization: toNum(row.degree_centralization),
    largest_component_ratio: toNum(row.largest_component_ratio),
    cross_role_edge_ratio: toNum(row.cross_role_edge_ratio),
  };
}

function normalizeThemeRow(row) {
  return {
    ...row,
    theme_1_score: toNum(row.theme_1_score),
    theme_2_score: toNum(row.theme_2_score),
    theme_3_score: toNum(row.theme_3_score),
  };
}

function normalizeNarrativeRow(row) {
  return {
    ...row,
    peak_position: toNum(row.peak_position),
    avg_intensity: toNum(row.avg_intensity),
    intensity_variance: toNum(row.intensity_variance),
    phase_start: toNum(row.phase_start),
    phase_develop: toNum(row.phase_develop),
    phase_turn: toNum(row.phase_turn),
    phase_close: toNum(row.phase_close),
    num_segments: toNum(row.num_segments),
    num_dialogues: toNum(row.num_dialogues),
    num_stage_directions: toNum(row.num_stage_directions),
  };
}

function joinData() {
  const themeById = new Map(state.data.playThemes.map((row) => [row.play_id, row]));
  const narrativeById = new Map(state.data.narrativeMetrics.map((row) => [row.play_id, row]));

  state.plays = state.data.networkMetrics
    .map((network) => {
      const theme = themeById.get(network.play_id) || {};
      const narrative = narrativeById.get(network.play_id) || {};
      return {
        ...network,
        title: network.title || theme.title || narrative.title || network.play_id,
        source_name: network.source_name || theme.source_name || narrative.source_name,
        theme_1: theme.theme_1 || "",
        theme_2: theme.theme_2 || "",
        theme_3: theme.theme_3 || "",
        theme_pattern: theme.theme_pattern || "",
        narrative_pattern: narrative.narrative_pattern || "",
        avg_intensity: narrative.avg_intensity || 0,
        peak_position: narrative.peak_position || 0,
        phase_start: narrative.phase_start || 0,
        phase_develop: narrative.phase_develop || 0,
        phase_turn: narrative.phase_turn || 0,
        phase_close: narrative.phase_close || 0,
      };
    })
    .sort((a, b) => b.num_nodes - a.num_nodes);

  state.selectedId = state.plays[0]?.play_id || null;
}

async function loadAll() {
  const [
    roleCharacters,
    roleBySource,
    roleSummary,
    networkMetrics,
    genreNetwork,
    playThemes,
    themeCo,
    themePatterns,
    narrativeMetrics,
    narrativePatterns,
    genreNarrative,
  ] = await Promise.all([
    loadCsv(files.roleCharacters),
    loadCsv(files.roleBySource),
    loadJson(files.roleSummary),
    loadCsv(files.networkMetrics),
    loadCsv(files.genreNetwork),
    loadCsv(files.playThemes),
    loadCsv(files.themeCo),
    loadCsv(files.themePatterns),
    loadCsv(files.narrativeMetrics),
    loadCsv(files.narrativePatterns),
    loadCsv(files.genreNarrative),
  ]);

  state.data = {
    roleCharacters: roleCharacters.map((row) => ({ ...row, confidence: toNum(row.confidence), line_count: toNum(row.line_count) })),
    roleBySource,
    roleSummary,
    networkMetrics: networkMetrics.map(normalizeNetworkRow),
    genreNetwork,
    playThemes: playThemes.map(normalizeThemeRow),
    themeCo: themeCo.map((row) => ({ ...row, count: toNum(row.count) })),
    themePatterns: themePatterns.map((row) => ({ ...row, count: toNum(row.count), ratio: toNum(row.ratio) })),
    narrativeMetrics: narrativeMetrics.map(normalizeNarrativeRow),
    narrativePatterns: narrativePatterns.map((row) => ({ ...row, count: toNum(row.count), ratio: toNum(row.ratio) })),
    genreNarrative: genreNarrative.map((row) => ({ ...row, count: toNum(row.count) })),
  };

  joinData();
}

function applyFilters() {
  const query = $("#searchInput").value.trim().toLowerCase();
  const genre = $("#genreFilter").value;
  const theme = $("#themeFilter").value;
  const pattern = $("#patternFilter").value;
  const source = $("#sourceFilter").value;

  state.filtered = state.plays.filter((play) => {
    const searchable = `${play.play_id} ${play.title} ${play.top_character || ""}`.toLowerCase();
    const themes = [play.theme_1, play.theme_2, play.theme_3];
    return (
      (!query || searchable.includes(query)) &&
      (!genre || play.genre === genre) &&
      (!theme || themes.includes(theme)) &&
      (!pattern || play.narrative_pattern === pattern) &&
      (!source || play.source_name === source)
    );
  });

  if (!state.filtered.some((play) => play.play_id === state.selectedId)) {
    state.selectedId = state.filtered[0]?.play_id || state.plays[0]?.play_id || null;
  }
  updateAll();
}

function selectedPlay() {
  return state.plays.find((play) => play.play_id === state.selectedId) || state.filtered[0] || state.plays[0];
}

function updateStats() {
  $("#statPlays").textContent = compactNumber(state.plays.length);
  $("#statRoles").textContent = compactNumber(state.data.roleSummary.total_character_records);
  $("#statThemes").textContent = compactNumber(new Set(state.data.playThemes.flatMap((row) => [row.theme_1, row.theme_2, row.theme_3]).filter(Boolean)).size);
  $("#statPatterns").textContent = compactNumber(state.data.narrativePatterns.length);
  $("#filteredCount").textContent = `${compactNumber(state.filtered.length)} 部`;
}

function renderPlayList() {
  const rows = state.filtered.slice(0, 160);
  $("#playList").innerHTML = rows
    .map(
      (play) => `
        <button class="play-item ${play.play_id === state.selectedId ? "active" : ""}" type="button" data-id="${escapeHtml(play.play_id)}">
          <strong>${escapeHtml(play.title)}</strong>
          <span>${escapeHtml(play.genre)} · ${escapeHtml(play.theme_pattern || "无主题")} · ${escapeHtml(play.narrative_pattern)}</span>
        </button>
      `,
    )
    .join("");
  $$("#playList .play-item").forEach((button) => {
    button.addEventListener("click", () => {
      state.selectedId = button.dataset.id;
      updateAll();
    });
  });
}

function renderDetails() {
  const play = selectedPlay();
  if (!play) return;
  $("#detailId").textContent = play.play_id;
  $("#detailTitle").textContent = play.title;
  $("#detailTags").innerHTML = [play.genre, play.theme_1, play.theme_2, play.narrative_pattern]
    .filter(Boolean)
    .map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`)
    .join("");
  $("#detailTop").textContent = play.top_character || "暂无";
  $("#detailDensity").textContent = play.density.toFixed(3);
  $("#detailTheme").textContent = play.theme_pattern || "暂无";
  $("#detailNarrative").textContent = play.narrative_pattern || "暂无";

  const phases = [
    ["起", play.phase_start],
    ["承", play.phase_develop],
    ["转", play.phase_turn],
    ["合", play.phase_close],
  ];
  const max = Math.max(...phases.map((item) => item[1]), 0.01);
  $("#phaseBars").innerHTML = phases
    .map(
      ([label, value]) => `
        <div class="phase-bar">
          <span>${label}</span>
          <div class="phase-track"><div class="phase-fill" style="width:${clamp((value / max) * 100, 4, 100)}%"></div></div>
          <span>${value.toFixed(2)}</span>
        </div>
      `,
    )
    .join("");
}

function renderOverviewText() {
  const play = selectedPlay();
  if (!play) return;
  $("#overviewTitle").textContent = `${play.title}：${play.theme_1 || "主题"}牵引下的${play.narrative_pattern || "叙事"}。`;
  $("#overviewCopy").textContent = `该剧归入“${play.genre || "未分类"}”，中心角色为“${play.top_character || "暂无"}”。网络密度 ${play.density.toFixed(3)}，平均剧情强度 ${play.avg_intensity.toFixed(3)}；左侧切换剧目后，这里的画像、主题高亮和叙事模式会同步更新。`;
}

function renderGenreChart() {
  const play = selectedPlay();
  if (!play) return;
  const maxNodes = Math.max(...state.filtered.map((row) => row.num_nodes), 1);
  const maxEdges = Math.max(...state.filtered.map((row) => row.num_edges), 1);
  const maxWeighted = Math.max(...state.filtered.map((row) => row.avg_weighted_degree), 1);
  const values = [
    clamp(play.num_nodes / maxNodes, 0, 1),
    clamp(play.num_edges / maxEdges, 0, 1),
    clamp(play.density, 0, 1),
    clamp(play.degree_centralization, 0, 1),
    clamp(play.avg_weighted_degree / maxWeighted, 0, 1),
    clamp(play.avg_intensity, 0, 1),
  ].map((value) => Number(value.toFixed(3)));
  chart("genreChart").setOption({
    backgroundColor: "transparent",
    tooltip: {
      backgroundColor: "rgba(32,14,12,.94)",
      borderColor: "rgba(213,164,70,.38)",
      textStyle: { color: "#ffe8bc" },
      formatter: () => `${play.title}<br/>节点 ${play.num_nodes} · 边 ${play.num_edges}<br/>密度 ${play.density.toFixed(3)} · 强度 ${play.avg_intensity.toFixed(3)}`,
    },
    radar: {
      radius: "66%",
      center: ["50%", "54%"],
      splitNumber: 4,
      axisName: { color: "#e5c99b" },
      axisLine: { lineStyle: { color: "rgba(230,179,94,.18)" } },
      splitLine: { lineStyle: { color: "rgba(230,179,94,.14)" } },
      splitArea: { areaStyle: { color: ["rgba(255,232,190,.035)", "rgba(184,59,45,.045)"] } },
      indicator: [
        { name: "角色量", max: 1 },
        { name: "关系量", max: 1 },
        { name: "密度", max: 1 },
        { name: "中心化", max: 1 },
        { name: "互动强度", max: 1 },
        { name: "剧情强度", max: 1 },
      ],
    },
    series: [
      {
        type: "radar",
        data: [
          {
            value: values,
            name: play.title,
            areaStyle: { color: "rgba(223,89,67,.24)" },
            lineStyle: { color: "#df5943", width: 3 },
            itemStyle: { color: "#d5a446" },
          },
        ],
      },
    ],
  });
}

function renderThemePatternChart() {
  const play = selectedPlay();
  const source = state.data.themePatterns.slice(0, 12).reverse();
  chart("themePatternChart").setOption(
    optionWith(
      { grid: { left: 96, right: 24, top: 16, bottom: 24, containLabel: true } },
      {
        xAxis: { type: "value" },
        yAxis: { type: "category", data: source.map((row) => row.theme_pattern), axisLabel: { color: palette.muted } },
        series: [
          {
            type: "bar",
            data: source.map((row) => ({
              value: row.count,
              itemStyle: {
                color: row.theme_pattern === play?.theme_pattern ? "#df5943" : "#d5a446",
                borderColor: row.theme_pattern === play?.theme_pattern ? "#ffe6b1" : "transparent",
                borderWidth: row.theme_pattern === play?.theme_pattern ? 2 : 0,
              },
            })),
            barWidth: 14,
          },
        ],
      },
    ),
  );
}

function renderNarrativePatternChart() {
  const play = selectedPlay();
  const rows = state.data.narrativePatterns;
  chart("narrativePatternChart").setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "item",
      backgroundColor: "rgba(32,14,12,.94)",
      borderColor: "rgba(213,164,70,.38)",
      textStyle: { color: "#ffe8bc" },
    },
    legend: { bottom: 0, textStyle: { color: palette.muted } },
    series: [
      {
        type: "pie",
        radius: ["42%", "72%"],
        center: ["50%", "44%"],
        label: { color: "#f7d8a5", formatter: "{b}\n{c}" },
        selectedMode: false,
        selectedOffset: 12,
        data: rows.map((row, i) => ({
          name: row.narrative_pattern,
          value: row.count,
          selected: row.narrative_pattern === play?.narrative_pattern,
          itemStyle: {
            color: row.narrative_pattern === play?.narrative_pattern ? "#df5943" : palette.themes[i % palette.themes.length],
            borderColor: row.narrative_pattern === play?.narrative_pattern ? "#ffe6b1" : "rgba(0,0,0,0)",
            borderWidth: row.narrative_pattern === play?.narrative_pattern ? 2 : 0,
          },
        })),
      },
    ],
  });
}

function renderRoleSourceChart() {
  const play = selectedPlay();
  if (!play) return;
  const roles = ["生", "旦", "净", "丑", "未知"];
  const roleLines = new Map(roles.map((role) => [role, 0]));
  state.data.roleCharacters
    .filter((row) => row.play_id === play.play_id)
    .forEach((row) => {
      const role = roles.includes(row.role_type) ? row.role_type : "未知";
      roleLines.set(role, (roleLines.get(role) || 0) + Math.max(1, row.line_count || 0));
    });
  const rows = roles.map((role) => ({ role, value: roleLines.get(role) || 0 })).filter((row) => row.value > 0);
  chart("roleSourceChart").setOption(
    optionWith(
      {
        grid: { left: 58, right: 34, top: 34, bottom: 38, containLabel: true },
      },
      {
        tooltip: { trigger: "axis", formatter: (items) => `${items[0].name}<br/>对白量 ${items[0].value}` },
        xAxis: {
          type: "value",
          axisLine: { lineStyle: { color: palette.line } },
          axisTick: { show: false },
          axisLabel: { color: palette.muted },
          splitLine: { lineStyle: { color: "rgba(230,179,94,.08)" } },
        },
        yAxis: {
          type: "category",
          data: rows.map((row) => row.role),
          axisLabel: { color: palette.muted },
          axisLine: { lineStyle: { color: palette.line } },
          axisTick: { show: false },
        },
        series: [
          {
            name: "对白量",
            type: "bar",
            data: rows.map((row) => ({
              value: row.value,
              itemStyle: {
                color: {
                  type: "linear",
                  x: 0,
                  y: 0,
                  x2: 1,
                  y2: 0,
                  colorStops: [
                    { offset: 0, color: palette.roles[row.role] || palette.roles["未知"] },
                    { offset: 1, color: "#d5a446" },
                  ],
                },
              },
            })),
            barWidth: 24,
            label: { show: true, position: "right", color: "#ffe6b1" },
          },
        ],
      },
    ),
  );
}

function renderRolePieChart() {
  const play = selectedPlay();
  if (!play) return;
  const rows = state.data.roleCharacters.filter((row) => row.play_id === play.play_id);
  const counts = countBy(rows, (row) => row.role_type || "未知").filter(([role]) => role);
  chart("rolePieChart").setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "item",
      backgroundColor: "rgba(32,14,12,.94)",
      borderColor: "rgba(213,164,70,.38)",
      textStyle: { color: "#ffe8bc" },
    },
    legend: { bottom: 2, textStyle: { color: palette.muted } },
    series: [
      {
        type: "pie",
        radius: ["38%", "68%"],
        center: ["50%", "44%"],
        minShowLabelAngle: 8,
        label: { show: false },
        emphasis: { label: { show: true, color: "#ffe6b1", formatter: "{b} {d}%", fontWeight: 700 } },
        data: counts.map(([role, value]) => ({ name: role, value, itemStyle: { color: palette.roles[role] || palette.roles["未知"] } })),
      },
    ],
  });
}

async function getNetworks() {
  if (!state.lazy.networks) state.lazy.networks = await loadJson(files.allNetworks);
  return state.lazy.networks;
}

function coreGraph(graph, maxNodes = 34, maxLinks = 70) {
  const degree = new Map();
  const weighted = new Map();
  graph.nodes.forEach((node) => {
    degree.set(node.name, 0);
    weighted.set(node.name, 0);
  });
  graph.links.forEach((link) => {
    degree.set(link.source, (degree.get(link.source) || 0) + 1);
    degree.set(link.target, (degree.get(link.target) || 0) + 1);
    weighted.set(link.source, (weighted.get(link.source) || 0) + toNum(link.value));
    weighted.set(link.target, (weighted.get(link.target) || 0) + toNum(link.value));
  });
  const keep = new Set(
    graph.nodes
      .slice()
      .sort((a, b) => (weighted.get(b.name) || 0) - (weighted.get(a.name) || 0))
      .slice(0, maxNodes)
      .map((node) => node.name),
  );
  const links = graph.links
    .filter((link) => keep.has(link.source) && keep.has(link.target))
    .sort((a, b) => toNum(b.value) - toNum(a.value))
    .slice(0, maxLinks);
  const linked = new Set(links.flatMap((link) => [link.source, link.target]));
  const nodes = graph.nodes
    .filter((node) => linked.has(node.name))
    .map((node) => ({
      ...node,
      degree: degree.get(node.name) || 0,
      weightedDegree: weighted.get(node.name) || 0,
    }));
  return { nodes, links, categories: graph.categories };
}

async function renderNetworkGraph() {
  const play = selectedPlay();
  if (!play) return;
  $("#networkTitle").textContent = `${play.title} · 核心角色关系`;
  const all = await getNetworks();
  const item = all[play.play_id];
  if (!item) return;
  const graph = coreGraph(item.graph);
  const roleColors = ["#c64332", "#d7a84c", "#5f9f83", "#4f8faf", "#9b7b65"];
  const topLabels = new Set(graph.nodes.slice().sort((a, b) => (b.weightedDegree || 0) - (a.weightedDegree || 0)).slice(0, 10).map((node) => node.name));
  chart("networkGraph").setOption({
    backgroundColor: "transparent",
    tooltip: {
      backgroundColor: "rgba(32,14,12,.94)",
      borderColor: "rgba(213,164,70,.38)",
      textStyle: { color: "#ffe8bc" },
    },
    legend: {
      top: 8,
      data: graph.categories.map((c) => c.name || "未知"),
      textStyle: { color: palette.muted },
    },
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        categories: graph.categories.map((c, i) => ({ ...c, name: c.name || "未知", itemStyle: { color: roleColors[i] } })),
        data: graph.nodes.map((node) => ({
          ...node,
          symbolSize: clamp(8 + Math.sqrt(node.weightedDegree || 1) * 4, 10, 42),
          label: { show: topLabels.has(node.name), color: "#fff0c8", fontWeight: 700 },
          itemStyle: { color: roleColors[node.category] || "#9b7b65" },
        })),
        links: graph.links.map((link) => ({
          ...link,
          lineStyle: {
            width: clamp(Math.sqrt(link.value), 1, 7),
            opacity: clamp(0.16 + link.value / 18, 0.18, 0.72),
            color: "rgba(230, 190, 125, .48)",
          },
        })),
        force: { repulsion: 220, edgeLength: [72, 190], gravity: 0.05, friction: 0.55 },
        label: { color: "#ffe8bc" },
        lineStyle: { curveness: 0.16 },
        emphasis: { focus: "adjacency", lineStyle: { opacity: 0.9 } },
      },
    ],
  });
}

async function renderNetworkMetricChart() {
  const play = selectedPlay();
  if (!play) return;
  const all = await getNetworks();
  const item = all[play.play_id];
  if (!item) return;
  const graph = coreGraph(item.graph, 48, 100);
  const rows = graph.links
    .slice()
    .sort((a, b) => toNum(b.value) - toNum(a.value))
    .slice(0, 12)
    .reverse();
  chart("networkMetricChart").setOption(
    optionWith(
      {
        grid: { left: 110, right: 28, top: 24, bottom: 28, containLabel: true },
      },
      {
        tooltip: { trigger: "axis", formatter: (items) => `${items[0].name}<br/>互动频次 ${items[0].value}` },
        xAxis: { type: "value" },
        yAxis: {
          type: "category",
          data: rows.map((row) => `${row.source}—${row.target}`),
          axisLabel: { color: palette.muted, width: 104, overflow: "truncate" },
        },
        series: [
          {
            name: "互动频次",
            type: "bar",
            data: rows.map((row) => row.value),
            itemStyle: {
              color: {
                type: "linear",
                x: 0,
                y: 0,
                x2: 1,
                y2: 0,
                colorStops: [
                  { offset: 0, color: "#df5943" },
                  { offset: 1, color: "#d5a446" },
                ],
              },
            },
            barWidth: 14,
            label: { show: true, position: "right", color: "#ffe6b1" },
          },
        ],
      },
    ),
  );
}

function renderThemeGraph() {
  const themes = Array.from(new Set(state.data.themeCo.flatMap((row) => [row.theme_a, row.theme_b])));
  const totals = new Map(themes.map((theme) => [theme, 0]));
  state.data.themeCo.forEach((row) => {
    totals.set(row.theme_a, (totals.get(row.theme_a) || 0) + row.count);
    totals.set(row.theme_b, (totals.get(row.theme_b) || 0) + row.count);
  });
  chart("themeGraph").setOption({
    backgroundColor: "transparent",
    tooltip: {
      backgroundColor: "rgba(32,14,12,.94)",
      borderColor: "rgba(213,164,70,.38)",
      textStyle: { color: "#ffe8bc" },
    },
    series: [
      {
        type: "graph",
        layout: "circular",
        roam: true,
        data: themes.map((theme, i) => ({
          name: theme,
          symbolSize: clamp(18 + (totals.get(theme) || 0) / 10, 24, 72),
          itemStyle: { color: palette.themes[i % palette.themes.length] },
          label: { show: true, color: "#ffe8bc" },
        })),
        links: state.data.themeCo.map((row) => ({ source: row.theme_a, target: row.theme_b, value: row.count, lineStyle: { width: clamp(row.count / 40, 1, 9), opacity: 0.42 } })),
        circular: { rotateLabel: true },
        emphasis: { focus: "adjacency" },
      },
    ],
  });
}

function renderThemeGenreChart() {
  const themes = Array.from(new Set(state.filtered.map((row) => row.theme_1).filter(Boolean))).slice(0, 8);
  const genres = Array.from(new Set(state.filtered.map((row) => row.genre).filter(Boolean))).slice(0, 8);
  const matrix = [];
  genres.forEach((genre, y) => {
    themes.forEach((theme, x) => {
      const value = state.filtered.filter((play) => play.genre === genre && [play.theme_1, play.theme_2, play.theme_3].includes(theme)).length;
      matrix.push([x, y, value]);
    });
  });
  chart("themeGenreChart").setOption(
    optionWith(
      {
        grid: { left: 82, right: 28, top: 40, bottom: 80, containLabel: true },
        visualMap: { min: 0, max: Math.max(...matrix.map((m) => m[2]), 1), show: false, inRange: { color: ["rgba(255,232,190,.12)", "#d5a446", "#df5943"] } },
      },
      {
        tooltip: {
          position: "top",
          formatter: (p) => `${genres[p.data[1]]} × ${themes[p.data[0]]}<br/>${p.data[2]} 部`,
        },
        xAxis: { type: "category", data: themes, axisLabel: { rotate: 35, color: palette.muted } },
        yAxis: { type: "category", data: genres, axisLabel: { color: palette.muted } },
        series: [{ type: "heatmap", data: matrix, label: { show: true, color: "#fff1c8" } }],
      },
    ),
  );
}

async function getNarrativeProfiles() {
  if (!state.lazy.narrativeProfiles) state.lazy.narrativeProfiles = await loadJson(files.narrativeProfiles);
  return state.lazy.narrativeProfiles;
}

async function renderTimelineChart() {
  const play = selectedPlay();
  if (!play) return;
  $("#timelineTitle").textContent = `${play.title} · 叙事强度曲线`;
  const profiles = await getNarrativeProfiles();
  const profile = profiles[play.play_id];
  if (!profile) return;
  const timeline = profile.timeline || [];
  chart("timelineChart").setOption(
    optionWith(
      {
        grid: { left: 44, right: 24, top: 34, bottom: 42, containLabel: true },
      },
      {
        tooltip: {
          trigger: "axis",
          formatter: (items) => {
            const item = items[0];
            const row = timeline[item.dataIndex];
            return `第 ${row.bin + 1} 段 · ${row.phase}<br/>强度 ${row.intensity}<br/>对白 ${row.dialogues} · 舞台提示 ${row.stage_directions}<br/>冲突词 ${row.tension_hits} · 动作词 ${row.action_hits}`;
          },
        },
        xAxis: { type: "category", data: timeline.map((row) => `${row.phase}${row.bin + 1}`) },
        yAxis: { type: "value", min: 0, max: 1 },
        series: [
          {
            name: "强度",
            type: "line",
            smooth: true,
            symbolSize: 7,
            data: timeline.map((row) => row.intensity),
            areaStyle: { color: "rgba(223,89,67,.18)" },
            lineStyle: { width: 3, color: "#df5943" },
            itemStyle: { color: "#d5a446" },
            markArea: {
              silent: true,
              itemStyle: { color: "rgba(213,164,70,.06)" },
              data: [
                [{ name: "起", xAxis: "起1" }, { xAxis: "起5" }],
                [{ name: "承", xAxis: "承6" }, { xAxis: "承10" }],
                [{ name: "转", xAxis: "转11" }, { xAxis: "转15" }],
                [{ name: "合", xAxis: "合16" }, { xAxis: "合20" }],
              ],
            },
          },
        ],
      },
    ),
  );
}

function renderGenreNarrativeChart() {
  const genres = Array.from(new Set(state.data.genreNarrative.map((row) => row.genre)));
  const patterns = Array.from(new Set(state.data.genreNarrative.map((row) => row.narrative_pattern)));
  chart("genreNarrativeChart").setOption(
    optionWith(
      {
        legend: { top: 4, textStyle: { color: palette.muted } },
        grid: { left: 80, right: 20, top: 56, bottom: 74, containLabel: true },
      },
      {
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: genres, axisLabel: { rotate: 30, color: palette.muted } },
        yAxis: { type: "value" },
        series: patterns.map((pattern, i) => ({
          name: pattern,
          type: "bar",
          stack: "total",
          data: genres.map((genre) => state.data.genreNarrative.find((row) => row.genre === genre && row.narrative_pattern === pattern)?.count || 0),
          itemStyle: { color: palette.themes[i % palette.themes.length] },
        })),
      },
    ),
  );
}

function renderFanStrip() {
  const play = selectedPlay();
  if (!play) return;
  $("#integratedTitle").textContent = `${play.title} 的主题、角色网络与叙事节奏`;
  $("#integratedCopy").textContent = `当前剧目以“${play.theme_pattern || play.theme_1 || "未识别主题"}”为主题组合，网络密度 ${play.density.toFixed(3)}，剧情强度 ${play.avg_intensity.toFixed(3)}。下方散点只展示同题材或同主题的相邻剧目，金色描边为当前剧目。`;
  const cards = [
    {
      label: "主题入口",
      value: play.theme_1 || "未识别",
      note: play.theme_pattern || "暂无组合",
    },
    {
      label: "网络承载",
      value: play.top_character || "暂无",
      note: `${play.num_nodes} 个角色节点 · ${play.num_edges} 条关系边`,
    },
    {
      label: "叙事落点",
      value: play.narrative_pattern || "未识别",
      note: `强度 ${play.avg_intensity.toFixed(3)} · 峰值位置 ${play.peak_position ? play.peak_position.toFixed(2) : "--"}`,
    },
  ];
  $("#fanStrip").innerHTML = cards
    .map(
      (card, i) => `
        <div class="fan-blade" style="background:linear-gradient(180deg, ${palette.themes[i % palette.themes.length]}, rgba(72,28,24,.92))">
          <small>${escapeHtml(card.label)}</small>
          <span>${escapeHtml(card.value)}</span>
          <b>0${i + 1}</b>
          <small>${escapeHtml(card.note)}</small>
        </div>
      `,
    )
    .join("");
}

function renderIntegratedScatter() {
  const selected = selectedPlay();
  if (!selected) return;
  const similar = state.filtered
    .filter(
      (play) =>
        play.play_id === selected.play_id ||
        play.genre === selected.genre ||
        [play.theme_1, play.theme_2, play.theme_3].some((theme) => theme && [selected.theme_1, selected.theme_2, selected.theme_3].includes(theme)),
    )
    .slice()
    .sort((a, b) => {
      if (a.play_id === selected.play_id) return -1;
      if (b.play_id === selected.play_id) return 1;
      const da = Math.abs(a.density - selected.density) + Math.abs(a.avg_intensity - selected.avg_intensity);
      const db = Math.abs(b.density - selected.density) + Math.abs(b.avg_intensity - selected.avg_intensity);
      return da - db;
    })
    .slice(0, 220);
  if (!similar.some((play) => play.play_id === selected.play_id)) similar.unshift(selected);
  const themeList = Array.from(new Set(similar.map((play) => play.theme_1).filter(Boolean)));
  chart("integratedScatter").setOption(
    optionWith(
      {
        grid: { left: 56, right: 26, top: 34, bottom: 48, containLabel: true },
      },
      {
        tooltip: {
          formatter: (p) => {
            const play = p.data.play;
            return `${play.title}<br/>题材：${play.genre}<br/>主题：${play.theme_pattern}<br/>密度：${play.density.toFixed(3)}<br/>强度：${play.avg_intensity.toFixed(3)}`;
          },
        },
        xAxis: {
          type: "value",
          name: "网络密度",
          nameTextStyle: { color: palette.muted },
          axisLine: { lineStyle: { color: palette.line } },
          axisTick: { show: false },
          axisLabel: { color: palette.muted },
          splitLine: { lineStyle: { color: "rgba(230,179,94,.08)" } },
        },
        yAxis: {
          type: "value",
          name: "剧情强度",
          nameTextStyle: { color: palette.muted },
          axisLine: { lineStyle: { color: palette.line } },
          axisTick: { show: false },
          axisLabel: { color: palette.muted },
          splitLine: { lineStyle: { color: "rgba(230,179,94,.08)" } },
        },
        series: [
          {
            type: "scatter",
            data: similar.map((play) => ({
              value: [play.density, play.avg_intensity, play.num_nodes],
              play,
              symbolSize: play.play_id === selected?.play_id ? clamp(14 + play.num_nodes * 0.7, 18, 48) : clamp(6 + play.num_nodes * 0.55, 8, 36),
              itemStyle: {
                color: play.play_id === selected?.play_id ? "#ffe6b1" : palette.themes[Math.max(0, themeList.indexOf(play.theme_1)) % palette.themes.length],
                opacity: play.play_id === selected?.play_id ? 1 : 0.68,
                borderColor: play.play_id === selected?.play_id ? "#df5943" : "transparent",
                borderWidth: play.play_id === selected?.play_id ? 4 : 0,
              },
              label: {
                show: play.play_id === selected?.play_id,
                formatter: play.title,
                color: "#ffe6b1",
                fontWeight: 800,
                position: "top",
              },
            })),
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: "rgba(255,230,177,.24)", type: "dashed" },
              data: [{ xAxis: selected.density }, { yAxis: selected.avg_intensity }],
            },
          },
        ],
      },
    ),
  );
  chart("integratedScatter").off("click");
  chart("integratedScatter").on("click", (params) => {
    if (params.data?.play?.play_id) {
      state.selectedId = params.data.play.play_id;
      updateAll();
    }
  });
}

function renderInsightText() {
  const rows = state.filtered;
  const selected = selectedPlay();
  if (!rows.length) {
    $("#insightText").innerHTML = "当前筛选没有匹配剧目。";
    return;
  }
  const topGenre = topCounts(rows, "genre", 1)[0] || ["未分类", 0];
  const topTheme = topCounts(rows, "theme_1", 1)[0] || ["未分类", 0];
  const topPattern = topCounts(rows, "narrative_pattern", 1)[0] || ["未分类", 0];
  const avgDensity = mean(rows, "density");
  const avgIntensity = mean(rows, "avg_intensity");
  const central = rows.slice().sort((a, b) => b.avg_weighted_degree - a.avg_weighted_degree)[0];
  $("#insightText").innerHTML = `
    <p>当前选中 <strong>${escapeHtml(selected?.title || "暂无")}</strong>：题材为 <strong>${escapeHtml(selected?.genre || "未分类")}</strong>，主题组合为 <strong>${escapeHtml(selected?.theme_pattern || "暂无")}</strong>，叙事模式为 <strong>${escapeHtml(selected?.narrative_pattern || "暂无")}</strong>。</p>
    <p>当前筛选得到 <strong>${compactNumber(rows.length)}</strong> 部剧目，最集中的题材是 <strong>${escapeHtml(topGenre[0])}</strong>，占 ${Math.round((topGenre[1] / rows.length) * 100)}%。</p>
    <p>主导主题为 <strong>${escapeHtml(topTheme[0])}</strong>，最常见叙事模式是 <strong>${escapeHtml(topPattern[0])}</strong>。</p>
    <p>平均网络密度为 <strong>${avgDensity.toFixed(3)}</strong>，平均剧情强度为 <strong>${avgIntensity.toFixed(3)}</strong>。互动最活跃的代表剧目是 <strong>${escapeHtml(central?.title || "暂无")}</strong>。</p>
  `;
}

function renderActiveView() {
  renderOverviewText();
  renderGenreChart();
  renderThemePatternChart();
  renderNarrativePatternChart();
  renderRoleSourceChart();
  renderRolePieChart();
  renderNetworkMetricChart();
  renderThemeGraph();
  renderThemeGenreChart();
  renderGenreNarrativeChart();
  renderFanStrip();
  renderIntegratedScatter();
  renderInsightText();
  renderNetworkGraph();
  renderTimelineChart();
}

function updateAll() {
  updateStats();
  renderPlayList();
  renderDetails();
  renderActiveView();
  setTimeout(() => Object.values(state.charts).forEach((instance) => instance.resize()), 0);
}

function bindEvents() {
  ["#searchInput", "#genreFilter", "#themeFilter", "#patternFilter", "#sourceFilter"].forEach((id) => {
    $(id).addEventListener("input", applyFilters);
    $(id).addEventListener("change", applyFilters);
  });
  $("#resetFilters").addEventListener("click", () => {
    $("#searchInput").value = "";
    $("#genreFilter").value = "";
    $("#themeFilter").value = "";
    $("#patternFilter").value = "";
    $("#sourceFilter").value = "";
    applyFilters();
  });
  $$(".tab").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeView = button.dataset.view;
      $$(".tab").forEach((tab) => tab.classList.toggle("active", tab === button));
      $$(".view").forEach((view) => view.classList.toggle("active", view.id === `view-${state.activeView}`));
      setTimeout(() => Object.values(state.charts).forEach((instance) => instance.resize()), 40);
    });
  });
  window.addEventListener("resize", () => Object.values(state.charts).forEach((instance) => instance.resize()));
}

function initFilters() {
  initSelect("#genreFilter", Array.from(new Set(state.plays.map((play) => play.genre))), "全部题材");
  initSelect("#themeFilter", Array.from(new Set(state.plays.flatMap((play) => [play.theme_1, play.theme_2, play.theme_3]).filter(Boolean))), "全部主题");
  initSelect("#patternFilter", Array.from(new Set(state.plays.map((play) => play.narrative_pattern))), "全部模式");
  initSelect("#sourceFilter", Array.from(new Set(state.plays.map((play) => play.source_name))), "全部来源");
}

async function boot() {
  try {
    await loadAll();
    initFilters();
    bindEvents();
    state.filtered = state.plays.slice();
    updateAll();
    $("#loading").classList.add("hidden");
  } catch (error) {
    console.error(error);
    $("#loading").innerHTML = `<p>数据加载失败：${escapeHtml(error.message)}。请确认从 VIS 项目根目录启动静态服务器。</p>`;
  }
}

boot();
