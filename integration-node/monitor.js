// Hive and batch monitoring: simulated readings (CSV) plus batches from the blockchain.
const fs = require("fs");
const path = require("path");
const express = require("express");
const { contract } = require("./common");

const router = express.Router();

const READINGS_FILE = process.env.MONITOR_READINGS_FILE ||
  path.join(__dirname, "..", "simulator", "hive_data.csv");
const NON_IDEAL_BELOW = 27.5;                    // the rule used by this system
const IDEAL_RANGE = [30, 35];                    // ideal range seen in our dataset
const HUMIDITY_ALERT = 80;                       // humidity range seen in the non-ideal data
const GAIN_G = { ideal: 322, non_ideal: 171 };   // average daily gain per condition (simulated data)
const HISTORY = 24;                              // readings used for the mini history

const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function loadReadings() {
  const text = fs.readFileSync(READINGS_FILE, "utf8").replace(/^\uFEFF/, "");
  const lines = text.split(/\r?\n/).filter((l) => l.trim());
  const head = lines[0].split(",").map((h) => h.trim());
  const idx = (n) => head.indexOf(n);
  const [iId, iTime, iT, iH, iB] = ["hive_id", "timestamp", "temperature", "humidity", "battery_level"].map(idx);
  if ([iId, iTime, iT, iH].some((i) => i < 0)) throw new Error("Unexpected columns in " + READINGS_FILE);
  const byHive = {};
  for (const line of lines.slice(1)) {
    const f = line.split(",");
    if (f.length < head.length) continue;
    const r = { hiveId: f[iId].trim(), time: f[iTime].trim(), temp: Number(f[iT]), humidity: Number(f[iH]),
                battery: iB >= 0 ? Number(f[iB]) : null };
    if (!r.hiveId || !Number.isFinite(r.temp) || !Number.isFinite(r.humidity)) continue;
    (byHive[r.hiveId] = byHive[r.hiveId] || []).push(r);
  }
  for (const rows of Object.values(byHive)) rows.sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
  return byHive;
}

function assess(r) {
  if (!r) return { condition: null, alerts: ["No reading found for this hive"], gainG: null, est30kg: null };
  const condition = r.temp < NON_IDEAL_BELOW ? "non_ideal" : "ideal";
  const alerts = [];
  if (r.temp < NON_IDEAL_BELOW) {
    alerts.push(`Hive temperature ${r.temp} C is below ${NON_IDEAL_BELOW} C (non-ideal in this system)`);
  } else if (r.temp < IDEAL_RANGE[0] || r.temp > IDEAL_RANGE[1]) {
    alerts.push(`Hive temperature ${r.temp} C is outside the ${IDEAL_RANGE[0]}-${IDEAL_RANGE[1]} C range seen in the ideal data`);
  }
  if (r.humidity >= HUMIDITY_ALERT) {
    alerts.push(`Humidity ${r.humidity}% is in the range seen in the non-ideal data (80-100%)`);
  }
  const gainG = GAIN_G[condition];
  return { condition, alerts, gainG, est30kg: Math.round((gainG * 30) / 100) / 10 };
}

function history(rows) {
  const last = rows.slice(-HISTORY);
  if (!last.length) return null;
  const temps = last.map((r) => r.temp);
  const avgHum = Math.round((last.reduce((s, r) => s + r.humidity, 0) / last.length) * 10) / 10;
  return { count: last.length, minTemp: Math.min(...temps), maxTemp: Math.max(...temps), avgHumidity: avgHum };
}

async function buildMonitor() {
  const byHive = loadReadings();
  const ids = await contract.getAllBatchIds();
  const batches = [];
  for (const id of ids) {
    const b = await contract.getBatch(id);
    const rows = byHive[b[2]] || [];
    const latest = rows.length ? rows[rows.length - 1] : null;
    batches.push({ batchId: b[0], hiveId: b[2], location: b[3], status: b[6], ...assess(latest) });
  }
  const hives = Object.keys(byHive).sort().map((hiveId) => {
    const rows = byHive[hiveId];
    const latest = rows[rows.length - 1];
    return { hiveId, latest, history: history(rows), ...assess(latest),
             batches: batches.filter((b) => b.hiveId === hiveId).map((b) => b.batchId) };
  });
  const clusters = {};
  for (const b of batches) {
    const c = clusters[b.location] || (clusters[b.location] =
      { location: b.location, batches: 0, hiveIds: new Set(), nonIdeal: 0, withAlerts: 0 });
    c.batches += 1;
    c.hiveIds.add(b.hiveId);
    if (b.condition === "non_ideal") c.nonIdeal += 1;
    if (b.alerts.length) c.withAlerts += 1;
  }
  return {
    hives,
    batches,
    clusters: Object.values(clusters).map((c) => ({
      location: c.location, batches: c.batches, hives: c.hiveIds.size, nonIdeal: c.nonIdeal, withAlerts: c.withAlerts })),
    note: "Simulated readings. Rule-based early warning, not a diagnosis. Estimates are averages from simulated data, not a forecast.",
  };
}

