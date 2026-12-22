"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const labels = {
  explicit_sponsorship: "Explicit sponsorship", affiliate: "Affiliate disclosure",
  discount_code: "Discount code", possible_promotion: "Possible promotion"
};
const date = (value) => value ? new Date(value).toLocaleString() : "Never";

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options, headers: {"Content-Type": "application/json", ...(options.headers || {})}
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "The request failed.");
  return data;
}
function message(id, text = "", error = false) {
  const box = $(id);
  box.textContent = text;
  box.className = "message" + (error ? " error" : "");
  box.hidden = !text;
}
function button(text, handler) {
  const b = el("button", text, "secondary");
  b.type = "button";
  b.addEventListener("click", handler);
  return b;
}
function showView(view) {
  if (!["analyze", "history", "channels"].includes(view)) view = "analyze";
  document.querySelectorAll(".view").forEach((section) => { section.hidden = section.id !== "view-" + view; });
  document.querySelectorAll("[data-view]").forEach((link) => {
    link.classList.toggle("active", link.dataset.view === view);
    if (link.dataset.view === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  $("crumb-current").textContent = {analyze: "Analyze video", history: "History", channels: "Channels"}[view];
  if (view === "analyze") loadRecent();
  if (view === "history") loadHistory();
  if (view === "channels") loadChannels();
}
window.addEventListener("hashchange", () => showView(location.hash.slice(1)));

function openAnalysis(item) {
  if (location.hash !== "#analyze") location.hash = "analyze";
  renderResult(item);
  $("video-url").value = "https://www.youtube.com/watch?v=" + item.video.id;
  message("analyze-message");
}
function record(item) {
  const row = el("div", null, "record");
  const info = el("div");
  const link = el("button", item.video.title || item.video.id, "record-link record-title");
  link.type = "button";
  link.addEventListener("click", () => openAnalysis(item));
  info.append(link, el("p", item.video.channel_title + " · " + date(item.created_at), "muted"));
  row.append(info, el("span", item.result.sponsorship_detected ? "Evidence found" : "No evidence",
    "badge " + (item.result.sponsorship_detected ? "positive" : "negative")));
  return row;
}
async function loadRecent() {
  try {
    const items = await api("/api/analyses");
    const list = $("recent-list");
    list.replaceChildren();
    if (!items.length) list.append(el("p", "No analyses yet. Your saved results will appear here.", "muted"));
    items.slice(0, 4).forEach((item) => list.append(record(item)));
  } catch (err) {
    $("recent-list").replaceChildren(el("p", err.message, "muted"));
  }
}
function renderResult(item) {
  const {video, result} = item;
  const badge = $("result-status");
  badge.textContent = result.sponsorship_detected ? "Evidence found" : "No evidence";
  badge.className = "badge " + (result.sponsorship_detected ? "positive" : "negative");
  const body = $("result-body");
  body.replaceChildren();
  const head = el("div", null, "video-head");
  if (/^https:\/\//.test(video.thumbnail || "")) {
    const img = el("img");
    img.src = video.thumbnail;
    img.alt = "";
    head.append(img);
  }
  const info = el("div");
  info.append(el("h3", video.title), el("p", video.channel_title, "muted"));
  const link = el("a", "Open on YouTube");
  link.href = "https://www.youtube.com/watch?v=" + encodeURIComponent(video.id);
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  info.append(link);
  head.append(info);
  body.append(head);
  const brands = el("div", null, "brand-summary");
  brands.append(el("div", "Detected brands", "overline"));
  const names = result.brands || [...new Set(result.findings.map((finding) => finding.brand).filter(Boolean))];
  brands.append(el("h3", names.length ? names.join(", ") : "No brand name identified"));
  body.append(brands);
  if (!result.findings.length) body.append(el("p", "No promotional evidence was found in the description.", "muted"));
  result.findings.forEach((finding) => {
    const box = el("div", null, "finding");
    const title = el("div", null, "finding-head");
    title.append(el("h3", finding.brand || "Brand not identified"),
      el("span", finding.confidence + " signal", "badge neutral"));
    box.append(title, el("p", labels[finding.type] || finding.type, "muted"),
      el("blockquote", finding.evidence));
    if (finding.discount_code) box.append(el("p", "Code: " + finding.discount_code, "muted"));
    body.append(box);
  });
  (result.warnings || []).forEach((warning) => body.append(el("p", warning, "message")));
  const details = el("details");
  details.append(el("summary", "Full video description"), el("p", video.description || "(Empty description)"));
  body.append(details);
  const refresh = button("Reanalyze", async () => {
    refresh.disabled = true;
    message("analyze-message", "Reanalyzing video…");
    try {
      const updated = await api("/api/analyze", {method: "POST", body: JSON.stringify({
        url: video.id, force: true, use_ai: !!result.ai_requested
      })});
      renderResult(updated);
      message("analyze-message", "Analysis saved.");
      loadRecent();
    } catch (err) { message("analyze-message", err.message, true); }
    finally { refresh.disabled = false; }
  });
  refresh.style.marginTop = "14px";
  body.append(refresh);
}
$("analyze-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const b = $("analyze-button");
  b.disabled = true;
  message("analyze-message", "Fetching and analyzing video…");
  try {
    const item = await api("/api/analyze", {method: "POST", body: JSON.stringify({
      url: $("video-url").value, use_ai: !!$("use-ai")?.checked
    })});
    renderResult(item);
    message("analyze-message", "Analysis loaded and saved in history.");
    loadRecent();
  } catch (err) { message("analyze-message", err.message, true); }
  finally { b.disabled = false; }
});

let historyRequest = 0;
let historyOffset = 0;
async function loadHistory(append = false) {
  if (!append) historyOffset = 0;
  const sequence = ++historyRequest;
  const params = new URLSearchParams({q: $("history-query").value, status: $("history-status").value});
  $("export-csv").href = "/api/export?" + params + "&format=csv";
  $("export-json").href = "/api/export?" + params + "&format=json";
  try {
    const items = await api("/api/analyses?" + params + "&offset=" + historyOffset);
    if (sequence !== historyRequest) return;
    const list = $("history-list");
    if (!append) list.replaceChildren();
    if (!items.length && !append) list.append(el("p", "No matching analyses.", "muted"));
    items.forEach((item) => list.append(record(item)));
    historyOffset += items.length;
    $("history-more").hidden = items.length < 100;
    message("history-message");
  } catch (err) { message("history-message", err.message, true); }
}
$("history-more").addEventListener("click", () => loadHistory(true));
let searchTimer;
$("history-query").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadHistory(), 200);
});
$("history-status").addEventListener("change", () => loadHistory());

