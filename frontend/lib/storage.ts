import type { AuthUser, ThemePreference, UploadedDocumentRecord } from "@/lib/types";

export const DEFAULT_USER_ID = "default_user";
export const USER_ID_STORAGE_KEY = "nexus-ai-user-id";
export const AUTH_TOKEN_STORAGE_KEY = "nexus-ai-auth-token";
export const AUTH_USER_STORAGE_KEY = "nexus-ai-auth-user";
export const THREAD_ID_STORAGE_KEY = "nexus-ai-thread-id";
export const THEME_STORAGE_KEY = "nexus-ai-theme";
export const DOCUMENTS_STORAGE_KEY = "nexus-ai-uploaded-documents";
export const USER_ID_CHANGED_EVENT = "nexus-ai-user-id-changed";
export const AUTH_CHANGED_EVENT = "nexus-ai-auth-changed";

function hasWindow() {
  return typeof window !== "undefined";
}

export function createId(prefix = "nexus") {
  if (hasWindow() && window.crypto?.randomUUID) {
    return `${prefix}-${window.crypto.randomUUID()}`;
  }

  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function getAuthToken(): string | null {
  if (!hasWindow()) {
    return null;
  }

  return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
}

export function getStoredAuthUser(): AuthUser | null {
  if (!hasWindow()) {
    return null;
  }

  const raw = window.localStorage.getItem(AUTH_USER_STORAGE_KEY);
  if (!raw) {
    return null;
  }

  try {
    const parsed = JSON.parse(raw) as Partial<AuthUser>;
    if (parsed && typeof parsed.id === "string" && typeof parsed.email === "string") {
      return {
        id: parsed.id,
        email: parsed.email,
        full_name: typeof parsed.full_name === "string" ? parsed.full_name : "",
        created_at: typeof parsed.created_at === "string" ? parsed.created_at : ""
      };
    }
    return null;
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, user: AuthUser) {
  if (!hasWindow()) {
    return;
  }

  window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
  window.localStorage.setItem(AUTH_USER_STORAGE_KEY, JSON.stringify(user));
  window.localStorage.setItem(USER_ID_STORAGE_KEY, user.id);
  window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
  window.dispatchEvent(new CustomEvent(USER_ID_CHANGED_EVENT, { detail: user.id }));
}

export function clearAuthSession() {
  if (!hasWindow()) {
    return;
  }

  window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  window.localStorage.removeItem(AUTH_USER_STORAGE_KEY);
  window.localStorage.removeItem(USER_ID_STORAGE_KEY);
  window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
  window.dispatchEvent(new CustomEvent(USER_ID_CHANGED_EVENT, { detail: DEFAULT_USER_ID }));
}

export function getUserId() {
  if (!hasWindow()) {
    return DEFAULT_USER_ID;
  }

  const authUser = getStoredAuthUser();
  if (authUser?.id) {
    return authUser.id;
  }

  const saved = window.localStorage.getItem(USER_ID_STORAGE_KEY);
  return saved?.trim() || DEFAULT_USER_ID;
}

export function setUserId(userId: string) {
  if (!hasWindow()) {
    return;
  }

  const normalized = userId.trim() || DEFAULT_USER_ID;
  window.localStorage.setItem(USER_ID_STORAGE_KEY, normalized);
  window.dispatchEvent(new CustomEvent(USER_ID_CHANGED_EVENT, { detail: normalized }));
}

export function createThreadId() {
  return createId("nexus-thread");
}

export function getThreadId() {
  if (!hasWindow()) {
    return "default";
  }

  const saved = window.localStorage.getItem(THREAD_ID_STORAGE_KEY);
  if (saved) {
    return saved;
  }

  const nextThreadId = createThreadId();
  window.localStorage.setItem(THREAD_ID_STORAGE_KEY, nextThreadId);
  return nextThreadId;
}

export function setThreadId(threadId: string) {
  if (!hasWindow()) {
    return;
  }

  window.localStorage.setItem(THREAD_ID_STORAGE_KEY, threadId);
}

export function startNewThread() {
  const threadId = createThreadId();
  setThreadId(threadId);
  return threadId;
}

export function getThemePreference(): ThemePreference {
  if (!hasWindow()) {
    return "dark";
  }

  const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (saved === "light" || saved === "system" || saved === "dark") {
    return saved;
  }

  return "dark";
}

export function setThemePreference(theme: ThemePreference) {
  if (!hasWindow()) {
    return;
  }

  window.localStorage.setItem(THEME_STORAGE_KEY, theme);
}

function readDocumentRecords(): UploadedDocumentRecord[] {
  if (!hasWindow()) {
    return [];
  }

  const raw = window.localStorage.getItem(DOCUMENTS_STORAGE_KEY);
  if (!raw) {
    return [];
  }

  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }

    return parsed.filter(isUploadedDocumentRecord);
  } catch {
    return [];
  }
}

function writeDocumentRecords(records: UploadedDocumentRecord[]) {
  if (!hasWindow()) {
    return;
  }

  window.localStorage.setItem(DOCUMENTS_STORAGE_KEY, JSON.stringify(records));
}

export function getUploadedDocuments(userId: string) {
  return readDocumentRecords().filter((document) => document.userId === userId);
}

export function addUploadedDocument(document: UploadedDocumentRecord) {
  const records = readDocumentRecords();
  const nextRecords = [document, ...records.filter((item) => item.id !== document.id)];
  writeDocumentRecords(nextRecords);
}

export function replaceUserDocuments(userId: string, userRecords: UploadedDocumentRecord[]) {
  const otherUsers = readDocumentRecords().filter((document) => document.userId !== userId);
  writeDocumentRecords([...userRecords, ...otherUsers]);
}

export function removeUploadedDocument(userId: string, docId: string) {
  const nextRecords = readDocumentRecords().filter(
    (document) => !(document.userId === userId && document.id === docId)
  );
  writeDocumentRecords(nextRecords);
}

function isUploadedDocumentRecord(value: unknown): value is UploadedDocumentRecord {
  if (!value || typeof value !== "object") {
    return false;
  }

  const record = value as Partial<UploadedDocumentRecord>;
  return (
    typeof record.id === "string" &&
    typeof record.userId === "string" &&
    typeof record.filename === "string" &&
    typeof record.size === "number" &&
    typeof record.chunks === "number" &&
    typeof record.uploadedAt === "string"
  );
}
