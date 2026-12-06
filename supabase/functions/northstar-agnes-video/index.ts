import { createClient } from "npm:@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Content-Type": "application/json",
};

function reply(status: number, body: Record<string, unknown>) {
  return new Response(JSON.stringify(body), { status, headers: corsHeaders });
}

function env(name: string): string {
  return Deno.env.get(name) ?? "";
}

// The workspace owner explicitly confirmed Agnes is free for this account,
// the provider terms were reviewed, and the intended use is commercially permitted.
// Keep this approval scoped to the authenticated owner; never infer it from public UI input.
const NORTHSTAR_OWNER_USER_ID = "2e65e569-1b9c-49f1-9fcd-250432c03ec5";
function ownerHasConfirmedAgnesUse(userId: string): boolean {
  return userId === NORTHSTAR_OWNER_USER_ID;
}
function assertAgnesEnabled(userId: string) {
  if (!env("AGNES_API_KEY")) throw new Error("AGNES_NOT_CONFIGURED");
  if (!ownerHasConfirmedAgnesUse(userId)) throw new Error("AGNES_OWNER_APPROVAL_REQUIRED");
}

function getAgnesBase() {
  const base = (env("AGNES_BASE_URL") || "https://apihub.agnes-ai.com/v1").replace(/\/$/, "");
  if (!["https://apihub.agnes-ai.com/v1", "https://apihub.agnes-ai.cn/v1"].includes(base)) {
    throw new Error("AGNES_BASE_URL_INVALID");
  }
  return base;
}
class AgnesHttpError extends Error {
  status: number;
  retryAfterSeconds: number;
  constructor(status: number, retryAfterSeconds: number) {
    super("AGNES_HTTP_" + status);
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}
async function agnesRequest(path: string, method = "GET", payload?: Record<string, unknown>) {
  // One provider submission per Edge Function call. Long queue waits happen in
  // the browser between calls so the Free-plan 150s request ceiling is respected.
  // Never retry timeouts or ambiguous transport failures: a task may have been accepted.
  const response = await fetch(getAgnesBase() + path, {
    method,
    headers: {
      "Authorization": "Bearer " + env("AGNES_API_KEY"),
      "Accept": "application/json",
      ...(payload ? { "Content-Type": "application/json" } : {}),
    },
    body: payload ? JSON.stringify(payload) : undefined,
    redirect: "error",
    signal: AbortSignal.timeout(20000),
  });
  if (response.ok) {
    const data = await response.json();
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("AGNES_BAD_RESPONSE");
    return { ...data as Record<string, unknown>, northstar_attempts: 1 };
  }
  const status = response.status;
  const retryAfterValue = Number(response.headers.get("retry-after") ?? "");
  const retryAfterSeconds = Number.isFinite(retryAfterValue) && retryAfterValue > 0
    ? Math.min(120, Math.ceil(retryAfterValue))
    : 0;
  await response.body?.cancel();
  throw new AgnesHttpError(status, retryAfterSeconds);
}
async function agnesPoll(videoId: string, modelName: string) {
  const origin = new URL(getAgnesBase()).origin;
  const url = new URL("/agnesapi", origin);
  url.searchParams.set("video_id", videoId);
  url.searchParams.set("model_name", modelName);
  const response = await fetch(url, {
    method: "GET",
    headers: { "Authorization": "Bearer " + env("AGNES_API_KEY"), "Accept": "application/json" },
    redirect: "error",
  });
  if (!response.ok) throw new Error("AGNES_HTTP_" + response.status);
  const data = await response.json();
  if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("AGNES_BAD_RESPONSE");
  return data as Record<string, unknown>;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
  if (req.method !== "POST") return reply(405, { error: "METHOD_NOT_ALLOWED" });

  const authHeader = req.headers.get("Authorization") ?? "";
  if (!authHeader.startsWith("Bearer ")) return reply(401, { error: "AUTH_REQUIRED" });
  const supabaseUrl = env("SUPABASE_URL");
  const anonKey = env("SUPABASE_ANON_KEY") || env("SUPABASE_PUBLISHABLE_KEY");
  if (!supabaseUrl || !anonKey) return reply(503, { error: "AUTH_SERVICE_NOT_CONFIGURED" });

  const supabase = createClient(supabaseUrl, anonKey, {
    global: { headers: { Authorization: authHeader } },
    auth: { persistSession: false, autoRefreshToken: false },
  });
  const token = authHeader.slice("Bearer ".length);
  const { data: userData, error: userError } = await supabase.auth.getUser(token);
  if (userError || !userData.user) return reply(401, { error: "INVALID_SESSION" });
  const userId = userData.user.id;

  let input: Record<string, unknown>;
  try {
    input = await req.json();
    if (!input || typeof input !== "object" || Array.isArray(input)) return reply(400, { error: "INVALID_JSON" });
  } catch {
    return reply(400, { error: "INVALID_JSON" });
  }

  try {
    const action = input.action;

    // Read-only readiness check: never requires generation consent and never contacts Agnes.
    if (action === "status") {
      const checks = {
        api_key_configured: Boolean(env("AGNES_API_KEY")),
        generation_enabled: ownerHasConfirmedAgnesUse(userId),
        terms_reviewed: ownerHasConfirmedAgnesUse(userId),
        commercial_use_confirmed: ownerHasConfirmedAgnesUse(userId),
        zero_cost_confirmed: ownerHasConfirmedAgnesUse(userId),
      };
      const ready = Object.values(checks).every(Boolean);
      return reply(200, {
        ready,
        checks,
        message: ready
          ? "Server settings are present. Provider quota and live generation are not verified."
          : "One or more private Agnes settings are missing. No generation request was sent.",
      });
    }

    // Read-only provider authentication probe. GET /models does not submit a generation task.
    if (action === "test_connection") {
      const configured = Boolean(env("AGNES_API_KEY"));
      const checks = {
        api_key_configured: configured,
        generation_enabled: ownerHasConfirmedAgnesUse(userId),
        terms_reviewed: ownerHasConfirmedAgnesUse(userId),
        zero_cost_confirmed: ownerHasConfirmedAgnesUse(userId),
        commercial_use_confirmed: ownerHasConfirmedAgnesUse(userId),
      };
      if (!configured) {
        return reply(200, { ready: false, checks, provider_connection: "not_configured",
          message: "No Agnes API key is configured. No provider request was sent." });
      }
      try {
        const probe = await fetch(getAgnesBase() + "/models", {
          method: "GET",
          headers: { "Authorization": "Bearer " + env("AGNES_API_KEY"), "Accept": "application/json" },
          redirect: "error",
          signal: AbortSignal.timeout(10000),
        });
        if (probe.status === 401 || probe.status === 403) {
          await probe.body?.cancel();
          return reply(200, { ready: false, checks, provider_connection: "invalid_credentials",
            provider_http_status: probe.status,
            message: "Agnes rejected the configured API key. No generation request was sent." });
        }
        if (!probe.ok) {
          await probe.body?.cancel();
          return reply(200, { ready: false, checks, provider_connection: "unverified",
            provider_http_status: probe.status,
            message: "Agnes did not provide a successful read-only model-list response. This does not prove the key is invalid; no generation request was sent." });
        }
        const catalog = await probe.json();
        const entries = Array.isArray(catalog?.data) ? catalog.data :
          Array.isArray(catalog?.models) ? catalog.models : [];
        const ids = entries.map((entry: Record<string, unknown>) => String(entry.id ?? entry.name ?? ""));
        const videoModelListed = ids.some((id: string) => /agnes-video-2\.5(-flash)?/i.test(id));
        const ready = Object.values(checks).every(Boolean) && videoModelListed;
        return reply(200, { ready, checks, provider_connection: "authenticated",
          video_model_listed: videoModelListed,
          message: videoModelListed
            ? "Agnes accepted the API key and listed the video model. The workspace owner confirmed the $0 allowance, provider terms, and commercial-use permission. The first live video test has not yet run."
            : "Agnes accepted the API key, but the expected video model was not confirmed in the returned model list. Free quota and generation remain unverified." });
      } catch (error) {
        return reply(200, { ready: false, checks, provider_connection: "unreachable",
          message: error instanceof Error && error.name === "TimeoutError"
            ? "Agnes read-only connection check timed out. No generation request was sent."
            : "Agnes read-only connection check failed. No generation request was sent." });
      }
    }

    if (action === "create") {
      if (input.confirm_external_generation !== true) return reply(400, { error: "EXPLICIT_CONFIRMATION_REQUIRED" });
      assertAgnesEnabled(userId);
      // First live validation is deliberately limited to one 5-second test per owner.
      const { data: priorTest, error: priorTestError } = await supabase.from("generation_jobs")
        .select("id").eq("owner_id", userId).eq("provider", "agnes").neq("status", "failed").limit(1).maybeSingle();
      if (priorTestError) return reply(503, { error: "TEST_LIMIT_CHECK_FAILED" });
      if (priorTest) return reply(409, { error: "INITIAL_TEST_ALREADY_SUBMITTED" });
      const projectId = String(input.project_id ?? "");
      const prompt = String(input.prompt ?? "").trim();
      const seconds = Number(input.seconds ?? 8);
      const mode = String(input.mode ?? "text");
      const aspectRatio = String(input.aspect_ratio ?? "16:9");
      const referencePaths = Array.isArray(input.reference_paths) ? input.reference_paths : [];
      const shotId = input.shot_id ? String(input.shot_id) : null;

      if (!/^[0-9a-f-]{36}$/i.test(projectId)) return reply(400, { error: "INVALID_PROJECT_ID" });
      if (!prompt || prompt.length > 10000) return reply(400, { error: "INVALID_PROMPT" });
      if (seconds !== 5) return reply(400, { error: "INITIAL_TEST_MUST_BE_5_SECONDS" });
      if (!["text", "reference", "keyframe"].includes(mode)) return reply(400, { error: "INVALID_MODE" });
      if (!["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"].includes(aspectRatio)) return reply(400, { error: "INVALID_ASPECT_RATIO" });
      if (referencePaths.length > 5 || referencePaths.some((v) =>
        typeof v !== "string" ||
        !v.startsWith(userId + "/" + projectId + "/") ||
        v.includes("..") ||
        v.includes("\\")
      )) return reply(400, { error: "INVALID_REFERENCE_PATHS" });
      if (mode === "reference" && referencePaths.length === 0) return reply(400, { error: "REFERENCE_IMAGES_REQUIRED" });
      if (mode === "text" && referencePaths.length !== 0) return reply(400, { error: "TEXT_MODE_CANNOT_INCLUDE_IMAGES" });
      if (mode === "keyframe") return reply(400, { error: "KEYFRAME_MODE_NOT_ENABLED_IN_HOSTED_PREVIEW" });

      const { data: job, error: insertError } = await supabase.from("generation_jobs").insert({
        owner_id: userId,
        project_id: projectId,
        shot_id: shotId,
        provider: "agnes",
        model: "agnes-video-2.5-flash",
        status: "awaiting_approval",
        request_data: { prompt, seconds, mode, aspect_ratio: aspectRatio, reference_paths: referencePaths, initial_test: true },
      }).select("id").single();
      if (insertError || !job) return reply(400, { error: "JOB_CREATE_FAILED" });

      try {
        const payload: Record<string, unknown> = {
          model: "agnes-video-2.5-flash",
          prompt,
          seconds: String(seconds),
          mode,
          size: "720P",
          aspect_ratio: aspectRatio,
          n: 1,
        };
        if (mode === "reference") {
          const signedImages: string[] = [];
          for (const path of referencePaths) {
            const { data: signed, error: signError } = await supabase.storage
              .from("northstar-references").createSignedUrl(path, 7200);
            if (signError || !signed?.signedUrl) throw new Error("REFERENCE_SIGNING_FAILED");
            signedImages.push(signed.signedUrl);
          }
          payload.images = signedImages;
        }
        const created = await agnesRequest("/videos", "POST", payload);
        const videoId = created.video_id || created.task_id || created.id;
        if (typeof videoId !== "string" || !videoId) throw new Error("AGNES_MISSING_VIDEO_ID");

        const { error: updateError } = await supabase.from("generation_jobs").update({
          provider_job_id: videoId,
          status: "submitted",
          result_data: { provider_status: created.status ?? "submitted" },
        }).eq("id", job.id).eq("owner_id", userId);
        if (updateError) return reply(500, { error: "JOB_PERSISTENCE_FAILED", job_id: job.id });
        return reply(200, { job_id: job.id, video_id: videoId, status: "submitted", model: "agnes-video-2.5-flash", provider_attempts: Number(created.northstar_attempts ?? 1) });
      } catch (error) {
        const code = error instanceof Error ? error.message : "AGNES_REQUEST_FAILED";
        await supabase.from("generation_jobs").update({ status: "failed", error_code: code }).eq("id", job.id).eq("owner_id", userId);
        const providerError = error instanceof AgnesHttpError ? error : null;
        // Only an explicit 503 rejection is retried. Network errors, timeouts,
        // 502 and 429 are not replayed because acceptance may be ambiguous.
        const retryable = providerError?.status === 503;
        return reply(200, {
          status: "failed",
          error: code,
          retryable,
          provider_attempts: 1,
          retry_after_seconds: providerError?.retryAfterSeconds ?? 0,
          job_id: job.id,
        });
      }
    }

    if (action === "download") {
      const jobId = String(input.job_id ?? "");
      if (!/^[0-9a-f-]{36}$/i.test(jobId)) return reply(400, { error: "INVALID_JOB_ID" });
      const { data: job, error: jobError } = await supabase.from("generation_jobs")
        .select("id, status, result_data").eq("id", jobId).eq("owner_id", userId).single();
      if (jobError || !job || job.status !== "completed") return reply(404, { error: "COMPLETED_JOB_NOT_FOUND" });
      const rawUrl = (job.result_data as Record<string, unknown> | null)?.url;
      if (typeof rawUrl !== "string" || rawUrl.length > 4096) return reply(422, { error: "VIDEO_URL_UNAVAILABLE" });
      let parsed: URL;
      try { parsed = new URL(rawUrl); } catch { return reply(422, { error: "INVALID_PROVIDER_URL" }); }
      const host = parsed.hostname.toLowerCase();
      if (parsed.protocol !== "https:" || !(host.endsWith(".agnes-ai.space") || host.endsWith(".agnes-ai.cn")) || parsed.username || parsed.password || (parsed.port && parsed.port !== "443") || !parsed.pathname.toLowerCase().endsWith(".mp4")) return reply(422, { error: "PROVIDER_URL_NOT_ALLOWED" });
      const upstream = await fetch(parsed.toString(), { headers: { Accept: "video/mp4" }, redirect: "manual" });
      if (!upstream.ok || !upstream.body) return reply(502, { error: "PROVIDER_DOWNLOAD_FAILED" });
      const ct = (upstream.headers.get("content-type") ?? "").toLowerCase();
      const length = Number(upstream.headers.get("content-length") ?? "0");
      if ((ct && !ct.includes("video/mp4") && !ct.includes("application/octet-stream")) || length > 500 * 1024 * 1024) { await upstream.body.cancel(); return reply(413, { error: "INVALID_OR_OVERSIZED_VIDEO" }); }
      let seen = 0; let prefix = new Uint8Array(0); let verified = false;
      const limited = upstream.body.pipeThrough(new TransformStream({
        transform(chunk, controller) {
          seen += chunk.byteLength;
          if (seen > 500 * 1024 * 1024) throw new Error("VIDEO_TOO_LARGE");
          if (!verified) {
            const combined = new Uint8Array(prefix.length + chunk.length); combined.set(prefix); combined.set(chunk, prefix.length); prefix = combined;
            if (prefix.length >= 8) {
              if (String.fromCharCode(...prefix.slice(4, 8)) !== "ftyp") throw new Error("INVALID_MP4_SIGNATURE");
              verified = true; controller.enqueue(prefix); prefix = new Uint8Array(0);
            }
          } else controller.enqueue(chunk);
        },
        flush() { if (!verified) throw new Error("INVALID_MP4_SIGNATURE"); }
      }));
      return new Response(limited, { status: 200, headers: { "Content-Type": "video/mp4", "Content-Disposition": "attachment; filename=northstar-" + jobId + ".mp4", "Cache-Control": "private, no-store, max-age=0", "X-Content-Type-Options": "nosniff" } });
    }
    if (action === "poll") {
      const jobId = String(input.job_id ?? "");
      if (!/^[0-9a-f-]{36}$/i.test(jobId)) return reply(400, { error: "INVALID_JOB_ID" });
      const { data: job, error: jobError } = await supabase.from("generation_jobs")
        .select("id, provider_job_id, status, result_data")
        .eq("id", jobId).eq("owner_id", userId).single();
      if (jobError || !job || !job.provider_job_id) return reply(404, { error: "JOB_NOT_FOUND" });
      if (job.status === "completed") return reply(200, { job_id: job.id, status: "completed", result: job.result_data });
      if (!env("AGNES_API_KEY")) return reply(503, { error: "AGNES_NOT_CONFIGURED" });
      // Polling an already-submitted job is not a new generation request; do not
      // block it if the free-trial or generation safety switches later change.
      const polled = await agnesPoll(job.provider_job_id, "agnes-video-2.5-flash");
      const status = String(polled.status ?? "processing").toLowerCase();
      const metadata = polled.metadata && typeof polled.metadata === "object"
        ? polled.metadata as Record<string, unknown>
        : {};
      const resultUrl = polled.url ?? polled.video_url ?? metadata.url ?? null;
      const providerError = typeof polled.error === "string" ? polled.error.slice(0, 500) : null;
      const providerCompleted = status === "success" || status === "finished" || status === "completed";
      const missingResultUrl = providerCompleted && (typeof resultUrl !== "string" || !resultUrl);
      const normalized = missingResultUrl || status === "failed" || status === "error" ? "failed" :
        providerCompleted ? "completed" :
        status === "queued" ? "queued" : "processing";
      const result = {
        provider_status: status,
        progress: polled.progress ?? null,
        url: typeof resultUrl === "string" ? resultUrl : null,
        ...(providerError ? { provider_error: providerError } : {}),
      };
      const { error: updateError } = await supabase.from("generation_jobs").update({
        status: normalized,
        result_data: result,
        error_code: missingResultUrl ? "AGNES_COMPLETED_WITHOUT_VIDEO_URL" :
          normalized === "failed" ? "AGNES_GENERATION_FAILED" : null,
      }).eq("id", job.id).eq("owner_id", userId);
      if (updateError) return reply(500, { error: "JOB_UPDATE_FAILED" });
      return reply(200, { job_id: job.id, status: normalized, result });
    }

    return reply(400, { error: "UNKNOWN_ACTION" });
  } catch (error) {
    const code = error instanceof Error ? error.message : "INTERNAL_ERROR";
    const status = code === "AGNES_NOT_CONFIGURED" || code.startsWith("AGNES_") ? 503 : 400;
    return reply(status, { error: code });
  }
});
