import { createFileRoute, Link } from "@tanstack/react-router";
import { useState, useEffect, useCallback, useRef } from "react";
import {
  Building2,
  Send,
  CheckCircle2,
  Clock,
  Megaphone,
  Bell,
  Search,
  AlertTriangle,
  Droplets,
  Zap,
  Trash2,
  Construction,
  Waves,
  User,
  BadgeCheck,
  Info,
  Loader2,
  ListChecks,
  FileText,
  Mic,
  Square,
  X,
  Sparkles,
  Volume2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  complaintsApi,
  alertsApi,
  downloadFileWithAuth,
  ComplaintData,
  AlertData,
  ComplaintClassifyResponse,
  VoiceTranscribeResponse,
} from "@/lib/api";
import { toast } from "sonner";
import { processCitizenComplaintTranslation } from "@/lib/geminiTranslate";
import { useLanguage, LanguageSwitcher } from "@/lib/i18n";

export const Route = createFileRoute("/citizen")({
  head: () => ({
    meta: [
      { title: "Citizen Portal — URBAN PULSE Platform" },
      {
        name: "description",
        content: "Report civic issues, track complaints, and view city alerts.",
      },
    ],
  }),
  component: CitizenDashboard,
});

const CATEGORIES = [
  "Road Damage",
  "Water Leakage",
  "Street Light Failure",
  "Garbage Issue",
  "Drainage Problem",
];
const ZONES = ["Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5", "Zone 6", "Zone 7"];

const statusColor: Record<string, string> = {
  SUBMITTED: "text-[#3B82F6] bg-[#3B82F6]/10 font-bold border border-[#3B82F6]/30",
  UNDER_REVIEW: "text-[#F59E0B] bg-[#F59E0B]/10 font-bold border border-[#F59E0B]/30",
  ASSIGNED: "text-purple-600 bg-purple-100 font-bold border border-purple-300",
  IN_PROGRESS: "text-amber-600 bg-amber-100 font-bold border border-amber-300",
  RESOLVED: "text-[#16A34A] bg-[#16A34A]/10 font-bold border border-[#16A34A]/30",
};

const statusLabel: Record<string, string> = {
  SUBMITTED: "Submitted",
  UNDER_REVIEW: "Under Review",
  ASSIGNED: "Assigned",
  IN_PROGRESS: "In Progress",
  RESOLVED: "Resolved",
};

const getBackendHost = () => {
  const envUrl = (import.meta as any).env?.VITE_API_BASE_URL;
  if (envUrl) {
    return envUrl.replace(/\/api\/?$/, "");
  }
  return "http://localhost:8082";
};

type Tab = "report" | "myreports" | "track" | "alerts";

