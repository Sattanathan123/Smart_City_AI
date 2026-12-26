const getNormalizedBase = () => {
  const raw = (import.meta as any).env?.VITE_API_BASE_URL || "http://localhost:8082/api";
  const trimmed = raw.replace(/\/+$/, "");
  return trimmed.endsWith("/api") ? trimmed : `${trimmed}/api`;
};

const BASE = getNormalizedBase();
const ML_BASE = ((import.meta as any).env?.VITE_ML_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

// Helper for multipart/form-data requests (no JSON headers)
export async function requestMultipart<T>(path: string, formData: FormData): Promise<T> {
  const user = (() => {
    if (typeof window === "undefined" || typeof sessionStorage === "undefined") return {};
    try {
      return JSON.parse(sessionStorage.getItem("user") ?? "{}");
    } catch {
      return {};
    }
  })();
  const token = user?.token ?? "";
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ message: res.statusText }));
    throw new Error(err.message ?? "Request failed");
  }
  return res.json();
}

export async function fetchWithAuth<T>(path: string, options?: RequestInit): Promise<T> {
  const user = (() => {
    if (typeof window === "undefined" || typeof sessionStorage === "undefined") return {};
    try {
      return JSON.parse(sessionStorage.getItem("user") ?? "{}");
    } catch {
      return {};
    }
  })();
  const token = user?.token ?? "";
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ message: res.statusText }));
    throw new Error(err.message ?? "Request failed");
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  return fetchWithAuth<T>(path, options);
}

