/* JUSIC PRO Frontend Application */

const state = {
  currentCode: "005930",
  currentData: null,
  marketData: null,
  activeRankKey: "kospi_cap",
  activeFinMode: "annual",
  chartBars: 130,
  watchlist: [],
  recent: [],
  memos: {},
  apiBase: "",
  staticSearchIndex: null,
  compareCodes: ["005930", "000660", "035420", "196170"],
  charts: {
    candle: null,
    rsi: null,
    macd: null,
    radar: null,
    fin: null,
    supply: null,
    bt: null,
  },
  searchTimer: null,
  searchIndex: -1,
};

const $ = (id) => document.getElementById(id);
const fmtNum = (n, decimals = 0) =>
  n === null || n === undefined || Number.isNaN(Number(n))
    ? "-"
    : Number(n).toLocaleString("ko-KR", { maximumFractionDigits: decimals });
const fmtSigned = (n, suffix = "") => {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "-";
  const num = Number(n);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toLocaleString("ko-KR")}${suffix}`;
};
const dirClass = (val) => {
  const num = Number(val);
  if (Number.isNaN(num) || num === 0) return "";
  return num > 0 ? "up" : "down";
};

async function apiJson(url, opts = {}) {
  const res = await fetch(url, opts);
  const json = await res.json();
  if (!res.ok || json.ok === false) {
    throw new Error(json.error || `요청 실패 (${res.status})`);
  }
  return json;
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function destroyChart(key) {
  if (state.charts[key]) {
    try {
      state.charts[key].destroy();
    } catch (_) {}
    state.charts[key] = null;
  }
}

function isSnapshotMode() {
  return Boolean(window.JUSIC_STATIC_MODE && !state.apiBase);
}

function apiUrl(path) {
  return `${state.apiBase}${path}`;
}

function updateConnectionUi() {
  const banner = $("pagesModeBanner");
  const statusEl = $("apiModeStatus");
  if (banner) {
    banner.classList.toggle("hidden", !isSnapshotMode());
  }
  if (statusEl) {
    if (state.apiBase) {
      statusEl.textContent = `실시간 API 서버 연결됨: ${state.apiBase}`;
    } else if (window.JUSIC_STATIC_MODE) {
      statusEl.textContent = "GitHub Pages 정적 스냅샷 모드 (주요 대표주·시장 랭킹 즉시 분석)";
    } else {
      statusEl.textContent = "자체 서버 직접 실행 모드 (실시간 전 종목 분석)";
    }
  }
  if ($("apiBaseInput")) {
    $("apiBaseInput").value = state.apiBase || "";
  }
}

/* ---------- Market & Sidebar ---------- */
async function loadMarket(refresh = false) {
  try {
    const url = isSnapshotMode() ? "./static_data/market.json" : apiUrl(`/api/market?refresh=${refresh ? 1 : 0}`);
    const res = await apiJson(url);
    state.marketData = res.data;
    renderMarketStrip(res.data.indices || []);
    renderRankings();
  } catch (err) {
    $("marketStrip").innerHTML = `<div class="strip-loading">시장 지수 조회 실패: ${escapeHtml(err.message)}</div>`;
  }
}

function renderMarketStrip(indices) {
  $("marketStrip").innerHTML = indices
    .map((idx) => {
      const rate = parseFloat(String(idx.changeRate).replace(/,/g, ""));
      const cls = idx.direction === "RISING" || rate > 0 ? "up" : idx.direction === "FALLING" || rate < 0 ? "down" : "";
      const arrow = cls === "up" ? "▲" : cls === "down" ? "▼" : "-";
      return `
        <div class="idx-pill">
          <span class="idx-name">${escapeHtml(idx.name)}</span>
          <span class="idx-price ${cls}">${escapeHtml(idx.price)}</span>
          <span class="${cls}">${arrow} ${escapeHtml(idx.change)} (${escapeHtml(idx.changeRate)}%)</span>
        </div>
      `;
    })
    .join("");
}

function renderRankings() {
  const rankings = (state.marketData && state.marketData.rankings) || {};
  const list = rankings[state.activeRankKey] || [];
  if (!list.length) {
    $("rankingBox").innerHTML = `<div class="muted-sm">랭킹 데이터가 없습니다.</div>`;
    return;
  }
  $("rankingBox").innerHTML = list
    .map((item, idx) => {
      const rate = parseFloat(String(item.changeRate).replace(/,/g, ""));
      const cls = rate > 0 ? "up" : rate < 0 ? "down" : "";
      const selected = item.code === state.currentCode ? "selected" : "";
      return `
        <div class="side-item ${selected}" data-code="${escapeHtml(item.code)}">
          <div class="side-item-main">
            <span class="side-item-name">${idx + 1}. ${escapeHtml(item.name)}</span>
            <span class="side-item-sub">${escapeHtml(item.code)} · ${escapeHtml(item.market)}</span>
          </div>
          <div class="side-item-right ${cls}">
            <div>${escapeHtml(item.price)}원</div>
            <div>${rate > 0 ? "+" : ""}${escapeHtml(item.changeRate)}%</div>
          </div>
        </div>
      `;
    })
    .join("");
}

const LS_KEYS = {
  watchlist: "jusic_watchlist_v1",
  recent: "jusic_recent_v1",
  memos: "jusic_memos_v1",
  apiBase: "jusic_api_base_v1",
};

const DEFAULT_SNAPSHOT_WATCHLIST = [
  { code: "005930", name: "삼성전자", market: "코스피" },
  { code: "000660", name: "SK하이닉스", market: "코스피" },
  { code: "035420", name: "NAVER", market: "코스피" },
  { code: "196170", name: "알테오젠", market: "코스닥" },
];

function readLocalJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw !== null ? JSON.parse(raw) : fallback;
  } catch (_) {
    return fallback;
  }
}

function writeLocalJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (_) {}
}

async function loadUserState() {
  const hasLocal = localStorage.getItem(LS_KEYS.watchlist) !== null;
  if (hasLocal) {
    state.watchlist = readLocalJson(LS_KEYS.watchlist, []);
    state.recent = readLocalJson(LS_KEYS.recent, []);
    state.memos = readLocalJson(LS_KEYS.memos, {});
    renderSidebarLists();
    return;
  }
  if (isSnapshotMode()) {
    state.watchlist = [...DEFAULT_SNAPSHOT_WATCHLIST];
    state.recent = [];
    state.memos = {};
    writeLocalJson(LS_KEYS.watchlist, state.watchlist);
    renderSidebarLists();
    return;
  }
  try {
    const res = await apiJson(apiUrl("/api/state"));
    state.watchlist = res.data.watchlist || [];
    state.recent = res.data.recent || [];
    state.memos = res.data.memos || {};
    writeLocalJson(LS_KEYS.watchlist, state.watchlist);
    writeLocalJson(LS_KEYS.recent, state.recent);
    writeLocalJson(LS_KEYS.memos, state.memos);
    renderSidebarLists();
  } catch (_) {
    state.watchlist = [...DEFAULT_SNAPSHOT_WATCHLIST];
    renderSidebarLists();
  }
}

function renderSidebarLists() {
  const renderList = (elId, items, emptyText) => {
    const el = $(elId);
    if (!items.length) {
      el.innerHTML = `<div class="muted-sm">${emptyText}</div>`;
      return;
    }
    el.innerHTML = items
      .map((item) => {
        const selected = item.code === state.currentCode ? "selected" : "";
        return `
          <div class="side-item ${selected}" data-code="${escapeHtml(item.code)}">
            <div class="side-item-main">
              <span class="side-item-name">${escapeHtml(item.name)}</span>
              <span class="side-item-sub">${escapeHtml(item.code)} · ${escapeHtml(item.market || "국내")}</span>
            </div>
            <div class="side-item-right muted-sm">분석 →</div>
          </div>
        `;
      })
      .join("");
  };

  renderList("watchlistBox", state.watchlist, "관심종목을 추가해보세요.");
  renderList("recentBox", state.recent, "조회 이력이 없습니다.");
}

async function searchStocks(q) {
  if (!isSnapshotMode()) {
    const res = await apiJson(apiUrl(`/api/search?q=${encodeURIComponent(q)}`));
    return res.items || [];
  }
  if (!state.staticSearchIndex) {
    try {
      state.staticSearchIndex = await apiJson("./static_data/search.json");
    } catch (_) {
      state.staticSearchIndex = { items: DEFAULT_SNAPSHOT_WATCHLIST.map((x) => ({ ...x, has_snapshot: true })) };
    }
  }
  const low = q.toLowerCase();
  const matched = (state.staticSearchIndex.items || []).filter(
    (it) => (it.name || "").toLowerCase().includes(low) || (it.code || "").toLowerCase().includes(low)
  );
  matched.sort((a, b) => Number(Boolean(b.has_snapshot)) - Number(Boolean(a.has_snapshot)));
  return matched.slice(0, 12);
}

/* ---------- Autocomplete Search ---------- */
function setupSearch() {
  const input = $("stockSearchInput");
  const dropdown = $("searchDropdown");

  input.addEventListener("input", () => {
    const q = input.value.trim();
    clearTimeout(state.searchTimer);
    if (!q) {
      dropdown.classList.add("hidden");
      return;
    }
    state.searchTimer = setTimeout(async () => {
      try {
        const items = await searchStocks(q);
        renderSearchDropdown(items);
      } catch (_) {
        dropdown.classList.add("hidden");
      }
    }, 180);
  });

  input.addEventListener("keydown", (e) => {
    const items = dropdown.querySelectorAll(".search-item");
    if (e.key === "ArrowDown" && items.length) {
      e.preventDefault();
      state.searchIndex = Math.min(items.length - 1, state.searchIndex + 1);
      items.forEach((el, i) => el.classList.toggle("active", i === state.searchIndex));
    } else if (e.key === "ArrowUp" && items.length) {
      e.preventDefault();
      state.searchIndex = Math.max(0, state.searchIndex - 1);
      items.forEach((el, i) => el.classList.toggle("active", i === state.searchIndex));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (state.searchIndex >= 0 && items[state.searchIndex]) {
        const code = items[state.searchIndex].dataset.code;
        dropdown.classList.add("hidden");
        loadStock(code);
      } else {
        triggerDirectSearch();
      }
    } else if (e.key === "Escape") {
      dropdown.classList.add("hidden");
    }
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-wrap")) {
      dropdown.classList.add("hidden");
    }
  });

  $("btnSearchGo").addEventListener("click", triggerDirectSearch);
}

function renderSearchDropdown(items) {
  const dropdown = $("searchDropdown");
  state.searchIndex = -1;
  if (!items.length) {
    dropdown.innerHTML = `<div class="search-item muted-sm">일치하는 국내 상장 종목이 없습니다.</div>`;
    dropdown.classList.remove("hidden");
    return;
  }
  dropdown.innerHTML = items
    .map(
      (item) => {
        const badge =
          isSnapshotMode() && item.has_snapshot === false
            ? `<span class="pill pill-status">API필요</span>`
            : `<span class="pill pill-market">${escapeHtml(item.market)}</span>`;
        return `
      <div class="search-item" data-code="${escapeHtml(item.code)}">
        <div>
          <strong>${escapeHtml(item.name)}</strong>
          <span class="search-item-code">${escapeHtml(item.code)}</span>
        </div>
        ${badge}
      </div>
    `;
      }
    )
    .join("");
  dropdown.classList.remove("hidden");
  dropdown.querySelectorAll(".search-item[data-code]").forEach((el) => {
    el.addEventListener("click", () => {
      dropdown.classList.add("hidden");
      $("stockSearchInput").value = el.querySelector("strong").textContent;
      loadStock(el.dataset.code);
    });
  });
}

async function triggerDirectSearch() {
  const q = $("stockSearchInput").value.trim();
  if (!q) return;
  $("searchDropdown").classList.add("hidden");
  if (/^[0-9A-Za-z]{6}$/.test(q)) {
    loadStock(q);
    return;
  }
  try {
    const items = await searchStocks(q);
    if (items.length) {
      loadStock(items[0].code);
    } else {
      showError(`'${q}'에 해당하는 국내 주식을 찾을 수 없습니다.`);
    }
  } catch (err) {
    showError(err.message);
  }
}

/* ---------- Load & Render Stock Analysis ---------- */
function showError(msg) {
  const el = $("errorBanner");
  el.textContent = msg;
  el.classList.remove("hidden");
}

async function loadStock(code, refresh = false) {
  state.currentCode = code;
  $("errorBanner").classList.add("hidden");
  $("loadingBanner").classList.remove("hidden");
  $("loadingTitle").textContent = `[${code}] 다중 루트 정밀 분석 중...`;

  renderSidebarLists();
  renderRankings();

  try {
    let res;
    if (isSnapshotMode()) {
      try {
        res = await apiJson(`./static_data/stocks/${encodeURIComponent(code)}.json`);
      } catch (_) {
        throw new Error(
          `[${code}] 종목은 현재 GitHub Pages 정적 스냅샷에 포함되어 있지 않습니다. 우측 상단 '🌐 서버 연결'에서 무료 Vercel 백엔드 URL을 연결하면 국내 전 종목(2,500+)을 실시간으로 분석할 수 있습니다.`
        );
      }
    } else {
      res = await apiJson(apiUrl(`/api/stock/${encodeURIComponent(code)}?refresh=${refresh ? 1 : 0}`));
    }
    const d = res.data;
    const recentFiltered = state.recent.filter((item) => item.code !== d.code);
    state.recent = [{ code: d.code, name: d.name, market: d.market }, ...recentFiltered].slice(0, 12);
    writeLocalJson(LS_KEYS.recent, state.recent);

    d.user = d.user || {};
    d.user.in_watchlist = state.watchlist.some((item) => item.code === d.code);
    d.user.memo = state.memos[d.code] !== undefined ? state.memos[d.code] : (d.user.memo || "");
    d.user.recent = state.recent;

    state.currentData = d;
    renderStockAnalysis(d);
    renderSidebarLists();
    renderRankings();
    $("analysisView").classList.remove("hidden");
  } catch (err) {
    showError(err.message);
  } finally {
    $("loadingBanner").classList.add("hidden");
  }
}

function renderStockAnalysis(d) {
  renderHero(d);
  renderScoreboard(d);
  renderStrategyTab(d);
  renderFundamentalsTab(d);
  renderSupplyNewsTab(d);
  renderBacktestTab(d);
  renderChartsTabIfVisible();
}

function renderHero(d) {
  const q = d.quote;
  const v = d.valuation;
  $("badgeMarket").textContent = d.market || "국내";
  $("badgeSector").textContent = v.sector_name || "업종 정보";
  $("badgeStatus").textContent = d.market_status || "장정보";
  $("badgeCode").textContent = d.code;
  $("stockTitle").textContent = d.name;

  const summaryPoints = (d.overview && d.overview.summary_points) || [];
  $("stockDesc").textContent = summaryPoints.length ? summaryPoints[0] : (d.overview.description || "").slice(0, 180);

  const cls = q.change_rate > 0 ? "up" : q.change_rate < 0 ? "down" : "";
  const arrow = q.change_rate > 0 ? "▲" : q.change_rate < 0 ? "▼" : "-";
  $("heroPrice").textContent = q.close_str || fmtNum(q.close);
  $("heroPrice").className = `hero-price ${cls}`;
  $("heroChange").textContent = `${arrow} ${q.change_str}원 (${q.change_rate > 0 ? "+" : ""}${q.change_rate}%)`;
  $("heroChange").className = `hero-change ${cls}`;

  const watchBtn = $("btnWatchToggle");
  const inWatch = d.user && d.user.in_watchlist;
  watchBtn.textContent = inWatch ? "★ 관심종목 등록됨" : "☆ 관심종목 추가";
  watchBtn.classList.toggle("active", Boolean(inWatch));

  const ret = d.period_returns || {};
  const chips = [
    { k: "시가총액", v: q.market_cap_str + (q.market_cap_rank ? ` (${q.market_cap_rank}위)` : "") },
    { k: "거래량 / 대금", v: `${q.volume_str} (${q.trading_value_str})` },
    { k: "외국인 소진율", v: q.foreign_rate !== null ? `${q.foreign_rate}%` : "-" },
    { k: "5일 / 20일 수익률", v: `${fmtSigned(ret["5d"], "%")} / ${fmtSigned(ret["20d"], "%")}` },
    { k: "60일 / 1년 수익률", v: `${fmtSigned(ret["60d"], "%")} / ${fmtSigned(ret["250d"], "%")}` },
    { k: "배당수익률", v: v.dividend_yield !== null ? `${v.dividend_yield}%` : "-" },
  ];
  $("heroMetricsGrid").innerHTML = chips
    .map((c) => `<div class="metric-chip"><div class="k">${c.k}</div><div class="v">${escapeHtml(c.v)}</div></div>`)
    .join("");

  // 52W Gauge
  const low52 = q.low_52w || 0;
  const high52 = q.high_52w || 0;
  $("w52Low").textContent = low52 ? `${fmtNum(low52)}원` : "-";
  $("w52High").textContent = high52 ? `${fmtNum(high52)}원` : "-";
  let posPct = 50;
  if (high52 > low52 && q.close) {
    posPct = Math.max(0, Math.min(100, ((q.close - low52) / (high52 - low52)) * 100));
  }
  $("w52Fill").style.width = `${posPct.toFixed(1)}%`;
  $("w52Dot").style.left = `${posPct.toFixed(1)}%`;
  const fromHighPct = high52 ? (((q.close - high52) / high52) * 100).toFixed(1) : "0";
  $("w52PosText").textContent = `현재 52주 범위의 ${posPct.toFixed(0)}% (고점 대비 ${fromHighPct}%)`;

  // Route badges
  $("routeBadges").innerHTML = (d.routes || [])
    .map(
      (r) =>
        `<span class="route-pill ${r.status === "ok" ? "ok" : r.status === "error" ? "err" : ""}" title="${escapeHtml(r.label)} (${r.ms}ms)">${escapeHtml(r.label)} · ${r.ms}ms</span>`
    )
    .join("");
}

function renderScoreboard(d) {
  const a = d.analysis;
  $("fetchedAtLabel").textContent = `기준 시각: ${d.fetched_at}`;
  $("gradeLetter").textContent = a.grade;
  $("totalScoreNum").textContent = `${a.total_score} / 100`;
  $("gradeRing").className = `grade-ring ${a.stance_color}`;
  $("stanceBadge").textContent = `${a.stance} (${a.grade}등급)`;
  $("stanceBadge").className = `stance-badge ${a.stance_color}`;

  $("pillarBars").innerHTML = a.pillars
    .map((p) => {
      const pct = Math.round((p.score / p.max) * 100);
      return `
        <div class="pillar-row">
          <div class="pillar-label-row">
            <span>${escapeHtml(p.label)}</span>
            <strong>${p.score} / ${p.max}</strong>
          </div>
          <div class="pillar-track"><div class="pillar-fill" style="width:${pct}%"></div></div>
        </div>
      `;
    })
    .join("");

  $("bullList").innerHTML = a.bull_factors.map((f) => `<li>${escapeHtml(f)}</li>`).join("");
  $("riskList").innerHTML = a.risk_factors.map((f) => `<li>${escapeHtml(f)}</li>`).join("");

  // Radar Chart
  destroyChart("radar");
  const ctx = $("radarChart").getContext("2d");
  state.charts.radar = new Chart(ctx, {
    type: "radar",
    data: {
      labels: a.pillars.map((p) => p.label),
      datasets: [
        {
          label: `${d.name} (${a.total_score}점)`,
          data: a.pillars.map((p) => Math.round((p.score / p.max) * 100)),
          backgroundColor: "rgba(56, 189, 248, 0.22)",
          borderColor: "#38bdf8",
          pointBackgroundColor: "#38bdf8",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        r: {
          min: 0,
          max: 100,
          ticks: { stepSize: 25, backdropColor: "transparent", color: "#94a3b8", font: { size: 10 } },
          grid: { color: "rgba(148,163,184,0.2)" },
          angleLines: { color: "rgba(148,163,184,0.2)" },
          pointLabels: { color: getComputedStyle(document.body).getPropertyValue("--text"), font: { size: 11 } },
        },
      },
      plugins: { legend: { display: false } },
    },
  });
}

/* ---------- Tab 1: Strategy & Calculator ---------- */
function renderStrategyTab(d) {
  const plan = (d.analysis && d.analysis.price_plan) || {};
  const boxes = [
    { cls: "buy", lbl: "1차 분할매수 권장가", val: `${fmtNum(plan.entry_1)}원`, sub: "단기 지지·20일선 부근" },
    { cls: "buy", lbl: "2차 눌림목 매수가", val: `${fmtNum(plan.entry_2)}원`, sub: "60일선·볼린저 하단" },
    { cls: "buy", lbl: "추세 돌파 감시가", val: `${fmtNum(plan.breakout_trigger)}원`, sub: "직전 단기 저항 돌파" },
    { cls: "target", lbl: "1차 익절 목표가", val: `${fmtNum(plan.target_1)}원`, sub: `1차 진입 대비 ${fmtSigned(plan.target_1_pct, "%")}` },
    { cls: "target", lbl: "2차 중기 목표가", val: `${fmtNum(plan.target_2)}원`, sub: `1차 진입 대비 ${fmtSigned(plan.target_2_pct, "%")}` },
    { cls: "stop", lbl: "손절 / 방어 기준가", val: `${fmtNum(plan.stop_loss)}원`, sub: `1차 진입 대비 ${fmtSigned(plan.stop_loss_pct, "%")} (ATR기반)` },
  ];
  $("pricePlanGrid").innerHTML = boxes
    .map(
      (b) => `
      <div class="plan-box ${b.cls}">
        <div class="lbl">${b.lbl}</div>
        <div class="val">${b.val}</div>
        <div class="sub muted-sm">${b.sub}</div>
      </div>
    `
    )
    .join("");

  const rr1 = plan.risk_reward_1 || 0;
  const rrGrade = rr1 >= 2.0 ? "우수 (진입 유리)" : rr1 >= 1.3 ? "보통 (분할 접근)" : "불리 (눌림목 대기 권장)";
  $("rrBox").innerHTML = `
    <span>일일 평균 변동폭(ATR14): <strong>${fmtNum(plan.atr14)}원</strong></span>
    <span>1차 목표 손익비: <strong class="${rr1 >= 1.5 ? "good" : "warn"}">${rr1} : 1</strong> (${rrGrade})</span>
    <span>2차 목표 손익비: <strong>${plan.risk_reward_2 || 0} : 1</strong></span>
  `;

  $("styleStrategies").innerHTML = (d.analysis.strategies_by_style || [])
    .map(
      (s) => `
      <div class="style-item">
        <div class="style-head">
          <span>${escapeHtml(s.style)}</span>
          <span class="style-fit">적합도: ${escapeHtml(s.fit)}</span>
        </div>
        <div class="muted">${escapeHtml(s.guide)}</div>
      </div>
    `
    )
    .join("");

  $("stockMemoInput").value = (d.user && d.user.memo) || "";
  $("memoStatus").textContent = "";
  updatePositionCalculator();
}

function updatePositionCalculator() {
  if (!state.currentData) return;
  const plan = state.currentData.analysis.price_plan || {};
  const capital = Math.max(0, Number($("calcCapital").value) || 0);
  const riskPct = Math.max(0.1, Number($("calcRiskPct").value) || 2.0);
  const mode = $("calcEntryMode").value;
  const entryPrice = Number(plan[mode] || plan.current || 0);
  const stopPrice = Number(plan.stop_loss || entryPrice * 0.93);
  const target1 = Number(plan.target_1 || entryPrice * 1.1);

  if (!entryPrice) {
    $("calcOutput").innerHTML = "";
    return;
  }

  const maxLossBudget = capital * (riskPct / 100.0);
  const perShareRisk = Math.max(1, entryPrice - stopPrice);
  const riskBasedShares = Math.floor(maxLossBudget / perShareRisk);
  const maxAffordableShares = Math.floor(capital / entryPrice);
  const recommendedShares = Math.max(0, Math.min(riskBasedShares, maxAffordableShares));
  const investAmount = recommendedShares * entryPrice;

  const s1 = Math.floor((capital * 0.3) / (plan.entry_1 || entryPrice));
  const s2 = Math.floor((capital * 0.3) / (plan.entry_2 || entryPrice));
  const s3 = Math.floor((capital * 0.4) / (plan.breakout_trigger || entryPrice));
  const expectedProfit = recommendedShares * Math.max(0, target1 - entryPrice);

  $("calcOutput").innerHTML = `
    <div class="calc-res-card">
      <div class="k">리스크 기반 적정 매수 수량 (최대 손실 ${fmtNum(maxLossBudget)}원 이내)</div>
      <div class="v">${fmtNum(recommendedShares)}주 (${fmtNum(investAmount)}원)</div>
    </div>
    <div class="calc-res-card">
      <div class="k">1차 목표가 도달 시 기대 수익</div>
      <div class="v good">+${fmtNum(expectedProfit)}원</div>
    </div>
    <div class="calc-res-card">
      <div class="k">3단계 분할매수 가이드 (30% / 30% / 40%)</div>
      <div class="v">${fmtNum(s1)}주 / ${fmtNum(s2)}주 / ${fmtNum(s3)}주</div>
    </div>
    <div class="calc-res-card">
      <div class="k">투자금 대비 적정 투입 비중</div>
      <div class="v">${capital ? ((investAmount / capital) * 100).toFixed(1) : 0}%</div>
    </div>
  `;
}

/* ---------- Tab 2: Charts & Technicals ---------- */
function renderChartsTabIfVisible() {
  if (!$("tabCharts").classList.contains("active") || !state.currentData) return;
  renderCandleChart();
  renderSubCharts();
  renderTechPanels();
}

function renderCandleChart() {
  const tech = state.currentData.technical || {};
  const allSeries = tech.series || [];
  const box = $("candleChartBox");
  if (!allSeries.length || !box.clientWidth) return;

  if (state.charts.candle) {
    try {
      state.charts.candle.remove();
    } catch (_) {}
    state.charts.candle = null;
  }

  const slice = allSeries.slice(-state.chartBars);
  const isDark = document.body.getAttribute("data-theme") !== "light";
  const chart = LightweightCharts.createChart(box, {
    width: box.clientWidth,
    height: 380,
    layout: {
      background: { color: isDark ? "#162033" : "#ffffff" },
      textColor: isDark ? "#cbd5e1" : "#334155",
    },
    grid: {
      vertLines: { color: isDark ? "rgba(148,163,184,0.1)" : "rgba(148,163,184,0.2)" },
      horzLines: { color: isDark ? "rgba(148,163,184,0.1)" : "rgba(148,163,184,0.2)" },
    },
    rightPriceScale: { borderColor: isDark ? "#26334d" : "#cbd5e1" },
    timeScale: { borderColor: isDark ? "#26334d" : "#cbd5e1", timeVisible: false },
  });

  const candleSeries = chart.addCandlestickSeries({
    upColor: "#f43f5e",
    downColor: "#3b82f6",
    borderUpColor: "#f43f5e",
    borderDownColor: "#3b82f6",
    wickUpColor: "#f43f5e",
    wickDownColor: "#3b82f6",
  });
  candleSeries.setData(
    slice.map((b) => ({ time: b.date, open: b.open, high: b.high, low: b.low, close: b.close }))
  );

  const volSeries = chart.addHistogramSeries({
    priceFormat: { type: "volume" },
    priceScaleId: "",
  });
  chart.priceScale("").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
  volSeries.setData(
    slice.map((b) => ({
      time: b.date,
      value: b.volume,
      color: b.close >= b.open ? "rgba(244,63,94,0.35)" : "rgba(59,130,246,0.35)",
    }))
  );

  if ($("chkMA").checked) {
    const maDefs = [
      { key: "ma5", color: "#fbbf24" },
      { key: "ma20", color: "#f43f5e" },
      { key: "ma60", color: "#10b981" },
      { key: "ma120", color: "#a855f7" },
    ];
    maDefs.forEach((m) => {
      const line = chart.addLineSeries({
        color: m.color,
        lineWidth: 1.5,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      line.setData(slice.filter((b) => b[m.key] !== null).map((b) => ({ time: b.date, value: b[m.key] })));
    });
  }

  if ($("chkBB").checked) {
    ["bb_upper", "bb_lower"].forEach((key) => {
      const bbLine = chart.addLineSeries({
        color: "rgba(56,189,248,0.65)",
        lineWidth: 1,
        lineStyle: 2,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      bbLine.setData(slice.filter((b) => b[key] !== null).map((b) => ({ time: b.date, value: b[key] })));
    });
  }

  chart.timeScale().fitContent();
  state.charts.candle = chart;
}

function renderSubCharts() {
  const series = (state.currentData.technical.series || []).slice(-state.chartBars);
  const labels = series.map((b) => b.date.slice(5));

  destroyChart("rsi");
  state.charts.rsi = new Chart($("rsiChart").getContext("2d"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "RSI(14)",
          data: series.map((b) => b.rsi14),
          borderColor: "#38bdf8",
          borderWidth: 1.8,
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "과매수(70)",
          data: series.map(() => 70),
          borderColor: "rgba(244,63,94,0.5)",
          borderDash: [4, 4],
          borderWidth: 1,
          pointRadius: 0,
        },
        {
          label: "과매도(30)",
          data: series.map(() => 30),
          borderColor: "rgba(16,185,129,0.5)",
          borderDash: [4, 4],
          borderWidth: 1,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { maxTicksLimit: 6, color: "#94a3b8" }, grid: { display: false } },
        y: { min: 0, max: 100, ticks: { stepSize: 20, color: "#94a3b8" } },
      },
    },
  });

  destroyChart("macd");
  state.charts.macd = new Chart($("macdChart").getContext("2d"), {
    data: {
      labels,
      datasets: [
        {
          type: "bar",
          label: "Histogram",
          data: series.map((b) => b.macd_hist),
          backgroundColor: series.map((b) => (b.macd_hist >= 0 ? "rgba(244,63,94,0.55)" : "rgba(59,130,246,0.55)")),
        },
        {
          type: "line",
          label: "MACD",
          data: series.map((b) => b.macd),
          borderColor: "#fbbf24",
          borderWidth: 1.6,
          pointRadius: 0,
        },
        {
          type: "line",
          label: "Signal",
          data: series.map((b) => b.macd_signal),
          borderColor: "#a855f7",
          borderWidth: 1.5,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { maxTicksLimit: 6, color: "#94a3b8" }, grid: { display: false } },
        y: { ticks: { color: "#94a3b8" } },
      },
    },
  });
}

function renderTechPanels() {
  const tech = state.currentData.technical || {};
  const lt = tech.latest || {};
  $("techAlignmentLabel").textContent = `배열 상태: ${lt.alignment || "-"} | OBV: ${lt.obv_trend || "-"}`;

  const sigs = tech.signals || [];
  $("techSignalsList").innerHTML = sigs.length
    ? sigs
        .map(
          (s) => `
          <div class="signal-item ${s.type === "긍정" ? "good" : "warn"}">
            <div class="signal-title">${escapeHtml(s.name)}</div>
            <div class="signal-detail">${escapeHtml(s.detail)}</div>
          </div>
        `
        )
        .join("")
    : `<div class="muted-sm">특이 시그널이 없습니다.</div>`;

  const levelsHtml = [
    ["저항선 (상단)", (tech.resistance_levels || []).map((x) => `${fmtNum(x)}원`).join(" · ") || "-"],
    ["지지선 (하단)", (tech.support_levels || []).map((x) => `${fmtNum(x)}원`).join(" · ") || "-"],
    ["5일 / 20일 이평", `${fmtNum(lt.ma5)}원 / ${fmtNum(lt.ma20)}원`],
    ["60일 / 120일 이평", `${fmtNum(lt.ma60)}원 / ${fmtNum(lt.ma120)}원`],
    ["20일 이격도", `${fmtSigned(lt.disp20, "%")}`],
    ["RSI(14) / Stoch K", `${lt.rsi14 ?? "-"} / ${lt.stoch_k ?? "-"}`],
    ["볼린저 %B / 거래량비", `${lt.bb_pct ?? "-"}% / ${lt.vol_ratio ?? "-"}배`],
  ]
    .map(([k, v]) => `<div class="level-row"><span class="muted">${k}</span><strong>${escapeHtml(v)}</strong></div>`)
    .join("");
  $("techLevelsBox").innerHTML = levelsHtml;

  const vp = tech.volume_profile || [];
  $("volumeProfileBox").innerHTML = vp
    .slice()
    .reverse()
    .map(
      (b) => `
      <div class="vp-row">
        <span>${escapeHtml(b.range)}</span>
        <div class="vp-bar-wrap"><div class="vp-bar ${b.is_poc ? "poc" : ""}" style="width:${b.bar_pct}%"></div></div>
        <span>${b.volume_pct}%</span>
      </div>
    `
    )
    .join("");
}

/* ---------- Tab 3: Fundamentals, Consensus & Peers ---------- */
function renderFundamentalsTab(d) {
  const v = d.valuation || {};
  const fh = (d.analysis && d.analysis.financial_highlights) || {};
  const valCards = [
    ["PER (현재)", v.per !== null ? `${v.per}배` : "-"],
    ["추정 PER (선행)", v.cns_per !== null ? `${v.cns_per}배` : "-"],
    ["업종 평균 PER", v.sector_per !== null ? `${v.sector_per}배` : "-"],
    ["PBR", v.pbr !== null ? `${v.pbr}배` : "-"],
    ["ROE", fh.roe !== null ? `${fh.roe}%` : "-"],
    ["영업이익률", fh.opm !== null ? `${fh.opm}%` : "-"],
    ["EPS / 추정EPS", `${fmtNum(v.eps)} / ${fmtNum(v.cns_eps)}원`],
    ["BPS (주당순자산)", v.bps !== null ? `${fmtNum(v.bps)}원` : "-"],
    ["부채비율", fh.debt_ratio !== null ? `${fh.debt_ratio}%` : "-"],
  ];
  $("valuationCards").innerHTML = valCards
    .map(([k, val]) => `<div class="val-card"><div class="k">${k}</div><div class="v">${escapeHtml(val)}</div></div>`)
    .join("");

  const c = d.consensus || {};
  const up = d.analysis.upside_pct;
  $("consensusSummary").innerHTML = `
    <div>
      <div class="muted-sm">증권사 목표주가 평균</div>
      <strong style="font-size:17px">${c.target_price ? fmtNum(c.target_price) + "원" : "집계 없음"}</strong>
      ${up !== null ? `<span class="${up >= 0 ? "up" : "down"}"> (${fmtSigned(up, "%")})</span>` : ""}
    </div>
    <div style="text-align:right">
      <div class="muted-sm">투자의견 평균 (5점 만점)</div>
      <strong style="font-size:17px">${c.rating ? c.rating + " / 5.0" : "-"}</strong>
    </div>
  `;

  const resList = d.researches || [];
  $("researchList").innerHTML = resList.length
    ? resList
        .slice(0, 6)
        .map(
          (r) => `
          <div class="research-item">
            <a href="${escapeHtml(r.url)}" target="_blank" rel="noopener">${escapeHtml(r.title)}</a>
            <span class="muted-sm">${escapeHtml(r.broker)} · ${escapeHtml(r.date)}</span>
          </div>
        `
        )
        .join("")
    : `<div class="muted-sm">최근 증권사 리서치 리포트가 없습니다.</div>`;

  renderFinancialTableAndChart();

  const peers = d.peers || [];
  $("peersTableWrap").innerHTML = peers.length
    ? `
      <table class="data-table">
        <thead>
          <tr><th>종목명</th><th>코드</th><th>시장</th><th>현재가</th><th>등락률</th><th>시가총액(억원)</th></tr>
        </thead>
        <tbody>
          ${peers
            .map((p) => {
              const rate = parseFloat(p.changeRate);
              const cls = rate > 0 ? "up" : rate < 0 ? "down" : "";
              return `
                <tr class="clickable peer-row" data-code="${escapeHtml(p.code)}">
                  <td>${escapeHtml(p.name)}</td>
                  <td>${escapeHtml(p.code)}</td>
                  <td>${escapeHtml(p.market)}</td>
                  <td>${escapeHtml(p.price)}원</td>
                  <td class="${cls}">${rate > 0 ? "+" : ""}${escapeHtml(p.changeRate)}%</td>
                  <td>${fmtNum(p.marketValueEok)}억</td>
                </tr>
              `;
            })
            .join("")}
        </tbody>
      </table>
    `
    : `<div class="muted-sm">동일업종 비교 데이터가 없습니다.</div>`;

  $("peersTableWrap").querySelectorAll(".peer-row").forEach((tr) => {
    tr.addEventListener("click", () => loadStock(tr.dataset.code));
  });
}

function renderFinancialTableAndChart() {
  if (!state.currentData) return;
  const table = (state.currentData.financials || {})[state.activeFinMode] || { periods: [], rows: [] };
  const periods = table.periods || [];
  const rows = table.rows || [];
  if (!periods.length) {
    $("finTableWrap").innerHTML = `<div class="muted-sm">재무제표 데이터가 없습니다.</div>`;
    destroyChart("fin");
    return;
  }

  $("finTableWrap").innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>항목 (억원 / % / 원)</th>
          ${periods.map((p) => `<th>${escapeHtml(p.label)}${p.is_consensus ? '<span class="est-tag">(E)</span>' : ""}</th>`).join("")}
        </tr>
      </thead>
      <tbody>
        ${rows
          .map(
            (r) => `
            <tr>
              <td>${escapeHtml(r.title)}</td>
              ${r.values.map((cell) => `<td>${escapeHtml(cell.raw)}</td>`).join("")}
            </tr>
          `
          )
          .join("")}
      </tbody>
    </table>
  `;

  const findRow = (name) => rows.find((r) => r.title === name);
  const revRow = findRow("매출액");
  const opRow = findRow("영업이익");
  destroyChart("fin");
  if (revRow || opRow) {
    state.charts.fin = new Chart($("finChart").getContext("2d"), {
      type: "bar",
      data: {
        labels: periods.map((p) => p.label + (p.is_consensus ? "(E)" : "")),
        datasets: [
          {
            label: "매출액(억원)",
            data: revRow ? revRow.values.map((v) => v.num) : [],
            backgroundColor: "rgba(56, 189, 248, 0.55)",
          },
          {
            label: "영업이익(억원)",
            data: opRow ? opRow.values.map((v) => v.num) : [],
            backgroundColor: "rgba(244, 63, 94, 0.72)",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: "#94a3b8" } },
          y: { ticks: { color: "#94a3b8" } },
        },
        plugins: { legend: { labels: { color: "#94a3b8" } } },
      },
    });
  }
}

