import { createClient } from "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.95.0/+esm";

const SUPABASE_URL = "https://myqznpyissltfkbhinzr.supabase.co";
const SUPABASE_PUBLISHABLE_KEY = "sb_publishable_CvceqUA7kLrS5Ev1mwSNsg_C8itZrFi";
const supabase = createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
const $ = (id) => document.getElementById(id);
let currentUser = null;
let currentProject = null;
let projectsCache = [];

function notice(message, error = false) {
  const node = $("notice");
  node.textContent = message;
  node.className = "notice " + (error ? "error" : "good");
  node.classList.remove("hidden");
}
function clearNotice() { $("notice").classList.add("hidden"); }
function showWorkspace(user) {
  currentUser = user;
  $("auth").classList.toggle("hidden", !!user);
  $("workspace").classList.toggle("hidden", !user);
  $("account").textContent = user ? "Signed in as " + user.email : "";
}
async function loadProjects() {
  const { data, error } = await supabase.from("projects")
    .select("id,title,description,project_data,updated_at")
    .order("updated_at", { ascending: false });
  if (error) throw error;
  projectsCache = data || [];
  renderProjects();
}
function renderProjects() {
  const root = $("projects");
  root.replaceChildren();
  if (!projectsCache.length) root.textContent = "No projects yet. Create one to begin.";
  projectsCache.forEach((project) => {
    const button = document.createElement("button");
    button.className = "project secondary" + (currentProject?.id === project.id ? " active" : "");
    button.textContent = project.title;
    button.onclick = () => selectProject(project);
    root.append(button);
  });
}
function selectProject(project) {
  currentProject = project;
  $("title").value = project.title;
  $("description").value = project.description || "";
  $("projectdata").value = JSON.stringify(project.project_data || {}, null, 2);
  renderProjects();
  loadJobs().catch((error) => notice(error.message, true));
}
async function loadJobs() {
  if (!currentProject) { $("jobs").textContent = "Select a project to view its jobs."; return; }
  const { data, error } = await supabase.from("generation_jobs")
    .select("id,model,status,created_at,result_data,error_code")
    .eq("project_id", currentProject.id)
    .order("created_at", { ascending: false }).limit(30);
  if (error) throw error;
  const root = $("jobs");
  root.replaceChildren();
  if (!data?.length) root.textContent = "No generation jobs yet.";
  (data || []).forEach((job) => {
    const item = document.createElement("div");
    item.className = "item";
    const heading = document.createElement("strong");
    heading.textContent = job.model + " · " + job.status;
    item.append(heading);
    const detail = document.createElement("p");
    detail.className = "muted";
    detail.textContent = job.id;
    item.append(detail);
    if (job.error_code) {
      const error = document.createElement("p");
      error.className = "muted";
      error.textContent = job.error_code;
      item.append(error);
    }
    if (job.status === "submitted" || job.status === "processing" || job.status === "queued") {
      const poll = document.createElement("button");
      poll.className = "secondary";
      poll.textContent = "Check generation";
      poll.onclick = async () => {
        poll.disabled = true;
        try {
          const { data: result, error: invokeError } = await supabase.functions.invoke("northstar-agnes-video", {
            body: { action: "poll", job_id: job.id, confirm_external_generation: true }
          });
          if (invokeError) throw invokeError;
          notice("Job status: " + result.status);
          await loadJobs();
        } catch (e) { notice(e.message, true); }
        finally { poll.disabled = false; }
      };
      item.append(poll);
    }
    const url = job.result_data?.url;
    if (url && typeof url === "string" && url.startsWith("https://")) {
      const link = document.createElement("a");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "Open generated video";
      item.append(link);
    }
    root.append(item);
  });
}
$("signin").onclick = async () => {
  clearNotice();
  const { data, error } = await supabase.auth.signInWithPassword({ email: $("email").value.trim(), password: $("password").value });
  if (error) return notice(error.message, true);
  showWorkspace(data.user);
  await loadProjects();
  notice("Signed in.");
};
$("signup").onclick = async () => {
  clearNotice();
  const { data, error } = await supabase.auth.signUp({ email: $("email").value.trim(), password: $("password").value });
  if (error) return notice(error.message, true);
  if (data.session) {
    showWorkspace(data.user);
    await loadProjects();
    notice("Account created.");
  } else {
    notice("Account created. Check your email to confirm the address, then sign in.");
  }
};
$("signout").onclick = async () => {
  const { error } = await supabase.auth.signOut();
  if (error) return notice(error.message, true);
  currentProject = null;
  projectsCache = [];
  showWorkspace(null);
  notice("Signed out.");
};
$("newproject").onclick = async () => {
  if (!currentUser) return;
  const title = "Untitled project";
  const { data, error } = await supabase.from("projects").insert({
    owner_id: currentUser.id, title, description: "", project_data: {}
  }).select("id,title,description,project_data,updated_at").single();
  if (error) return notice(error.message, true);
  projectsCache.unshift(data);
  selectProject(data);
  notice("Project created.");
};
$("save").onclick = async () => {
  if (!currentProject) return notice("Create or select a project first.", true);
  let projectData;
  try { projectData = JSON.parse($("projectdata").value || "{}"); }
  catch { return notice("Project data must be valid JSON.", true); }
  if (!projectData || Array.isArray(projectData) || typeof projectData !== "object") return notice("Project data must be a JSON object.", true);
  const { data, error } = await supabase.from("projects").update({
    title: $("title").value.trim(),
    description: $("description").value,
    project_data: projectData,
    updated_at: new Date().toISOString()
  }).eq("id", currentProject.id).select("id,title,description,project_data,updated_at").single();
  if (error) return notice(error.message, true);
  currentProject = data;
  await loadProjects();
  notice("Project saved and synced.");
};
$("generate").onclick = async () => {
  if (!currentProject) return notice("Create or select a project first.", true);
  const prompt = $("prompt").value.trim();
  if (!prompt) return notice("Enter a video prompt first.", true);
  const mode = $("mode").value;
  const images = $("references").value.split("\n").map((s) => s.trim()).filter(Boolean);
  if (mode === "reference" && images.length === 0) return notice("Add at least one public HTTPS reference image URL.", true);
  if (images.length > 5 || images.some((url) => !url.startsWith("https://"))) return notice("Use no more than five HTTPS image URLs.", true);
  const seconds = Number($("seconds").value);
  const ratio = $("ratio").value;
  const accepted = window.confirm("This sends your prompt and optional reference images to Agnes Video 2.5 Flash. The free promotion or quota may not apply; your account may be charged. Continue?");
  if (!accepted) return;
  const button = $("generate");
  button.disabled = true;
  try {
    const { data, error } = await supabase.functions.invoke("northstar-agnes-video", {
      body: {
        action: "create", confirm_external_generation: true,
        project_id: currentProject.id, prompt, seconds, mode,
        aspect_ratio: ratio, images
      }
    });
    if (error) throw error;
    notice("Generation submitted. Job ID: " + data.job_id);
    await loadJobs();
  } catch (e) {
    notice(e.message + " — if Agnes is not configured, the project owner must add its key and confirm the current terms in Supabase Function Secrets.", true);
  } finally { button.disabled = false; }
};

supabase.auth.onAuthStateChange(async (_event, session) => {
  showWorkspace(session?.user || null);
  if (session?.user) {
    try { await loadProjects(); } catch (error) { notice(error.message, true); }
  }
});
const { data: sessionData } = await supabase.auth.getSession();
if (sessionData.session?.user) {
  showWorkspace(sessionData.session.user);
  try { await loadProjects(); } catch (error) { notice(error.message, true); }
} else showWorkspace(null);

if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