async function loadChannels() {
  try {
    const channels = await api("/api/channels");
    const list = $("channel-list");
    list.replaceChildren();
    if (!channels.length) list.append(el("p", "No channels are being tracked yet.", "muted"));
    channels.forEach((channel) => {
      const row = el("div", null, "record");
      const info = el("div");
      info.append(el("div", channel.title, "record-title"), el("p", "Last checked: " + date(channel.last_checked), "muted"));
      if (channel.error) info.append(el("p", channel.error, "message error"));
      const actions = el("div", null, "actions");
      const check = button("Check", async () => {
        check.disabled = true;
        try {
          const result = await api("/api/channels/" + channel.id + "/check", {method: "POST"});
          message("channel-message", result.error || "Checked channel. " + result.processed + " new videos.", !!result.error);
          await loadChannels();
        } catch (err) { message("channel-message", err.message, true); }
        finally { check.disabled = false; }
      });
      actions.append(check);
      if (document.body.dataset.webhookReady === "true") {
        actions.append(button("Subscribe", async () => {
          try {
            const result = await api("/api/channels/" + channel.id + "/subscription", {
              method: "POST", body: JSON.stringify({mode: "subscribe"})
            });
            message("channel-message", result.message);
          } catch (err) { message("channel-message", err.message, true); }
        }));
        actions.append(button("Unsubscribe", async () => {
          try {
            const result = await api("/api/channels/" + channel.id + "/subscription", {
              method: "POST", body: JSON.stringify({mode: "unsubscribe"})
            });
            message("channel-message", result.message);
          } catch (err) { message("channel-message", err.message, true); }
        }));
      }
      actions.append(button("Remove", async () => {
        if (!confirm("Remove this channel from the watchlist? Saved analyses will remain.")) return;
        try {
          await api("/api/channels/" + channel.id, {method: "DELETE"});
          message("channel-message", "Channel removed.");
          loadChannels();
        } catch (err) { message("channel-message", err.message, true); }
      }));
      row.append(info, actions);
      list.append(row);
    });
  } catch (err) { message("channel-message", err.message, true); }
}
$("channel-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const b = event.currentTarget.querySelector("button");
  b.disabled = true;
  try {
    const result = await api("/api/channels", {method: "POST", body: JSON.stringify({channel: $("channel-input").value})});
    message("channel-message", result.created ? "Channel added. Existing uploads form the baseline." : "Channel is already tracked.");
    $("channel-input").value = "";
    loadChannels();
  } catch (err) { message("channel-message", err.message, true); }
  finally { b.disabled = false; }
});
$("check-all").addEventListener("click", async () => {
  const b = $("check-all");
  b.disabled = true;
  message("channel-message", "Checking tracked channels…");
  try {
    const results = await api("/api/channels/check", {method: "POST"});
    const errors = results.filter((r) => r.error);
    const count = results.reduce((sum, r) => sum + r.processed, 0);
    message("channel-message", count + " new videos processed." + (errors.length ? " " + errors.length + " channels had errors." : ""), !!errors.length);
    loadChannels();
  } catch (err) { message("channel-message", err.message, true); }
  finally { b.disabled = false; }
});
showView(location.hash.slice(1) || "analyze");
