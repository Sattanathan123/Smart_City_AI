package com.smartcity.controller;

import com.smartcity.entity.User;
import com.smartcity.service.ChatbotService;
import com.smartcity.service.ComplaintQueryService;
import com.smartcity.service.ConversationService;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

@RestController
@RequestMapping({"/api/chatbot", "/chatbot"})
public class ChatbotController {

    private static final Logger log = LoggerFactory.getLogger(ChatbotController.class);

    private final ChatbotService chatbotService;
    private final ConversationService conversationService;
    private final ComplaintQueryService complaintQueryService;
    private final ExecutorService streamExecutor;

    public ChatbotController(ChatbotService chatbotService,
                             ConversationService conversationService,
                             ComplaintQueryService complaintQueryService) {
        this.chatbotService = chatbotService;
        this.conversationService = conversationService;
        this.complaintQueryService = complaintQueryService;
        AtomicInteger threadSeq = new AtomicInteger(1);
        ThreadFactory factory = runnable -> {
            Thread t = new Thread(runnable, "chatbot-sse-" + threadSeq.getAndIncrement());
            t.setDaemon(true);
            return t;
        };
        this.streamExecutor = new ThreadPoolExecutor(
                2,
                8,
                60L,
                TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(50),
                factory,
                new ThreadPoolExecutor.AbortPolicy()
        );
    }

    @PreDestroy
    public void shutdownExecutor() {
        streamExecutor.shutdown();
        try {
            if (!streamExecutor.awaitTermination(5, TimeUnit.SECONDS)) {
                streamExecutor.shutdownNow();
            }
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            streamExecutor.shutdownNow();
        }
    }

    @GetMapping("/status")
    public ResponseEntity<Map<String, Object>> status() {
        return ResponseEntity.ok(chatbotService.getStatus());
    }

    @PostMapping("/query")
    public ResponseEntity<Map<String, Object>> query(@RequestBody(required = false) Map<String, String> body,
                                                     @AuthenticationPrincipal User currentUser) {
        String message = body != null ? body.get("message") : "";
        return ResponseEntity.ok(chatbotService.answerQuery(message, currentUser));
    }

    @PostMapping(value = "/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter stream(@RequestBody(required = false) Map<String, String> body,
                             @AuthenticationPrincipal User currentUser) {
        String message = body != null ? body.get("message") : "";
        // Validate message and enforce rate limit synchronously before opening SSE response
        ChatbotService.PreparedQuery prepared = chatbotService.prepareQuery(message, currentUser);

        SseEmitter emitter = new SseEmitter(60_000L);
        AtomicBoolean closed = new AtomicBoolean(false);
        emitter.onCompletion(() -> closed.set(true));
        emitter.onTimeout(() -> {
            closed.set(true);
            emitter.complete();
        });
        emitter.onError(ex -> closed.set(true));

        try {
            streamExecutor.execute(() -> {
                try {
                    sendEvent(emitter, closed, "status",
                            Map.of("text", prepared.isTamil()
                                    ? "அறிவுத் தளம் மற்றும் நேரடி தரவு சரிபார்க்கப்படுகிறது..."
                                    : "Checking knowledge base & live UrbanPulse data..."));

                    Map<String, Object> result = chatbotService.executeStream(
                            prepared,
                            statusText -> sendEvent(emitter, closed, "status", Map.of("text", statusText)),
                            delta -> sendEvent(emitter, closed, "token", Map.of("delta", delta))
                    );

                    sendEvent(emitter, closed, "result", Map.of(
                            "intent", result.getOrDefault("intent", "SEARCH"),
                            "data", result.getOrDefault("data", List.of()),
                            "sources", result.getOrDefault("sources", List.of()),
                            "suggestions", result.getOrDefault("suggestions", List.of()),
                            "aiPowered", result.getOrDefault("aiPowered", false),
                            "language", result.getOrDefault("language", "en")
                    ));

                    sendEvent(emitter, closed, "done", Map.of("ok", true));
                    if (!closed.get()) {
                        closed.set(true);
                        emitter.complete();
                    }
                } catch (Exception ex) {
                    log.warn("Chatbot SSE stream failed ({}).", ex.getClass().getSimpleName());
                    sendEvent(emitter, closed, "error",
                            Map.of("message", "Unable to complete response. Please retry."));
                    if (!closed.get()) {
                        closed.set(true);
                        emitter.completeWithError(ex);
                    }
                }
            });
        } catch (RejectedExecutionException ex) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                    "Chatbot is temporarily busy. Please try again in a moment.");
        }

        return emitter;
    }

    private void sendEvent(SseEmitter emitter, AtomicBoolean closed, String eventName, Object data) {
        if (closed.get()) return;
        try {
            emitter.send(SseEmitter.event().name(eventName).data(data));
        } catch (IOException ex) {
            closed.set(true);
        }
    }

    @GetMapping("/history")
    public ResponseEntity<List<ConversationService.ChatTurn>> getHistory(@AuthenticationPrincipal User currentUser) {
        if (currentUser == null) {
            return ResponseEntity.ok(List.of());
        }
        return ResponseEntity.ok(conversationService.getHistory(currentUser.getId()));
    }

    @DeleteMapping("/history")
    public ResponseEntity<Void> clearHistory(@AuthenticationPrincipal User currentUser) {
        if (currentUser != null) {
            conversationService.clearHistory(currentUser.getId());
        }
        return ResponseEntity.noContent().build();
    }

    @GetMapping("/complaints/{id}")
    public ResponseEntity<Map<String, Object>> getAuthorizedComplaint(@PathVariable Long id,
                                                                      @AuthenticationPrincipal User currentUser) {
        ComplaintQueryService.ComplaintLookupResult lookup =
                complaintQueryService.findAuthorizedComplaintById(id, currentUser, false);
        if (lookup.accessDenied()) {
            return ResponseEntity.status(403).body(Map.of("error", lookup.message()));
        }
        if (!lookup.found()) {
            return ResponseEntity.status(404).body(Map.of("error", lookup.message()));
        }
        return ResponseEntity.ok(Map.of(
                "id", lookup.complaint().getId(),
                "category", lookup.complaint().getCategory(),
                "status", lookup.complaint().getStatus(),
                "progress", lookup.complaint().getProgress() != null ? lookup.complaint().getProgress() : 0,
                "createdAt", String.valueOf(lookup.complaint().getCreatedAt()),
                "summary", lookup.message()
        ));
    }
}
