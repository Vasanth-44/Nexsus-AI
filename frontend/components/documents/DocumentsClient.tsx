"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, Download, FileText, Search, Trash2, UploadCloud } from "lucide-react";
import { askNexus, deleteDocument, downloadDocument, listDocuments, uploadDocument } from "@/lib/api";
import type { UploadedDocumentRecord } from "@/lib/types";
import {
  addUploadedDocument,
  createId,
  getThreadId,
  getUploadedDocuments,
  removeUploadedDocument,
  replaceUserDocuments
} from "@/lib/storage";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { MarkdownRenderer } from "@/components/ui/MarkdownRenderer";
import { Spinner } from "@/components/ui/Spinner";
import { useToast } from "@/components/ui/Toast";
import { useUserId } from "@/hooks/useUserId";
import { formatFileSize } from "@/lib/utils";

const allowedExtensions = [".pdf", ".txt"];

export function DocumentsClient() {
  const { userId } = useUserId();
  const { showToast } = useToast();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [documents, setDocuments] = useState<UploadedDocumentRecord[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [answerLoading, setAnswerLoading] = useState(false);
  const [answerError, setAnswerError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadDocuments = useCallback(async () => {
    try {
      const remoteDocs = await listDocuments(userId);
      replaceUserDocuments(userId, remoteDocs);
      setDocuments(remoteDocs);
    } catch {
      setDocuments(getUploadedDocuments(userId));
    }
  }, [userId]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  const validateFile = (file: File) => {
    const lowerName = file.name.toLowerCase();
    const valid = allowedExtensions.some((extension) => lowerName.endsWith(extension));

    if (!valid) {
      return "Only PDF and TXT files are supported.";
    }

    if (file.size === 0) {
      return "Uploaded file is empty.";
    }

    return null;
  };

  const chooseFile = (file: File | null) => {
    setUploadSuccess(null);
    setUploadError(null);

    if (!file) {
      setSelectedFile(null);
      return;
    }

    const validationError = validateFile(file);
    if (validationError) {
      setSelectedFile(null);
      setUploadError(validationError);
      return;
    }

    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile || uploading) {
      return;
    }

    setUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      const response = await uploadDocument(userId, selectedFile);
      const record: UploadedDocumentRecord = {
        id: response.id ?? createId("document"),
        userId: response.user_id ?? userId,
        filename: response.filename,
        size: response.size ?? selectedFile.size,
        chunks: response.chunks,
        uploadedAt: response.uploaded_at ?? new Date().toISOString()
      };

      addUploadedDocument(record);
      await loadDocuments();
      setUploadSuccess(`${response.chunks} knowledge chunks created`);
      setSelectedFile(null);
      showToast({
        title: "Uploaded successfully",
        description: `${response.filename} processed into ${response.chunks} chunks.`,
        type: "success"
      });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Something went wrong. Please check that the NEXUS AI backend is running.";
      setUploadError(message);
      showToast({
        title: "Upload failed",
        description: message,
        type: "error"
      });
    } finally {
      setUploading(false);
    }
  };

  const handleDownload = async (doc: UploadedDocumentRecord) => {
    if (downloadingId) {
      return;
    }

    setDownloadingId(doc.id);
    try {
      await downloadDocument(userId, doc.id, doc.filename);
    } catch (error) {
      showToast({
        title: "Download failed",
        description: error instanceof Error ? error.message : "Unable to access stored document.",
        type: "error"
      });
    } finally {
      setDownloadingId(null);
    }
  };

  const handleDelete = async (doc: UploadedDocumentRecord) => {
    if (deletingId) {
      return;
    }

    setDeletingId(doc.id);
    try {
      await deleteDocument(userId, doc.id);
      removeUploadedDocument(userId, doc.id);
      setDocuments((current) => current.filter((item) => item.id !== doc.id));
      showToast({
        title: "Document removed",
        description: `${doc.filename} and its vector chunks were deleted.`,
        type: "success"
      });
    } catch (error) {
      showToast({
        title: "Delete failed",
        description: error instanceof Error ? error.message : "Unable to delete document.",
        type: "error"
      });
    } finally {
      setDeletingId(null);
    }
  };

  const askDocuments = async () => {
    const trimmed = question.trim();
    if (!trimmed || answerLoading) {
      return;
    }

    setAnswerLoading(true);
    setAnswerError(null);
    setAnswer("");

    try {
      const response = await askNexus(userId, trimmed, getThreadId());
      setAnswer(response.result);
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Something went wrong. Please check that the NEXUS AI backend is running.";
      setAnswerError(message);
      showToast({
        title: "Document question failed",
        description: "Please check that the backend is running.",
        type: "error"
      });
    } finally {
      setAnswerLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24 }}
        className="rounded-lg border border-border/70 bg-panel/[0.68] p-5 backdrop-blur-xl sm:p-6"
      >
        <div className="flex items-start gap-4">
          <div className="grid size-12 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground">
            <FileText className="size-6" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-2xl font-semibold text-foreground sm:text-3xl">Knowledge Base</h2>
            <p className="mt-2 max-w-2xl text-muted-foreground">
              Upload resumes, notes, PDFs, and text documents for RAG-backed career and learning support.
            </p>
          </div>
        </div>
      </motion.section>

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <Card>
          <CardBody>
            <div
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                chooseFile(event.dataTransfer.files.item(0));
              }}
              className={`relative overflow-hidden rounded-lg border border-dashed p-8 text-center transition ${
                dragging ? "border-accent bg-accent/[0.10]" : "border-border bg-muted/35"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.txt"
                className="sr-only"
                onChange={(event) => chooseFile(event.target.files?.item(0) ?? null)}
              />
              <div className="mx-auto grid size-14 place-items-center rounded-lg border border-accent/30 bg-accent/[0.12] text-accent">
                <UploadCloud className="size-7" aria-hidden="true" />
              </div>
              <h3 className="mt-5 text-lg font-semibold text-foreground">Drop your document here</h3>
              <p className="mt-2 text-sm text-muted-foreground">PDF or TXT</p>
              <Button
                variant="secondary"
                className="mt-5"
                onClick={() => fileInputRef.current?.click()}
                icon={<FileText className="size-4" aria-hidden="true" />}
              >
                Choose File
              </Button>
              {uploading ? (
                <div className="absolute inset-x-0 bottom-0 h-1 overflow-hidden bg-muted">
                  <motion.div
                    className="h-full w-1/3 bg-accent"
                    animate={{ x: ["-120%", "320%"] }}
                    transition={{ repeat: Infinity, duration: 1.2, ease: "easeInOut" }}
                  />
                </div>
              ) : null}
            </div>

            {selectedFile ? (
              <div className="mt-4 rounded-lg border border-border bg-muted/35 p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-foreground">{selectedFile.name}</p>
                    <p className="mt-1 text-xs text-muted-foreground">{formatFileSize(selectedFile.size)}</p>
                  </div>
                  <Button
                    onClick={handleUpload}
                    disabled={uploading}
                    icon={<UploadCloud className="size-4" aria-hidden="true" />}
                  >
                    {uploading ? "Uploading" : "Upload Document"}
                  </Button>
                </div>
              </div>
            ) : null}

            {uploading ? <div className="mt-4"><Spinner label="Processing document" /></div> : null}
            {uploadSuccess ? (
              <div className="mt-4 flex items-center gap-2 rounded-lg border border-success/35 bg-success/[0.12] p-3 text-sm text-success">
                <CheckCircle2 className="size-4" aria-hidden="true" />
                <span>Uploaded successfully · {uploadSuccess}</span>
              </div>
            ) : null}
            {uploadError ? (
              <div className="mt-4 rounded-lg border border-danger/30 bg-danger/[0.08] p-3 text-sm text-danger">
                {uploadError}
              </div>
            ) : null}
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <h3 className="font-semibold text-foreground">Uploaded Documents</h3>
            <p className="mt-1 text-sm text-muted-foreground">Synced with backend knowledge base for the current user ID.</p>
          </CardHeader>
          <CardBody>
            {documents.length > 0 ? (
              <div className="space-y-3">
                {documents.map((document) => (
                  <div key={document.id} className="rounded-lg border border-border bg-muted/35 p-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex min-w-0 items-start gap-3">
                        <FileText className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden="true" />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-foreground">{document.filename}</p>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {formatFileSize(document.size)} · {document.chunks} chunks
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          className="size-8 p-0 text-muted-foreground hover:text-accent"
                          disabled={downloadingId === document.id}
                          onClick={() => void handleDownload(document)}
                          aria-label={`Download ${document.filename}`}
                        >
                          <Download className="size-4" aria-hidden="true" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="size-8 p-0 text-muted-foreground hover:text-danger"
                          disabled={deletingId === document.id}
                          onClick={() => void handleDelete(document)}
                          aria-label={`Delete ${document.filename}`}
                        >
                          <Trash2 className="size-4" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No uploaded documents found for this user.</p>
            )}
          </CardBody>
        </Card>
      </section>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <Search className="size-5 text-accent" aria-hidden="true" />
            <div>
              <h3 className="font-semibold text-foreground">Ask about your documents</h3>
              <p className="text-sm text-muted-foreground">Questions are sent through the NEXUS assistant endpoint.</p>
            </div>
          </div>
        </CardHeader>
        <CardBody>
          <form
            className="flex flex-col gap-3 sm:flex-row"
            onSubmit={(event) => {
              event.preventDefault();
              void askDocuments();
            }}
          >
            <label htmlFor="document-question" className="sr-only">
              Ask about your documents
            </label>
            <input
              id="document-question"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="What skills are mentioned in my resume?"
              className="h-11 min-w-0 flex-1 rounded-lg border border-border bg-background/70 px-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
            />
            <Button type="submit" disabled={answerLoading || !question.trim()} icon={<Search className="size-4" aria-hidden="true" />}>
              Ask
            </Button>
          </form>

          <div className="mt-5">
            {answerLoading ? (
              <Spinner label="Searching your knowledge base" />
            ) : answerError ? (
              <EmptyState title="Unable to search documents" description={answerError} />
            ) : answer ? (
              <MarkdownRenderer content={answer} />
            ) : null}
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