function encodeWavMono16k(
  chunks: Float32Array[],
  inputSampleRate: number,
  maxSeconds = 60
): { blob: Blob; rms: number; durationSeconds: number } {
  const totalInput = chunks.reduce((acc, c) => acc + c.length, 0);
  if (totalInput === 0 || !inputSampleRate) {
    return { blob: new Blob([], { type: "audio/wav" }), rms: 0, durationSeconds: 0 };
  }

  const maxInputSamples = Math.floor(inputSampleRate * maxSeconds);
  const startOffset = Math.max(0, totalInput - maxInputSamples);
  const merged = new Float32Array(Math.min(totalInput, maxInputSamples));
  let written = 0;
  let skipped = 0;
  for (const chunk of chunks) {
    if (skipped + chunk.length <= startOffset) {
      skipped += chunk.length;
      continue;
    }
    const sliceStart = Math.max(0, startOffset - skipped);
    const slice = sliceStart > 0 ? chunk.subarray(sliceStart) : chunk;
    merged.set(slice, written);
    written += slice.length;
    skipped += chunk.length;
  }

  const targetRate = 16000;
  const ratio = inputSampleRate / targetRate;
  const targetLen = Math.max(1, Math.floor(merged.length / ratio));
  const buffer = new ArrayBuffer(44 + targetLen * 2);
  const view = new DataView(buffer);

  const writeString = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  writeString(0, "RIFF");
  view.setUint32(4, 36 + targetLen * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, "data");
  view.setUint32(40, targetLen * 2, true);

  let sumSq = 0;
  for (let i = 0; i < targetLen; i++) {
    const srcIdx = i * ratio;
    const i0 = Math.floor(srcIdx);
    const i1 = Math.min(merged.length - 1, i0 + 1);
    const frac = srcIdx - i0;
    const sample = merged[i0] + (merged[i1] - merged[i0]) * frac;
    const clamped = Math.max(-1, Math.min(1, sample));
    sumSq += clamped * clamped;
    view.setInt16(44 + i * 2, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
  }

  return {
    blob: new Blob([buffer], { type: "audio/wav" }),
    rms: Math.sqrt(sumSq / targetLen),
    durationSeconds: targetLen / targetRate,
  };
}

function CitizenDashboard() {
  const [user, setUser] = useState<{ id?: number; name?: string; email?: string; role?: string }>({});
  const [activeTab, setActiveTab] = useState<Tab>("report");

  // Form State
  const [category, setCategory] = useState(CATEGORIES[0]);
  const [zone, setZone] = useState(ZONES[0]);
  const [address, setAddress] = useState("");
  const [phone, setPhone] = useState("");
  const [latitude, setLatitude] = useState<number | null>(null);
  const [longitude, setLongitude] = useState<number | null>(null);
  const [locating, setLocating] = useState(false);
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedId, setSubmittedId] = useState<number | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);

  // Phase 2C: Voice Complaint Recording, ASR & NLP Classification State
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [micPermissionError, setMicPermissionError] = useState<string | null>(null);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioFileName, setAudioFileName] = useState("voice_complaint.webm");
  const [audioPreviewUrl, setAudioPreviewUrl] = useState<string | null>(null);
  const [transcribingVoice, setTranscribingVoice] = useState(false);
  const [voiceResult, setVoiceResult] = useState<VoiceTranscribeResponse | null>(null);
  const [liveSpeechDraft, setLiveSpeechDraft] = useState("");
  const [liveWhisperActive, setLiveWhisperActive] = useState(false);
  const [liveDetectedLanguage, setLiveDetectedLanguage] = useState<string | null>(null);
  const [classifyingText, setClassifyingText] = useState(false);
  const [nlpResult, setNlpResult] = useState<ComplaintClassifyResponse | null>(null);
  const [manualCategorySelected, setManualCategorySelected] = useState(false);
  const [voiceLanguage, setVoiceLanguage] = useState<"auto" | "en" | "ta">("auto");

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<BlobPart[]>([]);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const liveStreamTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const scriptNodeRef = useRef<ScriptProcessorNode | null>(null);
  const pcmBuffersRef = useRef<Float32Array[]>([]);
  const pcmSampleRateRef = useRef<number>(16000);
  const inFlightLiveRef = useRef(false);
  const isRecordingActiveRef = useRef(false);
  const preRecordingTextRef = useRef("");
  const userEditedDuringSpeechRef = useRef(false);
  const cancelRecordingFlagRef = useRef(false);
  const descriptionRef = useRef("");
  const liveDraftRef = useRef("");

  // Data State
  const [complaints, setComplaints] = useState<ComplaintData[]>([]);
  const [alerts, setAlerts] = useState<AlertData[]>([]);
  const [searchTrackingId, setSearchTrackingId] = useState("");
  const [trackedComplaint, setTrackedComplaint] = useState<ComplaintData | null>(null);
  const [trackError, setTrackError] = useState(false);

  // Complaints Table Search, Filter, Sort & Pagination State
  const [reportsSearch, setReportsSearch] = useState("");
  const [reportsCategory, setReportsCategory] = useState("ALL");
  const [reportsStatus, setReportsStatus] = useState("ALL");
  const [reportsSort, setReportsSort] = useState("newest");
  const [reportsPage, setReportsPage] = useState(1);
  const [reportsPageSize, setReportsPageSize] = useState(5);

  useEffect(() => {
    try {
      const savedUser = JSON.parse(sessionStorage.getItem("user") ?? "{}");
      setUser(savedUser);
      if (savedUser.phone) setPhone(savedUser.phone);
    } catch {}
  }, []);

  useEffect(() => {
    setReportsPage(1);
  }, [reportsSearch, reportsCategory, reportsStatus, reportsSort, reportsPageSize]);

  const loadComplaints = useCallback(() => {
    if (user.id) {
      complaintsApi
        .getByUser(user.id)
        .then(setComplaints)
        .catch(() => {
          complaintsApi.getAll().then((all) => setComplaints(all.filter((c) => c.userId === user.id || c.userName === user.name))).catch(() => {});
        });
    } else if (user.name) {
      complaintsApi
        .getAll()
        .then((all) => setComplaints(all.filter((c) => c.userName === user.name)))
        .catch(() => {});
    } else {
      setComplaints([]);
    }
  }, [user.id, user.name]);

  const loadAlerts = useCallback(() => {
    alertsApi
      .getActive()
      .then(setAlerts)
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadComplaints();
    loadAlerts();
  }, [activeTab, loadComplaints, loadAlerts]);

  const captureLocation = () => {
    if (!navigator.geolocation) {
      toast.error("Location services are not available in this browser.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatitude(position.coords.latitude);
        setLongitude(position.coords.longitude);
        setLocating(false);
        toast.success("Complaint location captured.");
      },
      () => {
        setLocating(false);
        toast.error("Unable to capture your location.");
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 300000 }
    );
  };

  useEffect(() => {
    descriptionRef.current = description;
  }, [description]);

  useEffect(() => {
    liveDraftRef.current = liveSpeechDraft;
  }, [liveSpeechDraft]);

  useEffect(() => {
    return () => {
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      if (liveStreamTimerRef.current) clearInterval(liveStreamTimerRef.current);
      if (audioContextRef.current) {
        try {
          audioContextRef.current.close();
        } catch {}
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
    };
  }, [audioPreviewUrl]);

  const formatDuration = (secs: number) => {
    const mins = Math.floor(secs / 60);
    const rem = secs % 60;
    return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  };

  const cleanupMediaTracks = () => {
    isRecordingActiveRef.current = false;
    setLiveWhisperActive(false);
    if (recordingTimerRef.current) {
      clearInterval(recordingTimerRef.current);
      recordingTimerRef.current = null;
    }
    if (liveStreamTimerRef.current) {
      clearInterval(liveStreamTimerRef.current);
      liveStreamTimerRef.current = null;
    }
    if (scriptNodeRef.current) {
      try {
        scriptNodeRef.current.disconnect();
      } catch {}
      scriptNodeRef.current = null;
    }
    if (audioContextRef.current) {
      try {
        audioContextRef.current.close();
      } catch {}
      audioContextRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
  };

  const applyNlpResult = (
    cls: ComplaintClassifyResponse | null | undefined,
    options?: { silentToast?: boolean }
  ) => {
    if (!cls) return;
    setNlpResult(cls);
    setManualCategorySelected(false);
    if (!cls.lowConfidence && cls.predictedCategory && CATEGORIES.includes(cls.predictedCategory)) {
      setCategory(cls.predictedCategory);
      if (!options?.silentToast) {
        toast.info(`AI suggested "${cls.predictedCategory}" (${Math.round(cls.confidence * 100)}% confidence). Please review and confirm before submitting.`);
      }
    } else if (cls.lowConfidence && !options?.silentToast) {
      toast.warning("Confidence is low. Please select the complaint category manually before submitting.");
    }
  };

  const handleTranscribeBlob = async (blob: Blob, fileName: string, baseExistingText?: string) => {
    if (!blob || blob.size === 0) {
      toast.error("Recorded audio is empty. Please record again.");
      return;
    }
    setTranscribingVoice(true);
    try {
      const existing = (baseExistingText ?? descriptionRef.current).trim();
      const res = await complaintsApi.transcribeVoice(blob, existing, voiceLanguage, fileName);
      setVoiceResult(res);

      if (res.processingStatus === "COMPLETED" && res.combinedText) {
        if (!userEditedDuringSpeechRef.current) {
          setDescription(res.combinedText);
        }
        setLiveSpeechDraft(res.transcription);
        setLiveDetectedLanguage(res.detectedLanguage || null);
        toast.success("Whisper voice transcription & NLP classification updated!");
        applyNlpResult(res.classification);
      } else {
        const draft = liveDraftRef.current.trim();
        if (draft && !userEditedDuringSpeechRef.current && (!existing || !existing.includes(draft))) {
          const merged = existing ? `${existing}\n${draft}` : draft;
          setDescription(merged);
          const cls = await complaintsApi.classifyText(merged).catch(() => null);
          applyNlpResult(cls);
        } else if (res.classification) {
          applyNlpResult(res.classification);
        }
        if (res.error) {
          toast.warning(res.error);
        }
      }
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Voice transcription failed.");
    } finally {
      setTranscribingVoice(false);
    }
  };

  const startRecording = async () => {
    setMicPermissionError(null);
    setVoiceResult(null);
    setLiveSpeechDraft("");
    setLiveDetectedLanguage(null);
    liveDraftRef.current = "";
    preRecordingTextRef.current = descriptionRef.current.trim();
    userEditedDuringSpeechRef.current = false;
    pcmBuffersRef.current = [];
    inFlightLiveRef.current = false;

    if (typeof window === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      const msg = "Microphone recording (MediaRecorder) is not supported in this browser. Please enter your complaint manually.";
      setMicPermissionError(msg);
      toast.error(msg);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      audioChunksRef.current = [];
      cancelRecordingFlagRef.current = false;

      // Capture raw 16kHz mono PCM alongside MediaRecorder for real-time Whisper chunking
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (AudioCtx) {
        try {
          const ctx = new AudioCtx();
          const source = ctx.createMediaStreamSource(stream);
          const processor = ctx.createScriptProcessor(4096, 1, 1);
          const silentGain = ctx.createGain();
          silentGain.gain.value = 0;
          pcmSampleRateRef.current = ctx.sampleRate || 16000;
          processor.onaudioprocess = (ev) => {
            if (!isRecordingActiveRef.current) return;
            const inputData = ev.inputBuffer.getChannelData(0);
            pcmBuffersRef.current.push(new Float32Array(inputData));
          };
          source.connect(processor);
          processor.connect(silentGain);
          silentGain.connect(ctx.destination);
          audioContextRef.current = ctx;
          scriptNodeRef.current = processor;
        } catch {}
      }

      const preferredTypes = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
      const supportedType = preferredTypes.find((t) => MediaRecorder.isTypeSupported?.(t));
      const recorder = supportedType ? new MediaRecorder(stream, { mimeType: supportedType }) : new MediaRecorder(stream);
      const ext = (supportedType || recorder.mimeType || "").includes("ogg")
        ? ".ogg"
        : (supportedType || recorder.mimeType || "").includes("mp4")
          ? ".m4a"
          : ".webm";
      const targetName = `voice_complaint${ext}`;
      setAudioFileName(targetName);

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          audioChunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = () => {
        const finalWav = encodeWavMono16k(pcmBuffersRef.current, pcmSampleRateRef.current, 60);
        cleanupMediaTracks();
        setIsRecording(false);
        if (cancelRecordingFlagRef.current) {
          cancelRecordingFlagRef.current = false;
          audioChunksRef.current = [];
          pcmBuffersRef.current = [];
          return;
        }
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size === 0) {
          toast.error("Recording was empty. Please speak into the microphone and try again.");
          return;
        }
        if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
        const url = URL.createObjectURL(blob);
        setAudioBlob(blob);
        setAudioPreviewUrl(url);
        const asrBlob = finalWav.blob.size > 44 ? finalWav.blob : blob;
        const asrName = finalWav.blob.size > 44 ? "voice_complaint.wav" : targetName;
        handleTranscribeBlob(asrBlob, asrName, preRecordingTextRef.current);
      };

      mediaRecorderRef.current = recorder;
      isRecordingActiveRef.current = true;
      recorder.start(250);
      setRecordingSeconds(0);
      setIsRecording(true);
      recordingTimerRef.current = setInterval(() => {
        setRecordingSeconds((s) => s + 1);
      }, 1000);

      // Real-time Whisper streaming + live NLP classification every 1.8 seconds while speaking
      liveStreamTimerRef.current = setInterval(async () => {
        if (!isRecordingActiveRef.current || inFlightLiveRef.current) return;
        const { blob: liveWav, rms, durationSeconds } = encodeWavMono16k(
          pcmBuffersRef.current,
          pcmSampleRateRef.current,
          20
        );
        if (durationSeconds < 0.6 || rms < 0.002 || liveWav.size <= 44) return;

        inFlightLiveRef.current = true;
        setLiveWhisperActive(true);
        try {
          const liveRes = await complaintsApi.streamVoiceChunk(
            liveWav,
            preRecordingTextRef.current,
            voiceLanguage,
            "live_chunk.wav"
          );
          if (!isRecordingActiveRef.current) return;
          if (liveRes.processingStatus === "COMPLETED" && liveRes.transcription) {
            setLiveSpeechDraft(liveRes.transcription);
            setLiveDetectedLanguage(liveRes.detectedLanguage || null);
            if (!userEditedDuringSpeechRef.current && liveRes.combinedText) {
              setDescription(liveRes.combinedText);
            }
            if (liveRes.classification) {
              applyNlpResult(liveRes.classification, { silentToast: true });
            }
          }
        } catch {
          // Live stream is best-effort; final transcription runs reliably on Stop
        } finally {
          inFlightLiveRef.current = false;
          setLiveWhisperActive(false);
        }
      }, 1800);
    } catch (err: any) {
      cleanupMediaTracks();
      const msg = err?.name === "NotAllowedError"
        ? "Microphone permission was denied. Allow microphone access or type your complaint manually."
        : "Unable to access microphone device. Please check permissions or enter your complaint manually.";
      setMicPermissionError(msg);
      toast.error(msg);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  };

  const cancelRecording = () => {
    cancelRecordingFlagRef.current = true;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupMediaTracks();
      setIsRecording(false);
    }
    setRecordingSeconds(0);
    setLiveSpeechDraft("");
    toast.info("Voice recording cancelled.");
  };

  const discardAudio = () => {
    if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
    setAudioBlob(null);
    setAudioPreviewUrl(null);
    setVoiceResult(null);
    setLiveSpeechDraft("");
  };

  const handleClassifyText = async () => {
    if (!description.trim()) {
      toast.error("Enter or record complaint text first.");
      return;
    }
    setClassifyingText(true);
    try {
      const res = await complaintsApi.classifyText(description.trim());
      applyNlpResult(res);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Category classification failed.");
    } finally {
      setClassifyingText(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!description.trim()) {
      toast.error("Please fill in issue description");
      return;
    }
    if (!imageFile && !audioBlob) {
      toast.error("Please upload an evidence image/video or attach a voice recording!");
      return;
    }
    if (nlpResult && !manualCategorySelected) {
      toast.error(
        nlpResult.lowConfidence
          ? "AI category confidence is low — please confirm or choose the Issue Category manually before submitting."
          : "Please review the editable transcript and confirm the suggested Issue Category before submitting."
      );
      return;
    }
    if ((latitude == null) !== (longitude == null)) {
      toast.error("Provide both latitude and longitude, or leave both blank");
      return;
    }
    if (latitude != null && (latitude < -90 || latitude > 90)) {
      toast.error("Latitude must be between -90 and 90");
      return;
    }
    if (longitude != null && (longitude < -180 || longitude > 180)) {
      toast.error("Longitude must be between -180 and 180");
      return;
    }
    setSubmitting(true);
    try {
      // Automatically detect Tamil input and translate to English for Officers using Gemini AI
      const { isTamil, finalDescription } = await processCitizenComplaintTranslation(description);

      const created = await complaintsApi.create({
        userId: user.id ?? 1,
        userName: user.name ?? "Citizen User",
        category,
        description: finalDescription,
        zone,
        address,
        phone,
        image: imageFile ?? undefined,
        audio: audioBlob ?? undefined,
        audioFilename: audioFileName,
        latitude,
        longitude,
      });
      setSubmittedId(created.id);
      if (isTamil) {
        toast.success("தமிழ் புகார் பெறப்பட்டது! (Gemini AI translated to English for Officer review)");
      } else {
        toast.success("Complaint submitted successfully!");
      }
      setDescription("");
      setAddress("");
      setLatitude(null);
      setLongitude(null);
      setImageFile(null);
      discardAudio();
      setNlpResult(null);
      setManualCategorySelected(false);
      loadComplaints();
    } catch {
      toast.error("Failed to submit complaint");
    } finally {
      setSubmitting(false);
    }
  };

  const handleTrackSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setTrackError(false);
    const id = parseInt(searchTrackingId.replace("#", "").trim(), 10);
    if (isNaN(id)) {
      setTrackError(true);
      setTrackedComplaint(null);
      return;
    }
    const found = complaints.find((c) => c.id === id);
    if (found) {
      setTrackedComplaint(found);
    } else {
      setTrackError(true);
      setTrackedComplaint(null);
    }
  };

  const fieldClass =
    "mt-1 w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#0F172A] outline-none focus:border-[#1E3A8A] focus:ring-1 focus:ring-[#1E3A8A]";

  const { t, tText } = useLanguage();

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#0F172A]">
      {/* Navbar Header */}
      <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-[#1E3A8A] text-white shadow-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 md:px-6">
          <div className="flex items-center gap-3">
            <Link to="/" className="flex items-center gap-2">
              <div className="grid h-9 w-9 place-items-center rounded-lg bg-[#3B82F6] text-white font-black">
                UP
              </div>
              <span className="font-extrabold text-sm text-white tracking-wide">{t.appName}</span>
            </Link>
            <span className="hidden sm:inline text-xs text-blue-200 border-l border-blue-800 pl-3">
              Citizen Civic Services Portal
            </span>
          </div>

          <div className="flex items-center gap-3">
            <LanguageSwitcher />

            <Button
              variant="ghost"
              size="sm"
              onClick={() => setActiveTab("alerts")}
              className="relative text-blue-100 hover:bg-blue-800 hover:text-white"
            >
              <Bell className="h-4 w-4" />
              {alerts.length > 0 && (
                <span className="absolute -top-1 -right-1 grid h-4 w-4 place-items-center rounded-full bg-[#DC2626] text-[9px] font-black text-white">
                  {alerts.length}
                </span>
              )}
            </Button>

            <div className="flex items-center gap-2 text-xs">
              <User className="h-4 w-4 text-blue-300" />
              <span className="font-bold">{user.name ?? "Citizen"}</span>
            </div>
            <Button asChild size="sm" variant="outline" className="text-xs font-bold border-blue-400 text-white bg-transparent hover:bg-blue-800">
              <Link to="/login">{t.signOut}</Link>
            </Button>
          </div>
        </div>
      </header>

      {/* Main Content Body */}
      <main className="mx-auto max-w-6xl px-4 py-6 md:px-6 space-y-6">
        {/* Navigation Tabs */}
        <div className="flex rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-1 shadow-sm overflow-x-auto">
          {[
            { id: "report", label: tText("Submit Grievance"), icon: Megaphone },
            { id: "myreports", label: `${tText("My Complaints")} (${complaints.length})`, icon: Clock },
            { id: "track", label: tText("Track Complaint"), icon: Search },
            { id: "alerts", label: `${tText("City Advisory Alerts")} (${alerts.length})`, icon: Bell },
          ].map((tabItem) => (
            <button
              key={tabItem.id}
              onClick={() => setActiveTab(tabItem.id as Tab)}
              className={cn(
                "flex items-center gap-2 rounded-md px-4 py-2 text-xs font-bold whitespace-nowrap transition-all flex-1 justify-center",
                activeTab === tabItem.id
                  ? "bg-[#1E3A8A] text-white shadow-sm"
                  : "text-slate-600 hover:bg-[#F8FAFC] hover:text-[#0F172A]"
              )}
            >
              <tabItem.icon className="h-4 w-4" />
              {tabItem.label}
            </button>
          ))}
        </div>

        {/* TAB 1: Report Issue */}
        {activeTab === "report" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-6 shadow-sm space-y-4">
              <div className="border-b border-[#E2E8F0] pb-3">
                <h2 className="text-lg font-black text-[#0F172A]">Submit Civic Infrastructure Complaint</h2>
                <p className="text-xs text-slate-600 font-medium mt-0.5">
                  Report road damage, water leaks, or drainage issues directly to municipal departments.
                </p>
              </div>

              {submittedId ? (
                <div className="p-6 text-center space-y-3 bg-[#16A34A]/5 border border-[#16A34A]/30 rounded-lg">
                  <CheckCircle2 className="h-10 w-10 text-[#16A34A] mx-auto" />
                  <h3 className="text-base font-bold text-[#0F172A]">Complaint Submitted Successfully</h3>
                  <p className="text-xs text-slate-600 font-medium">
                    Tracking Identifier: <span className="font-extrabold text-[#1E3A8A]">#{submittedId}</span>
                  </p>
                  <div className="flex justify-center gap-3 pt-2">
                    <Button
                      size="sm"
                      onClick={() => setSubmittedId(null)}
                      className="bg-slate-700 hover:bg-slate-800 text-white font-bold text-xs"
                    >
                      Submit Another Report
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => {
                        setSubmittedId(null);
                        setActiveTab("myreports");
                        loadComplaints();
                      }}
                      className="bg-[#1E3A8A] hover:bg-[#1E3A8A]/90 text-white font-bold text-xs gap-1.5"
                    >
                      <ListChecks className="h-4 w-4" /> View My Complaints History
                    </Button>
                  </div>
                </div>
              ) : (
                <form onSubmit={handleSubmit} className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs font-bold text-[#0F172A] flex items-center justify-between">
                        <span>Issue Category *</span>
                        {nlpResult && !nlpResult.lowConfidence && nlpResult.predictedCategory && (
                          <span className="text-[10px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">
                            AI: {nlpResult.predictedCategory} ({Math.round(nlpResult.confidence * 100)}%{nlpResult.language ? ` · ${nlpResult.language}` : ""})
                          </span>
                        )}
                      </label>
                      <select
                        value={category}
                        onChange={(e) => {
                          setCategory(e.target.value);
                          setManualCategorySelected(true);
                        }}
                        className={cn(
                          fieldClass,
                          nlpResult && !manualCategorySelected && "border-amber-500 ring-1 ring-amber-400"
                        )}
                      >
                        {CATEGORIES.map((c) => (
                          <option key={c} value={c} className="bg-white text-[#0F172A]">{c}</option>
                        ))}
                      </select>
                      {nlpResult?.lowConfidence && (
                        <p className="mt-1 text-[11px] font-semibold text-amber-700">
                          Low classification confidence ({Math.round(nlpResult.confidence * 100)}% &lt; {Math.round(nlpResult.threshold * 100)}%). Please confirm category manually.
                        </p>
                      )}
                      {nlpResult && (
                        <label className="mt-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-[#0F172A] cursor-pointer">
                          <input
                            type="checkbox"
                            checked={manualCategorySelected}
                            onChange={(e) => setManualCategorySelected(e.target.checked)}
                            className="h-3.5 w-3.5 accent-[#1E3A8A]"
                          />
                          Confirm category &quot;{category}&quot; before submitting
                        </label>
                      )}
                    </div>

                    <div className="flex items-center gap-3">
                      <Button type="button" variant="outline" size="sm" onClick={captureLocation} disabled={locating}>
                        {locating ? "Capturing..." : "Capture complaint location"}
                      </Button>
                      {latitude != null && longitude != null && (
                        <span className="text-xs font-medium text-slate-600">
                          {latitude.toFixed(6)}, {longitude.toFixed(6)}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs font-bold text-[#0F172A]">Manual Latitude (optional)</label>
                      <input
                        type="number"
                        min={-90}
                        max={90}
                        step="any"
                        value={latitude ?? ""}
                        onChange={(e) => setLatitude(e.target.value === "" ? null : Number(e.target.value))}
                        placeholder="e.g. 13.0827"
                        className={fieldClass}
                      />
                    </div>
                    <div>
                      <label className="text-xs font-bold text-[#0F172A]">Manual Longitude (optional)</label>
                      <input
                        type="number"
                        min={-180}
                        max={180}
                        step="any"
                        value={longitude ?? ""}
                        onChange={(e) => setLongitude(e.target.value === "" ? null : Number(e.target.value))}
                        placeholder="e.g. 80.2707"
                        className={fieldClass}
                      />
                    </div>

                    <div>
                      <label className="text-xs font-bold text-[#0F172A]">Municipal Zone *</label>
                      <select value={zone} onChange={(e) => setZone(e.target.value)} className={fieldClass}>
                        {ZONES.map((z) => (
                          <option key={z} value={z} className="bg-white text-[#0F172A]">{z}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs font-bold text-[#0F172A]">Contact Phone Number *</label>
                      <input
                        type="tel"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="e.g. +91 9876543210"
                        className={fieldClass}
                        required
                      />
                    </div>

                    <div>
                      <label className="text-xs font-bold text-[#0F172A]">Specific Address / Street Landmark *</label>
                      <input
                        type="text"
                        value={address}
                        onChange={(e) => setAddress(e.target.value)}
                        placeholder="e.g. Door No. 42, 2nd Main Road, Near Bus Stand"
                        className={fieldClass}
                        required
                      />
                    </div>
                  </div>

                  {/* Voice Complaint Recording & Speech-to-Text Panel */}
                  <div className="rounded-lg border border-[#3B82F6]/30 bg-[#F8FAFC] p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-xs font-bold text-[#0F172A] flex items-center gap-1.5">
                          <Mic className="h-4 w-4 text-[#1E3A8A]" /> Voice Complaint Registration (Optional)
                        </p>
                        <p className="text-[11px] text-slate-600">
                          Record your grievance by voice or continue typing manually below. Original text is never overwritten.
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          aria-label="Voice language"
                          value={voiceLanguage}
                          onChange={(e) => setVoiceLanguage(e.target.value as "auto" | "en" | "ta")}
                          disabled={isRecording || transcribingVoice}
                          className="h-8 rounded-md border border-[#E2E8F0] bg-white px-2 text-[11px] font-bold text-[#0F172A] outline-none"
                        >
                          <option value="auto">Auto (Tamil / English)</option>
                          <option value="en">English (IN / EN)</option>
                          <option value="ta">Tamil (தமிழ்)</option>
                        </select>
                        {!isRecording ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={startRecording}
                            disabled={transcribingVoice}
                            className="h-8 gap-1.5 border-[#1E3A8A] text-[#1E3A8A] font-bold text-xs"
                          >
                            <Mic className="h-3.5 w-3.5" /> Start Recording
                          </Button>
                        ) : (
                          <>
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-red-100 px-2.5 py-1 text-[11px] font-extrabold text-red-700">
                              <span className="h-2 w-2 rounded-full bg-red-600 animate-ping" />
                              Recording {formatDuration(recordingSeconds)}
                            </span>
                            <Button
                              type="button"
                              size="sm"
                              onClick={stopRecording}
                              className="h-8 gap-1.5 bg-[#1E3A8A] text-white font-bold text-xs"
                            >
                              <Square className="h-3 w-3" /> Stop
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={cancelRecording}
                              className="h-8 gap-1 border-red-300 text-red-700 font-bold text-xs"
                            >
                              <X className="h-3.5 w-3.5" /> Cancel
                            </Button>
                          </>
                        )}
                      </div>
                    </div>

                    {micPermissionError && (
                      <div className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-[11px] font-semibold text-amber-800">
                        {micPermissionError}
                      </div>
                    )}

                    {isRecording && (
                      <div className="rounded border border-blue-200 bg-blue-50/70 px-3 py-2 text-[11px] text-[#0F172A] space-y-1">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold text-[#1E3A8A] flex items-center gap-1.5">
                            {liveWhisperActive && <Loader2 className="h-3 w-3 animate-spin" />}
                            Whisper Real-Time Caption ({liveDetectedLanguage || voiceLanguage}):
                          </span>
                          {nlpResult && (
                            <span className={cn(
                              "text-[10px] font-bold px-1.5 py-0.5 rounded border",
                              nlpResult.lowConfidence
                                ? "bg-amber-50 border-amber-300 text-amber-800"
                                : "bg-emerald-50 border-emerald-300 text-emerald-800"
                            )}>
                              Live NLP: {nlpResult.suggestedCategory || "Pending"} ({Math.round(nlpResult.confidence * 100)}%)
                            </span>
                          )}
                        </div>
                        <p className="text-[#0F172A]">
                          {liveSpeechDraft || "Listening via Whisper ASR... speak in Tamil or English."}
                        </p>
                      </div>
                    )}

                    {audioPreviewUrl && !isRecording && (
                      <div className="space-y-2 rounded border border-[#E2E8F0] bg-white p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-[11px] font-bold text-[#0F172A] flex items-center gap-1.5">
                            <Volume2 className="h-3.5 w-3.5 text-[#1E3A8A]" /> Audio Preview ({formatDuration(recordingSeconds)})
                          </span>
                          <div className="flex items-center gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={transcribingVoice || !audioBlob}
                              onClick={() => audioBlob && handleTranscribeBlob(audioBlob, audioFileName)}
                              className="h-7 text-[11px] font-bold border-[#1E3A8A] text-[#1E3A8A]"
                            >
                              {transcribingVoice ? "Transcribing..." : "Re-Transcribe Audio"}
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              onClick={discardAudio}
                              className="h-7 text-[11px] font-bold text-red-600"
                            >
                              Remove Audio
                            </Button>
                          </div>
                        </div>
                        <audio controls src={audioPreviewUrl} className="w-full h-9" />
                        {voiceResult && (
                          <div className={cn(
                            "rounded px-2.5 py-1.5 text-[11px] font-medium border",
                            voiceResult.processingStatus === "COMPLETED"
                              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                              : "bg-amber-50 border-amber-200 text-amber-800"
                          )}>
                            <b>Speech Status ({voiceResult.processingStatus}):</b>{" "}
                            {voiceResult.processingStatus === "COMPLETED"
                              ? `Transcribed (${voiceResult.asrEngine || "ASR"}${voiceResult.detectedLanguage ? `, lang=${voiceResult.detectedLanguage}` : ""}): "${voiceResult.transcription}"`
                              : voiceResult.error || "Please review or enter complaint text below."}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="text-xs font-bold text-[#0F172A]">Description of Issue &amp; Location *</label>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={classifyingText || !description.trim()}
                        onClick={handleClassifyText}
                        className="h-7 gap-1 text-[11px] font-bold border-[#1E3A8A] text-[#1E3A8A]"
                      >
                        <Sparkles className="h-3 w-3" />
                        {classifyingText ? "Classifying..." : "Detect Category (NLP)"}
                      </Button>
                    </div>
                    <textarea
                      rows={4}
                      value={description}
                      onChange={(e) => {
                        if (isRecording) {
                          userEditedDuringSpeechRef.current = true;
                        }
                        setDescription(e.target.value);
                      }}
                      placeholder="Describe the issue details manually or use voice recording above..."
                      className={fieldClass}
                      required
                    />
                  </div>

                  <div className="mt-2">
                    <label className="text-xs font-bold text-[#0F172A]">
                      Attach Evidence (Image or Video){audioBlob ? " (optional when voice audio attached)" : " *"}
                    </label>
                    <input
                      type="file"
                      accept="image/*,video/*"
                      required={!audioBlob}
                      onChange={e => setImageFile(e.target.files?.[0] ?? null)}
                      className={fieldClass}
                    />
                  </div>

                  <Button
                    type="submit"
                    disabled={submitting}
                    className="w-full bg-[#1E3A8A] hover:bg-[#1E3A8A]/90 text-white font-extrabold text-xs h-10 shadow-sm gap-2"
                  >
                    {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                    Submit Complaint Entry
                  </Button>
                </form>
              )}
            </div>

            {/* Quick Helpline Info */}
            <div className="space-y-4">
              <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-5 shadow-sm space-y-3">
                <h3 className="font-bold text-sm text-[#0F172A] flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-[#1E3A8A]" /> Municipal Helplines
                </h3>
                <div className="space-y-2 text-xs font-medium">
                  <div className="p-2.5 rounded border border-[#E2E8F0] bg-[#F8FAFC]">
                    <span className="text-slate-500 font-bold block">ROAD & DRAINAGE CONTROL</span>
                    <span className="font-mono text-[#0F172A] font-bold">1800-425-7001</span>
                  </div>
                  <div className="p-2.5 rounded border border-[#E2E8F0] bg-[#F8FAFC]">
                    <span className="text-slate-500 font-bold block">WATER SUPPLY LEAKAGE</span>
                    <span className="font-mono text-[#0F172A] font-bold">1800-425-7002</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: My Complaints */}
        {activeTab === "myreports" && (
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-6 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <h2 className="text-base font-black text-[#0F172A]">My Registered Complaints</h2>
                <p className="text-xs text-slate-500 font-medium">Viewing civic issues submitted by your account ({user.name ?? "Citizen"})</p>
              </div>
            </div>

            {/* Filter, Search, Sort Toolbar */}
            <div className="p-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2.5 w-full sm:w-auto">
                  <div className="relative w-full sm:w-56">
                    <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                    <input
                      placeholder="Search ID, category, details..."
                      value={reportsSearch}
                      onChange={(e) => setReportsSearch(e.target.value)}
                      className="pl-8 h-8 w-full text-xs rounded border border-[#E2E8F0] bg-white text-[#0F172A] px-2 outline-none"
                    />
                  </div>

                  <div className="flex items-center gap-1 text-xs text-slate-600">
                    <span>Category:</span>
                    <select
                      value={reportsCategory}
                      onChange={(e) => setReportsCategory(e.target.value)}
                      className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 font-semibold text-[#0F172A]"
                    >
                      <option value="ALL">All Categories</option>
                      {CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>{cat}</option>
                      ))}
                    </select>
                  </div>

                  <div className="flex items-center gap-1 text-xs text-slate-600">
                    <span>Status:</span>
                    <select
                      value={reportsStatus}
                      onChange={(e) => setReportsStatus(e.target.value)}
                      className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 font-semibold text-[#0F172A]"
                    >
                      <option value="ALL">All Statuses</option>
                      <option value="SUBMITTED">Submitted</option>
                      <option value="UNDER_REVIEW">Under Review</option>
                      <option value="ASSIGNED">Assigned</option>
                      <option value="IN_PROGRESS">In Progress</option>
                      <option value="RESOLVED">Resolved</option>
                    </select>
                  </div>

                  <div className="flex items-center gap-1 text-xs text-slate-600">
                    <span>Sort:</span>
                    <select
                      value={reportsSort}
                      onChange={(e) => setReportsSort(e.target.value)}
                      className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 font-semibold text-[#0F172A]"
                    >
                      <option value="newest">Newest First</option>
                      <option value="oldest">Oldest First</option>
                    </select>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-xs text-slate-500 font-medium">
                  <span>Per Page:</span>
                  <select
                    value={reportsPageSize}
                    onChange={(e) => setReportsPageSize(Number(e.target.value))}
                    className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 font-bold text-[#0F172A]"
                  >
                    <option value={5}>5</option>
                    <option value={10}>10</option>
                    <option value={20}>20</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Filtered & Paginated Complaint Calculations */}
            {(() => {
              const filteredComp = complaints.filter((c) => {
                if (reportsCategory !== "ALL" && c.category !== reportsCategory) return false;
                if (reportsStatus !== "ALL" && c.status !== reportsStatus) return false;
                if (!reportsSearch.trim()) return true;
                const q = reportsSearch.toLowerCase().trim();
                return (
                  String(c.id).includes(q) ||
                  c.category.toLowerCase().includes(q) ||
                  c.zone.toLowerCase().includes(q) ||
                  c.description.toLowerCase().includes(q)
                );
              });

              const sortedComp = [...filteredComp].sort((a, b) => {
                if (reportsSort === "newest") return b.id - a.id;
                if (reportsSort === "oldest") return a.id - b.id;
                return 0;
              });

              const totalPages = Math.ceil(sortedComp.length / reportsPageSize) || 1;
              const startIndex = (reportsPage - 1) * reportsPageSize;
              const paginatedComp = sortedComp.slice(startIndex, startIndex + reportsPageSize);

              return (
                <div className="space-y-3">
                  <div className="overflow-x-auto rounded-lg border border-[#E2E8F0]">
                    <table className="w-full text-xs text-left text-[#0F172A]">
                      <thead className="bg-[#F8FAFC] uppercase text-[10px] text-slate-500 font-bold border-b border-[#E2E8F0]">
                        <tr>
                          <th className="px-4 py-3">Tracking ID</th>
                          <th className="px-4 py-3">Category & Zone</th>
                          <th className="px-4 py-3">Description</th>
                          <th className="px-4 py-3">Assigned Officer</th>
                          <th className="px-4 py-3">Evidence Media</th>
                          <th className="px-4 py-3">AI Verification</th>
                          <th className="px-4 py-3">Status</th>
                          <th className="px-4 py-3">Submitted Date</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E2E8F0]">
                        {paginatedComp.length === 0 ? (
                          <tr>
                            <td colSpan={8} className="px-4 py-8 text-center text-slate-500 font-medium">
                              No complaints match your search or filter criteria.
                            </td>
                          </tr>
                        ) : (
                          paginatedComp.map((c) => {
                            const isVideo = c.mediaType === "VIDEO" || (c.imageUrl && (c.imageUrl.toLowerCase().endsWith(".mp4") || c.imageUrl.toLowerCase().endsWith(".webm") || c.imageUrl.toLowerCase().endsWith(".mov")));
                            return (
                              <tr key={c.id} className="hover:bg-[#F8FAFC] transition">
                                <td className="px-4 py-3 font-mono font-bold text-[#1E3A8A]">#{c.id}</td>
                                <td className="px-4 py-3 font-bold">{c.category} ({c.zone})</td>
                                <td className="px-4 py-3 font-medium text-slate-600 max-w-xs truncate">{c.description}</td>
                                <td className="px-4 py-3 font-bold text-[#1E3A8A] max-w-xs">
                                  {c.assignedOfficer ?? "Department Officer Assigned"}
                                </td>
                                <td className="px-4 py-3">
                                  {c.imageUrl ? (
                                    isVideo ? (
                                      <video src={`${getBackendHost()}/${c.imageUrl}`} controls className="h-12 w-20 object-cover rounded bg-black" />
                                    ) : (
                                      <a href={`${getBackendHost()}/${c.imageUrl}`} target="_blank" rel="noreferrer" title="Click to view full high-res image">
                                        <img src={`${getBackendHost()}/${c.imageUrl}`} alt="Complaint Evidence" className="h-12 w-12 object-cover rounded border hover:opacity-80 hover:scale-105 transition cursor-pointer" />
                                      </a>
                                    )
                                  ) : "-"}
                                </td>
                                <td className="px-4 py-3">
                                  {c.imageUrl ? (
                                    c.verificationStatus === "SUSPICIOUS" ? (
                                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200" title={c.detectionReason ?? ""}>
                                        ⚠️ Suspicious ({c.authenticityScore ?? 35}%)
                                      </span>
                                    ) : (
                                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200" title={c.detectionReason ?? ""}>
                                        🛡️ Authentic ({c.authenticityScore ?? 95}%)
                                      </span>
                                    )
                                  ) : (
                                    <span className="text-slate-400 font-mono">-</span>
                                  )}
                                </td>
                                <td className="px-4 py-3">
                                  <span className={cn("px-2.5 py-1 rounded text-[10px]", statusColor[c.status] ?? "bg-slate-100 text-slate-700 font-bold")}>
                                    {statusLabel[c.status] ?? c.status}
                                  </span>
                                </td>
                                <td className="px-4 py-3 font-mono text-slate-500">{new Date(c.createdAt).toLocaleDateString()}</td>
                              </tr>
                            );
                          })
                        )}
                      </tbody>
                    </table>
                  </div>

                  {/* Pagination Controls */}
                  <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0] flex flex-col sm:flex-row items-center justify-between gap-2 text-xs">
                    <span className="text-slate-500 font-medium">
                      Showing <b>{sortedComp.length === 0 ? 0 : startIndex + 1}</b> to <b>{Math.min(startIndex + reportsPageSize, sortedComp.length)}</b> of <b>{sortedComp.length}</b> Complaints
                    </span>

                    <div className="flex items-center gap-1.5">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={reportsPage === 1}
                        onClick={() => setReportsPage((p) => Math.max(1, p - 1))}
                        className="h-7 px-2.5 text-xs font-bold border-[#E2E8F0]"
                      >
                        &larr; Prev
                      </Button>

                      <span className="px-2 font-bold text-[#1E3A8A]">
                        Page {reportsPage} of {totalPages}
                      </span>

                      <Button
                        variant="outline"
                        size="sm"
                        disabled={reportsPage >= totalPages}
                        onClick={() => setReportsPage((p) => Math.min(totalPages, p + 1))}
                        className="h-7 px-2.5 text-xs font-bold border-[#E2E8F0]"
                      >
                        Next &rarr;
                      </Button>
                    </div>
                  </div>
                </div>
              );
            })()}
          </div>
        )}

        {/* TAB 3: Track Status */}
        {activeTab === "track" && (
          <div className="max-w-2xl mx-auto rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-6 shadow-sm space-y-4">
            <h2 className="text-base font-black text-[#0F172A]">Track Complaint Status</h2>
            <form onSubmit={handleTrackSearch} className="flex gap-2">
              <input
                value={searchTrackingId}
                onChange={(e) => setSearchTrackingId(e.target.value)}
                placeholder="Enter Complaint Tracking # (e.g. 1)"
                className={fieldClass}
              />
              <Button type="submit" className="bg-[#1E3A8A] hover:bg-[#1E3A8A]/90 text-white font-bold text-xs px-6">
                Search
              </Button>
            </form>

            {trackedComplaint && (
              <div className="p-4 rounded border border-[#E2E8F0] bg-[#F8FAFC] space-y-3">
                <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-2">
                  <span className="font-extrabold text-sm text-[#1E3A8A]">Complaint #{trackedComplaint.id}</span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        downloadFileWithAuth(
                          `/reports/complaint/${trackedComplaint.id}/pdf`,
                          `URBAN_PULSE_Complaint_${trackedComplaint.id}.pdf`
                        ).catch(() => toast.error("Failed to download PDF report"))
                      }
                      className="px-2.5 py-1 rounded bg-[#1E3A8A] text-white text-[10px] font-bold hover:bg-[#1E3A8A]/90 transition cursor-pointer"
                    >
                      📄 Download PDF Report
                    </button>
                    <span className={cn("px-2.5 py-1 rounded text-[10px]", statusColor[trackedComplaint.status])}>
                      {statusLabel[trackedComplaint.status] ?? trackedComplaint.status}
                    </span>
                  </div>
                </div>
                <div className="text-xs space-y-2 font-medium text-[#0F172A]">
                  <p><b>Category:</b> {trackedComplaint.category}</p>
                  <p><b>Zone:</b> {trackedComplaint.zone}</p>
                  {trackedComplaint.address && <p><b>Address / Landmark:</b> {trackedComplaint.address}</p>}
                  {trackedComplaint.phone && <p><b>Contact Phone:</b> {trackedComplaint.phone}</p>}
                  <p><b>Assigned Officer:</b> <span className="font-extrabold text-[#1E3A8A]">{trackedComplaint.assignedOfficer ?? "Department Executive Officer"}</span></p>
                  <p><b>Officer Action:</b> Field inspection & resolution action scheduled within 48 hours.</p>
                  <p><b>Description:</b> {trackedComplaint.description}</p>
                  <div>
                    <b>Attached Media:</b>
                    {trackedComplaint.imageUrl ? (
                      <div className="mt-2 space-y-2">
                        {trackedComplaint.mediaType === "VIDEO" || trackedComplaint.imageUrl.toLowerCase().endsWith(".mp4") || trackedComplaint.imageUrl.toLowerCase().endsWith(".webm") ? (
                          <video src={`${getBackendHost()}/${trackedComplaint.imageUrl}`} controls className="h-36 w-64 object-cover rounded bg-black border" />
                        ) : (
                          <img src={`${getBackendHost()}/${trackedComplaint.imageUrl}`} alt="Complaint" className="h-32 w-48 object-cover rounded border" />
                        )}
                        <div>
                          {trackedComplaint.verificationStatus === "SUSPICIOUS" ? (
                            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded text-xs font-extrabold bg-amber-50 text-amber-700 border border-amber-200">
                              ⚠️ AI Media Verification: SUSPICIOUS ({trackedComplaint.authenticityScore}% Score)
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded text-xs font-extrabold bg-emerald-50 text-emerald-700 border border-emerald-200">
                              🛡️ AI Media Verification: AUTHENTIC ({trackedComplaint.authenticityScore ?? 95}% Score)
                            </span>
                          )}
                          {trackedComplaint.detectionReason && (
                            <p className="text-[11px] text-slate-600 mt-1 font-mono bg-white p-2 rounded border border-slate-200">
                              <b>AI Forensic Logs:</b> {trackedComplaint.detectionReason}
                            </p>
                          )}
                        </div>
                      </div>
                    ) : (
                      " No media attached"
                    )}
                  </div>
                </div>
              </div>
            )}

            {trackError && (
              <div className="p-4 rounded border border-[#DC2626]/30 bg-[#DC2626]/10 text-[#DC2626] font-bold text-xs text-center">
                No complaint entry found with that tracking identifier.
              </div>
            )}
          </div>
        )}

        {/* TAB 4: Alerts */}
        {activeTab === "alerts" && (
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-6 shadow-sm space-y-4">
            <h2 className="text-base font-black text-[#0F172A]">Active City Advisory Alerts</h2>
            <div className="space-y-3">
              {alerts.map((a) => (
                <div key={a.id} className="p-4 rounded border border-[#3B82F6]/30 bg-[#3B82F6]/10 text-xs font-medium space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#1E3A8A] text-sm">{a.title}</span>
                    <span className="font-mono text-slate-500 text-[10px]">{a.type}</span>
                  </div>
                  <p className="text-slate-700">{a.description}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
