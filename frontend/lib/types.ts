export type ProgressStatus = "not_started" | "in_progress" | "completed";

export type AuthUser = {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
};

export type AuthResponse = {
  access_token: string;
  token_type: string;
  user: AuthUser;
};

export type SkillProgress = {
  skill: string;
  status: ProgressStatus | string;
  progress: number;
};

export type ProjectProgress = {
  project: string;
  status: ProgressStatus | string;
  progress: number;
};

export type UserProgress = {
  user_id: string;
  skills: SkillProgress[];
  projects: ProjectProgress[];
};

export type NexusAskRequest = {
  user_id?: string;
  message: string;
  thread_id: string;
};

export type NexusAskResponse = {
  result: string;
  agent_type?: string;
  thread_id?: string;
};

export type ThreadSummary = {
  thread_id: string;
  user_id: string;
  title: string;
  is_pinned?: boolean;
  is_archived?: boolean;
  created_at: string;
  updated_at: string;
  message_count: number;
  last_message: string;
};

export type ThreadListResponse = {
  user_id: string;
  threads: ThreadSummary[];
};

export type NexusHistoryResponse = {
  user_id: string;
  thread_id: string;
  messages: ChatMessage[];
};

export type RoadmapRequest = {
  goal: string;
  skills: string[];
  experience: string;
  available_time: string;
  duration: string;
};

export type RoadmapMilestone = {
  id: string;
  title: string;
  completed: boolean;
  skill_name?: string | null;
};

export type RoadmapPhase = {
  id: string;
  title: string;
  duration: string;
  description: string;
  resources: string[];
  milestones: RoadmapMilestone[];
};

export type StructuredRoadmap = {
  id?: string;
  goal: string;
  current_level: string;
  skill_gaps: string[];
  roadmap: string[];
  phases: RoadmapPhase[];
  projects: string[];
  next_steps: string[];
  created_at?: string;
  updated_at?: string;
};

export type RoadmapListResponse = {
  roadmaps: StructuredRoadmap[];
};

export type CareerAnalysis = {
  match_score: number;
  strong_matches: string[];
  missing_skills: string[];
  resume_gaps: string[];
  recommended_projects: string[];
  interview_topics: string[];
  action_plan: string[];
};

export type CareerAnalysisResponse = {
  result: CareerAnalysis;
};

export type UploadDocumentResponse = {
  message: string;
  id?: string;
  user_id?: string;
  filename: string;
  size?: number;
  chunks: number;
  uploaded_at?: string;
};

export type BackendDocumentItem = {
  id: string;
  user_id: string;
  filename: string;
  size: number;
  chunks: number;
  uploaded_at: string;
};

export type DocumentListResponse = {
  user_id: string;
  documents: BackendDocumentItem[];
};

export type DeleteDocumentResponse = {
  message: string;
  id: string;
};

export type DocumentDownloadResponse = {
  id: string;
  filename: string;
  signed_url?: string;
  expires_in?: number;
  storage_provider?: string;
  size?: number;
  sha256?: string;
};

export type HealthResponse = {
  status: string;
  database: string;
  storage?: string;
  checkpointer?: string;
  llm_configured?: boolean;
  tavily_configured?: boolean;
};

export type UploadedDocumentRecord = {
  id: string;
  userId: string;
  filename: string;
  size: number;
  chunks: number;
  uploadedAt: string;
};

export type ChatRole = "user" | "assistant";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  agent_type?: string;
  createdAt: string;
};

export type ThemePreference = "dark" | "light" | "system";
