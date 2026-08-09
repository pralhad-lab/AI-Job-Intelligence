const apiStatus = document.querySelector("#api-status");
const apiDetail = document.querySelector("#api-detail");
const statusDot = document.querySelector("#api-status-dot");
const roleForm = document.querySelector("#role-form");
const roleInput = document.querySelector("#role-input");
const searchButton = document.querySelector("#search-button");
const formMessage = document.querySelector("#form-message");
const resultsSection = document.querySelector("#results-section");
const resultsTitle = document.querySelector("#results-title");
const resultsSummary = document.querySelector("#results-summary");
const jobResults = document.querySelector("#job-results");
const analyticsSection = document.querySelector("#analytics-section");
const analyticsCaption = document.querySelector("#analytics-caption");
const metricGrid = document.querySelector("#metric-grid");
const skillChart = document.querySelector("#skill-chart");
const companyList = document.querySelector("#company-list");
const locationList = document.querySelector("#location-list");
const profileForm = document.querySelector("#profile-form");
const profileTools = document.querySelector("#profile-tools");
const profileMessage = document.querySelector("#profile-message");
const manualSkillsForm = document.querySelector("#manual-skills-form");
const resumeForm = document.querySelector("#resume-form");
const userSkills = document.querySelector("#user-skills");
const userSkillsList = document.querySelector("#user-skills-list");
let currentProfileId = null;
let currentSearchRunId = null;
const gapForm = document.querySelector("#gap-form");
const gapProfileId = document.querySelector("#gap-profile-id");
const gapSearchRunId = document.querySelector("#gap-search-run-id");
const gapMessage = document.querySelector("#gap-message");
const gapResults = document.querySelector("#gap-results");
const matchScore = document.querySelector("#match-score");
const matchedSkills = document.querySelector("#matched-skills");
const missingSkills = document.querySelector("#missing-skills");
const recommendationList = document.querySelector("#recommendation-list");

async function readResponseData(response) {
  try {
    const body = await response.text();
    return body ? JSON.parse(body) : null;
  } catch {
    return null;
  }
}

function errorMessageForStatus(status, fallbackMessage) {
  if (status === 400 || status === 422) return "Please check the information entered and try again.";
  if (status === 404) return "The requested profile or search data could not be found.";
  if (status === 502 || status === 503) return "The job search service is temporarily unavailable. Please try again shortly.";
  if (status >= 500) return "The server could not complete the request. Please try again.";
  return fallbackMessage;
}

async function requestJson(url, options, fallbackMessage) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Unable to reach the server. Check that it is running and try again.");
  }

  const data = await readResponseData(response);
  if (!response.ok) throw new Error(errorMessageForStatus(response.status, fallbackMessage));
  if (!data || typeof data !== "object") throw new Error("The server returned an unexpected response. Please try again.");
  return data;
}

function userMessage(error, fallbackMessage) {
  return error instanceof Error && error.message ? error.message : fallbackMessage;
}

async function checkApiHealth() {
  try {
    const data = await requestJson("/health", undefined, "Health check failed.");
    apiStatus.textContent = "Online";
    apiDetail.textContent = `${data.app_name} v${data.version} is running locally.`;
    statusDot.classList.remove("offline");
    statusDot.classList.add("online");
  } catch (error) {
    apiStatus.textContent = "Unavailable";
    apiDetail.textContent = "Start the FastAPI server, then refresh this page.";
    statusDot.classList.remove("online");
    statusDot.classList.add("offline");
  }
}

checkApiHealth();

profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await requestJson("/api/profiles", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.querySelector("#profile-name").value.trim() || null,
        target_role: document.querySelector("#target-role").value.trim(),
      }),
    }, "Profile creation failed.");
    currentProfileId = data.id;
    gapProfileId.value = currentProfileId;
    profileTools.hidden = false;
    profileMessage.classList.remove("error");
    profileMessage.textContent = "Profile created. Add skills or upload a resume.";
  } catch (error) {
    showProfileError(userMessage(error, "Profile creation failed."));
  }
});

manualSkillsForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentProfileId) return;
  const values = document.querySelector("#manual-skills").value.split(",").map((value) => value.trim()).filter(Boolean);
  try {
    const data = await requestJson(`/api/profiles/${currentProfileId}/skills`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ skills: values }),
    }, "Skills could not be added.");
    document.querySelector("#manual-skills").value = "";
    renderUserSkills(data.skills);
    profileMessage.classList.remove("error");
    profileMessage.textContent = "Skills updated.";
  } catch (error) {
    showProfileError(userMessage(error, "Skills could not be added."));
  }
});

resumeForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentProfileId) return;
  const resumeFile = document.querySelector("#resume-file").files[0];
  if (!resumeFile) return;
  const formData = new FormData();
  formData.append("file", resumeFile);
  profileMessage.textContent = "Processing your resume locally…";
  try {
    const data = await requestJson(`/api/profiles/${currentProfileId}/resume`, { method: "POST", body: formData }, "Resume upload failed.");
    await refreshUserSkills();
    profileMessage.classList.remove("error");
    profileMessage.textContent = `${data.skill_count} skills detected from your resume.`;
  } catch (error) {
    showProfileError(userMessage(error, "Resume upload failed."));
  }
});

async function refreshUserSkills() {
  const data = await requestJson(`/api/profiles/${currentProfileId}/skills`, undefined, "Your skills could not be refreshed.");
  renderUserSkills(data.skills);
}

function renderUserSkills(skills) {
  userSkillsList.replaceChildren(...skills.map((skill) => {
    const item = document.createElement("li");
    item.textContent = `✓ ${skill.name}`;
    return item;
  }));
  userSkills.hidden = false;
}

function showProfileError(message) {
  profileMessage.classList.add("error");
  profileMessage.textContent = message;
}

roleForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const role = roleInput.value.trim();
  if (!role) return;

  searchButton.disabled = true;
  searchButton.textContent = "Searching…";
  formMessage.classList.remove("error");
  formMessage.textContent = "Searching job pages and retrieving available content…";

  try {
    const data = await requestJson("/api/jobs/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role, num_results: 10 }),
    }, "The job search could not be completed.");

    resultsTitle.textContent = `Job pages for ${data.query}`;
    resultsSummary.textContent = `${data.jobs_saved} saved · ${data.duplicates_skipped} duplicates skipped`;
    jobResults.replaceChildren(...data.jobs.map(createJobCard));
    if (!data.jobs.length) {
      jobResults.textContent = "No new pages were saved. They may already exist in the local database.";
    }
    resultsSection.hidden = false;
    currentSearchRunId = data.search_run_id;
    gapSearchRunId.value = currentSearchRunId;
    await loadAnalytics(data.search_run_id);
    formMessage.textContent = `Search complete: ${data.total_results_received} results received.`;
  } catch (error) {
    formMessage.classList.add("error");
    formMessage.textContent = userMessage(error, "The job search could not be completed.");
  } finally {
    searchButton.disabled = false;
    searchButton.textContent = "Find job pages";
  }
});

function createJobCard(job) {
  const card = document.createElement("article");
  card.className = "job-item";
  const title = document.createElement("h3");
  title.textContent = job.title || "Untitled job page";
  const detail = document.createElement("p");
  detail.textContent = job.description_preview || `Source: ${job.source_domain || "Unknown domain"}`;
  const link = document.createElement("a");
  link.href = job.source_url;
  link.target = "_blank";
  link.rel = "noreferrer";
  link.textContent = "Open source page ↗";
  const metadata = document.createElement("p");
  const experience = formatExperience(job.experience_min_years, job.experience_max_years);
  const details = [job.company, job.location, experience, job.skills.join(", ")].filter(Boolean);
  metadata.textContent = details.join(" · ");
  card.append(title, metadata, detail, link);
  return card;
}

function formatExperience(minimum, maximum) {
  if (minimum === null && maximum === null) return "";
  if (minimum !== null && maximum !== null) return `${minimum}-${maximum} years experience`;
  return `${minimum} years experience`;
}

