import { clearAuthSession, getAuthToken } from "@/lib/storage";
import type {
  AuthResponse,
  AuthUser,
  CareerAnalysisResponse,
  DeleteDocumentResponse,
  DocumentDownloadResponse,
  DocumentListResponse,
  HealthResponse,
  NexusAskRequest,
  NexusAskResponse,
  NexusHistoryResponse,
  ProgressStatus,
  RoadmapListResponse,
  RoadmapRequest,
  StructuredRoadmap,
  ThreadListResponse,
  ThreadSummary,
  UploadDocumentResponse,
  UploadedDocumentRecord,
  UserProgress
} from "@/lib/types";

const DEFAULT_TIMEOUT_MS = 65000;
const HEALTH_TIMEOUT_MS = 60000;
const AI_TIMEOUT_MS = 95000;
const COLD_START_RETRY_DELAY_MS = 2500;

export class ApiError extends Error {
  readonly status: number;
  readonly details: unknown;

  constructor(message: string, status: number, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

export function getApiBaseUrl(): string {
  const raw =
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000";
  return raw.trim().replace(/\/+$/, "");
}

function createUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${getApiBaseUrl()}${normalizedPath}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function sanitizeDetailText(detail: string): string {
  const trimmed = detail.trim();
  if (!trimmed) {
    return "";
  }
  // Never surface raw Python tracebacks or HTML error pages in UI alerts
  if (
    trimmed.includes("Traceback (most recent call last)") ||
    trimmed.startsWith("<!DOCTYPE") ||
    trimmed.startsWith("<html")
  ) {
    return "";
  }
  return trimmed;
}

function formatValidationErrors(detail: unknown[]): string | null {
  const parts: string[] = [];
  for (const item of detail) {
    if (!isRecord(item) || typeof item.msg !== "string") {
      continue;
    }
    const loc = Array.isArray(item.loc)
      ? item.loc
          .filter((segment) => segment !== "body" && segment !== "query")
          .map(String)
          .join(".")
      : "";
    parts.push(loc ? `${loc}: ${item.msg}` : item.msg);
  }
  return parts.length > 0 ? parts.join("; ") : null;
}

function formatHttpError(status: number, payload: unknown): string {
  let backendDetail = "";

  if (isRecord(payload)) {
    if (typeof payload.detail === "string") {
      backendDetail = sanitizeDetailText(payload.detail);
    } else if (Array.isArray(payload.detail)) {
      const formatted = formatValidationErrors(payload.detail);
      if (formatted) {
        backendDetail = formatted;
      }
    } else if (typeof payload.message === "string") {
      backendDetail = sanitizeDetailText(payload.message);
    }
  }

  switch (status) {
    case 400:
      return backendDetail || "Invalid request. Please check your input and try again.";
    case 401:
      return backendDetail || "Your session has expired or credentials are invalid. Please sign in again.";
    case 403:
      return backendDetail || "Access denied. You do not have permission to perform this action.";
    case 404:
      return backendDetail || "The requested resource was not found.";
    case 408:
      return "The request timed out while waiting for the backend (Render may be waking up from sleep). Please try again.";
    case 409:
      return backendDetail || "This item conflicts with an existing record.";
    case 413:
      return backendDetail || "The uploaded file is too large. Please upload a smaller file.";
    case 422:
      return backendDetail ? `Validation error: ${backendDetail}` : "Please check the submitted fields and try again.";
    case 429:
      return backendDetail || "Too many requests right now. Please wait a moment and try again.";
    case 500:
      return "An unexpected server error occurred. Please try again shortly.";
    case 502:
    case 503:
    case 504:
      return (
        backendDetail ||
        "The NEXUS AI backend is starting up or temporarily unavailable. Please wait a few seconds and try again."
      );
    default:
      return backendDetail || "Something went wrong while communicating with the NEXUS AI backend.";
  }
}

async function parseResponse<T>(response: Response, allowUnauthorizedClear = true): Promise<T> {
  const text = await response.text();
  let payload: unknown = null;

  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = text;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && allowUnauthorizedClear) {
      clearAuthSession();
    }

    throw new ApiError(formatHttpError(response.status, payload), response.status, payload);
  }

  return payload as T;
}

