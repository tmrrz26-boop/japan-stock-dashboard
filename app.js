document.addEventListener("DOMContentLoaded", () => {
  renderHeader();
  renderKPIs();
  renderMatrix();
  renderTimeline();
  renderSectors();
  initScenarios();
  renderChart();
});

function renderHeader() {
  document.getElementById("baseDateDisplay").textContent = "基準日: " + DASHBOARD_DATA.baseDate;
  const activeRegime = DASHBOARD_DATA.matrices[DASHBOARD_DATA.activeMatrixIndex];
  if (activeRegime) {
    document.getElementById("currentRegimeBadge").textContent = "現在局面: " + activeRegime.badgeText;
  }
}

function renderKPIs() {
  const container = document.getElementById("kpiGrid");
  container.innerHTML = DASHBOARD_DATA.kpis.map(kpi => `
    <div class="kpi-box">
      <div class="kpi-label">${kpi.label}</div>
      <div class="kpi-val">${kpi.value}</div>
      <div class="kpi-subval">${kpi.subValue}</div>
      <div class="kpi-diff">
        <span class="${kpi.status}">${kpi.diffLeft}</span>
        <span>${kpi.diffRight}</span>
      </div>
    </div>
  `).join("");
}

function renderMatrix() {
  const container = document.getElementById("matrixGrid");
  container.innerHTML = DASHBOARD_DATA.matrices.map((m, idx) => `
    <div class="matrix-cell ${idx === DASHBOARD_DATA.activeMatrixIndex ? 'active' : ''}"
         onclick="selectCycle(this, '${m.badgeText}')">
      <h4>${m.title}</h4>
      <p>${m.desc}</p>
    </div>
  `).join("");
}

function selectCycle(element, regimeText) {
  document.querySelectorAll(".matrix-cell").forEach(cell => cell.classList.remove("active"));
  element.classList.add("active");
  document.getElementById("currentRegimeBadge").textContent = "現在局面: " + regimeText;
}

function renderTimeline() {
  const container = document.getElementById("integratedTimeline");
  container.innerHTML = DASHBOARD_DATA.timelineEvents.map(ev => `
    <div class="tl-item ${ev.type}">
      <div class="tl-header">
        <span>${ev.title}</span>
        <span>${ev.tag}</span>
      </div>
      <div>${ev.body}</div>
    </div>
  `).join("");
}

function getHeatClass(val) {
  if (val >= 5.0) return "heat-pos-high";
  if (val > 0) return "heat-pos-low";
  if (val <= -3.0) return "heat-neg-high";
  return "heat-neg-low";
}

function formatPct(val) {
  return (val > 0 ? "+" : "") + val.toFixed(1) + "%";
}

function renderSectors() {
  const tbody = document.getElementById("sectorTableBody");
  tbody.innerHTML = DASHBOARD_DATA.sectors.map(s => `
    <tr>
      <td>${s.name} <span class="sector-type">${s.tag}</span></td>
      <td class="${getHeatClass(s.w1)}">${formatPct(s.w1)}</td>
      <td class="${getHeatClass(s.m1)}">${formatPct(s.m1)}</td>
      <td class="${getHeatClass(s.m3)}">${formatPct(s.m3)}</td>
    </tr>
  `).join("");
  document.getElementById("sectorNote").innerHTML = DASHBOARD_DATA.sectorObservation;
}

function initScenarios() {
  const past = localStorage.getItem("jp_trade_note_past") || DASHBOARD_DATA.defaultScenarios.past;
  const bull = localStorage.getItem("jp_trade_note_bull") || DASHBOARD_DATA.defaultScenarios.bull;
  const bear = localStorage.getItem("jp_trade_note_bear") || DASHBOARD_DATA.defaultScenarios.bear;

  document.getElementById("notePast").value = past;
  document.getElementById("noteBull").value = bull;
  document.getElementById("noteBear").value = bear;
}

function saveScenarios() {
  localStorage.setItem("jp_trade_note_past", document.getElementById("notePast").value);
  localStorage.setItem("jp_trade_note_bull", document.getElementById("noteBull").value);
  localStorage.setItem("jp_trade_note_bear", document.getElementById("noteBear").value);

  const msg = document.getElementById("saveMsg");
  msg.style.opacity = "1";
  setTimeout(() => { msg.style.opacity = "0"; }, 2000);
}

function resetScenarios() {
  if (!confirm("入力内容を初期テンプレートに戻しますか？")) return;
  document.getElementById("notePast").value = DASHBOARD_DATA.defaultScenarios.past;
  document.getElementById("noteBull").value = DASHBOARD_DATA.defaultScenarios.bull;
  document.getElementById("noteBear").value = DASHBOARD_DATA.defaultScenarios.bear;
  saveScenarios();
}

function renderChart() {
  const ctx = document.getElementById("japanMacroChart").getContext("2d");
  const cData = DASHBOARD_DATA.chart;

  new Chart(ctx, {
    type: "line",
    data: {
      labels: cData.labels,
      datasets: [
        {
          label: "日経平均（実績・左軸）",
          data: cData.nikkeiActual,
          yAxisID: "y",
          borderColor: "#38bdf8",
          backgroundColor: "rgba(56, 189, 248, 0.12)",
          borderWidth: 2.5,
          tension: 0.2,
          fill: true
        },
        {
          label: "日経平均：ポジティブ予測",
          data: cData.nikkeiBull,
          yAxisID: "y",
          borderColor: "#4ade80",
          borderDash: [5, 5],
          borderWidth: 2,
          tension: 0.2
        },
        {
          label: "日経平均：ネガティブ予測",
          data: cData.nikkeiBear,
          yAxisID: "y",
          borderColor: "#f87171",
          borderDash: [5, 5],
          borderWidth: 2,
          tension: 0.2
        },
        {
          label: "米国S&P500（比較・右軸）",
          data: cData.sp500Actual,
          yAxisID: "y1",
          borderColor: "#fb923c",
          borderWidth: 1.8,
          pointRadius: 2,
          tension: 0.2
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { labels: { color: "#cbd5e1", font: { size: 10 } } }
      },
      scales: {
        x: {
          ticks: {
            color: (context) => {
              const label = context.tick && context.tick.label ? context.tick.label : "";
              if (label.includes("FOMC") || label.includes("日銀")) return "#fb923c";
              if (label.includes("[")) return "#c084fc";
              return "#94a3b8";
            },
            font: { size: 10 }
          },
          grid: { color: "rgba(51, 65, 85, 0.4)" }
        },
        y: {
          type: "linear",
          position: "left",
          ticks: { color: "#38bdf8", font: { size: 10 } },
          grid: { color: "rgba(51, 65, 85, 0.4)" }
        },
        y1: {
          type: "linear",
          position: "right",
          ticks: { color: "#fb923c", font: { size: 10 } },
          grid: { drawOnChartArea: false }
        }
      }
    }
  });
}