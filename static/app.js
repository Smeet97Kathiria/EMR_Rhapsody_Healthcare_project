const $ = (selector) => document.querySelector(selector);
const state = {
  selectedMessageId: "",
};

const metricLabels = {
  patients: "Patients",
  active_encounters: "Active Visits",
  messages_today: "Messages Today",
  needs_review: "Needs Review",
  rejected_messages: "Rejected Msgs",
  avg_quality: "Data Quality",
  abnormal_labs: "Abnormal Labs",
  last_run_status: "Last Run",
};

async function getJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function friendlyStatus(value) {
  return String(value || "not_started").replaceAll("_", " ");
}

function friendlyMessageType(value) {
  return String(value || "unknown").replaceAll("_", " ");
}

function metricValue(key, value) {
  if (key !== "last_run_status") return value;
  if (value === "completed") return "OK";
  if (value === "failed_validation") return "Review";
  if (value === "running") return "Running";
  return "Idle";
}

function metricTone(key, value) {
  if (key === "needs_review" && Number(value) > 0) return "warning";
  if (key === "rejected_messages" && Number(value) > 0) return "danger";
  if (key === "last_run_status" && String(value).includes("failed")) return "danger";
  return "";
}

function renderMetrics(data) {
  $("#metrics").innerHTML = Object.entries(metricLabels)
    .map(([key, label]) => {
      const value = metricValue(key, data[key]);
      const statusClass = key === "last_run_status" ? "status-metric" : "";
      const actionLabel = metricActionLabel(key);
      return `<article class="metric ${metricTone(key, data[key])} ${statusClass} ${actionLabel ? "actionable" : ""}" data-metric="${key}" ${actionLabel ? `title="${actionLabel}"` : ""}><span>${label}</span><strong>${escapeHtml(value)}</strong></article>`;
    })
    .join("");
  document.querySelectorAll("[data-metric]").forEach((card) => {
    card.addEventListener("click", () => handleMetricClick(card.dataset.metric));
  });
}

function metricActionLabel(key) {
  const labels = {
    patients: "Jump to patient lookup",
    messages_today: "Show all recent messages",
    needs_review: "Jump to active exception queue",
    rejected_messages: "Show rejected message history",
    avg_quality: "Jump to data quality",
    abnormal_labs: "View abnormal lab result breakdown",
    last_run_status: "View recent pipeline runs",
  };
  return labels[key] || "";
}