function assertObjectResponse<T>(payload: unknown, endpoint: string): T {
  if (!isRecord(payload)) {
    throw new ApiError(
      `Unexpected response format from ${endpoint}. Please verify backend availability.`,
      502,
      payload
    );
  }
  return payload as T;
}

function delay(ms: number) {
  return new Promise((resolve) => globalThis.setTimeout(resolve, ms));
}

async function executeFetch<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number; skipAuthClear?: boolean }
): Promise<T> {
  const controller = new AbortController();
  const timeoutMs = init?.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

  const token = getAuthToken();
  const authHeader: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};

  try {
    const response = await fetch(createUrl(path), {
      ...init,
      signal: init?.signal ?? controller.signal,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...authHeader,
        ...(init?.headers ?? {})
      }
    });

    return await parseResponse<T>(response, !init?.skipAuthClear);
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }

    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(
        "Request timed out while waiting for NEXUS AI backend (Render Free cold starts can take up to 60s).",
        408
      );
    }

    throw new ApiError(
      "Unable to reach the NEXUS AI backend. Please verify the service is awake and CORS/API URL settings are configured.",
      0
    );
  } finally {
    globalThis.clearTimeout(timeoutId);
  }
}

async function request<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number; skipAuthClear?: boolean }
): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const isIdempotentGet = method === "GET" && !init?.signal;

  try {
    return await executeFetch<T>(path, init);
  } catch (error) {
    const transient =
      error instanceof ApiError &&
      (error.status === 0 || error.status === 502 || error.status === 503 || error.status === 504);

    if (isIdempotentGet && transient) {
      await delay(COLD_START_RETRY_DELAY_MS);
      return executeFetch<T>(path, init);
    }

    throw error;
  }
}

export async function registerUser(payload: { email: string; password: string; full_name?: string }) {
  const data = await request<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthClear: true
  });
  const validated = assertObjectResponse<AuthResponse>(data, "/auth/register");
  if (typeof validated.access_token !== "string" || !isRecord(validated.user)) {
    throw new ApiError("Invalid registration response from server.", 502, data);
  }
  return validated;
}

export async function loginUser(payload: { email: string; password: string }) {
  const data = await request<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthClear: true
  });
  const validated = assertObjectResponse<AuthResponse>(data, "/auth/login");
  if (typeof validated.access_token !== "string" || !isRecord(validated.user)) {
    throw new ApiError("Invalid login response from server.", 502, data);
  }
  return validated;
}

export async function fetchCurrentUser() {
  const data = await request<AuthUser>("/auth/me", {
    method: "GET",
    timeoutMs: HEALTH_TIMEOUT_MS
  });
  const validated = assertObjectResponse<AuthUser>(data, "/auth/me");
  if (typeof validated.id !== "string" || typeof validated.email !== "string") {
    throw new ApiError("Invalid user profile payload from server.", 502, data);
  }
  return validated;
}

export async function askNexus(userId: string, message: string, threadId: string) {
  const body: NexusAskRequest = {
    user_id: userId,
    message,
    thread_id: threadId
  };

  const data = await request<NexusAskResponse>("/nexus/ask", {
    method: "POST",
    body: JSON.stringify(body),
    timeoutMs: AI_TIMEOUT_MS
  });
  const validated = assertObjectResponse<NexusAskResponse>(data, "/nexus/ask");
  if (typeof validated.result !== "string") {
    throw new ApiError("Assistant response was missing reply content.", 502, data);
  }
  return validated;
}

export async function listThreads(query?: string) {
  const qs = query?.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
  const data = await request<ThreadListResponse>(`/nexus/threads${qs}`, {
    method: "GET"
  });
  const validated = assertObjectResponse<ThreadListResponse>(data, "/nexus/threads");
  if (!Array.isArray(validated.threads)) {
    throw new ApiError("Invalid thread list payload from server.", 502, data);
  }
  return validated.threads;
}

export async function createThread(title?: string) {
  const data = await request<ThreadSummary>("/nexus/threads", {
    method: "POST",
    body: JSON.stringify({ title })
  });
  return assertObjectResponse<ThreadSummary>(data, "/nexus/threads");
}

