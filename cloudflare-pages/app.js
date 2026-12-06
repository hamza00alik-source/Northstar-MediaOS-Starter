import { createClient } from "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.95.0/+esm";

const APP_ORIGIN = "https://northstar-mediaos.pages.dev";
const SUPABASE_URL = "https://myqznpyissltfkbhinzr.supabase.co";
const SUPABASE_PUBLISHABLE_KEY = "sb_publishable_CvceqUA7kLrS5Ev1mwSNsg_C8itZrFi";
const supabase = createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
const $ = (id) => document.getElementById(id);
let currentUser = null;
let currentProject = null;
let projectsCache = [];
const selectedAssemblyJobs = new Set();
let generationJobsCache = [];
let charactersCache = [];
let shotsCache = [];
let selectedShot = null;
let loadedUserId = null;
let workspaceLoadFor = null;
let workspaceLoadPromise = null;
let authGeneration = 0;
let projectSelectionGeneration = 0;

function notice(message, error = false) {
  const node = $("notice");
  node.textContent = message;
  node.className = "notice " + (error ? "error" : "good");
  node.classList.remove("hidden");
}
function clearNotice() { $("notice").classList.add("hidden"); }
function renderAgnesStatus(result) {
  const root = $("agnes-status");
  if (!root) return;
  root.replaceChildren();
  const heading = document.createElement("strong");
  const connection = result.provider_connection || "not_tested";
  heading.textContent = connection === "authenticated"
    ? "Agnes API key accepted"
    : connection === "invalid_credentials"
      ? "Agnes rejected the API key"
      : connection === "unreachable"
        ? "Agnes connection unavailable"
        : connection === "unverified"
          ? "Agnes connection not verified"
          : "Agnes API configuration";
  root.append(heading);
  const checks = [
    ["API key configured", result.checks?.api_key_configured],
    ["Provider authentication", connection === "authenticated"],
    ["Video model listed", result.video_model_listed],
    ["Generation enabled", result.checks?.generation_enabled],
    ["Provider terms reviewed", result.checks?.terms_reviewed],
    ["Zero-cost use confirmed", result.checks?.zero_cost_confirmed],
    ["Commercial use confirmed", result.checks?.commercial_use_confirmed]
  ];
  const list = document.createElement("ul");
  checks.forEach(([label, ok]) => {
    const item = document.createElement("li");
    item.textContent = label + ": " + (ok ? "Complete" : "Not verified");
    list.append(item);
  });
  root.append(list);
  const note = document.createElement("p");
  note.className = "muted";
  note.textContent = result.message || "This read-only check does not create a video. The workspace owner confirmed the account's $0 allowance; the first live test will validate actual generation.";
  root.append(note);
  root.dataset.ready = result.ready ? "true" : "false";
  const generateButton = $("generate");
  if (generateButton) generateButton.disabled = result.ready !== true;
}
let statusController = null;
async function refreshAgnesStatus() {
  const root = $("agnes-status");
  const button = $("refresh-agnes-status");
  if (!root) return;
  if (statusController) return;
  const controller = new AbortController();
  statusController = controller;
  if (button) { button.disabled = true; button.textContent = "Testing…"; }
  root.textContent = "Testing Agnes API authentication with a read-only request. No video will be generated.";
  root.dataset.ready = "checking";
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const { data: sessionData, error: sessionError } = await supabase.auth.getSession();
    if (sessionError) throw new Error("Session check failed: " + sessionError.message);
    const token = sessionData.session?.access_token;
    if (!token) throw new Error("You are signed out. Sign in again, then test the connection.");
    const response = await fetch(SUPABASE_URL + "/functions/v1/northstar-agnes-video", {
      method: "POST", cache: "no-store", signal: controller.signal,
      headers: { "Authorization": "Bearer " + token, "apikey": SUPABASE_PUBLISHABLE_KEY, "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ action: "test_connection" })
    });
    const raw = await response.text();
    let data;
    try { data = JSON.parse(raw); }
    catch { throw new Error("Server returned an unreadable response (HTTP " + response.status + ")."); }
    if (!response.ok) throw new Error((data.error || "HTTP " + response.status) + ".");
    if (!data || !data.checks || typeof data.provider_connection !== "string") throw new Error("Server response format was unexpected.");
    renderAgnesStatus(data);
  } catch (error) {
    root.replaceChildren();
    const heading = document.createElement("strong");
    heading.textContent = "Agnes connection test unavailable";
    const detail = document.createElement("p");
    detail.className = "muted";
    detail.textContent = error.name === "AbortError"
      ? "Request stopped or timed out after 15 seconds. Tap Test API connection to try again."
      : (error.message || "Could not reach the private connection-test endpoint.");
    root.append(heading, detail);
    root.dataset.ready = "unknown";
  } finally {
    clearTimeout(timeout);
    if (statusController === controller) statusController = null;
    if (button) { button.disabled = false; button.textContent = "Test API connection"; }
  }
}
function showWorkspace(user) {
  currentUser = user;
  $("auth").classList.toggle("hidden", !!user);
  $("workspace").classList.toggle("hidden", !user);
  $("account").textContent = user ? "Signed in as " + user.email : "";
}
async function loadProjects() {
  const userId = currentUser?.id;
  if (!userId) return;
  const { data, error } = await supabase.from("projects")
    .select("id,title,description,project_data,updated_at")
    .order("updated_at", { ascending: false });
  if (error) throw error;
  if (currentUser?.id !== userId) return;
  projectsCache = data || [];
  if (currentProject && !projectsCache.some((project) => project.id === currentProject.id)) {
    currentProject = null;
    selectedShot = null;
  }
  renderProjects();
  // Restore a useful workspace automatically after sign-in or page refresh.
  if (!currentProject && projectsCache.length) {
    selectProject(projectsCache[0]);
    return;
  }
  if (currentProject) {
    await Promise.all([loadJobs(), loadCharacters(), loadShots()]);
  } else {
    generationJobsCache = [];
    charactersCache = [];
    shotsCache = [];
    $("jobs").textContent = "Create or select a project to view its jobs.";
    $("characters").textContent = "Create or select a project to manage characters.";
    $("shots").textContent = "Create or select a project to plan shots.";
  }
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
  if (!project || !currentUser) return;
  projectSelectionGeneration += 1;
  const selection = projectSelectionGeneration;
  selectedAssemblyJobs.clear();
  selectedShot = null;
  charactersCache = [];
  shotsCache = [];
  generationJobsCache = [];
  $("assembly-status").textContent = "";
  $("assemble-film").disabled = true;
  $("characters").textContent = "Loading characters…";
  $("shots").textContent = "Loading shot plan…";
  $("jobs").textContent = "Loading generation jobs…";
  currentProject = project;
  $("title").value = project.title;
  $("description").value = project.description || "";
  $("projectdata").value = JSON.stringify(project.project_data || {}, null, 2);
  renderProjects();
  Promise.all([loadJobs(), loadCharacters(), loadShots()])
    .catch((error) => { if (selection === projectSelectionGeneration) notice(error.message, true); });
}
async function loadCharacters() {
  const projectId = currentProject?.id;
  if (!projectId) return;
  const { data, error } = await supabase.from("characters")
    .select("id,name,profile,reference_asset_path,reference_asset_paths")
    .eq("project_id", projectId).order("created_at", { ascending: true });
  if (error) throw error;
  if (currentProject?.id !== projectId) return;
  charactersCache = data || [];
  renderCharacters();
}
function renderCharacters() {
  const root = $("characters");
  root.replaceChildren();
  const shotSelect = $("shot-character");
  const generationSelect = $("generation-character");
  shotSelect.replaceChildren(new Option("No character linked", ""));
  generationSelect.replaceChildren(new Option("No character reference", ""));
  if (!charactersCache.length) root.textContent = "No characters yet. Add one above.";
  charactersCache.forEach((character) => {
    const option = new Option(character.name, character.id);
    shotSelect.add(option.cloneNode(true));
    generationSelect.add(option.cloneNode(true));
    const item = document.createElement("div");
    item.className = "item";
    const title = document.createElement("strong");
    title.textContent = character.name;
    item.append(title);
    const detail = document.createElement("p");
    detail.className = "muted";
    detail.textContent = character.profile?.description || "No continuity notes";
    item.append(detail);
    const count = (character.reference_asset_paths || (character.reference_asset_path ? [character.reference_asset_path] : [])).length;
    const refs = document.createElement("p");
    refs.className = "muted";
    refs.textContent = count + " private reference image(s)";
    item.append(refs);
    root.append(item);
  });
  if (selectedShot?.character_id) $("shot-character").value = selectedShot.character_id;
  if (currentProject) renderShots();
}
async function loadShots() {
  const projectId = currentProject?.id;
  if (!projectId) return;
  const { data, error } = await supabase.from("shots")
    .select("id,shot_order,prompt,shot_data,character_id")
    .eq("project_id", projectId).order("shot_order", { ascending: true });
  if (error) throw error;
  if (currentProject?.id !== projectId) return;
  shotsCache = data || [];
  renderShots();
}
function renderShots() {
  const root = $("shots");
  const select = $("generation-shot");
  root.replaceChildren();
  select.replaceChildren(new Option("Standalone clip", ""));
  if (!shotsCache.length) root.textContent = "No shots planned yet.";
  shotsCache.forEach((shot) => {
    const character = charactersCache.find((c) => c.id === shot.character_id);
    const option = new Option((shot.shot_order + 1) + ". " + (shot.shot_data?.title || "Shot"), shot.id);
    select.add(option);
    const item = document.createElement("div");
    item.className = "item";
    const title = document.createElement("strong");
    title.textContent = (shot.shot_order + 1) + ". " + (shot.shot_data?.title || "Shot");
    item.append(title);
    const prompt = document.createElement("p");
    prompt.className = "muted";
    prompt.textContent = shot.prompt;
    item.append(prompt);
    if (character) {
      const link = document.createElement("p");
      link.className = "muted";
      link.textContent = "Character: " + character.name;
      item.append(link);
    }
    const use = document.createElement("button");
    use.className = "secondary";
    use.textContent = "Use this shot";
    use.onclick = () => {
      selectedShot = shot;
      $("generation-shot").value = shot.id;
      $("prompt").value = shot.prompt;
      $("generation-character").value = shot.character_id || "";
      notice("Shot loaded into the generation panel.");
    };
    item.append(use);
    root.append(item);
  });
}
async function loadJobs() {
  const projectId = currentProject?.id;
  if (!projectId) { $("jobs").textContent = "Select a project to view its jobs."; return; }
  const { data, error } = await supabase.from("generation_jobs")
    .select("id,model,status,created_at,result_data,error_code,shot_id")
    .eq("project_id", projectId)
    .order("created_at", { ascending: false }).limit(30);
  if (error) throw error;
  if (currentProject?.id !== projectId) return;
  generationJobsCache = data || [];
  const availableIds = new Set(generationJobsCache.filter((job) => job.status === "completed" && typeof job.result_data?.url === "string").map((job) => job.id));
  for (const id of selectedAssemblyJobs) if (!availableIds.has(id)) selectedAssemblyJobs.delete(id);
  const root = $("jobs");
  root.replaceChildren();
  if (!data?.length) root.textContent = "No generation jobs yet.";
  const assembleButton = $("assemble-film");
  if (assembleButton) {
    assembleButton.disabled = selectedAssemblyJobs.size < 2 || selectedAssemblyJobs.size > 5;
    assembleButton.onclick = assembleSelectedFilm;
  }
  (data || []).forEach((job) => {
    const item = document.createElement("div");
    item.className = "item";
    const heading = document.createElement("strong");
    heading.textContent = job.model + " · " + job.status;
    item.append(heading);
    if (job.status === "completed" && typeof job.result_data?.url === "string") {
      const selectLabel = document.createElement("label");
      selectLabel.style.display = "flex";
      selectLabel.style.alignItems = "center";
      selectLabel.style.gap = "8px";
      const select = document.createElement("input");
      select.type = "checkbox";
      select.style.width = "auto";
      select.checked = selectedAssemblyJobs.has(job.id);
      select.onchange = () => {
        if (select.checked) selectedAssemblyJobs.add(job.id);
        else selectedAssemblyJobs.delete(job.id);
        $("assemble-film").disabled = selectedAssemblyJobs.size < 2 || selectedAssemblyJobs.size > 5;
        $("assembly-status").textContent = selectedAssemblyJobs.size > 5 ? "Select no more than five clips for this device-local assembly." : "";
      };
      selectLabel.append(select, document.createTextNode("Include this completed shot in film"));
      item.append(selectLabel);
    }
    const detail = document.createElement("p");
    detail.className = "muted";
    const progress = Number(job.result_data?.progress);
    detail.textContent = job.id + (Number.isFinite(progress) ? " · " + Math.max(0, Math.min(100, Math.round(progress))) + "%" : "");
    item.append(detail);
    if (job.result_data?.provider_error) {
      const providerError = document.createElement("p");
      providerError.className = "muted";
      providerError.textContent = job.result_data.provider_error;
      item.append(providerError);
    }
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
    if (job.status === "completed" && url && typeof url === "string") {
      const download = document.createElement("button");
      download.textContent = "Download MP4";
      download.onclick = async () => {
        download.disabled = true;
        download.textContent = "Preparing download…";
        try {
          const { data: sessionData, error: sessionError } = await supabase.auth.getSession();
          if (sessionError || !sessionData.session?.access_token) throw new Error("Please sign in again.");
          const response = await fetch(SUPABASE_URL + "/functions/v1/northstar-agnes-video", {
            method: "POST",
            headers: {
              "Authorization": "Bearer " + sessionData.session.access_token,
              "apikey": SUPABASE_PUBLISHABLE_KEY,
              "Content-Type": "application/json"
            },
            body: JSON.stringify({ action: "download", job_id: job.id, confirm_external_generation: true })
          });
          if (!response.ok) {
            let detail = "Download failed (" + response.status + ").";
            try { detail = (await response.json()).error || detail; } catch {}
            throw new Error(detail);
          }
          const blob = await response.blob();
          if (!blob.size || (blob.type && !blob.type.includes("video/mp4"))) throw new Error("The provider did not return a valid MP4 file.");
          const objectUrl = URL.createObjectURL(blob);
          const anchor = document.createElement("a");
          anchor.href = objectUrl;
          anchor.download = "northstar-" + job.id + ".mp4";
          document.body.append(anchor);
          anchor.click();
          anchor.remove();
          setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
          notice("MP4 download started. The video is delivered to your device; Northstar does not save a permanent cloud copy.");
        } catch (error) {
          notice(error.message || "Video download failed.", true);
        } finally {
          download.disabled = false;
          download.textContent = "Download MP4";
        }
      };
      item.append(download);
    }
    root.append(item);
  });
}
async function assembleSelectedFilm() {
  const shotOrder = new Map(shotsCache.map((shot) => [shot.id, shot.shot_order]));
  const jobsById = new Map(generationJobsCache.map((job) => [job.id, job]));
  const ids = [...selectedAssemblyJobs].sort((a, b) => {
    const ja = jobsById.get(a), jb = jobsById.get(b);
    const oa = ja?.shot_id && shotOrder.has(ja.shot_id) ? shotOrder.get(ja.shot_id) : Number.MAX_SAFE_INTEGER;
    const ob = jb?.shot_id && shotOrder.has(jb.shot_id) ? shotOrder.get(jb.shot_id) : Number.MAX_SAFE_INTEGER;
    if (oa !== ob) return oa - ob;
    return String(ja?.created_at || "").localeCompare(String(jb?.created_at || ""));
  });
  const status = $("assembly-status");
  const button = $("assemble-film");
  if (ids.length < 2 || ids.length > 5) { status.textContent = "Select between two and five completed shots."; return; }
  button.disabled = true;
  status.textContent = "Preparing clips on this device. Keep this tab open.";
  let ffmpeg;
  try {
    const { data: sessionData, error: sessionError } = await supabase.auth.getSession();
    if (sessionError || !sessionData.session?.access_token) throw new Error("Please sign in again.");
    const { FFmpeg } = await import("https://cdn.jsdelivr.net/npm/@ffmpeg/ffmpeg@0.12.10/+esm");
    const { toBlobURL } = await import("https://cdn.jsdelivr.net/npm/@ffmpeg/util@0.12.1/+esm");
    ffmpeg = new FFmpeg();
    ffmpeg.on("log", ({ message }) => { if (message) status.textContent = "Assembling locally: " + message.slice(-110); });
    const base = "https://unpkg.com/@ffmpeg/core@0.12.10/dist/umd";
    await ffmpeg.load({ coreURL: await toBlobURL(base + "/ffmpeg-core.js", "text/javascript"), wasmURL: await toBlobURL(base + "/ffmpeg-core.wasm", "application/wasm") });
    const files = [];
    let totalBytes = 0;
    for (let i = 0; i < ids.length; i++) {
      status.textContent = "Downloading temporary shot " + (i + 1) + " of " + ids.length + "…";
      const response = await fetch(SUPABASE_URL + "/functions/v1/northstar-agnes-video", {
        method: "POST",
        headers: { "Authorization": "Bearer " + sessionData.session.access_token, "apikey": SUPABASE_PUBLISHABLE_KEY, "Content-Type": "application/json" },
        body: JSON.stringify({ action: "download", job_id: ids[i], confirm_external_generation: true })
      });
      if (!response.ok) {
        let detail = "Could not retrieve shot " + (i + 1) + ".";
        try { detail = (await response.json()).error || detail; } catch {}
        throw new Error(detail);
      }
      const blob = await response.blob();
      totalBytes += blob.size;
      if (!blob.size || blob.size > 100 * 1024 * 1024 || totalBytes > 350 * 1024 * 1024) throw new Error("For reliable phone memory use, keep each shot under 100 MB and the selected clips under 350 MB total.");
      const bytes = new Uint8Array(await blob.arrayBuffer());
      const name = "shot" + String(i).padStart(2, "0") + ".mp4";
      await ffmpeg.writeFile(name, bytes);
      files.push(name);
    }
    const manifest = files.map(name => "file '" + name + "'").join("\n");
    await ffmpeg.writeFile("concat.txt", new TextEncoder().encode(manifest));
    status.textContent = "Joining clips on your device. This may take several minutes.";
    const result = await ffmpeg.exec(["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "-movflags", "+faststart", "northstar-film.mp4"]);
    if (result !== 0) throw new Error("These clips could not be joined directly. They may use incompatible video settings.");
    const output = await ffmpeg.readFile("northstar-film.mp4");
    const video = new Blob([output], { type: "video/mp4" });
    if (video.size < 12) throw new Error("The assembled file is empty or invalid.");
    const objectUrl = URL.createObjectURL(video);
    const link = document.createElement("a");
    link.href = objectUrl; link.download = "northstar-film.mp4";
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
    status.textContent = "Film assembled and downloaded. Temporary working files remain only in this browser session.";
    selectedAssemblyJobs.clear();
    await loadJobs();
  } catch (error) {
    status.textContent = error.message || "Local assembly failed.";
  } finally {
    try { if (ffmpeg) await ffmpeg.terminate(); } catch {}
    button.disabled = selectedAssemblyJobs.size < 2;
  }
}

$("signin").onclick = async () => {
  clearNotice();
  const button = $("signin");
  button.disabled = true;
  try {
    const email = $("email").value.trim();
    const password = $("password").value;
    if (!email || !password) throw new Error("Enter your email and password.");
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw error;
    $("password").value = "";
    await handleAuthSession(data.session);
    notice("Signed in. Your private workspace is unlocked.");
  } catch (error) {
    notice(error.message || "Sign-in failed.", true);
  } finally { button.disabled = false; }
};
$("reset-password").onclick = async () => {
  clearNotice();
  const email = $("email").value.trim();
  if (!email) return notice("Enter your email address first.", true);
  const button = $("reset-password");
  button.disabled = true;
  try {
    const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: APP_ORIGIN + "/" });
    if (error) throw error;
    notice("If the address belongs to an account, a password-reset email has been sent.");
  } catch (error) {
    notice(error.message || "Password reset could not be requested.", true);
  } finally { button.disabled = false; }
};
$("signout").onclick = async () => {
  const button = $("signout");
  button.disabled = true;
  try {
    const { error } = await supabase.auth.signOut();
    if (error) throw error;
    clearPrivateWorkspace();
    notice("Signed out. Private workspace data cleared from this page.");
  } catch (error) {
    notice(error.message || "Sign-out failed.", true);
  } finally { button.disabled = false; }
};
$("newproject").onclick = async () => {
  if (!currentUser) return;
  const ownerId = currentUser.id;
  const button = $("newproject");
  button.disabled = true;
  try {
    const { data, error } = await supabase.from("projects").insert({
      owner_id: ownerId, title: "Untitled project", description: "", project_data: {}
    }).select("id,title,description,project_data,updated_at").single();
    if (error) throw error;
    if (currentUser?.id !== ownerId) return;
    projectsCache.unshift(data);
    selectProject(data);
    notice("Project created.");
  } catch (error) {
    notice(error.message || "Project creation failed.", true);
  } finally { button.disabled = false; }
};
$("save").onclick = async () => {
  if (!currentProject) return notice("Create or select a project first.", true);
  const projectTitle = $("title").value.trim();
  if (!projectTitle) return notice("Project title cannot be empty.", true);
  if (projectTitle.length > 160) return notice("Project title must be 160 characters or fewer.", true);
  let projectData;
  try { projectData = JSON.parse($("projectdata").value || "{}"); }
  catch { return notice("Project data must be valid JSON.", true); }
  if (!projectData || Array.isArray(projectData) || typeof projectData !== "object") return notice("Project data must be a JSON object.", true);
  const projectId = currentProject.id;
  const button = $("save");
  button.disabled = true;
  try {
    const { data, error } = await supabase.from("projects").update({
      title: projectTitle,
      description: $("description").value,
      project_data: projectData,
      updated_at: new Date().toISOString()
    }).eq("id", projectId).select("id,title,description,project_data,updated_at").single();
    if (error) throw error;
    if (currentProject?.id === projectId) currentProject = data;
    await loadProjects();
    notice("Project saved and synced.");
  } catch (error) {
    notice(error.message || "Project save failed.", true);
  } finally { button.disabled = false; }
};
$("save-character").onclick = async () => {
  if (!currentProject || !currentUser) return notice("Create or select a project first.", true);
  const name = $("character-name").value.trim();
  const description = $("character-profile").value.trim();
  const files = Array.from($("character-files").files || []);
  if (!name) return notice("Enter a character name.", true);
  if (files.length > 5) return notice("Choose no more than five reference images.", true);
  const allowed = new Set(["image/jpeg", "image/png", "image/webp"]);
  if (files.some((file) => !allowed.has(file.type) || file.size > 10 * 1024 * 1024)) {
    return notice("Use JPG, PNG or WebP images no larger than 10 MB each.", true);
  }
  const ownerId = currentUser.id;
  const projectId = currentProject.id;
  const button = $("save-character");
  button.disabled = true;
  const uploadedPaths = [];
  let characterCreated = false;
  try {
    for (const file of files) {
      const ext = file.type === "image/jpeg" ? "jpg" : file.type === "image/png" ? "png" : "webp";
      const path = ownerId + "/" + projectId + "/" + crypto.randomUUID() + "." + ext;
      const { error: uploadError } = await supabase.storage.from("northstar-references").upload(path, file, {
        contentType: file.type, upsert: false
      });
      if (uploadError) throw uploadError;
      uploadedPaths.push(path);
    }
    if (currentUser?.id !== ownerId || currentProject?.id !== projectId) {
      throw new Error("The selected project changed during upload. The temporary uploads will be cleaned up; please retry.");
    }
    const { error } = await supabase.from("characters").insert({
      owner_id: ownerId,
      project_id: projectId,
      name,
      profile: { description },
      reference_asset_paths: uploadedPaths
    });
    if (error) throw error;
    characterCreated = true;
    $("character-name").value = "";
    $("character-profile").value = "";
    $("character-files").value = "";
    await loadCharacters();
    await loadShots();
    notice("Character saved with " + uploadedPaths.length + " private reference image(s).");
  } catch (e) {
    if (!characterCreated && uploadedPaths.length) {
      const { error: cleanupError } = await supabase.storage.from("northstar-references").remove(uploadedPaths);
      if (cleanupError) notice("Character save failed and some temporary reference uploads may need cleanup: " + cleanupError.message, true);
      else notice(e.message || "Character save failed.", true);
    } else {
      notice(e.message || "Character save failed.", true);
    }
  } finally { button.disabled = false; }
};
$("add-shot").onclick = async () => {
  if (!currentProject || !currentUser) return notice("Create or select a project first.", true);
  const title = $("shot-title").value.trim();
  const prompt = $("shot-prompt").value.trim();
  if (!title || !prompt) return notice("Enter both a shot title and shot prompt.", true);
  const ownerId = currentUser.id;
  const projectId = currentProject.id;
  const characterId = $("shot-character").value || null;
  if (characterId && !charactersCache.some((character) => character.id === characterId)) {
    return notice("Choose a character from the selected project.", true);
  }
  const order = shotsCache.length ? Math.max(...shotsCache.map((shot) => shot.shot_order)) + 1 : 0;
  const button = $("add-shot");
  button.disabled = true;
  try {
    const { error } = await supabase.from("shots").insert({
      owner_id: ownerId,
      project_id: projectId,
      character_id: characterId,
      shot_order: order,
      prompt,
      shot_data: { title }
    });
    if (error) throw error;
    $("shot-title").value = "";
    $("shot-prompt").value = "";
    if (currentProject?.id === projectId) await loadShots();
    notice("Shot added to the project plan.");
  } catch (error) {
    notice(error.message || "Shot could not be added.", true);
  } finally { button.disabled = false; }
};

