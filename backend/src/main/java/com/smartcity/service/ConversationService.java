package com.smartcity.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.smartcity.entity.ChatMessage;
import com.smartcity.repository.ChatMessageRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/**
 * Persists bounded per-user conversation history in MySQL for multi-turn chatbot context.
 */
@Service
public class ConversationService {

    private static final Logger log = LoggerFactory.getLogger(ConversationService.class);
    private static final int MAX_MESSAGES_PER_USER = 20;
    private static final TypeReference<List<Map<String, Object>>> CARDS_TYPE = new TypeReference<>() {};
    private static final TypeReference<List<String>> STRINGS_TYPE = new TypeReference<>() {};

    public record ChatTurn(
            String id,
            String sender,
            String text,
            String intent,
            List<Map<String, Object>> cards,
            List<String> sources,
            List<String> suggestions,
            boolean aiPowered,
            Instant timestamp
    ) {}

    private final ChatMessageRepository chatMessageRepository;
    private final ObjectMapper objectMapper;

    public ConversationService(ChatMessageRepository chatMessageRepository, ObjectMapper objectMapper) {
        this.chatMessageRepository = chatMessageRepository;
        this.objectMapper = objectMapper;
    }

    public void appendTurn(Long userId,
                           String sender,
                           String text,
                           String intent,
                           List<Map<String, Object>> cards,
                           List<String> sources,
                           List<String> suggestions) {
        appendTurn(userId, sender, text, intent, cards, sources, suggestions, false);
    }

    public void appendTurn(Long userId,
                           String sender,
                           String text,
                           String intent,
                           List<Map<String, Object>> cards,
                           List<String> sources,
                           List<String> suggestions,
                           boolean aiPowered) {
        if (userId == null) return;
        try {
            ChatMessage entity = new ChatMessage();
            entity.setUserId(userId);
            entity.setSender(sender != null ? sender : "bot");
            entity.setMessage(text != null ? text : "");
            entity.setIntent(intent);
            entity.setCardsJson(writeJson(cards != null ? cards : List.of()));
            entity.setSourcesJson(writeJson(sources != null ? sources : List.of()));
            entity.setSuggestionsJson(writeJson(suggestions != null ? suggestions : List.of()));
            entity.setAiPowered(aiPowered);
            entity.setCreatedAt(Instant.now());
            chatMessageRepository.save(entity);
        } catch (DataAccessException ex) {
            log.warn("Unable to persist chat turn ({}); continuing without history write.", ex.getClass().getSimpleName());
        }
    }

    public List<ChatTurn> getHistory(Long userId) {
        if (userId == null) return List.of();
        try {
            List<ChatMessage> rows = chatMessageRepository.findTop20ByUserIdOrderByCreatedAtDescIdDesc(userId);
            if (rows == null || rows.isEmpty()) {
                return List.of();
            }
            List<ChatTurn> ordered = new ArrayList<>(rows.size());
            for (ChatMessage row : rows) {
                ordered.add(toChatTurn(row));
            }
            Collections.reverse(ordered);
            return ordered.size() > MAX_MESSAGES_PER_USER
                    ? ordered.subList(ordered.size() - MAX_MESSAGES_PER_USER, ordered.size())
                    : ordered;
        } catch (DataAccessException ex) {
            log.warn("Unable to load chat history ({}).", ex.getClass().getSimpleName());
            return List.of();
        }
    }

    public List<ChatTurn> getRecentContext(Long userId, int maxTurns) {
        List<ChatTurn> all = getHistory(userId);
        if (all.size() <= maxTurns) return all;
        return all.subList(all.size() - maxTurns, all.size());
    }

    public void clearHistory(Long userId) {
        if (userId != null) {
            chatMessageRepository.deleteByUserId(userId);
        }
    }

    private ChatTurn toChatTurn(ChatMessage row) {
        return new ChatTurn(
                row.getId() != null ? String.valueOf(row.getId()) : "",
                row.getSender(),
                row.getMessage(),
                row.getIntent() != null ? row.getIntent() : "",
                readJson(row.getCardsJson(), CARDS_TYPE, List.of()),
                readJson(row.getSourcesJson(), STRINGS_TYPE, List.of()),
                readJson(row.getSuggestionsJson(), STRINGS_TYPE, List.of()),
                row.isAiPowered(),
                row.getCreatedAt()
        );
    }

    private String writeJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (Exception ex) {
            return "[]";
        }
    }

    private <T> T readJson(String raw, TypeReference<T> type, T fallback) {
        if (raw == null || raw.isBlank()) return fallback;
        try {
            return objectMapper.readValue(raw, type);
        } catch (Exception ex) {
            return fallback;
        }
    }
}
