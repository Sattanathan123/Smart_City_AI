package com.smartcity;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.smartcity.service.LLMService;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class LLMServiceTest {

    private HttpServer server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.stop(0);
            server = null;
        }
    }

    @Test
    void unconfiguredServiceSkipsHttpCalls() {
        LLMService service = new LLMService("gemini", "", "gemini-flash-latest", 5000, "", new ObjectMapper());
        assertFalse(service.isConfigured());
        assertTrue(service.generateReply("sys", "hi").isEmpty());
        assertFalse(service.streamReply("sys", "hi", token -> fail("should not emit")));
    }

    @Test
    void generateReplyUsesHeaderKeyAndParsesResponse() throws Exception {
        AtomicReference<String> seenHeader = new AtomicReference<>();
        AtomicReference<String> seenQuery = new AtomicReference<>();
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/models/gemini-flash-latest:generateContent", exchange -> {
            seenHeader.set(exchange.getRequestHeaders().getFirst("x-goog-api-key"));
            seenQuery.set(exchange.getRequestURI().getQuery());
            byte[] body = "{\"candidates\":[{\"content\":{\"parts\":[{\"text\":\"Hello from Gemini\"}]}}]}"
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(body);
            }
        });
        server.start();

        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        LLMService service = new LLMService("gemini", "test-secret-key", "gemini-flash-latest", 5000, baseUrl, new ObjectMapper());

        Optional<String> reply = service.generateReply("system rule", "question");
        assertEquals(Optional.of("Hello from Gemini"), reply);
        assertEquals("test-secret-key", seenHeader.get());
        assertNull(seenQuery.get());
    }

    @Test
    void streamReplyEmitsSseTokensIncrementally() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/models/gemini-flash-latest:streamGenerateContent", exchange -> {
            exchange.getResponseHeaders().add("Content-Type", "text/event-stream");
            exchange.sendResponseHeaders(200, 0);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write("data: {\"candidates\":[{\"content\":{\"parts\":[{\"text\":\"Hello \"}]}}]}\n\n".getBytes(StandardCharsets.UTF_8));
                os.flush();
                os.write("data: {\"candidates\":[{\"content\":{\"parts\":[{\"text\":\"UrbanPulse!\"}]}}]}\n\n".getBytes(StandardCharsets.UTF_8));
                os.flush();
            }
        });
        server.start();

        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        LLMService service = new LLMService("gemini", "test-secret-key", "gemini-flash-latest", 5000, baseUrl, new ObjectMapper());

        List<String> tokens = new ArrayList<>();
        boolean streamed = service.streamReply("sys", "hi", tokens::add);
        assertTrue(streamed);
        assertEquals(List.of("Hello ", "UrbanPulse!"), tokens);
    }

    @Test
    void streamReplyRetriesOnceOn500ThenFallsBack() throws Exception {
        AtomicInteger attempts = new AtomicInteger(0);
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/models/gemini-flash-latest:streamGenerateContent", exchange -> {
            attempts.incrementAndGet();
            exchange.sendResponseHeaders(500, -1);
            exchange.close();
        });
        server.start();

        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        LLMService service = new LLMService("gemini", "test-secret-key", "gemini-flash-latest", 5000, baseUrl, new ObjectMapper());

        List<String> tokens = new ArrayList<>();
        boolean streamed = service.streamReply("sys", "hi", tokens::add);
        assertFalse(streamed);
        assertTrue(tokens.isEmpty());
        assertEquals(2, attempts.get());
    }
}
