import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { useRouterState } from "@tanstack/react-router";
import {
  Bot,
  Loader2,
  MessageSquare,
  RefreshCw,
  RotateCcw,
  Send,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { chatbotApi, type ChatbotResultCard, type ChatbotStatusResponse } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ChatMessage {
  id: string;
  sender: "user" | "bot";
  text: string;
  streaming?: boolean;
  failed?: boolean;
  retryPrompt?: string;
  aiPowered?: boolean;
  cards?: ChatbotResultCard[];
  sources?: string[];
  suggestions?: string[];
}

const ENGLISH_SUGGESTIONS = [
  "How do I register a complaint?",
  "Check my complaint status.",
  "Which department handles water leakage?",
  "How can I report damaged roads?",
  "What is UrbanPulse?",
];

const TAMIL_SUGGESTIONS = [
  "புகார் பதிவு செய்வது எப்படி?",
  "என் புகார் நிலை என்ன?",
  "குடிநீர் கசிவு எந்த துறை?",
  "சாலை சேதம் புகார் எப்படி செய்வது?",
  "நகர சுருக்கம்",
];

function formatInlineTokens(line: string, keyPrefix: string) {
  const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={`${keyPrefix}-${idx}`} className="font-bold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={`${keyPrefix}-${idx}`}
          className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] text-[#1E3A8A]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <Fragment key={`${keyPrefix}-${idx}`}>{part}</Fragment>;
  });
}

function renderFormattedMessage(text: string) {
  const lines = text.split("\n");
  return lines.map((line, lineIdx) => {
    const bulletMatch = line.match(/^\s*[-*]\s+(.*)$/);
    const content = bulletMatch ? `• ${bulletMatch[1]}` : line;
    return (
      <Fragment key={`line-${lineIdx}`}>
        {formatInlineTokens(content, `l${lineIdx}`)}
        {lineIdx < lines.length - 1 && <br />}
      </Fragment>
    );
  });
}

function buildWelcomeMessage(lang: "en" | "ta"): ChatMessage {
  return {
    id: "welcome",
    sender: "bot",
    text:
      lang === "ta"
        ? "வணக்கம்! UrbanPulse AI உதவியாளருக்கு வரவேற்கிறோம். புகார் பதிவு செய்ய, புகார் நிலையை அறிய மற்றும் ஸ்மார்ட் சிட்டி சேவைகளைப் புரிந்துகொள்ள நான் உதவுவேன். இன்று உங்களுக்கு எப்படி உதவலாம்?"
        : "Hello! Welcome to UrbanPulse AI Assistant. I can help you register complaints, check complaint status and understand smart city services. How can I help you today?",
    suggestions: lang === "ta" ? TAMIL_SUGGESTIONS : ENGLISH_SUGGESTIONS,
  };
}

function getSessionInfo(): { key: string; token: string | null } {
  if (typeof window === "undefined" || typeof sessionStorage === "undefined") {
    return { key: "anon", token: null };
  }
  try {
    const raw = sessionStorage.getItem("user");
    if (!raw) return { key: "anon", token: null };
    const parsed = JSON.parse(raw);
    const token: string | null = parsed?.token || null;
    if (!token) return { key: "anon", token: null };
    const id = parsed?.id ?? parsed?.email ?? "auth";
    return { key: `${id}:${token.slice(-12)}`, token };
  } catch {
    return { key: "anon", token: null };
  }
}

