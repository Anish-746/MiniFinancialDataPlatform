const listEl = document.getElementById("company-list");
const daysEl = document.getElementById("days");
const reloadBtn = document.getElementById("reload-btn");
const showPredictionEl = document.getElementById("show-prediction");

const kpiHigh = document.getElementById("kpi-high");
const kpiLow = document.getElementById("kpi-low");
const kpiAvg = document.getElementById("kpi-avg");
const chartTitle = document.getElementById("chart-title");
const gainersListEl = document.getElementById("gainers-list");
const losersListEl = document.getElementById("losers-list");

let selectedSymbol = null;
let priceChart = null;
let returnChart = null;

async function fetchJSON(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`API request failed: ${url}`);
  }
  return response.json();
}

function makeCurrency(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
  });
}

function renderCompanyList(companies) {
  listEl.innerHTML = "";

  companies.forEach((company, idx) => {
    const button = document.createElement("button");
    button.className = "company-item";
    button.textContent = `${company.symbol} - ${company.name}`;

    button.addEventListener("click", async () => {
      document
        .querySelectorAll(".company-item")
        .forEach((el) => el.classList.remove("active"));
      button.classList.add("active");
      selectedSymbol = company.symbol;
      await loadSelectedSymbol();
    });

    listEl.appendChild(button);

    if (idx === 0) {
      selectedSymbol = company.symbol;
      button.classList.add("active");
    }
  });
}

function drawCharts(symbol, data, prediction = [], showPrediction = true) {
  const labels = data.map((d) => d.date);
  const close = data.map((d) => d.close);
  const ma7 = data.map((d) => d.ma_7);
  const dailyReturns = data.map((d) => (d.daily_return || 0) * 100);
  const predDates = prediction.map((d) => d.date);
  const predValues = prediction.map((d) => d.predicted_close);

  const combinedLabels = labels.concat(predDates);
  const closeSeries = close.concat(Array(predValues.length).fill(null));
  const ma7Series = ma7.concat(Array(predValues.length).fill(null));

  const predictionSeries =
    labels.length > 0
      ? Array(labels.length - 1)
          .fill(null)
          .concat([close[close.length - 1]])
          .concat(predValues)
      : predValues;

  if (priceChart) priceChart.destroy();
  if (returnChart) returnChart.destroy();

  chartTitle.textContent = `${symbol} Closing Price`;

  priceChart = new Chart(document.getElementById("price-chart"), {
    type: "line",
    data: {
      labels: combinedLabels,
      datasets: [
        {
          label: "Close",
          data: closeSeries,
          borderColor: "#d94f24",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.22,
        },
        {
          label: "MA 7",
          data: ma7Series,
          borderColor: "#1f3f5b",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "Prediction",
          data: predictionSeries,
          borderColor: "#a1720f",
          borderWidth: 2,
          pointRadius: 0,
          borderDash: [6, 4],
          tension: 0.2,
          hidden: !showPrediction,
        },
      ],
    },
    options: {
      responsive: true,
      plugins: { legend: { position: "bottom" } },
    },
  });

  returnChart = new Chart(document.getElementById("return-chart"), {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Daily Return %",
          data: dailyReturns,
          backgroundColor: dailyReturns.map((v) =>
            v >= 0 ? "#3fa76a" : "#b34632",
          ),
        },
      ],
    },
    options: {
      responsive: true,
      plugins: { legend: { display: false } },
    },
  });
}

function renderMovers(movers) {
  const renderList = (el, rows, good = true) => {
    el.innerHTML = "";
    rows.forEach((item) => {
      const li = document.createElement("li");
      const arrow = item.change_pct >= 0 ? "▲" : "▼";
      const pct = Number(item.change_pct).toFixed(2);
      li.textContent = `${item.symbol} (${item.name}) ${arrow} ${pct}%`;
      li.style.color = good ? "#217d4e" : "#9c2f2f";
      el.appendChild(li);
    });

    if (!rows.length) {
      const li = document.createElement("li");
      li.textContent = "No data";
      el.appendChild(li);
    }
  };

  renderList(gainersListEl, movers.gainers || [], true);
  renderList(losersListEl, movers.losers || [], false);
}

async function loadSelectedSymbol() {
  if (!selectedSymbol) return;

  const days = Number(daysEl.value);
  const [data, summary, prediction] = await Promise.all([
    fetchJSON(`/data/${selectedSymbol}?days=${days}`),
    fetchJSON(`/summary/${selectedSymbol}`),
    fetchJSON(`/predict/${selectedSymbol}?days=${days}&future=7`),
  ]);

  kpiHigh.textContent = makeCurrency(summary.high_52w);
  kpiLow.textContent = makeCurrency(summary.low_52w);
  kpiAvg.textContent = makeCurrency(summary.avg_close);

  drawCharts(
    selectedSymbol,
    data,
    prediction.prediction || [],
    Boolean(showPredictionEl.checked),
  );
}

async function loadMovers() {
  const movers = await fetchJSON("/movers?limit=3");
  renderMovers(movers);
}

async function init() {
  const companies = await fetchJSON("/companies");
  renderCompanyList(companies);
  await Promise.all([loadSelectedSymbol(), loadMovers()]);
}

reloadBtn.addEventListener("click", async () => {
  await Promise.all([loadSelectedSymbol(), loadMovers()]);
});

daysEl.addEventListener("change", loadSelectedSymbol);
showPredictionEl.addEventListener("change", loadSelectedSymbol);

init().catch((err) => {
  listEl.innerHTML = `<p>Unable to load dashboard: ${err.message}</p>`;
});