async function loadAnalytics(searchRunId) {
  const data = await requestJson(
    `/api/analysis/overview?search_run_id=${searchRunId}`,
    undefined,
    "Job pages were saved, but analytics could not be loaded.",
  );
  analyticsCaption.textContent = `Based on ${data.total_jobs} unique job page${data.total_jobs === 1 ? "" : "s"}.`;
  renderMetrics(data);
  renderSkillChart(data.most_demanded_skills);
  renderRanking(companyList, data.top_companies, "companies");
  renderRanking(locationList, data.top_locations, "locations");
  analyticsSection.hidden = false;
}

function renderMetrics(data) {
  const metrics = [
    ["Jobs analyzed", data.total_jobs],
    ["Companies", data.unique_companies],
    ["Locations", data.unique_locations],
    ["Skills detected", data.unique_skills],
  ];
  metricGrid.replaceChildren(...metrics.map(([label, value]) => {
    const card = document.createElement("article");
    card.className = "metric-card";
    card.innerHTML = `<p>${label}</p><strong>${value}</strong>`;
    return card;
  }));
}

function renderSkillChart(skills) {
  if (!skills.length) {
    skillChart.textContent = "No normalized technical skills were detected in these job pages yet.";
    return;
  }
  skillChart.replaceChildren(...skills.map((skill) => {
    const row = document.createElement("div");
    const label = document.createElement("div");
    label.className = "skill-bar-label";
    label.innerHTML = `<strong>${skill.name}</strong><span>${skill.demand_percentage}% · ${skill.jobs_count} jobs</span>`;
    const track = document.createElement("div");
    track.className = "skill-bar-track";
    const value = document.createElement("div");
    value.className = "skill-bar-value";
    value.style.width = `${skill.demand_percentage}%`;
    value.setAttribute("aria-label", `${skill.name}: ${skill.demand_percentage}% demand`);
    track.append(value);
    row.append(label, track);
    return row;
  }));
}

function renderRanking(element, items, label) {
  if (!items.length) {
    const emptyItem = document.createElement("li");
    emptyItem.textContent = `No ${label} extracted yet.`;
    element.replaceChildren(emptyItem);
    return;
  }
  element.replaceChildren(...items.map((item) => {
    const row = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = item.name;
    const count = document.createElement("span");
    count.textContent = `${item.jobs_count} jobs`;
    row.append(name, count);
    return row;
  }));
}

gapForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await requestJson("/api/analysis/skill-gap", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: Number(gapProfileId.value), search_run_id: Number(gapSearchRunId.value) }),
    }, "Skill-gap analysis failed.");
    gapMessage.classList.remove("error");
    gapMessage.textContent = `Recommendations generated using ${data.recommendation_mode} guidance.`;
    matchScore.textContent = `${data.match_percentage}%`;
  renderGapSkillList(matchedSkills, data.matched_skills, "✓");
  renderGapSkillList(missingSkills, data.missing_skills, "⚠");
    renderRecommendations(data.recommendations);
    gapResults.hidden = false;
  } catch (error) {
    gapMessage.classList.add("error");
    gapMessage.textContent = userMessage(error, "Skill-gap analysis failed.");
  }
});

function renderGapSkillList(element, skills, icon) {
  if (!skills.length) {
    const item = document.createElement("li");
    item.textContent = "None";
    element.replaceChildren(item);
    return;
  }
  element.replaceChildren(...skills.map((skill) => {
    const item = document.createElement("li");
    item.textContent = `${icon} ${skill.name} — ${skill.demand_percentage}% demand (${skill.priority})`;
    return item;
  }));
}

function renderRecommendations(recommendations) {
  recommendationList.replaceChildren(...recommendations.map((recommendation) => {
    const item = document.createElement("li");
    const title = document.createElement("strong");
    title.textContent = `${recommendation.name} (${recommendation.priority} priority)`;
    const explanation = document.createElement("p");
    explanation.textContent = recommendation.explanation;
    const practice = document.createElement("p");
    practice.textContent = `Practice: ${recommendation.practice_direction}`;
    item.append(title, explanation, practice);
    return item;
  }));
}
