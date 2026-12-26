package com.smartcity.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;

/**
 * Configurable LLM client service supporting Gemini generateContent and true SSE streaming
 * with header-based API key auth, timeouts, safe retry, and graceful fallback.
 */
@Service
public class LLMService {

    private static final Logger log = LoggerFactory.getLogger(LLMService.class);
    private static final String DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta";

    private final String provider;
    private final String apiKey;
    private final String model;
    private final String baseUrl;
    private final long timeoutMs;
    private final ObjectMapper objectMapper;
    private final HttpClient httpClient;

    public LLMService(
            @Value("${llm.provider:gemini}") String provider,
            @Value("${llm.api-key:}") String apiKey,
            @Value("${llm.model:gemini-flash-lite-latest}") String model,
            @Value("${llm.timeout-ms:12000}") long timeoutMs,
            @Value("${llm.base-url:}") String baseUrl,
            ObjectMapper objectMapper) {
        this.provider = provider != null && !provider.isBlank() ? provider.trim() : "gemini";
        this.apiKey = apiKey != null ? apiKey.trim() : "";
        this.model = model != null && !model.isBlank() ? model.trim() : "gemini-flash-lite-latest";
        this.baseUrl = (baseUrl != null && !baseUrl.isBlank() ? baseUrl.trim() : DEFAULT_BASE_URL)
                .replaceAll("/+$", "");
        this.timeoutMs = Math.max(3000L, timeoutMs);
        this.objectMapper = objectMapper;
        this.httpClient = HttpClient.newBuilder()
                .connectTimeout(Duration.ofMillis(Math.min(5000L, this.timeoutMs)))
                .build();
    }

    public boolean isConfigured() {
        return "gemini".equalsIgnoreCase(provider) && !apiKey.isBlank();
    }

    public String getProvider() {
        return provider;
    }

    public String getModel() {
        return model;
    }

    public Optional<String> generateReply(String systemInstruction, String userPrompt) {
        if (!isConfigured()) {
            return Optional.empty();
        }

        String encodedModel = URLEncoder.encode(model, StandardCharsets.UTF_8);
        String endpoint = String.format("%s/models/%s:generateContent", baseUrl, encodedModel);
        Map<String, Object> payload = buildPayload(systemInstruction, userPrompt);

        int maxAttempts = 2;
        for (int attempt = 1; attempt <= maxAttempts; attempt++) {
            try {
                String body = objectMapper.writeValueAsString(payload);
                HttpRequest request = HttpRequest.newBuilder()
                        .uri(URI.create(endpoint))
                        .timeout(Duration.ofMillis(timeoutMs))
                        .header("Content-Type", "application/json")
                        .header("x-goog-api-key", apiKey)
                        .POST(HttpRequest.BodyPublishers.ofString(body))
                        .build();

                HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
                if (response.statusCode() >= 200 && response.statusCode() < 300) {
                    String text = extractText(response.body());
                    return text.isBlank() ? Optional.empty() : Optional.of(text);
                }

                if (response.statusCode() >= 500 && attempt < maxAttempts) {
                    log.warn("LLM provider returned HTTP {}; retrying once.", response.statusCode());
                    continue;
                }

                log.warn("LLM provider returned HTTP {}; falling back to grounded response.", response.statusCode());
                return Optional.empty();
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
                log.warn("LLM request interrupted; falling back to grounded response.");
                return Optional.empty();
            } catch (Exception ex) {
                if (attempt < maxAttempts) {
                    log.warn("LLM request attempt {} failed ({}); retrying once.", attempt, ex.getClass().getSimpleName());
                } else {
                    log.warn("LLM request failed ({}); falling back to grounded response.", ex.getClass().getSimpleName());
                }
            }
        }
        return Optional.empty();
    }