router.get("/api/monitor", async (req, res) => {
  try {
    res.json(await buildMonitor());
  } catch (e) {
    console.error("monitor error:", e);
    res.status(500).json({ error: "Could not build the monitoring data" });
  }
});

router.get("/api/monitor/hive/:id", (req, res) => {
  try {
    const rows = loadReadings()[req.params.id];
    if (!rows) return res.status(404).json({ error: "Hive not found" });
    res.json({ hiveId: req.params.id,
               readings: rows.slice(-48).map((r) => ({ time: r.time, temp: r.temp, humidity: r.humidity })) });
  } catch (e) {
    console.error("monitor error:", e);
    res.status(500).json({ error: "Could not read the readings" });
  }
});

const page = (body) => `<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>HoneyChain monitoring</title>
<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:20px auto;padding:0 16px;color:#222}
.card{border:1px solid #ddd;border-radius:12px;padding:12px 16px;margin:12px 0}.warn{background:#fff8e1;border-color:#e6c200}
.note{font-size:13px;color:#666}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:6px 8px;text-align:left}</style></head>
<body><h1>HoneyChain monitoring</h1>${body}
<p class="note">Simulated hive readings. Rule-based early warning, not a diagnosis. Estimates are averages from simulated data, not a forecast. This page shows records and does not test honey.</p>
</body></html>`;

router.get("/monitor", async (req, res) => {
  try {
    const m = await buildMonitor();
    const clusterRows = m.clusters.map((c) =>
      `<tr><td>${esc(c.location)}</td><td>${c.batches}</td><td>${c.hives}</td><td>${c.nonIdeal}</td><td>${c.withAlerts}</td></tr>`
    ).join("") || `<tr><td colspan="5">No batches yet</td></tr>`;

    const batchRows = m.batches.map((b) =>
      `<tr><td><a href="/verify/${encodeURIComponent(b.batchId)}">${esc(b.batchId)}</a></td><td>${esc(b.hiveId)}</td><td>${esc(b.location)}</td><td>${esc(b.status)}</td><td>${esc(b.condition || "no reading")}</td></tr>`
    ).join("") || `<tr><td colspan="5">No batches yet</td></tr>`;

    const hiveCards = m.hives.map((h) => {
      const r = h.latest;
      const battery = r.battery != null && Number.isFinite(r.battery) ? `, battery ${r.battery}%` : "";
      const hist = h.history
        ? `<p class="note">Last ${h.history.count} readings: temperature ${h.history.minTemp}-${h.history.maxTemp} C, average humidity ${h.history.avgHumidity}%</p>` : "";
      const alerts = h.alerts.length
        ? `<ul>${h.alerts.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>` : `<p>No alerts.</p>`;
      const linked = h.batches.length ? "Batches: " + h.batches.map((b) => esc(b)).join(", ") : "No batch linked";
      return `<div class="card ${h.alerts.length ? "warn" : ""}"><h3>Hive ${esc(h.hiveId)}</h3>
        <p>Latest simulated reading (${esc(r.time)}): ${r.temp} C, ${r.humidity}% humidity${battery}</p>
        <p>Condition by the 27.5 C rule: <b>${esc(h.condition)}</b></p>${alerts}${hist}
        <p>Rough estimate: about ${h.gainG} g/day, so about ${h.est30kg} kg in 30 days if conditions stay the same</p>
        <p class="note">${linked}</p></div>`;
    }).join("");

    res.send(page(`<h2>Clusters (by batch location)</h2>
      <table><tr><th>Location</th><th>Batches</th><th>Hives</th><th>Non-ideal</th><th>With alerts</th></tr>${clusterRows}</table>
      <h2>Batches</h2>
      <table><tr><th>Batch</th><th>Hive</th><th>Location</th><th>Status</th><th>Condition</th></tr>${batchRows}</table>
      <h2>Hives</h2>${hiveCards}`));
  } catch (e) {
    console.error("monitor error:", e);
    res.status(500).send(page(`<div class="card warn"><p>Could not build the monitoring data. Check that the node window is open and that the simulator file exists.</p></div>`));
  }
});

module.exports = router;