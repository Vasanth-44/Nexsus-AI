"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bot,
  Check,
  MessageSquare,
  PanelLeft,
  Pencil,
  Pin,
  Plus,
  Search,
  Send,
  Sparkles,
  Trash2,
  UserRound,
  X
} from "lucide-react";
import {
  askNexus,
  clearNexusHistory,
  createThread,
  getNexusHistory,
  listThreads,
  renameThread
} from "@/lib/api";
import type { ChatMessage, ThreadSummary } from "@/lib/types";
import { createId, getThreadId, setThreadId, startNewThread } from "@/lib/storage";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { MarkdownRenderer } from "@/components/ui/MarkdownRenderer";
import { Spinner } from "@/components/ui/Spinner";
import { useToast } from "@/components/ui/Toast";
import { requestProgressRefresh } from "@/hooks/useProgress";
import { useUserId } from "@/hooks/useUserId";
import { cn } from "@/lib/utils";

const starterPrompts = [
  "Create my AI roadmap",
  "What should I learn next?",
  "Analyze my career path",
  "Help me prepare for interviews",
  "Research the latest GenAI technologies",
  "Explain RAG to me"
];

function formatTimestamp(iso: string) {
  if (!iso) {
    return "";
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  });
}

export function AssistantClient() {
  const { userId } = useUserId();
  const { showToast } = useToast();
  const [threadId, setThreadIdState] = useState("default");
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [threadsLoading, setThreadsLoading] = useState(true);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [threadSearch, setThreadSearch] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  const loadThreads = useCallback(async (searchTerm?: string) => {
    setThreadsLoading(true);
    try {
      const items = await listThreads(searchTerm);
      setThreads(items);
    } catch {
      setThreads([]);
    } finally {
      setThreadsLoading(false);
    }
  }, []);

  const loadHistory = useCallback(
    async (targetThreadId: string) => {
      setHistoryLoading(true);
      setError(null);
      try {
        const history = await getNexusHistory(userId, targetThreadId);
        setMessages(history.messages);
      } catch {
        setMessages([]);
      } finally {
        setHistoryLoading(false);
      }
    },
    [userId]
  );

  useEffect(() => {
    const activeThread = getThreadId();
    setThreadIdState(activeThread);
    void loadThreads();
    void loadHistory(activeThread);
  }, [loadHistory, loadThreads]);

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading]);

  const sendMessage = useCallback(
    async (content: string) => {
      const trimmed = content.trim();
      if (!trimmed || loading) {
        return;
      }

      const activeThreadId = threadId || getThreadId();
      setThreadId(activeThreadId);

      const userMessage: ChatMessage = {
        id: createId("message"),
        role: "user",
        content: trimmed,
        createdAt: new Date().toISOString()
      };

      setMessages((current) => [...current, userMessage]);
      setDraft("");
      setLoading(true);
      setError(null);

      try {
        const response = await askNexus(userId, trimmed, activeThreadId);
        const assistantMessage: ChatMessage = {
          id: createId("message"),
          role: "assistant",
          content: response.result,
          agent_type: response.agent_type,
          createdAt: new Date().toISOString()
        };

        setMessages((current) => [...current, assistantMessage]);
        requestProgressRefresh();
        await loadThreads();
      } catch (sendError) {
        const message =
          sendError instanceof Error
            ? sendError.message
            : "Something went wrong. Please check that the NEXUS AI backend is running.";
        setError(message);
        showToast({
          title: "Assistant request failed",
          description: message,
          type: "error"
        });
      } finally {
        setLoading(false);
      }
    },
    [loadThreads, loading, showToast, threadId, userId]
  );

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    await sendMessage(draft);
  };

  const handleNewChat = async () => {
    try {
      const created = await createThread("New Conversation");
      setThreadId(created.thread_id);
      setThreadIdState(created.thread_id);
      setMessages([]);
      setDraft("");
      setError(null);
      setConfirmDeleteId(null);
      setMobileDrawerOpen(false);
      await loadThreads();
      inputRef.current?.focus();
    } catch {
      const nextThreadId = startNewThread();
      setThreadIdState(nextThreadId);
      setMessages([]);
      setDraft("");
      setError(null);
      setMobileDrawerOpen(false);
      inputRef.current?.focus();
    }
  };

  const handleSelectThread = async (selectedThreadId: string) => {
    setThreadId(selectedThreadId);
    setThreadIdState(selectedThreadId);
    setConfirmDeleteId(null);
    setRenamingId(null);
    setMobileDrawerOpen(false);
    await loadHistory(selectedThreadId);
  };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadThreads(threadSearch);
    }, 200);
    return () => window.clearTimeout(timer);
  }, [loadThreads, threadSearch]);

  const handleTogglePin = async (thread: ThreadSummary) => {
    try {
      await renameThread(userId, thread.thread_id, undefined, {
        is_pinned: !thread.is_pinned
      });
      await loadThreads(threadSearch);
    } catch {
      showToast({
        title: "Pin update failed",
        description: "Unable to update conversation pin status.",
        type: "error"
      });
    }
  };

  const handleSaveRename = async (targetThreadId: string) => {
    const trimmed = renameDraft.trim();
    if (!trimmed) {
      return;
    }

    try {
      await renameThread(userId, targetThreadId, trimmed);
      setRenamingId(null);
      setRenameDraft("");
      await loadThreads();
    } catch (renameError) {
      showToast({
        title: "Rename failed",
        description: renameError instanceof Error ? renameError.message : "Unable to rename conversation.",
        type: "error"
      });
    }
  };

  const handleDeleteThread = async (targetThreadId: string) => {
    try {
      await clearNexusHistory(userId, targetThreadId);
      setConfirmDeleteId(null);
      const remaining = threads.filter((t) => t.thread_id !== targetThreadId);
      setThreads(remaining);

      if (targetThreadId === threadId) {
        if (remaining.length > 0) {
          const nextId = remaining[0].thread_id;
          setThreadId(nextId);
          setThreadIdState(nextId);
          await loadHistory(nextId);
        } else {
          const nextId = startNewThread();
          setThreadIdState(nextId);
          setMessages([]);
        }
      }
      showToast({
        title: "Conversation deleted",
        description: "Thread and messages were removed.",
        type: "success"
      });
    } catch (deleteError) {
      showToast({
        title: "Delete failed",
        description: deleteError instanceof Error ? deleteError.message : "Unable to delete conversation.",
        type: "error"
      });
    }
  };

  const threadSidebarContent = (
    <div className="flex h-full flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MessageSquare className="size-4 text-accent" aria-hidden="true" />
          <h3 className="font-semibold text-foreground">Conversations</h3>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => void handleNewChat()}
          icon={<Plus className="size-4" aria-hidden="true" />}
        >
          New
        </Button>
      </div>

      <div className="relative">
        <Search className="pointer-events-none absolute left-2.5 top-2.5 size-3.5 text-muted-foreground" />
        <input
          value={threadSearch}
          onChange={(e) => setThreadSearch(e.target.value)}
          placeholder="Search conversations..."
          aria-label="Search conversations"
          className="h-8 w-full rounded-lg border border-border bg-background/70 pl-8 pr-2 text-xs text-foreground outline-none placeholder:text-muted-foreground"
        />
      </div>

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1 app-scrollbar">
        {threadsLoading ? (
          <div className="py-6">
            <Spinner label="Loading threads" />
          </div>
        ) : threads.length === 0 ? (
          <div className="rounded-lg border border-border bg-muted/30 p-4 text-center text-xs text-muted-foreground">
            No saved conversations yet. Send a message to start your first thread.
          </div>
        ) : (
          threads.map((thread) => {
            const isActive = thread.thread_id === threadId;
            const isRenaming = renamingId === thread.thread_id;
            const isConfirmingDelete = confirmDeleteId === thread.thread_id;

            return (
              <div
                key={thread.thread_id}
                className={cn(
                  "rounded-lg border p-3 transition",
                  isActive
                    ? "border-accent/60 bg-accent/[0.10]"
                    : "border-border bg-muted/35 hover:border-border/90 hover:bg-muted/55"
                )}
              >
                {isRenaming ? (
                  <div className="flex items-center gap-1.5">
                    <input
                      value={renameDraft}
                      onChange={(e) => setRenameDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          void handleSaveRename(thread.thread_id);
                        } else if (e.key === "Escape") {
                          setRenamingId(null);
                        }
                      }}
                      className="h-8 min-w-0 flex-1 rounded border border-border bg-background px-2 text-xs text-foreground outline-none"
                      autoFocus
                    />
                    <Button
                      size="sm"
                      variant="ghost"
                      className="size-7 p-0 text-success"
                      onClick={() => void handleSaveRename(thread.thread_id)}
                      aria-label="Save title"
                    >
                      <Check className="size-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="size-7 p-0"
                      onClick={() => setRenamingId(null)}
                      aria-label="Cancel rename"
                    >
                      <X className="size-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                ) : (
                  <div className="flex items-start justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => void handleSelectThread(thread.thread_id)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <p className="truncate text-sm font-medium text-foreground">{thread.title}</p>
                      {thread.last_message ? (
                        <p className="mt-1 truncate text-xs text-muted-foreground">{thread.last_message}</p>
                      ) : null}
                      <p className="mt-1.5 text-[11px] text-muted-foreground">
                        {formatTimestamp(thread.updated_at)} · {thread.message_count} msgs
                      </p>
                    </button>
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => void handleTogglePin(thread)}
                        className={cn(
                          "grid size-7 place-items-center rounded hover:bg-muted",
                          thread.is_pinned ? "text-accent" : "text-muted-foreground hover:text-foreground"
                        )}
                        aria-label={thread.is_pinned ? `Unpin ${thread.title}` : `Pin ${thread.title}`}
                        title={thread.is_pinned ? "Unpin" : "Pin"}
                      >
                        <Pin className="size-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setRenamingId(thread.thread_id);
                          setRenameDraft(thread.title);
                          setConfirmDeleteId(null);
                        }}
                        className="grid size-7 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-foreground"
                        aria-label={`Rename ${thread.title}`}
                      >
                        <Pencil className="size-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(isConfirmingDelete ? null : thread.thread_id)}
                        className="grid size-7 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-danger"
                        aria-label={`Delete ${thread.title}`}
                      >
                        <Trash2 className="size-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                )}

                {isConfirmingDelete ? (
                  <div className="mt-2 flex items-center justify-between gap-2 rounded border border-danger/30 bg-danger/[0.08] px-2.5 py-2 text-xs">
                    <span className="text-danger">Delete thread?</span>
                    <div className="flex items-center gap-1.5">
                      <Button
                        size="sm"
                        variant="danger"
                        className="h-7 px-2 text-xs"
                        onClick={() => void handleDeleteThread(thread.thread_id)}
                      >
                        Confirm
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-7 px-2 text-xs"
                        onClick={() => setConfirmDeleteId(null)}
                      >
                        Cancel
                      </Button>
                    </div>
                  </div>
                ) : null}
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <div className="grid min-h-[calc(100vh-7rem)] gap-6 xl:grid-cols-[19rem_minmax(0,1fr)]">
      <Card className="hidden min-h-[calc(100vh-7rem)] flex-col p-4 xl:flex">{threadSidebarContent}</Card>

      <AnimatePresence>
        {mobileDrawerOpen ? (
          <>
            <motion.div
              className="fixed inset-0 z-40 bg-black/55 xl:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileDrawerOpen(false)}
            />
            <motion.div
              className="fixed inset-y-0 right-0 z-50 w-[min(21rem,90vw)] border-l border-border bg-panel p-4 shadow-xl xl:hidden"
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ duration: 0.2 }}
            >
              <div className="mb-3 flex justify-end">
                <Button
                  variant="ghost"
                  size="sm"
                  className="size-8 p-0"
                  onClick={() => setMobileDrawerOpen(false)}
                  aria-label="Close conversations"
                >
                  <X className="size-4" aria-hidden="true" />
                </Button>
              </div>
              <div className="h-[calc(100%-3rem)]">{threadSidebarContent}</div>
            </motion.div>
          </>
        ) : null}
      </AnimatePresence>

      <Card className="flex min-h-[calc(100vh-7rem)] flex-col overflow-hidden">
        <div className="flex items-center justify-between gap-4 border-b border-border/70 p-5">
          <div className="min-w-0">
            <h2 className="text-xl font-semibold text-foreground">NEXUS AI Assistant</h2>
            <p className="mt-1 truncate text-sm text-muted-foreground">
              Multi-agent career, learning, research & roadmap guidance
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              className="xl:hidden"
              onClick={() => setMobileDrawerOpen(true)}
              icon={<PanelLeft className="size-4" aria-hidden="true" />}
            >
              Threads
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void handleNewChat()}
              icon={<Plus className="size-4" aria-hidden="true" />}
            >
              New Chat
            </Button>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-4 app-scrollbar sm:p-6">
          {historyLoading ? (
            <div className="flex min-h-full items-center justify-center py-12">
              <Spinner label="Restoring conversation" />
            </div>
          ) : messages.length === 0 ? (
            <div className="flex min-h-full items-center justify-center py-12">
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25 }}
                className="w-full max-w-3xl text-center"
              >
                <div className="mx-auto grid size-14 place-items-center rounded-lg border border-accent/30 bg-accent/[0.12] text-accent">
                  <Sparkles className="size-7" aria-hidden="true" />
                </div>
                <h3 className="mt-5 text-2xl font-semibold text-foreground">Ask NEXUS anything</h3>
                <p className="mx-auto mt-2 max-w-xl text-sm text-muted-foreground">
                  Get career direction, learning plans, project critique, interview prep, or RAG-backed answers from your uploaded documents.
                </p>
                <div className="mt-6 grid gap-3 sm:grid-cols-2">
                  {starterPrompts.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void sendMessage(prompt)}
                      className="rounded-lg border border-border bg-muted/45 px-4 py-3 text-left text-sm text-foreground transition hover:border-accent/50 hover:bg-muted"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </motion.div>
            </div>
          ) : (
            <div className="space-y-5">
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} />
              ))}
              {loading ? (
                <div className="flex justify-start">
                  <div className="max-w-[82%] rounded-lg border border-border bg-muted/45 px-4 py-3">
                    <Spinner label="NEXUS is thinking" />
                  </div>
                </div>
              ) : null}
              <div ref={scrollRef} />
            </div>
          )}
        </div>

        {error ? (
          <div className="border-t border-danger/30 bg-danger/[0.08] px-5 py-3 text-sm text-danger">{error}</div>
        ) : null}

        <form onSubmit={handleSubmit} className="border-t border-border/70 bg-panel/[0.86] p-4">
          <label htmlFor="assistant-message" className="sr-only">
            Ask NEXUS anything
          </label>
          <div className="flex items-end gap-3 rounded-lg border border-border bg-background/70 p-2">
            <textarea
              id="assistant-message"
              ref={inputRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void sendMessage(draft);
                }
              }}
              placeholder="Ask NEXUS anything..."
              rows={1}
              className="max-h-36 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm text-foreground outline-none placeholder:text-muted-foreground"
              disabled={loading}
            />
            <Button
              type="submit"
              className="size-10 p-0"
              disabled={loading || !draft.trim()}
              aria-label="Send message"
            >
              <Send className="size-4" aria-hidden="true" />
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className={cn("flex gap-3", isUser ? "justify-end" : "justify-start")}
    >
      {!isUser ? (
        <div className="mt-1 grid size-9 shrink-0 place-items-center rounded-full border border-accent/30 bg-accent/[0.12] text-accent">
          <Bot className="size-4" aria-hidden="true" />
        </div>
      ) : null}
      <div
        className={cn(
          "max-w-[88%] rounded-lg px-4 py-3 text-sm sm:max-w-[78%]",
          isUser
            ? "bg-accent text-accent-foreground"
            : "border border-border bg-muted/45 text-foreground"
        )}
      >
        {!isUser && message.agent_type ? (
          <div className="mb-2 flex items-center gap-2 text-[11px] font-medium uppercase tracking-wide text-accent">
            <span>{message.agent_type} agent</span>
          </div>
        ) : null}
        {isUser ? <p className="whitespace-pre-wrap">{message.content}</p> : <MarkdownRenderer content={message.content} />}
      </div>
      {isUser ? (
        <div className="mt-1 grid size-9 shrink-0 place-items-center rounded-full border border-border bg-panel text-muted-foreground">
          <UserRound className="size-4" aria-hidden="true" />
        </div>
      ) : null}
    </motion.div>
  );
}
