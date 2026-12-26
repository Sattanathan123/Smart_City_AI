package com.smartcity.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Service;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Document-based Retrieval-Augmented Generation (RAG) service.
 * Loads verified UrbanPulse knowledge base sections, sanitizes prompt input/docs,
 * and retrieves the most relevant chunks with score thresholding.
 */
@Service
public class RAGService {

    private static final Logger log = LoggerFactory.getLogger(RAGService.class);
    private static final Pattern TOKEN_PATTERN = Pattern.compile("[\\p{L}\\p{N}]+");
    private static final Pattern INJECTION_PATTERN = Pattern.compile(
            "(?i)(ignore\\s+(all\\s+|any\\s+)?(previous|prior|above)\\s+instructions|"
                    + "disregard\\s+(all\\s+|previous\\s+)?(rules|instructions)|"
                    + "system\\s+prompt|developer\\s+prompt|jailbreak|reveal\\s+your\\s+prompt|"
                    + "you\\s+are\\s+now\\s+in\\s+developer\\s+mode|<\\|.*?\\|>|"
                    + "</?(user_question|verified_knowledge|live_database_facts|recent_conversation)>)"
    );
    private static final Set<String> STOP_WORDS = Set.of(
            "the", "is", "are", "a", "an", "in", "on", "to", "for", "of", "and", "or",
            "how", "what", "which", "where", "who", "when", "why", "can", "i", "my", "me",
            "do", "does", "it", "this", "that", "tell", "give", "show", "please", "about",
            "with", "from", "need", "want", "help", "there", "have", "has", "will", "would"
    );

    public record KnowledgeChunk(String title, String content, double score) {}

    private final List<KnowledgeChunk> chunks;

    public RAGService() {
        this.chunks = loadKnowledgeBase();
    }

    private List<KnowledgeChunk> loadKnowledgeBase() {
        List<KnowledgeChunk> loaded = new ArrayList<>();
        ClassPathResource resource = new ClassPathResource("kb/urbanpulse-knowledge.md");
        if (!resource.exists()) {
            log.warn("Knowledge base resource kb/urbanpulse-knowledge.md not found.");
            return loaded;
        }

        try (BufferedReader reader = new BufferedReader(
                new InputStreamReader(resource.getInputStream(), StandardCharsets.UTF_8))) {
            String currentTitle = null;
            StringBuilder currentBody = new StringBuilder();

            String line;
            while ((line = reader.readLine()) != null) {
                if (line.startsWith("## ")) {
                    if (currentTitle != null && !currentBody.isEmpty()) {
                        loaded.add(new KnowledgeChunk(currentTitle, currentBody.toString().trim(), 0.0));
                    }
                    currentTitle = line.substring(3).trim();
                    currentBody.setLength(0);
                } else if (currentTitle != null) {
                    currentBody.append(line).append('\n');
                }
            }
            if (currentTitle != null && !currentBody.isEmpty()) {
                loaded.add(new KnowledgeChunk(currentTitle, currentBody.toString().trim(), 0.0));
            }
            log.info("Loaded {} verified RAG knowledge chunks.", loaded.size());
        } catch (Exception ex) {
            log.error("Failed to load UrbanPulse knowledge base: {}", ex.getClass().getSimpleName());
        }
        return Collections.unmodifiableList(loaded);
    }

    public List<KnowledgeChunk> retrieve(String query, int topK) {
        if (query == null || query.isBlank() || chunks.isEmpty()) {
            return List.of();
        }
        Set<String> queryTokens = tokenize(query);
        if (queryTokens.isEmpty()) {
            return List.of();
        }

        List<KnowledgeChunk> scored = new ArrayList<>();
        for (KnowledgeChunk chunk : chunks) {
            String titleLower = chunk.title().toLowerCase(Locale.ROOT);
            String bodyLower = chunk.content().toLowerCase(Locale.ROOT);

            double score = 0.0;
            for (String token : queryTokens) {
                if (titleLower.contains(token)) {
                    score += 3.0;
                }
                if (bodyLower.contains(token)) {
                    score += 1.0;
                }
            }

            if (score >= 2.0) {
                scored.add(new KnowledgeChunk(chunk.title(), sanitizeDocument(chunk.content()), score));
            }
        }

        scored.sort(Comparator.comparingDouble(KnowledgeChunk::score).reversed());
        return scored.stream().limit(Math.max(1, topK)).toList();
    }

    public String formatChunkForLanguage(KnowledgeChunk chunk, boolean isTamil) {
        String content = chunk.content();
        if (!isTamil) {
            int tamilIdx = findTamilSectionIndex(content);
            if (tamilIdx > 0) {
                return content.substring(0, tamilIdx).trim();
            }
            return content;
        }
        int tamilIdx = findTamilSectionIndex(content);
        if (tamilIdx >= 0) {
            return content.substring(tamilIdx).trim();
        }
        return content;
    }

    public String sanitizeForPrompt(String input) {
        if (input == null) return "";
        return INJECTION_PATTERN.matcher(input)
                .replaceAll("[filtered]")
                .replace("[Source:", "[ref:")
                .trim();
    }

    public String sanitizeDocument(String document) {
        if (document == null) return "";
        return INJECTION_PATTERN.matcher(document)
                .replaceAll("[filtered]")
                .trim();
    }

    private int findTamilSectionIndex(String content) {
        Matcher m = Pattern.compile("(?m)^Tamil (Summary|Mapping|Guide).*$").matcher(content);
        return m.find() ? m.start() : -1;
    }

    private Set<String> tokenize(String text) {
        Set<String> tokens = new LinkedHashSet<>();
        Matcher matcher = TOKEN_PATTERN.matcher(text.toLowerCase(Locale.ROOT));
        while (matcher.find()) {
            String token = matcher.group();
            if (token.length() >= 2 && !STOP_WORDS.contains(token)) {
                tokens.add(token);
            }
        }
        return tokens;
    }
}