$("generate-all-shots").onclick = async () => {
  if (!currentProject) return notice("Create or select a project first.", true);
  if (!shotsCache.length) return notice("Add at least one planned shot first.", true);
  const projectId = currentProject.id;
  const ready = shotsCache.filter((shot) => (shot.prompt || "").trim().length > 0);
  const characterSnapshot = [...charactersCache];
  if (!ready.length) return notice("No planned shots have prompts.", true);
  const accepted = window.confirm(
    "Submit " + ready.length + " separate video generations to Agnes Video 2.5 Flash? Each shot is a separate provider task and may consume quota or incur charges. Compatible completed clips can later be assembled locally on this device."
  );
  if (!accepted) return;
  const button = $("generate-all-shots");
  button.disabled = true;
  let submitted = 0;
  const failures = [];
  try {
    for (const shot of ready) {
      const character = characterSnapshot.find((item) => item.id === shot.character_id);
      const paths = character
        ? (character.reference_asset_paths || (character.reference_asset_path ? [character.reference_asset_path] : []))
        : [];
      const mode = paths.length ? "reference" : "text";
      notice("Submitting shot " + (submitted + failures.length + 1) + " of " + ready.length + ": " + (shot.shot_data?.title || "Shot"));
      const { data, error } = await supabase.functions.invoke("northstar-agnes-video", {
        body: {
          action: "create",
          confirm_external_generation: true,
          project_id: projectId,
          shot_id: shot.id,
          prompt: shot.prompt,
          seconds: 8,
          mode,
          aspect_ratio: "16:9",
          reference_paths: mode === "reference" ? paths.slice(0, 5) : []
        }
      });
      if (error || data?.error) {
        failures.push((shot.shot_data?.title || shot.id) + ": " + (data?.error || error.message));
      } else {
        submitted += 1;
      }
    }
    await loadJobs();
    if (failures.length) {
      notice("Submitted " + submitted + " of " + ready.length + " shots. Failures:\n" + failures.join("\n"), true);
    } else {
      notice("Submitted all " + submitted + " shot jobs. Check Generation Jobs for their progress.");
    }
  } catch (e) {
    notice("Submitted " + submitted + " shots before stopping: " + (e.message || "Unexpected error"), true);
    await loadJobs();
  } finally {
    button.disabled = false;
  }
};
window.northstarRefreshAgnesStatus = refreshAgnesStatus;
$("refresh-agnes-status").addEventListener("click", refreshAgnesStatus);
$("generate").onclick = async () => {
  if (!currentProject) {
    if (!currentUser) return notice("Please sign in first.", true);
    const ownerId = currentUser.id;
    try {
      const { data: project, error } = await supabase.from("projects").insert({
        owner_id: ownerId,
        title: "Northstar Free Video Test",
        description: "One-time five-second Agnes Video 2.5 Flash validation clip.",
        project_data: { purpose: "initial_free_video_test" }
      }).select("id,title,description,project_data,updated_at").single();
      if (error) throw error;
      if (currentUser?.id !== ownerId) return;
      projectsCache.unshift(project);
      selectProject(project);
    } catch (error) {
      return notice(error.message || "Could not create the test project.", true);
    }
  }
  const shotId = $("generation-shot").value || null;
  const shot = shotsCache.find((item) => item.id === shotId);
  const prompt = $("prompt").value.trim() || shot?.prompt || "";
  if (!prompt) return notice("Enter a video prompt or select a planned shot.", true);
  const mode = $("mode").value;
  const characterId = $("generation-character").value || shot?.character_id || "";
  const character = charactersCache.find((item) => item.id === characterId);
  const referencePaths = character
    ? (character.reference_asset_paths || (character.reference_asset_path ? [character.reference_asset_path] : []))
    : [];
  if (mode === "reference" && referencePaths.length === 0) {
    return notice("Choose a character that has private reference images uploaded.", true);
  }
  if (mode === "text" && referencePaths.length) {
    // Text-only mode intentionally does not send the selected reference images.
  }
  const seconds = Number($("seconds").value);
  const ratio = $("ratio").value;
  const accepted = window.confirm("This submits one 5-second, 720p test to Agnes Video 2.5 Flash using your confirmed $0 allowance. No paid generation is authorized. Continue?");
  if (!accepted) return;
  const button = $("generate");
  button.disabled = true;
  try {
    const data = await submitAgnesWithBackoff({
      action: "create", confirm_external_generation: true,
      project_id: currentProject.id, shot_id: shotId, prompt, seconds, mode,
      aspect_ratio: ratio, reference_paths: mode === "reference" ? referencePaths.slice(0, 5) : []
    }, (message) => notice(message));
    if (data?.status === "failed" || data?.error) {
      const messages = {
        AGNES_HTTP_503: "Agnes's free video queue remained full after four submissions and waits of up to two minutes. No video task was created; the failed attempts are saved for diagnostics. You can try again later.",
        AGNES_HTTP_502: "Agnes gateway returned 502. Northstar did not replay this ambiguous response to avoid duplicate video tasks.",
        AGNES_HTTP_429: "Agnes returned a rate-limit response. Northstar did not automatically replay it.",
        AGNES_MISSING_VIDEO_ID: "Agnes responded without a video task ID. No completed video was created.",
        AGNES_RETRY_LIMIT_REACHED: "Agnes rejected all four provider submissions: one initial request plus three retries, with waits of 30, 60 and 120 seconds. No video task ID was returned, so no video was created. Each rejected submission is listed in Generation Jobs."
      };
      const messageKey = Object.keys(messages).find((key) => data.error === key || data.error.startsWith(key + "_")) || "";
      notice((messages[messageKey] || ("Agnes could not start the video: " + data.error)) + (data.provider_attempts ? " Provider submissions attempted: " + data.provider_attempts + "." : "") + (data.job_id ? " Failed attempt saved for diagnostics." : ""), true);
      await loadJobs();
      return;
    }
    notice("Generation submitted. Job ID: " + data.job_id);
    await loadJobs();
  } catch (e) {
    notice(e.message || "Video request failed. Check the generation jobs list before retrying.", true);
  } finally { button.disabled = false; }
};

