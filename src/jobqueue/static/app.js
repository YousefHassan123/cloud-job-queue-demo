const jobsElement = document.querySelector("#jobs");
const metricsElement = document.querySelector("#metrics");
const form = document.querySelector("#job-form");
const message = document.querySelector("#form-message");

const labels = {
  total: "All jobs",
  queued: "Queued",
  completed: "Completed",
  dead_letter: "Dead letter",
};

function title(value) {
  return value.replaceAll("_", " ");
}

async function loadDashboard() {
  const [jobsResponse, metricsResponse] = await Promise.all([
    fetch("/api/v1/jobs"),
    fetch("/api/v1/metrics"),
  ]);
  const jobs = await jobsResponse.json();
  const metrics = await metricsResponse.json();

  metricsElement.innerHTML = Object.entries(labels).map(([key, label]) => `
    <article class="metric"><span>${label}</span><strong>${metrics[key]}</strong></article>
  `).join("");

  if (!jobs.items.length) {
    jobsElement.innerHTML = '<div class="empty">No report jobs have been submitted.</div>';
    return;
  }

  jobsElement.innerHTML = jobs.items.map((job) => `
    <article class="job">
      <div class="job-top">
        <h3>${title(job.payload.report_type)}</h3>
        <span class="badge ${job.status}">${title(job.status)}</span>
      </div>
      <div class="job-meta">
        <span>${job.payload.start_date} to ${job.payload.end_date}</span>
        <span>${job.attempts} attempt${job.attempts === 1 ? "" : "s"}</span>
        <span>${job.id.slice(0, 8)}</span>
      </div>
      <div class="progress" aria-label="${job.progress} percent complete"><span style="width:${job.progress}%"></span></div>
      ${job.error ? `<p class="error">${job.error}</p>` : ""}
      ${job.status === "dead_letter" || job.status === "failed" ? `<button class="retry" data-retry="${job.id}">Retry job</button>` : ""}
    </article>
  `).join("");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = Object.fromEntries(new FormData(form));
  const response = await fetch("/api/v1/jobs", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify(body),
  });
  const result = await response.json();
  message.textContent = response.ok ? `Job ${result.id.slice(0, 8)} submitted.` : (result.detail || "Unable to submit job.");
  await loadDashboard();
});

jobsElement.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-retry]");
  if (!button) return;
  await fetch(`/api/v1/jobs/${button.dataset.retry}/retry`, { method: "POST" });
  await loadDashboard();
});

document.querySelector("#refresh").addEventListener("click", loadDashboard);
loadDashboard();
setInterval(loadDashboard, 5000);