function scrollToSection(selector) {
  document.querySelector(selector)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function handleMetricClick(key) {
  if (key === "needs_review") {
    scrollToSection("#exceptions");
  } else if (key === "rejected_messages") {
    $("#sourceFilter").value = "";
    $("#statusFilter").value = "rejected";
    state.selectedMessageId = "";
    await refresh();
    scrollToSection("#messages");
  } else if (key === "messages_today") {
    $("#sourceFilter").value = "";
    $("#statusFilter").value = "";
    state.selectedMessageId = "";
    await refresh();
    scrollToSection("#messages");
  } else if (key === "patients") {
    scrollToSection(".patients-panel");
  } else if (key === "avg_quality") {
    scrollToSection("#quality");
  } else if (key === "abnormal_labs") {
    scrollToSection("#labSignalsPanel");
  } else if (key === "last_run_status") {
    scrollToSection("#pipelinePanel");
  }
}

function renderPatients(rows) {
  $("#patients").innerHTML = rows
    .map(
      (p) => `
        <tr>
          <td>${escapeHtml(p.mrn)}</td>
          <td><strong>${escapeHtml(p.last_name)}, ${escapeHtml(p.first_name)}</strong><br><span class="muted">${escapeHtml(p.address)}</span></td>
          <td>${escapeHtml(p.birth_date)}</td>
          <td>${escapeHtml(p.gender)}</td>
          <td>${escapeHtml(p.phone)}</td>
        </tr>`
    )
    .join("");
}

function renderMessages(rows) {
  $("#messages").innerHTML = rows
    .map(
      (m) => `
        <article class="message ${state.selectedMessageId === m.message_id ? "selected" : ""}" data-message-id="${escapeHtml(m.message_id)}">
          <div><strong>${escapeHtml(m.message_id)}</strong><span class="muted">${escapeHtml(m.source)}</span></div>
          <div>${escapeHtml(friendlyMessageType(m.message_type))}<br><span class="muted">Patient ${escapeHtml(m.patient_id || "not matched yet")}</span></div>
          <div><span class="pill ${escapeHtml(m.status)}">${escapeHtml(friendlyStatus(m.status))}</span></div>
          <div><strong>${escapeHtml(m.validation_score)}</strong><span class="muted">quality</span></div>
        </article>`
    )
    .join("");
  document.querySelectorAll("[data-message-id]").forEach((item) => {
    item.addEventListener("click", () => selectMessage(item.dataset.messageId));
  });
}

function renderQuality(rows) {
  if (!rows.length) {
    $("#quality").innerHTML = `<div class="empty-state">No messages have been processed yet.</div>`;
    return;
  }
  $("#quality").innerHTML = rows
    .map(
      (row) =>
        `<div class="quality-row"><strong>${escapeHtml(friendlyStatus(row.status))}</strong><span>${escapeHtml(row.count)} messages / avg ${escapeHtml(row.avg_score)}</span></div>`
    )
    .join("");
}

function renderLabs(rows) {
  if (!rows.length) {
    $("#labs").innerHTML = `<div class="empty-state">No lab results have landed yet.</div>`;
    return;
  }
  const grouped = rows.reduce((acc, row) => {
    acc[row.test_name] = acc[row.test_name] || { total: 0, abnormal: 0 };
    acc[row.test_name].total += row.count;
    if (["H", "L", "A"].includes(row.abnormal_flag)) acc[row.test_name].abnormal += row.count;
    return acc;
  }, {});

  $("#labs").innerHTML = Object.entries(grouped)
    .map(([name, data]) => `<div class="bar"><span style="width:100%">${escapeHtml(name)}: ${data.abnormal}/${data.total}</span></div>`)
    .join("");
}

function renderVendors(rows) {
  $("#vendors").innerHTML = rows
    .map(
      (vendor) => `
        <article class="vendor-card">
          <div>
            <strong>${escapeHtml(vendor.display_name)}</strong>
            <span>${escapeHtml(vendor.connection_type)}</span>
          </div>
          <p>${escapeHtml(vendor.best_use)}</p>
          <small>${escapeHtml(vendor.auth_model)}</small>
          <button class="ghost-button" data-vendor="${escapeHtml(vendor.key)}" title="Ingest a generated ${escapeHtml(vendor.display_name)} patient payload">Ingest Patient</button>
        </article>`
    )
    .join("");

  document.querySelectorAll("[data-vendor]").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await getJson(`/api/workflows/ehr/${button.dataset.vendor}/patient`, { method: "POST" });
        await refresh();
      } finally {
        button.disabled = false;
      }
    });
  });
}

function renderSources(rows) {
  const selected = $("#sourceFilter").value;
  $("#sourceFilter").innerHTML = `<option value="">All sources</option>${rows
    .map((source) => `<option value="${escapeHtml(source)}">${escapeHtml(source)}</option>`)
    .join("")}`;
  $("#sourceFilter").value = rows.includes(selected) ? selected : "";
}

function renderPipeline(data) {
  const totals = data.totals || { runs: 0, loaded: 0, rejected: 0 };
  const runs = data.recent || [];
  const summary = `
    <div class="metrics">
      <article class="metric"><span>Runs</span><strong>${escapeHtml(totals.runs)}</strong></article>
      <article class="metric"><span>Loaded</span><strong>${escapeHtml(totals.loaded)}</strong></article>
      <article class="metric ${Number(totals.rejected) ? "warning" : ""}"><span>Rejected</span><strong>${escapeHtml(totals.rejected)}</strong></article>
    </div>`;
  const recent = runs.length
    ? `<div class="stack">${runs
        .map(
          (run) => `
          <article class="run">
            <div><strong>${escapeHtml(run.source)}</strong><span class="muted">${escapeHtml(run.run_id.slice(0, 12))}</span></div>
            <div><span class="pill ${escapeHtml(run.status)}">${escapeHtml(friendlyStatus(run.status))}</span></div>
            <div><strong>${escapeHtml(run.records_loaded)}</strong><span class="muted">loaded</span></div>
            <div><strong>${escapeHtml(run.records_rejected)}</strong><span class="muted">rejected</span></div>
          </article>`
        )
        .join("")}</div>`
    : `<div class="empty-state">No pipeline runs yet.</div>`;
  $("#pipeline").innerHTML = `${summary}${recent}`;
}