async function submitAgnesWithBackoff(payload, onWait) {
  const waits = [30000, 60000, 120000];
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const { data, error } = await supabase.functions.invoke("northstar-agnes-video", { body: payload });
    if (error) throw error; // Transport failures are ambiguous: never submit them again automatically.
    if (data?.status === "failed" && data.retryable === true && data.error === "AGNES_HTTP_503") {
      if (attempt >= waits.length) {
        return { ...data, error: "AGNES_RETRY_LIMIT_REACHED", provider_attempts: attempt + 1 };
      }
      const providerDelay = Math.max(0, Number(data.retry_after_seconds || 0)) * 1000;
      const waitMs = Math.min(120000, Math.max(waits[attempt], providerDelay));
      const deadline = Date.now() + waitMs;
      while (Date.now() < deadline) {
        const secondsLeft = Math.max(1, Math.ceil((deadline - Date.now()) / 1000));
        onWait("Agnes queue is full. Retrying in " + secondsLeft + " seconds (attempt " + (attempt + 2) + " of 4). Keep this page open.");
        await new Promise((resolve) => setTimeout(resolve, Math.min(1000, deadline - Date.now())));
      }
      continue;
    }
    return data?.status === "failed" ? { ...data, provider_attempts: attempt + 1 } : data;
  }
  return { status: "failed", error: "AGNES_RETRY_LIMIT_REACHED", retryable: false, provider_attempts: 4 };
}