export async function renameThread(
  userId: string,
  threadId: string,
  title?: string,
  options?: { is_pinned?: boolean; is_archived?: boolean }
) {
  const data = await request<ThreadSummary>(
    `/nexus/history/${encodeURIComponent(userId)}/${encodeURIComponent(threadId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({
        ...(title !== undefined ? { title } : {}),
        ...(options?.is_pinned !== undefined ? { is_pinned: options.is_pinned } : {}),
        ...(options?.is_archived !== undefined ? { is_archived: options.is_archived } : {})
      })
    }
  );
  return assertObjectResponse<ThreadSummary>(data, "/nexus/history");
}

export async function getNexusHistory(userId: string, threadId: string) {
  const data = await request<NexusHistoryResponse>(
    `/nexus/history/${encodeURIComponent(userId)}/${encodeURIComponent(threadId)}`,
    { method: "GET" }
  );
  const validated = assertObjectResponse<NexusHistoryResponse>(data, "/nexus/history");
  if (!Array.isArray(validated.messages)) {
    throw new ApiError("Invalid conversation history payload from server.", 502, data);
  }
  return validated;
}

export async function clearNexusHistory(userId: string, threadId: string) {
  return request<{ message: string; deleted: number }>(
    `/nexus/history/${encodeURIComponent(userId)}/${encodeURIComponent(threadId)}`,
    { method: "DELETE" }
  );
}

export async function generateStructuredRoadmap(payload: RoadmapRequest) {
  const data = await request<StructuredRoadmap>("/roadmap", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: AI_TIMEOUT_MS
  });
  const validated = assertObjectResponse<StructuredRoadmap>(data, "/roadmap");
  if (!Array.isArray(validated.phases) || !Array.isArray(validated.skill_gaps)) {
    throw new ApiError("Invalid roadmap structure received from server.", 502, data);
  }
  return validated;
}

export async function listRoadmaps() {
  const data = await request<RoadmapListResponse>("/roadmap", {
    method: "GET"
  });
  const validated = assertObjectResponse<RoadmapListResponse>(data, "/roadmap");
  if (!Array.isArray(validated.roadmaps)) {
    throw new ApiError("Invalid roadmap list payload from server.", 502, data);
  }
  return validated.roadmaps;
}

export async function toggleRoadmapMilestone(
  roadmapId: string,
  milestoneId: string,
  completed: boolean,
  syncToProgress = true
) {
  const data = await request<StructuredRoadmap>(
    `/roadmap/${encodeURIComponent(roadmapId)}/milestones/${encodeURIComponent(milestoneId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({
        completed,
        sync_to_progress: syncToProgress
      })
    }
  );
  return assertObjectResponse<StructuredRoadmap>(data, "/roadmap/milestones");
}

export async function deleteRoadmap(roadmapId: string) {
  return request<{ message: string; id: string }>(`/roadmap/${encodeURIComponent(roadmapId)}`, {
    method: "DELETE"
  });
}

export async function getProgress(userId: string) {
  const data = await request<UserProgress>(`/progress/${encodeURIComponent(userId)}`, {
    method: "GET"
  });
  const validated = assertObjectResponse<UserProgress>(data, "/progress");
  if (!Array.isArray(validated.skills) || !Array.isArray(validated.projects)) {
    throw new ApiError("Invalid progress payload received from server.", 502, data);
  }
  return validated;
}

export async function updateSkill(userId: string, skill: string, progress: number, status: ProgressStatus) {
  const params = new URLSearchParams({
    skill,
    progress: String(progress),
    status
  });

  const data = await request<UserProgress>(
    `/progress/${encodeURIComponent(userId)}/skill?${params.toString()}`,
    { method: "POST" }
  );
  return assertObjectResponse<UserProgress>(data, "/progress/skill");
}

export async function deleteSkill(userId: string, skill: string) {
  const params = new URLSearchParams({ skill });

  const data = await request<UserProgress>(
    `/progress/${encodeURIComponent(userId)}/skill?${params.toString()}`,
    { method: "DELETE" }
  );
  return assertObjectResponse<UserProgress>(data, "/progress/skill");
}

export async function updateProject(userId: string, project: string, progress: number, status: ProgressStatus) {
  const params = new URLSearchParams({
    project,
    progress: String(progress),
    status
  });

  const data = await request<UserProgress>(
    `/progress/${encodeURIComponent(userId)}/project?${params.toString()}`,
    { method: "POST" }
  );
  return assertObjectResponse<UserProgress>(data, "/progress/project");
}

export async function deleteProject(userId: string, project: string) {
  const params = new URLSearchParams({ project });

  const data = await request<UserProgress>(
    `/progress/${encodeURIComponent(userId)}/project?${params.toString()}`,
    { method: "DELETE" }
  );
  return assertObjectResponse<UserProgress>(data, "/progress/project");
}

export async function uploadDocument(userId: string, file: File) {
  const formData = new FormData();
  formData.append("file", file);

  const data = await request<UploadDocumentResponse>(
    `/documents/upload?user_id=${encodeURIComponent(userId)}`,
    {
      method: "POST",
      body: formData,
      timeoutMs: AI_TIMEOUT_MS
    }
  );
  const validated = assertObjectResponse<UploadDocumentResponse>(data, "/documents/upload");
  if (typeof validated.filename !== "string" || typeof validated.chunks !== "number") {
    throw new ApiError("Invalid upload confirmation payload from server.", 502, data);
  }
  return validated;
}

export async function listDocuments(userId: string): Promise<UploadedDocumentRecord[]> {
  const data = await request<DocumentListResponse>(`/documents/${encodeURIComponent(userId)}`, {
    method: "GET"
  });
  const validated = assertObjectResponse<DocumentListResponse>(data, "/documents");
  if (!Array.isArray(validated.documents)) {
    throw new ApiError("Invalid documents list payload from server.", 502, data);
  }

  return validated.documents.map((doc) => ({
    id: doc.id,
    userId: doc.user_id,
    filename: doc.filename,
    size: doc.size,
    chunks: doc.chunks,
    uploadedAt: doc.uploaded_at
  }));
}

export async function downloadDocument(userId: string, docId: string, fallbackFilename?: string) {
  const info = await request<DocumentDownloadResponse>(
    `/documents/${encodeURIComponent(userId)}/${encodeURIComponent(docId)}/download?mode=signed`,
    { method: "GET" }
  );

  if (info && typeof info.signed_url === "string" && info.signed_url) {
    window.open(info.signed_url, "_blank", "noopener,noreferrer");
    return;
  }

  // Fallback for storage backends without signed URLs: stream file with Bearer token
  const controller = new AbortController();
  const timeoutId = globalThis.setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);
  const token = getAuthToken();

  try {
    const response = await fetch(
      createUrl(
        `/documents/${encodeURIComponent(userId)}/${encodeURIComponent(docId)}/download?mode=stream`
      ),
      {
        method: "GET",
        signal: controller.signal,
        headers: token ? { Authorization: `Bearer ${token}` } : {}
      }
    );

    if (!response.ok) {
      await parseResponse(response);
      return;
    }

    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = info?.filename || fallbackFilename || "document";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    throw new ApiError("Unable to download document from backend.", 502);
  } finally {
    globalThis.clearTimeout(timeoutId);
  }
}