    /**
     * Streams generated tokens from Gemini SSE endpoint.
     * Retries once only if failure happens before any token has been delivered.
     *
     * @return true if at least one non-empty token delta was streamed, false otherwise.
     */
    public boolean streamReply(String systemInstruction, String userPrompt, Consumer<String> onDelta) {
        if (!isConfigured()) {
            return false;
        }

        String encodedModel = URLEncoder.encode(model, StandardCharsets.UTF_8);
        String endpoint = String.format("%s/models/%s:streamGenerateContent?alt=sse", baseUrl, encodedModel);
        Map<String, Object> payload = buildPayload(systemInstruction, userPrompt);

        int maxAttempts = 2;
        AtomicBoolean emittedAny = new AtomicBoolean(false);

        for (int attempt = 1; attempt <= maxAttempts; attempt++) {
            try {
                String body = objectMapper.writeValueAsString(payload);
                HttpRequest request = HttpRequest.newBuilder()
                        .uri(URI.create(endpoint))
                        .timeout(Duration.ofMillis(timeoutMs))
                        .header("Content-Type", "application/json")
                        .header("Accept", "text/event-stream")
                        .header("x-goog-api-key", apiKey)
                        .POST(HttpRequest.BodyPublishers.ofString(body))
                        .build();

                HttpResponse<InputStream> response = httpClient.send(request, HttpResponse.BodyHandlers.ofInputStream());
                if (response.statusCode() < 200 || response.statusCode() >= 300) {
                    try (InputStream ignored = response.body()) {
                        // drain/close stream without logging potential provider payloads
                    }
                    if (response.statusCode() >= 500 && attempt < maxAttempts && !emittedAny.get()) {
                        log.warn("LLM stream returned HTTP {}; retrying once.", response.statusCode());
                        continue;
                    }
                    log.warn("LLM stream returned HTTP {}; falling back to grounded response.", response.statusCode());
                    return false;
                }

                try (BufferedReader reader = new BufferedReader(
                        new InputStreamReader(response.body(), StandardCharsets.UTF_8))) {
                    StringBuilder dataBuffer = new StringBuilder();
                    String line;
                    while ((line = reader.readLine()) != null) {
                        if (Thread.currentThread().isInterrupted()) {
                            return emittedAny.get();
                        }
                        if (line.startsWith("data:")) {
                            dataBuffer.append(line.substring(5).trim());
                        } else if (line.isBlank() && !dataBuffer.isEmpty()) {
                            processSseChunk(dataBuffer.toString(), onDelta, emittedAny);
                            dataBuffer.setLength(0);
                        }
                    }
                    if (!dataBuffer.isEmpty()) {
                        processSseChunk(dataBuffer.toString(), onDelta, emittedAny);
                    }
                }
                return emittedAny.get();
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
                log.warn("LLM stream interrupted.");
                return emittedAny.get();
            } catch (Exception ex) {
                if (emittedAny.get()) {
                    log.warn("LLM stream interrupted mid-response ({}).", ex.getClass().getSimpleName());
                    return true;
                }
                if (attempt < maxAttempts) {
                    log.warn("LLM stream attempt {} failed ({}); retrying once.", attempt, ex.getClass().getSimpleName());
                } else {
                    log.warn("LLM stream failed ({}); falling back to grounded response.", ex.getClass().getSimpleName());
                }
            }
        }
        return false;
    }

    private void processSseChunk(String jsonPayload, Consumer<String> onDelta, AtomicBoolean emittedAny) {
        if ("[DONE]".equals(jsonPayload)) {
            return;
        }
        try {
            String delta = extractTextRaw(jsonPayload);
            if (!delta.isEmpty()) {
                emittedAny.set(true);
                onDelta.accept(delta);
            }
        } catch (Exception ex) {
            log.debug("Skipping malformed SSE chunk from LLM provider.");
        }
    }

    private Map<String, Object> buildPayload(String systemInstruction, String userPrompt) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("system_instruction", Map.of("parts", List.of(Map.of("text", systemInstruction))));
        payload.put("contents", List.of(Map.of("role", "user", "parts", List.of(Map.of("text", userPrompt)))));
        payload.put("generationConfig", Map.of(
                "temperature", 0.25,
                "maxOutputTokens", 512
        ));
        return payload;
    }

    private String extractText(String responseBody) {
        try {
            return extractTextRaw(responseBody).trim();
        } catch (Exception ex) {
            return "";
        }
    }

    private String extractTextRaw(String responseBody) throws Exception {
        JsonNode root = objectMapper.readTree(responseBody);
        JsonNode parts = root.path("candidates").path(0).path("content").path("parts");
        if (!parts.isArray() || parts.isEmpty()) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        for (JsonNode part : parts) {
            String text = part.path("text").asText("");
            if (!text.isEmpty()) {
                sb.append(text);
            }
        }
        return sb.toString();
    }
}