function clearPrivateWorkspace() {
  authGeneration += 1;
  if (statusController) statusController.abort();
  statusController = null;
  loadedUserId = null;
  workspaceLoadFor = null;
  workspaceLoadPromise = null;
  projectSelectionGeneration += 1;
  currentProject = null;
  selectedShot = null;
  projectsCache = [];
  generationJobsCache = [];
  charactersCache = [];
  shotsCache = [];
  selectedAssemblyJobs.clear();
  $("password").value = "";
  $("title").value = "";
  $("description").value = "";
  $("projectdata").value = "{}";
  $("character-name").value = "";
  $("character-profile").value = "";
  $("character-files").value = "";
  $("shot-title").value = "";
  $("shot-prompt").value = "";
  $("prompt").value = "";
  $("shot-character").value = "";
  $("generation-character").value = "";
  $("generation-shot").value = "";
  $("projects").replaceChildren();
  $("characters").textContent = "Sign in to view private characters.";
  $("shots").textContent = "Sign in to view private shots.";
  $("jobs").textContent = "Sign in to view private generation jobs.";
  $("assembly-status").textContent = "";
  $("assemble-film").disabled = true;
  $("agnes-status").textContent = "Sign in to check private API configuration.";
  $("agnes-status").dataset.ready = "unknown";
  showWorkspace(null);
}
async function handleAuthSession(session) {
  const user = session?.user || null;
  if (!user) {
    if (currentUser || loadedUserId) clearPrivateWorkspace();
    else showWorkspace(null);
    return;
  }
  if (currentUser && currentUser.id !== user.id) clearPrivateWorkspace();
  showWorkspace(user);
  if (loadedUserId === user.id) return;
  if (workspaceLoadFor === user.id && workspaceLoadPromise) return workspaceLoadPromise;
  const generation = ++authGeneration;
  workspaceLoadFor = user.id;
  const task = (async () => {
    try {
      await loadProjects();
      if (authGeneration === generation && currentUser?.id === user.id) {
        loadedUserId = user.id;
        refreshAgnesStatus();
      }
    } catch (error) {
      if (authGeneration === generation) notice(error.message || "Workspace could not be loaded.", true);
      if (authGeneration === generation) loadedUserId = null;
    }
  })();
  workspaceLoadPromise = task;
  try { await task; }
  finally {
    if (workspaceLoadFor === user.id && workspaceLoadPromise === task) {
      workspaceLoadFor = null;
      workspaceLoadPromise = null;
    }
  }
}
// Supabase warns against awaiting Supabase work inside this callback: defer it
// until after the auth lock has been released to avoid a session deadlock.
supabase.auth.onAuthStateChange((_event, session) => {
  queueMicrotask(() => { void handleAuthSession(session); });
});
const { data: sessionData, error: initialSessionError } = await supabase.auth.getSession();
if (initialSessionError) {
  showWorkspace(null);
  notice("Could not restore your sign-in session. Please sign in again.", true);
} else {
  await handleAuthSession(sessionData.session);
}

if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