function renderExceptions(rows) {
  $("#exceptions").innerHTML = rows.length
    ? `<div class="stack">${rows
        .map(
          (item) => `
          <article class="exception">
            <div><strong>${escapeHtml(friendlyMessageType(item.message_type))}</strong><span class="muted">${escapeHtml(item.source)}</span></div>
            <div>${escapeHtml(item.reason)}<br><span class="muted">${escapeHtml(item.correlation_id.slice(0, 14))}</span></div>
            <button class="mini-button" data-resolve-id="${escapeHtml(item.quarantine_id)}">Mark reviewed</button>
          </article>`
        )
        .join("")}</div>`
    : `<div class="empty-state">Nothing is waiting for review.</div>`;
  document.querySelectorAll("[data-resolve-id]").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      await getJson(`/api/exceptions/${button.dataset.resolveId}/resolve`, { method: "POST" });
      await refresh();
    });
  });
}

function renderMessageDetail(detail) {
  const errors = detail.errors?.length
    ? detail.errors.map((error) => `<li>${escapeHtml(error)}</li>`).join("")
    : "<li>No validation errors recorded.</li>";
  $("#messageDetail").innerHTML = `
    <h3>${escapeHtml(detail.message_id)}</h3>
    <div class="detail-grid">
      <span>Source</span><strong>${escapeHtml(detail.source)}</strong>
      <span>Type</span><strong>${escapeHtml(friendlyMessageType(detail.message_type))}</strong>
      <span>Status</span><strong>${escapeHtml(friendlyStatus(detail.status))}</strong>
      <span>Patient</span><strong>${escapeHtml(detail.patient_id || "not matched yet")}</strong>
      <span>Quality</span><strong>${escapeHtml(detail.validation_score)}</strong>
    </div>
    <h4>Validation Notes</h4>
    <ul class="brief-list compact-list">${errors}</ul>
    <h4>Raw Payload</h4>
    <pre>${escapeHtml(detail.raw_payload)}</pre>
  `;
}

async function selectMessage(messageId) {
  state.selectedMessageId = messageId;
  const detail = await getJson(`/api/message?id=${encodeURIComponent(messageId)}`);
  renderMessageDetail(detail);
  await refresh(false);
}

async function refresh(updateDetail = true) {
  const messageQuery = new URLSearchParams({
    source: $("#sourceFilter")?.value || "",
    status: $("#statusFilter")?.value || "",
  });
  const [metrics, patients, messages, quality, labs, pipeline, exceptions, vendors, sources] = await Promise.all([
    getJson("/api/metrics"),
    getJson(`/api/patients?q=${encodeURIComponent($("#patientSearch").value)}`),
    getJson(`/api/messages?${messageQuery}`),
    getJson("/api/quality"),
    getJson("/api/labs"),
    getJson("/api/pipeline"),
    getJson("/api/exceptions"),
    getJson("/api/ehr/vendors"),
    getJson("/api/message-sources"),
  ]);
  renderMetrics(metrics);
  renderPatients(patients);
  renderMessages(messages);
  renderQuality(quality);
  renderLabs(labs);
  renderPipeline(pipeline);
  renderExceptions(exceptions);
  renderVendors(vendors);
  renderSources(sources);
  if (updateDetail && !state.selectedMessageId && messages[0]) {
    await selectMessage(messages[0].message_id);
  }
}

$("#patientSearch").addEventListener("input", () => refresh());
$("#sourceFilter").addEventListener("change", () => {
  state.selectedMessageId = "";
  refresh();
});
$("#statusFilter").addEventListener("change", () => {
  state.selectedMessageId = "";
  refresh();
});
$("#clearFiltersBtn").addEventListener("click", () => {
  $("#sourceFilter").value = "";
  $("#statusFilter").value = "";
  state.selectedMessageId = "";
  refresh();
});
$("#hl7IngestBtn").addEventListener("click", async () => {
  $("#hl7IngestBtn").disabled = true;
  try {
    await getJson("/api/workflows/rhapsody", { method: "POST" });
    await refresh();
  } finally {
    $("#hl7IngestBtn").disabled = false;
  }
});
$("#badPayloadBtn").addEventListener("click", async () => {
  $("#badPayloadBtn").disabled = true;
  try {
    const result = await getJson("/api/workflows/validation-check", { method: "POST" });
    state.selectedMessageId = result.message_id;
    await refresh();
    await selectMessage(result.message_id);
  } finally {
    $("#badPayloadBtn").disabled = false;
  }
});
refresh();
setInterval(refresh, 15000);
