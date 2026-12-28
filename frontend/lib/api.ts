import { clearAuthSession, getAuthToken } from "@/lib/storage";
import type {
  AuthResponse,
  AuthUser,
  CareerAnalysisResponse,
  DeleteDocumentResponse,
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

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const BROWSER_PROXY_BASE = "/api/backend";
const DEFAULT_TIMEOUT_MS = 45000;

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

function getBaseUrl() {
  return typeof window === "undefined" ? API_BASE_URL : BROWSER_PROXY_BASE;
}

function createUrl(path: string) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${getBaseUrl()}${normalizedPath}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function getErrorMessage(payload: unknown, fallback: string) {
  if (isRecord(payload)) {
    const detail = payload.detail;
    const message = payload.message;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail) && detail.length > 0 && isRecord(detail[0]) && typeof detail[0].msg === "string") {
      return detail[0].msg;
    }

    if (typeof message === "string") {
      return message;
    }
  }

  return fallback;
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

    throw new ApiError(
      getErrorMessage(payload, "Something went wrong. Please check that the NEXUS AI backend is running."),
      response.status,
      payload
    );
  }

  return payload as T;
}

async function request<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number; skipAuthClear?: boolean }
) {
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
      throw new ApiError("Request timed out while waiting for NEXUS AI backend.", 408);
    }

    throw new ApiError(
      "Unable to reach the NEXUS AI backend. Please verify the server is running.",
      0
    );
  } finally {
    globalThis.clearTimeout(timeoutId);
  }
}

export async function registerUser(payload: { email: string; password: string; full_name?: string }) {
  return request<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthClear: true
  });
}

export async function loginUser(payload: { email: string; password: string }) {
  return request<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuthClear: true
  });
}

export async function fetchCurrentUser() {
  return request<AuthUser>("/auth/me", {
    method: "GET",
    timeoutMs: 12000
  });
}

export async function askNexus(userId: string, message: string, threadId: string) {
  const body: NexusAskRequest = {
    user_id: userId,
    message,
    thread_id: threadId
  };

  return request<NexusAskResponse>("/nexus/ask", {
    method: "POST",
    body: JSON.stringify(body),
    timeoutMs: 90000
  });
}

export async function listThreads(query?: string) {
  const qs = query?.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
  const response = await request<ThreadListResponse>(`/nexus/threads${qs}`, {
    method: "GET"
  });
  return response.threads;
}

export async function createThread(title?: string) {
  return request<ThreadSummary>("/nexus/threads", {
    method: "POST",
    body: JSON.stringify({ title })
  });
}

export async function renameThread(
  userId: string,
  threadId: string,
  title?: string,
  options?: { is_pinned?: boolean; is_archived?: boolean }
) {
  return request<ThreadSummary>(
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
}

export async function getNexusHistory(userId: string, threadId: string) {
  return request<NexusHistoryResponse>(
    `/nexus/history/${encodeURIComponent(userId)}/${encodeURIComponent(threadId)}`,
    { method: "GET" }
  );
}

export async function clearNexusHistory(userId: string, threadId: string) {
  return request<{ message: string; deleted: number }>(
    `/nexus/history/${encodeURIComponent(userId)}/${encodeURIComponent(threadId)}`,
    { method: "DELETE" }
  );
}

export async function generateStructuredRoadmap(payload: RoadmapRequest) {
  return request<StructuredRoadmap>("/roadmap", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 90000
  });
}

export async function listRoadmaps() {
  const response = await request<RoadmapListResponse>("/roadmap", {
    method: "GET"
  });
  return response.roadmaps;
}

export async function toggleRoadmapMilestone(
  roadmapId: string,
  milestoneId: string,
  completed: boolean,
  syncToProgress = true
) {
  return request<StructuredRoadmap>(
    `/roadmap/${encodeURIComponent(roadmapId)}/milestones/${encodeURIComponent(milestoneId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({
        completed,
        sync_to_progress: syncToProgress
      })
    }
  );
}

export async function deleteRoadmap(roadmapId: string) {
  return request<{ message: string; id: string }>(`/roadmap/${encodeURIComponent(roadmapId)}`, {
    method: "DELETE"
  });
}

export async function getProgress(userId: string) {
  return request<UserProgress>(`/progress/${encodeURIComponent(userId)}`, {
    method: "GET"
  });
}

export async function updateSkill(userId: string, skill: string, progress: number, status: ProgressStatus) {
  const params = new URLSearchParams({
    skill,
    progress: String(progress),
    status
  });

  return request<UserProgress>(`/progress/${encodeURIComponent(userId)}/skill?${params.toString()}`, {
    method: "POST"
  });
}

export async function deleteSkill(userId: string, skill: string) {
  const params = new URLSearchParams({ skill });

  return request<UserProgress>(`/progress/${encodeURIComponent(userId)}/skill?${params.toString()}`, {
    method: "DELETE"
  });
}

export async function updateProject(userId: string, project: string, progress: number, status: ProgressStatus) {
  const params = new URLSearchParams({
    project,
    progress: String(progress),
    status
  });

  return request<UserProgress>(`/progress/${encodeURIComponent(userId)}/project?${params.toString()}`, {
    method: "POST"
  });
}

export async function deleteProject(userId: string, project: string) {
  const params = new URLSearchParams({ project });

  return request<UserProgress>(`/progress/${encodeURIComponent(userId)}/project?${params.toString()}`, {
    method: "DELETE"
  });
}

export async function uploadDocument(userId: string, file: File) {
  const formData = new FormData();
  formData.append("file", file);

  return request<UploadDocumentResponse>(`/documents/upload?user_id=${encodeURIComponent(userId)}`, {
    method: "POST",
    body: formData,
    timeoutMs: 90000
  });
}

export async function listDocuments(userId: string): Promise<UploadedDocumentRecord[]> {
  const response = await request<DocumentListResponse>(`/documents/${encodeURIComponent(userId)}`, {
    method: "GET"
  });

  return response.documents.map((doc) => ({
    id: doc.id,
    userId: doc.user_id,
    filename: doc.filename,
    size: doc.size,
    chunks: doc.chunks,
    uploadedAt: doc.uploaded_at
  }));
}

export async function deleteDocument(userId: string, docId: string) {
  return request<DeleteDocumentResponse>(
    `/documents/${encodeURIComponent(userId)}/${encodeURIComponent(docId)}`,
    { method: "DELETE" }
  );
}

export async function analyzeCareer(userId: string, jobDescription: string) {
  return request<CareerAnalysisResponse>("/career/analyze", {
    method: "POST",
    body: JSON.stringify({
      user_id: userId,
      job_description: jobDescription
    }),
    timeoutMs: 90000
  });
}

export async function checkApiHealth(): Promise<HealthResponse> {
  try {
    return await request<HealthResponse>("/health", {
      method: "GET",
      timeoutMs: 10000
    });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      await request<{ message?: string }>("/", { method: "GET", timeoutMs: 10000 });
      return { status: "ok", database: "unknown" };
    }
    throw error;
  }
}