/* ---------- Tab 4: Supply, News & Disclosures ---------- */
function renderSupplyNewsTab(d) {
  const s = d.analysis.supply_summary || {};
  const cards = [
    ["외국인 5일 순매수", `${fmtSigned(s.frgn_5d)}주`, s.frgn_5d],
    ["기관 5일 순매수", `${fmtSigned(s.inst_5d)}주`, s.inst_5d],
    ["연속 순매수(외/기)", `${s.frgn_streak || 0}일 / ${s.inst_streak || 0}일`, 0],
    ["외국인 20일 누적", `${fmtSigned(s.frgn_20d)}주`, s.frgn_20d],
    ["기관 20일 누적", `${fmtSigned(s.inst_20d)}주`, s.inst_20d],
    ["외+기 60일 합산", `${fmtSigned((s.frgn_60d || 0) + (s.inst_60d || 0))}주`, (s.frgn_60d || 0) + (s.inst_60d || 0)],
  ];
  $("supplyCards").innerHTML = cards
    .map(
      ([k, val, raw]) =>
        `<div class="val-card"><div class="k">${k}</div><div class="v ${dirClass(raw)}">${val}</div></div>`
    )
    .join("");

  const inv = (d.investor_days || []).slice(-30);
  destroyChart("supply");
  state.charts.supply = new Chart($("supplyChart").getContext("2d"), {
    type: "bar",
    data: {
      labels: inv.map((x) => x.date.slice(5)),
      datasets: [
        { label: "외국인", data: inv.map((x) => x.foreign), backgroundColor: "rgba(244,63,94,0.75)" },
        { label: "기관", data: inv.map((x) => x.institution), backgroundColor: "rgba(16,185,129,0.75)" },
        { label: "개인", data: inv.map((x) => x.individual), backgroundColor: "rgba(59,130,246,0.55)" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { maxTicksLimit: 10, color: "#94a3b8" } },
        y: { ticks: { color: "#94a3b8" } },
      },
      plugins: { legend: { labels: { color: "#94a3b8" } } },
    },
  });

  // Disclosures
  const discs = d.disclosures || [];
  $("disclosureList").innerHTML = discs.length
    ? discs
        .map((dc) => {
          const badgeCls = dc.tag === "긍정" ? "tag-good" : dc.tag === "주의" ? "tag-warn" : "tag-neutral";
          return `
            <div class="disc-card">
              <div class="news-meta">
                <span><span class="tag-badge ${badgeCls}">${dc.tag}</span> ${escapeHtml(dc.author)}</span>
                <span>${escapeHtml(dc.datetime)}</span>
              </div>
              <a class="news-title" href="${escapeHtml(dc.url)}" target="_blank" rel="noopener">${escapeHtml(dc.title)}</a>
            </div>
          `;
        })
        .join("")
    : `<div class="muted-sm">최근 공시가 없습니다.</div>`;

  // News
  const ns = d.analysis.news_sentiment || {};
  $("newsSentimentBadges").innerHTML = `
    <span class="tag-badge tag-good">긍정 ${ns.positive || 0}</span>
    <span class="tag-badge tag-neutral">중립 ${ns.neutral || 0}</span>
    <span class="tag-badge tag-warn">주의 ${ns.negative || 0}</span>
  `;
  const news = d.news || [];
  $("newsList").innerHTML = news.length
    ? news
        .map((n) => {
          const badgeCls = n.sentiment === "긍정" ? "tag-good" : n.sentiment === "주의" ? "tag-warn" : "tag-neutral";
          return `
            <div class="news-card">
              <div class="news-meta">
                <span><span class="tag-badge ${badgeCls}">${n.sentiment}</span> ${escapeHtml(n.route)} · ${escapeHtml(n.source)}</span>
                <span>${escapeHtml(n.datetime)}</span>
              </div>
              <a class="news-title" href="${escapeHtml(n.link || "#")}" target="_blank" rel="noopener">${escapeHtml(n.title)}</a>
              ${n.summary ? `<div class="muted-sm">${escapeHtml(n.summary)}</div>` : ""}
            </div>
          `;
        })
        .join("")
    : `<div class="muted-sm">수집된 최신 뉴스가 없습니다.</div>`;
}