export async function downloadFileWithAuth(path: string, filename: string): Promise<void> {
  const user = (() => {
    if (typeof window === "undefined" || typeof sessionStorage === "undefined") return {};
    try {
      return JSON.parse(sessionStorage.getItem("user") ?? "{}");
    } catch {
      return {};
    }
  })();
  const token = user?.token ?? "";
  const normalizedPath = path.startsWith("/api/") ? path.slice(4) : path;
  const res = await fetch(`${BASE}${normalizedPath}`, {
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// ── Auth ──────────────────────────────────────────────────────────────────────
export interface AuthResponse {
  id: number;
  name: string;
  email: string;
  phone: string | null;
  department: string;
  role: string;
  token: string;
  message: string;
}

export const authApi = {
  register: (body: {
    name: string;
    email: string;
    password: string;
    employeeId?: string;
    phone?: string;
    department: string;
    role: string;
  }) => request<AuthResponse>("/auth/register", { method: "POST", body: JSON.stringify(body) }),

  login: (body: { email: string; password: string }) =>
    request<AuthResponse>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
};

// ── Projects ──────────────────────────────────────────────────────────────────
export interface ProjectPayload {
  projectName: string;
  department: string;
  projectType: string;
  zone: string;
  budgetLakhs: number;
  durationDays: number;
  trafficDensity: number;
  weatherRisk: number;
  utilityDependency: number;
  populationDensity: number;
  criticalInfrastructure: number;
  citizenImpact: number;
  resourceRequirement: number;
  contractorAvailability: number;
  status?: string;
  latitude?: number | null;
  longitude?: number | null;
}

export interface PredictionData {
  id: number;
  projectId: number;
  conflictProbability: number;
  conflictPrediction: string;
  priorityPrediction: string;
  explanations?: string[];
  recommendations?: string[];
  predictionTime: string;
}

export interface ProjectData extends ProjectPayload {
  id: number;
  status: string;
  createdAt: string;
  sanctionedBy: string | null;
  sanctionRemark: string | null;
  prediction: PredictionData | null;
}

export type Project = ProjectData;

export const projectsApi = {
  getAll: () => request<ProjectData[]>("/projects"),
  getById: (id: number) => request<ProjectData>(`/projects/${id}`),
  getPendingApproval: () => request<ProjectData[]>("/projects/pending-approval"),
  create: (body: ProjectPayload) =>
    request<ProjectData>("/projects", { method: "POST", body: JSON.stringify(body) }),
  update: (id: number, body: ProjectPayload) =>
    request<ProjectData>(`/projects/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  delete: (id: number) => request<void>(`/projects/${id}`, { method: "DELETE" }),
  submitForApproval: (id: number) =>
    request<ProjectData>(`/projects/${id}`, {
      method: "PUT",
      body: JSON.stringify({ status: "PENDING_APPROVAL" }),
    }),
  sanction: (id: number, action: "APPROVE" | "REJECT", sanctionedBy: string, remark: string) =>
    request<ProjectData>(`/projects/${id}/sanction`, {
      method: "PATCH",
      body: JSON.stringify({ action, sanctionedBy, remark }),
    }),
};

export const fetchProjects = () => projectsApi.getAll();

// ── Predict ───────────────────────────────────────────────────────────────────
export const predictApi = {
  predict: (body: ProjectPayload) =>
    request<ProjectData>("/predict", { method: "POST", body: JSON.stringify(body) }),
};

// ── Complaints ──────────────────────────────────────────────────────────────
export interface ComplaintData {
  id: number;
  userId: number;
  userName: string;
  category: string;
  description: string;
  zone: string;
  address?: string | null;
  phone?: string | null;
  imageUrl: string | null;
  status: string;
  progress: number;
  createdAt: string;
  mediaType?: string | null;
  authenticityScore?: number | null;
  verificationStatus?: string | null;
  detectionReason?: string | null;
  assignedOfficer?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

export interface ComplaintClassifyResponse {
  text: string;
  predictedCategory: string | null;
  suggestedCategory: string | null;
  confidence: number;
  threshold: number;
  lowConfidence: boolean;
  requiresManualSelection: boolean;
  processingStatus: string;
  probabilities: Record<string, number>;
  usingTrainedModel?: boolean;
  algorithm?: string;
  language?: string;
  model_version?: string;
  message?: string;
}

export interface VoiceTranscribeResponse {
  transcription: string;
  combinedText: string;
  originalTextPreserved: boolean;
  processingStatus: string;
  asrEngine?: string | null;
  realtime?: boolean;
  detectedLanguage?: string | null;
  languageConfidence?: number | null;
  language?: string;
  durationSeconds?: number | null;
  error?: string | null;
  audioStoredSafely?: boolean;
  audioSizeBytes?: number;
  classification?: ComplaintClassifyResponse | null;
}

export const complaintsApi = {
  // Create complaint with optional image/video or voice audio upload using multipart/form-data
  create: (data: {
    userId: number;
    userName: string;
    category: string;
    description: string;
    zone: string;
    address?: string;
    phone?: string;
    image?: File;
    audio?: File | Blob;
    audioFilename?: string;
    latitude?: number | null;
    longitude?: number | null;
  }) => {
    const formData = new FormData();
    formData.append('userId', String(data.userId));
    formData.append('userName', data.userName);
    formData.append('category', data.category);
    formData.append('description', data.description);
    formData.append('zone', data.zone);
    if (data.address) formData.append('address', data.address);
    if (data.phone) formData.append('phone', data.phone);
    if (data.latitude != null) formData.append('latitude', String(data.latitude));
    if (data.longitude != null) formData.append('longitude', String(data.longitude));
    if (data.image) {
      formData.append('image', data.image);
    }
    if (data.audio) {
      formData.append('audio', data.audio, data.audioFilename || 'voice_complaint.webm');
    }
    return requestMultipart<ComplaintData>("/complaints", formData);
  },
  transcribeVoice: (audio: Blob, existingText = "", language = "auto", fileName = "voice_complaint.webm") => {
    const formData = new FormData();
    formData.append("audio", audio, fileName);
    formData.append("existingText", existingText);
    formData.append("language", language);
    return requestMultipart<VoiceTranscribeResponse>("/complaints/voice/transcribe", formData);
  },
  streamVoiceChunk: (audio: Blob, existingText = "", language = "auto", fileName = "live_chunk.wav") => {
    const formData = new FormData();
    formData.append("audio", audio, fileName);
    formData.append("existingText", existingText);
    formData.append("language", language);
    return requestMultipart<VoiceTranscribeResponse>("/complaints/voice/stream-chunk", formData);
  },
  classifyText: (text: string) =>
    request<ComplaintClassifyResponse>("/complaints/classify", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  getByUser: (userId: number) => request<ComplaintData[]>(`/complaints/user/${userId}`),
  getAll: () => request<ComplaintData[]>("/complaints"),
  getById: (id: number) => request<ComplaintData>(`/complaints/${id}`),
};

// ── Alerts ────────────────────────────────────────────────────────────────────
export interface AlertData {
  id: number;
  type: string;
  title: string;
  description: string;
  active: boolean;
  createdAt: string;
}

export const alertsApi = {
  getActive: () => request<AlertData[]>("/alerts"),
  dismiss: (id: number) => request<void>(`/alerts/${id}`, { method: "DELETE" }),
};

// ── Analytics ────────────────────────────────────────────────────────────────
export interface MonthlyData {
  month: string;
  started: number;
  completed: number;
}
export interface DeptData {
  dept: string;
  total: number;
  completed: number;
  score: number;
}
export interface DistributionData {
  name: string;
  value: number;
  color?: string;
}

export interface ZoneAnalyticsData {
  zone: string;
  complaints: number;
  conflicts: number;
}
export interface MediaAuthenticityData {
  name: string;
  value: number;
  count?: number;
  color: string;
}

export const analyticsApi = {
  summary: () => request<Record<string, number>>("/analytics/summary"),
  monthly: () => request<MonthlyData[]>("/analytics/monthly"),
  departments: () => request<DeptData[]>("/analytics/departments"),
  priorityDistribution: () => request<DistributionData[]>("/analytics/priority-distribution"),
  statusDistribution: () => request<DistributionData[]>("/analytics/status-distribution"),
  zones: () => request<ZoneAnalyticsData[]>("/analytics/zones"),
  mediaAuthenticity: () => request<MediaAuthenticityData[]>("/analytics/media-authenticity"),
};

// ── Dashboard ─────────────────────────────────────────────────────────────────
export interface DashboardData {
  totalProjects: number;
  conflictProjects: number;
  highPriorityProjects: number;
  mediumPriorityProjects: number;
  lowPriorityProjects: number;
  activeProjects?: number;
  totalBudgetLakhs?: number;
  sanctionedBudgetLakhs?: number;
  budgetUtilizationPercent?: number;
  latestProjects: ProjectData[];
}

export const dashboardApi = {
  get: () => request<DashboardData>("/dashboard"),
};

// ── Notifications API ────────────────────────────────────────────────────────
export interface NotificationData {
  id: number;
  recipientRole: string;
  recipientUserId?: number;
  title: string;
  message: string;
  type: string;
  read: boolean;
  createdAt: string;
}

export const notificationsApi = {
  get: (role?: string, userId?: number) => request<NotificationData[]>(`/notifications?role=${role ?? "CITIZEN"}${userId ? `&userId=${userId}` : ""}`),
  markAsRead: (id: number) => request<void>(`/notifications/${id}/read`, { method: "PUT" }),
};

// ── Audit Logs API ───────────────────────────────────────────────────────────
export interface AuditLogData {
  id: number;
  userEmail: string;
  role: string;
  action: string;
  details: string;
  ipAddress: string;
  timestamp: string;
}

export const auditLogsApi = {
  get: (query?: string) => request<AuditLogData[]>(`/admin/audit-logs${query ? `?query=${encodeURIComponent(query)}` : ""}`),
};

// ── SHAP Explainability & GIS API ─────────────────────────────────────────────
export interface ShapFeature {
  feature: string;
  weight: number;
  percentage: number;
  impactType: "POSITIVE" | "NEGATIVE";
  description: string;
}

export interface ShapExplanationResponse {
  modelType: string;
  explanationSummary: string;
  features: ShapFeature[];
}

export interface GisConflictItem {
  conflictId: string;
  projectA: any;
  projectB: any;
  distanceMeters: number;
  overlapPercentage: number;
  conflictLat: number;
  conflictLng: number;
  riskLevel: "HIGH" | "MEDIUM" | "LOW";
  reason: string;
}

export interface GisAnalysisResponse {
  totalProjects: number;
  totalConflicts: number;
  spatialConflicts: GisConflictItem[];
  heatmapPoints: [number, number, number][];
}

export interface GisComplaintPoint {
  id: number;
  category: string;
  zone: string;
  status: string;
  latitude: number | null;
  longitude: number | null;
  createdAt: string;
}

export interface GisProjectPoint {
  id: number;
  projectName: string;
  department: string;
  projectType: string;
  zone: string;
  status: string;
  latitude: number | null;
  longitude: number | null;
  createdAt: string;
}

export interface GisHotspotCluster {
  clusterId: string;
  centerLatitude: number;
  centerLongitude: number;
  radiusMeters: number;
  complaintCount: number;
  associatedComplaintIds: number[];
  densityPerKm2: number;
  unresolvedCount: number;
  severityScore: number;
  severity: "LOW" | "MEDIUM" | "HIGH";
}

export interface GisHotspotResponse {
  clusters: GisHotspotCluster[];
  isolatedComplaints: number[];
  totalComplaints: number;
  validCoordinateCount: number;
  missingCoordinateCount: number;
  invalidCoordinateCount: number;
  epsMeters: number;
  minSamples: number;
  mlUnavailable?: boolean;
  complaintPoints: GisComplaintPoint[];
  projectPoints: GisProjectPoint[];
}

export const shapApi = {
  getExplanation: (payload: Record<string, any>) =>
    fetch(`${ML_BASE}/predict/shap-explanation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((res) => res.json() as Promise<ShapExplanationResponse>),
};

export const gisApi = {
  getConflictAnalysis: (projects: any[]) =>
    fetch(`${ML_BASE}/predict/gis-conflict-analyzer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ projects }),
    }).then((res) => res.json() as Promise<GisAnalysisResponse>),
  getHotspots: (filters?: {
    department?: string;
    category?: string;
    dateFrom?: string;
    dateTo?: string;
  }) => {
    const params = new URLSearchParams();
    if (filters?.department && filters.department !== "ALL") params.set("department", filters.department);
    if (filters?.category && filters.category !== "ALL") params.set("category", filters.category);
    if (filters?.dateFrom) params.set("dateFrom", filters.dateFrom);
    if (filters?.dateTo) params.set("dateTo", filters.dateTo);
    const query = params.toString();
    return request<GisHotspotResponse>(`/gis/hotspots${query ? `?${query}` : ""}`);
  },
};

// ── Reports & PDF Export API ──────────────────────────────────────────────────
export const reportsApi = {
  getComplaintPdfUrl: (id: number) => `${BASE}/reports/complaint/${id}/pdf`,
  getProjectPdfUrl: (id: number) => `${BASE}/reports/project/${id}/pdf`,
  getAnalyticsPdfUrl: (timeRange = "30d") => `${BASE}/reports/analytics/monthly/pdf?timeRange=${timeRange}`,
};

export const exportApi = {
  getComplaintsExcelUrl: () => `${BASE}/export/complaints`,
  getProjectsExcelUrl: () => `${BASE}/export/projects`,
  getAuditLogsExcelUrl: () => `${BASE}/export/audit-logs`,
};

// ── Weather Risk API ──────────────────────────────────────────────────────────
export interface ProjectWeatherRiskData {
  id: number;
  projectId: number;
  workabilityScore: number;
  riskLevel: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  recommendedAction: "CONTINUE" | "CAUTION" | "REVIEW" | "DELAY" | "STOP" | "PRIORITIZE";
  delayHours: number;
  weatherSummary: string;
  riskReasons: string;
  createdAt: string;
}

export const weatherApi = {
  getCurrent: (zone = "Zone 1") => request<any>(`/weather/current?zone=${encodeURIComponent(zone)}`),
  getAllRisks: () => request<ProjectWeatherRiskData[]>("/weather/risk/projects"),
  getProjectRisk: (id: number) => request<ProjectWeatherRiskData>(`/weather/risk/project/${id}`),
  evaluateRisk: (id: number) => request<ProjectWeatherRiskData>(`/weather/risk/evaluate/${id}`, { method: "POST" }),
};

// ── Admin Users & Roles API ──────────────────────────────────────────────────
export interface UserData {
  id: number;
  name: string;
  email: string;
  role: string;
  department: string;
  employeeId?: string;
  phone?: string;
  createdAt?: string;
}

export const adminApi = {
  getUsers: () => request<UserData[]>("/admin/users"),
  createUser: (body: any) => request<UserData>("/admin/users", { method: "POST", body: JSON.stringify(body) }),
  updateUser: (id: number, body: any) => request<UserData>(`/admin/users/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteUser: (id: number) => request<void>(`/admin/users/${id}`, { method: "DELETE" }),
};

// ── Chatbot API ───────────────────────────────────────────────────────────────
export interface ChatbotResultCard {
  title: string;
  subtitle: string;
  badge?: string;
}

export interface ChatbotResponse {
  intent: string;
  reply: string;
  data: ChatbotResultCard[];
  sources?: string[];
  suggestions: string[];
  aiPowered?: boolean;
  language?: "en" | "ta";
}

export interface ChatbotHistoryTurn {
  id: string;
  sender: "user" | "bot";
  text: string;
  intent: string;
  cards: ChatbotResultCard[];
  sources: string[];
  suggestions: string[];
  aiPowered?: boolean;
  timestamp: string;
}

export interface ChatbotStatusResponse {
  llmConfigured: boolean;
  provider: string;
  model: string;
  streamingEnabled: boolean;
}

export interface ChatbotStreamCallbacks {
  onStatus?: (text: string) => void;
  onToken?: (delta: string) => void;
  onResult?: (
    payload: Pick<ChatbotResponse, "intent" | "data" | "sources" | "suggestions" | "aiPowered" | "language">
  ) => void;
  onDone?: () => void;
}

function processSseFrame(frame: string, callbacks: ChatbotStreamCallbacks) {
  if (!frame.trim()) return;
  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of frame.split(/\r?\n/)) {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }

  if (dataLines.length === 0) return;
  let payload: any;
  try {
    payload = JSON.parse(dataLines.join("\n"));
  } catch {
    return;
  }

  if (eventName === "status") {
    callbacks.onStatus?.(payload.text ?? "");
  } else if (eventName === "token") {
    callbacks.onToken?.(payload.delta ?? "");
  } else if (eventName === "result") {
    callbacks.onResult?.({
      intent: payload.intent ?? "SEARCH",
      data: payload.data ?? [],
      sources: payload.sources ?? [],
      suggestions: payload.suggestions ?? [],
      aiPowered: payload.aiPowered ?? false,
      language: payload.language,
    });
  } else if (eventName === "error") {
    throw new Error(payload.message ?? "Stream error");
  } else if (eventName === "done") {
    callbacks.onDone?.();
  }
}

export const chatbotApi = {
  getStatus: () => request<ChatbotStatusResponse>("/chatbot/status"),

  query: (message: string) =>
    request<ChatbotResponse>("/chatbot/query", {
      method: "POST",
      body: JSON.stringify({ message }),
    }),

  getHistory: () => request<ChatbotHistoryTurn[]>("/chatbot/history"),

  clearHistory: () => request<void>("/chatbot/history", { method: "DELETE" }),

  streamQuery: async (
    message: string,
    callbacks: ChatbotStreamCallbacks,
    signal?: AbortSignal
  ): Promise<void> => {
    const user = (() => {
      if (typeof window === "undefined" || typeof sessionStorage === "undefined") return {};
      try {
        return JSON.parse(sessionStorage.getItem("user") ?? "{}");
      } catch {
        return {};
      }
    })();
    const token = user?.token ?? "";
    const res = await fetch(`${BASE}/chatbot/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream, application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ message }),
      signal,
    });

    if (!res.ok || !res.body) {
      const err = await res.json().catch(() => ({ message: res.statusText }));
      throw new Error(err.message ?? "Stream request failed");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split(/\r?\n\r?\n/);
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          processSseFrame(frame, callbacks);
        }
      }

      buffer += decoder.decode();
      if (buffer.trim()) {
        processSseFrame(buffer, callbacks);
      }
    } finally {
      reader.releaseLock();
    }
  },
};