export async function deleteDocument(userId: string, docId: string) {
  return request<DeleteDocumentResponse>(
    `/documents/${encodeURIComponent(userId)}/${encodeURIComponent(docId)}`,
    { method: "DELETE" }
  );
}

export async function analyzeCareer(userId: string, jobDescription: string) {
  const data = await request<CareerAnalysisResponse>("/career/analyze", {
    method: "POST",
    body: JSON.stringify({
      user_id: userId,
      job_description: jobDescription
    }),
    timeoutMs: AI_TIMEOUT_MS
  });
  const validated = assertObjectResponse<CareerAnalysisResponse>(data, "/career/analyze");
  if (!isRecord(validated.result)) {
    throw new ApiError("Invalid career analysis payload from server.", 502, data);
  }
  return validated;
}

export async function checkApiHealth(): Promise<HealthResponse> {
  try {
    const data = await request<HealthResponse>("/health/ready", {
      method: "GET",
      timeoutMs: HEALTH_TIMEOUT_MS
    });
    return assertObjectResponse<HealthResponse>(data, "/health/ready");
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      const data = await request<HealthResponse>("/health", {
        method: "GET",
        timeoutMs: HEALTH_TIMEOUT_MS
      });
      return assertObjectResponse<HealthResponse>(data, "/health");
    }
    // Preserve 503 degraded health payload if backend returned valid JSON health status
    if (error instanceof ApiError && error.status === 503 && isRecord(error.details)) {
      const details = error.details as Partial<HealthResponse>;
      if (typeof details.status === "string" && typeof details.database === "string") {
        return details as HealthResponse;
      }
    }
    throw error;
  }
}