export function CityChatbot() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const [open, setOpen] = useState(false);
  const [lang, setLang] = useState<"en" | "ta">("en");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [sessionKey, setSessionKey] = useState<string>(() => getSessionInfo().key);
  const [serviceStatus, setServiceStatus] = useState<ChatbotStatusResponse | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([buildWelcomeMessage("en")]);

  const scrollRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const inFlightRef = useRef(false);

  const syncSession = useCallback(() => {
    const next = getSessionInfo().key;
    setSessionKey((prev) => {
      if (prev === next) return prev;
      abortRef.current?.abort();
      abortRef.current = null;
      inFlightRef.current = false;
      setLoading(false);
      setStatusText("");
      setHistoryLoaded(false);
      setServiceStatus(null);
      setMessages([buildWelcomeMessage(lang)]);
      return next;
    });
  }, [lang]);

  useEffect(() => {
    syncSession();
  }, [pathname, open, syncSession]);

  useEffect(() => {
    const handler = () => syncSession();
    window.addEventListener("urbanpulse-auth-changed", handler);
    window.addEventListener("storage", handler);
    return () => {
      window.removeEventListener("urbanpulse-auth-changed", handler);
      window.removeEventListener("storage", handler);
    };
  }, [syncSession]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, open, loading, statusText]);

  useEffect(() => {
    if (!open || historyLoaded) return;
    const { token } = getSessionInfo();
    if (!token) {
      setHistoryLoaded(true);
      return;
    }

    let cancelled = false;
    const expectedKey = sessionKey;

    Promise.allSettled([chatbotApi.getHistory(), chatbotApi.getStatus()])
      .then(([historyRes, statusRes]) => {
        if (cancelled || getSessionInfo().key !== expectedKey) return;
        if (statusRes.status === "fulfilled") {
          setServiceStatus(statusRes.value);
        }
        if (historyRes.status === "fulfilled" && historyRes.value?.length > 0) {
          setMessages([
            buildWelcomeMessage(lang),
            ...historyRes.value.map((t) => ({
              id: t.id,
              sender: t.sender,
              text: t.text,
              aiPowered: t.aiPowered,
              cards: t.cards,
              sources: t.sources,
              suggestions: t.suggestions,
            })),
          ]);
        }
      })
      .finally(() => {
        if (!cancelled) setHistoryLoaded(true);
      });

    return () => {
      cancelled = true;
    };
  }, [open, historyLoaded, sessionKey, lang]);

  const resetChat = async () => {
    if (loading || inFlightRef.current) return;
    const { token } = getSessionInfo();
    if (token) {
      await chatbotApi.clearHistory().catch(() => {});
    }
    setMessages([buildWelcomeMessage(lang)]);
    setStatusText("");
  };

  const toggleLanguage = () => {
    if (loading || inFlightRef.current) return;
    const next = lang === "en" ? "ta" : "en";
    setLang(next);
    setMessages((prev) =>
      prev.length === 1 && prev[0].id === "welcome" ? [buildWelcomeMessage(next)] : prev
    );
  };

  const sendQuery = async (rawText: string) => {
    const trimmed = rawText.trim();
    if (!trimmed || loading || inFlightRef.current) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: "user",
      text: trimmed,
    };
    const botId = `b-${Date.now() + 1}`;

    setMessages((prev) => [...prev, userMsg]);
    setInput("");

    const { token, key: activeKey } = getSessionInfo();
    if (!token) {
      setMessages((prev) => [
        ...prev,
        {
          id: botId,
          sender: "bot",
          text:
            lang === "ta"
              ? "உங்கள் புகார் நிலை மற்றும் நேரடி நகர தரவைப் பார்க்க முதலில் Sign In (/login) பக்கத்தில் உள்நுழையவும்."
              : "Please sign in first on the Sign In page (/login) so I can securely query your UrbanPulse account and live city data.",
          suggestions: lang === "ta" ? TAMIL_SUGGESTIONS : ENGLISH_SUGGESTIONS,
        },
      ]);
      return;
    }

    inFlightRef.current = true;
    setLoading(true);
    setStatusText(
      lang === "ta" ? "தரவுத்தளத்தில் தேடுகிறது..." : "Querying live UrbanPulse data..."
    );

    const controller = new AbortController();
    abortRef.current = controller;

    setMessages((prev) => [
      ...prev,
      {
        id: botId,
        sender: "bot",
        text: "",
        streaming: true,
      },
    ]);

    try {
      await chatbotApi.streamQuery(
        trimmed,
        {
          onStatus: (text) => {
            if (getSessionInfo().key !== activeKey) return;
            setStatusText(text);
          },
          onToken: (delta) => {
            if (getSessionInfo().key !== activeKey) return;
            setStatusText("");
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, text: m.text + delta } : m))
            );
          },
          onResult: (payload) => {
            if (getSessionInfo().key !== activeKey) return;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? {
                      ...m,
                      streaming: false,
                      aiPowered: payload.aiPowered,
                      cards: payload.data,
                      sources: payload.sources,
                      suggestions: payload.suggestions,
                    }
                  : m
              )
            );
          },
          onDone: () => {
            if (getSessionInfo().key !== activeKey) return;
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, streaming: false } : m))
            );
          },
        },
        controller.signal
      );
    } catch (err) {
      if (controller.signal.aborted || getSessionInfo().key !== activeKey) {
        return;
      }
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? {
                ...m,
                streaming: false,
                failed: true,
                retryPrompt: trimmed,
                text:
                  err instanceof Error
                    ? `Service error: ${err.message}`
                    : "Failed to reach UrbanPulse AI Assistant.",
                suggestions: lang === "ta" ? TAMIL_SUGGESTIONS : ENGLISH_SUGGESTIONS,
              }
            : m
        )
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      inFlightRef.current = false;
      if (getSessionInfo().key === activeKey) {
        setLoading(false);
        setStatusText("");
        setMessages((prev) =>
          prev.map((m) => (m.id === botId && m.streaming ? { ...m, streaming: false } : m))
        );
      }
    }
  };

  const isSignedIn = sessionKey !== "anon";
  const statusSubtitle = !isSignedIn
    ? "Sign in for live account data"
    : serviceStatus?.llmConfigured
      ? `Live AI • ${serviceStatus.model}`
      : "Verified KB + Live DB Mode";

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col items-end sm:bottom-5 sm:right-5">
      {open && (
        <div className="mb-3 flex h-[min(540px,calc(100vh-6rem))] w-[min(390px,calc(100vw-2rem))] flex-col overflow-hidden rounded-xl border border-[#E2E8F0] bg-white shadow-2xl">
          {/* Header */}
          <div className="flex items-center justify-between bg-[#1E3A8A] px-4 py-3 text-white">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-[#3B82F6]/30">
                <Bot className="h-4 w-4 text-white" />
              </div>
              <div className="min-w-0">
                <h3 className="truncate text-xs font-bold tracking-wide uppercase">
                  UrbanPulse AI Assistant
                </h3>
                <p className="flex items-center gap-1.5 truncate text-[10px] text-blue-100">
                  <span
                    className={cn(
                      "inline-block h-1.5 w-1.5 shrink-0 rounded-full",
                      serviceStatus?.llmConfigured
                        ? "animate-pulse bg-emerald-400"
                        : isSignedIn
                          ? "bg-amber-300"
                          : "bg-slate-300"
                    )}
                  />
                  <span className="truncate">{statusSubtitle}</span>
                </p>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <button
                type="button"
                onClick={toggleLanguage}
                disabled={loading}
                className="rounded-md border border-white/20 px-2 py-0.5 text-[10px] font-bold text-blue-100 hover:bg-white/10 hover:text-white disabled:opacity-40"
                title="Switch English / Tamil"
              >
                {lang === "en" ? "தமிழ்" : "EN"}
              </button>
              <button
                type="button"
                onClick={resetChat}
                disabled={loading}
                className="rounded-md p-1 text-blue-100 hover:bg-white/10 hover:text-white disabled:opacity-40"
                aria-label="Clear conversation"
                title="Clear conversation"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-md p-1 text-blue-100 hover:bg-white/10 hover:text-white"
                aria-label="Close chatbot"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto bg-[#F8FAFC] p-3">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={cn("flex gap-2", msg.sender === "user" ? "justify-end" : "justify-start")}
              >
                {msg.sender === "bot" && (
                  <div className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-[#1E3A8A] text-white">
                    <Sparkles className="h-3 w-3" />
                  </div>
                )}

                <div
                  className={cn(
                    "max-w-[85%] space-y-2 rounded-lg px-3 py-2 text-xs leading-relaxed shadow-xs",
                    msg.sender === "user"
                      ? "bg-[#1E3A8A] text-white"
                      : "border border-[#E2E8F0] bg-white text-[#0F172A]"
                  )}
                >
                  {msg.streaming && !msg.text ? (
                    <div className="flex items-center gap-1 py-1" aria-label="Assistant is typing">
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#1E3A8A]/70 [animation-delay:-0.2s]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#1E3A8A]/70 [animation-delay:-0.1s]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#1E3A8A]/70" />
                    </div>
                  ) : (
                    <p className="whitespace-pre-line break-words">
                      {msg.sender === "bot" ? renderFormattedMessage(msg.text) : msg.text}
                      {msg.streaming && (
                        <span className="ml-0.5 inline-block h-3.5 w-1.5 animate-pulse bg-[#1E3A8A] align-middle" />
                      )}
                    </p>
                  )}

                  {msg.failed && msg.retryPrompt && (
                    <button
                      type="button"
                      onClick={() => sendQuery(msg.retryPrompt!)}
                      className="inline-flex items-center gap-1 rounded-md border border-red-200 bg-red-50 px-2 py-1 text-[10px] font-bold text-red-700 hover:bg-red-100"
                    >
                      <RefreshCw className="h-3 w-3" /> Retry
                    </button>
                  )}

                  {msg.cards && msg.cards.length > 0 && (
                    <div className="space-y-1.5 pt-1">
                      {msg.cards.map((card, idx) => (
                        <div
                          key={idx}
                          className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-2 text-[11px]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-[#0F172A]">{card.title}</span>
                            {card.badge && (
                              <span className="shrink-0 rounded bg-[#1E3A8A]/10 px-1.5 py-0.5 text-[10px] font-bold text-[#1E3A8A]">
                                {card.badge}
                              </span>
                            )}
                          </div>
                          {card.subtitle && (
                            <p className="mt-0.5 text-[10px] text-slate-600">{card.subtitle}</p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {((msg.sources && msg.sources.length > 0) ||
                    (msg.sender === "bot" && !msg.streaming && msg.id !== "welcome" && !msg.failed)) && (
                    <div className="flex flex-wrap gap-1 pt-0.5">
                      {msg.sender === "bot" && !msg.streaming && msg.id !== "welcome" && !msg.failed && (
                        <span
                          className={cn(
                            "rounded px-1.5 py-0.5 text-[9px] font-semibold",
                            msg.aiPowered
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-amber-50 text-amber-700"
                          )}
                        >
                          {msg.aiPowered ? "AI Generated" : "Verified KB + Live DB"}
                        </span>
                      )}
                      {msg.sources?.map((src) => (
                        <span
                          key={src}
                          className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-medium text-slate-600"
                        >
                          Source: {src}
                        </span>
                      ))}
                    </div>
                  )}

                  {msg.sender === "bot" &&
                    !msg.streaming &&
                    msg.suggestions &&
                    msg.suggestions.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {msg.suggestions.map((s) => (
                          <button
                            key={s}
                            type="button"
                            onClick={() => sendQuery(s)}
                            disabled={loading}
                            className="rounded-full border border-[#CBD5E1] bg-white px-2.5 py-1 text-[10px] font-semibold text-[#1E3A8A] transition hover:bg-[#EFF6FF] disabled:opacity-50"
                          >
                            {s}
                          </button>
                        ))}
                      </div>
                    )}
                </div>

                {msg.sender === "user" && (
                  <div className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-slate-200 text-slate-700">
                    <User className="h-3 w-3" />
                  </div>
                )}
              </div>
            ))}

            {loading && statusText && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[#1E3A8A]" />
                <span>{statusText}</span>
              </div>
            )}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuery(input);
            }}
            className="flex items-center gap-2 border-t border-[#E2E8F0] bg-white p-2.5"
          >
            <input
              type="text"
              value={input}
              maxLength={1000}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                lang === "ta" ? "உங்கள் கேள்வியை தட்டச்சு செய்யவும்..." : "Type your message..."
              }
              className="flex-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#0F172A] outline-none focus:border-[#1E3A8A]"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[#1E3A8A] text-white transition hover:bg-[#1E3A8A]/90 disabled:opacity-50"
              aria-label="Send message"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-2 rounded-full bg-[#1E3A8A] px-4 py-3 text-xs font-bold text-white shadow-lg transition hover:bg-[#1E3A8A]/90"
      >
        <MessageSquare className="h-4 w-4" />
        <span>{open ? "Close AI Chat" : "Ask UrbanPulse AI"}</span>
      </button>
    </div>
  );
}