/* ---------- Tab 5: Backtest ---------- */
function renderBacktestTab(d) {
  const bt = d.backtest || {};
  $("btPeriodLabel").textContent = bt.period_start ? `검증 기간: ${bt.period_start} ~ ${bt.period_end} (${bt.bars}거래일)` : "";
  $("btBestBadge").textContent = bt.best_strategy ? `최고 성과 전략: ${bt.best_strategy}` : "데이터 부족";

  const strats = bt.strategies || [];
  destroyChart("bt");
  if (strats.length) {
    const palette = ["#f43f5e", "#38bdf8", "#10b981", "#fbbf24"];
    const baseCurve = strats[0].equity_curve || [];
    state.charts.bt = new Chart($("btChart").getContext("2d"), {
      type: "line",
      data: {
        labels: baseCurve.map((pt) => pt.date.slice(2)),
        datasets: strats.map((st, idx) => ({
          label: `${st.name} (${fmtSigned(st.return_pct, "%")})`,
          data: (st.equity_curve || []).map((pt) => pt.value),
          borderColor: palette[idx % palette.length],
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.15,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { maxTicksLimit: 10, color: "#94a3b8" } },
          y: { ticks: { color: "#94a3b8", callback: (v) => `${v}%` } },
        },
        plugins: { legend: { labels: { color: "#94a3b8" } } },
      },
    });
  }

  $("btTableWrap").innerHTML = `
    <table class="data-table">
      <thead>
        <tr><th>매매 전략</th><th>전략 설명</th><th>누적 수익률</th><th>단순보유 대비</th><th>승률</th><th>최대낙폭(MDD)</th><th>거래 횟수</th></tr>
      </thead>
      <tbody>
        <tr>
          <td>단순 보유 (Buy &amp; Hold)</td>
          <td style="text-align:left">기간 시작일 매수 후 계속 보유 기준선</td>
          <td class="${dirClass(bt.buy_hold_pct)}">${fmtSigned(bt.buy_hold_pct, "%")}</td>
          <td>0.0%</td>
          <td>-</td>
          <td class="down">${bt.buy_hold_mdd_pct}%</td>
          <td>1</td>
        </tr>
        ${strats
          .map(
            (st) => `
            <tr>
              <td>${escapeHtml(st.name)}</td>
              <td style="text-align:left">${escapeHtml(st.description)}</td>
              <td class="${dirClass(st.return_pct)}"><strong>${fmtSigned(st.return_pct, "%")}</strong></td>
              <td class="${st.excess_vs_bh >= 0 ? "good" : "down"}">${fmtSigned(st.excess_vs_bh, "%p")}</td>
              <td>${st.win_rate_pct}%</td>
              <td class="down">${st.mdd_pct}%</td>
              <td>${st.trades}회</td>
            </tr>
          `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

/* ---------- Compare Modal ---------- */
async function runCompare() {
  const codes = $("compareCodesInput").value.trim();
  if (!codes) return;
  $("compareResultBox").innerHTML = `<div class="muted">최대 4종목 데이터를 병렬 비교 분석 중...</div>`;
  try {
    let items = [];
    if (isSnapshotMode()) {
      const codeList = codes
        .split(",")
        .map((c) => c.trim().toUpperCase())
        .filter(Boolean)
        .slice(0, 4);
      const settled = await Promise.allSettled(
        codeList.map((c) => apiJson(`./static_data/stocks/${encodeURIComponent(c)}.json`))
      );
      items = settled
        .filter((r) => r.status === "fulfilled" && r.value && r.value.data)
        .map((r) => {
          const d = r.value.data;
          const q = d.quote || {};
          const v = d.valuation || {};
          const a = d.analysis || {};
          const s = a.supply_summary || {};
          return {
            code: d.code,
            name: d.name,
            price_str: q.close_str,
            change_rate: q.change_rate,
            total_score: a.total_score,
            grade: a.grade,
            per: v.per,
            pbr: v.pbr,
            roe: (a.financial_highlights || {}).roe ?? null,
            upside_pct: a.upside_pct ?? null,
            major_20d: (s.frgn_20d || 0) + (s.inst_20d || 0),
            rsi14: ((d.technical || {}).latest || {}).rsi14 ?? null,
            risk_reward: (a.price_plan || {}).risk_reward_1 ?? null,
          };
        });
    } else {
      const res = await apiJson(apiUrl(`/api/compare?codes=${encodeURIComponent(codes)}`));
      items = res.items || [];
    }
    if (!items.length) {
      $("compareResultBox").innerHTML = `<div class="muted">비교 결과가 없습니다.</div>`;
      return;
    }
    $("compareResultBox").innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>종목</th><th>종합점수</th><th>현재가</th><th>등락률</th><th>PER</th><th>PBR</th><th>ROE</th><th>목표가 여력</th><th>20일 외+기 수급</th><th>RSI(14)</th><th>손익비</th>
          </tr>
        </thead>
        <tbody>
          ${items
            .map(
              (it) => `
              <tr class="clickable cmp-row" data-code="${escapeHtml(it.code)}">
                <td><strong>${escapeHtml(it.name)}</strong> <span class="muted-sm">(${escapeHtml(it.code)})</span></td>
                <td><strong>${it.total_score}점 (${it.grade})</strong></td>
                <td>${escapeHtml(it.price_str)}원</td>
                <td class="${dirClass(it.change_rate)}">${fmtSigned(it.change_rate, "%")}</td>
                <td>${it.per ?? "-"}</td>
                <td>${it.pbr ?? "-"}</td>
                <td>${it.roe !== null ? it.roe + "%" : "-"}</td>
                <td class="${dirClass(it.upside_pct)}">${fmtSigned(it.upside_pct, "%")}</td>
                <td class="${dirClass(it.major_20d)}">${fmtSigned(it.major_20d)}주</td>
                <td>${it.rsi14 ?? "-"}</td>
                <td>${it.risk_reward ?? "-"}:1</td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    `;
    $("compareResultBox").querySelectorAll(".cmp-row").forEach((tr) => {
      tr.addEventListener("click", () => {
        $("compareModal").classList.add("hidden");
        loadStock(tr.dataset.code);
      });
    });
  } catch (err) {
    $("compareResultBox").innerHTML = `<div class="bad">${escapeHtml(err.message)}</div>`;
  }
}

/* ---------- Events & Init ---------- */
function bindEvents() {
  setupSearch();

  $("btnHome").addEventListener("click", () => loadStock("005930"));
  $("btnRefreshMarket").addEventListener("click", () => loadMarket(true));
  $("btnRefreshStock").addEventListener("click", () => loadStock(state.currentCode, true));

  $("btnWatchToggle").addEventListener("click", async () => {
    if (!state.currentData) return;
    const d = state.currentData;
    const exists = state.watchlist.some((item) => item.code === d.code);
    if (exists) {
      state.watchlist = state.watchlist.filter((item) => item.code !== d.code);
      d.user.in_watchlist = false;
    } else {
      state.watchlist = [{ code: d.code, name: d.name, market: d.market }, ...state.watchlist];
      d.user.in_watchlist = true;
    }
    writeLocalJson(LS_KEYS.watchlist, state.watchlist);
    renderHero(d);
    renderSidebarLists();
    if (!isSnapshotMode()) {
      try {
        await apiJson(apiUrl("/api/watchlist/toggle"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code: d.code, name: d.name, market: d.market }),
        });
      } catch (_) {}
    }
  });

  $("btnSaveMemo").addEventListener("click", async () => {
    if (!state.currentData) return;
    const memo = $("stockMemoInput").value;
    const code = state.currentData.code;
    if (memo.trim()) {
      state.memos[code] = memo.trim();
    } else {
      delete state.memos[code];
    }
    writeLocalJson(LS_KEYS.memos, state.memos);
    state.currentData.user.memo = memo;
    $("memoStatus").textContent = "브라우저 저장소에 메모가 저장되었습니다.";
    if (!isSnapshotMode()) {
      try {
        await apiJson(apiUrl("/api/memo"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, memo }),
        });
      } catch (_) {}
    }
  });

  const openApiModal = () => {
    updateConnectionUi();
    $("apiTestMsg").textContent = "";
    $("apiModal").classList.remove("hidden");
  };
  if ($("btnApiModal")) $("btnApiModal").addEventListener("click", openApiModal);
  if ($("btnPagesApiQuick")) $("btnPagesApiQuick").addEventListener("click", openApiModal);

  if ($("btnSaveApiBase")) {
    $("btnSaveApiBase").addEventListener("click", async () => {
      const raw = ($("apiBaseInput").value || "").trim().replace(/\/+$/, "");
      if (!raw) {
        $("btnClearApiBase").click();
        return;
      }
      $("apiTestMsg").textContent = "서버 연결 확인 중...";
      try {
        const res = await apiJson(`${raw}/api/health`);
        if (res.status !== "ok") throw new Error("유효한 JUSIC 서버 응답이 아닙니다.");
        state.apiBase = raw;
        localStorage.setItem(LS_KEYS.apiBase, raw);
        updateConnectionUi();
        $("apiTestMsg").textContent = "연결 성공! 실시간 모드로 전환합니다.";
        $("apiModal").classList.add("hidden");
        await Promise.all([loadMarket(true), loadStock(state.currentCode, true)]);
      } catch (err) {
        $("apiTestMsg").textContent = `연결 실패: ${err.message}`;
      }
    });
  }

  if ($("btnClearApiBase")) {
    $("btnClearApiBase").addEventListener("click", async () => {
      state.apiBase = "";
      localStorage.removeItem(LS_KEYS.apiBase);
      updateConnectionUi();
      $("apiTestMsg").textContent = "기본/스냅샷 모드로 전환했습니다.";
      $("apiModal").classList.add("hidden");
      await Promise.all([loadMarket(), loadStock(state.currentCode)]);
    });
  }

  $("btnAddCompare").addEventListener("click", () => {
    if (!state.currentData) return;
    const code = state.currentData.code;
    if (!state.compareCodes.includes(code)) {
      state.compareCodes = [code, ...state.compareCodes].slice(0, 4);
    }
    $("compareCodesInput").value = state.compareCodes.join(",");
    $("compareModal").classList.remove("hidden");
    runCompare();
  });

  $("btnCompareModal").addEventListener("click", () => {
    $("compareCodesInput").value = state.compareCodes.join(",");
    $("compareModal").classList.remove("hidden");
    runCompare();
  });
  $("btnRunCompare").addEventListener("click", runCompare);
  $("btnLoadWatchCompare").addEventListener("click", () => {
    const codes = state.watchlist.slice(0, 4).map((x) => x.code);
    if (codes.length) {
      $("compareCodesInput").value = codes.join(",");
      runCompare();
    }
  });

  $("btnManualModal").addEventListener("click", () => $("manualModal").classList.remove("hidden"));
  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => $(btn.dataset.close).classList.add("hidden"));
  });

  $("btnThemeToggle").addEventListener("click", () => {
    const curr = document.body.getAttribute("data-theme");
    const next = curr === "dark" ? "light" : "dark";
    document.body.setAttribute("data-theme", next);
    localStorage.setItem("jusic_theme", next);
    renderChartsTabIfVisible();
  });

  // Sidebar click delegation
  ["watchlistBox", "recentBox", "rankingBox"].forEach((id) => {
    $(id).addEventListener("click", (e) => {
      const item = e.target.closest(".side-item[data-code]");
      if (item) loadStock(item.dataset.code);
    });
  });

  // Ranking tabs
  $("rankTabs").addEventListener("click", (e) => {
    const btn = e.target.closest(".rank-tab");
    if (!btn) return;
    document.querySelectorAll(".rank-tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.activeRankKey = btn.dataset.rank;
    renderRankings();
  });

  // Main tabs
  $("mainTabs").addEventListener("click", (e) => {
    const btn = e.target.closest(".main-tab");
    if (!btn) return;
    document.querySelectorAll(".main-tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(btn.dataset.tab).classList.add("active");
    if (btn.dataset.tab === "tabCharts") {
      setTimeout(renderChartsTabIfVisible, 30);
    }
  });

  // Chart controls
  ["chkMA", "chkBB"].forEach((id) => $(id).addEventListener("change", renderCandleChart));
  document.querySelectorAll(".range-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".range-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.chartBars = Number(btn.dataset.bars);
      renderChartsTabIfVisible();
    });
  });

  // Financial mode tabs
  document.querySelectorAll(".fin-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".fin-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.activeFinMode = btn.dataset.fin;
      renderFinancialTableAndChart();
    });
  });

  // Position calculator
  ["calcCapital", "calcRiskPct", "calcEntryMode"].forEach((id) => {
    $(id).addEventListener("input", updatePositionCalculator);
    $(id).addEventListener("change", updatePositionCalculator);
  });

  window.addEventListener("resize", () => {
    if (state.charts.candle && $("candleChartBox").clientWidth) {
      state.charts.candle.applyOptions({ width: $("candleChartBox").clientWidth });
    }
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  const savedTheme = localStorage.getItem("jusic_theme");
  if (savedTheme) document.body.setAttribute("data-theme", savedTheme);

  const params = new URLSearchParams(window.location.search);
  const queryApi = params.get("api");
  if (queryApi) {
    const cleaned = queryApi.trim().replace(/\/+$/, "");
    localStorage.setItem(LS_KEYS.apiBase, cleaned);
    state.apiBase = cleaned;
  } else {
    state.apiBase = (localStorage.getItem(LS_KEYS.apiBase) || "").trim().replace(/\/+$/, "");
  }

  updateConnectionUi();
  bindEvents();
  await Promise.all([loadMarket(), loadUserState()]);
  const initialCode = (state.watchlist[0] && state.watchlist[0].code) || "005930";
  await loadStock(initialCode);
});
