package com.smartcity.service;

import com.smartcity.exception.BadRequestException;
import com.smartcity.ml.MlServiceClient;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.*;

@Service
public class VoiceComplaintService {

    private static final Logger log = LoggerFactory.getLogger(VoiceComplaintService.class);
    private static final Set<String> ALLOWED_EXTENSIONS = Set.of(".wav", ".webm", ".ogg", ".mp3", ".m4a");
    private static final Set<String> ALLOWED_CONTENT_TYPES = Set.of(
            "audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave",
            "audio/webm", "video/webm",
            "audio/ogg", "application/ogg",
            "audio/mpeg", "audio/mp3",
            "audio/mp4", "audio/m4a", "audio/x-m4a", "application/octet-stream"
    );

    private final MlServiceClient mlServiceClient;
    private final Path voiceStorageDir;
    private final long maxAudioBytes;
    private final double confidenceThreshold;

    public VoiceComplaintService(
            MlServiceClient mlServiceClient,
            @Value("${voice.storage-dir:uploads/complaints/voice}") String voiceStorageDir,
            @Value("${voice.max-audio-bytes:15728640}") long maxAudioBytes,
            @Value("${nlp.classification.threshold:0.55}") double confidenceThreshold) {
        this.mlServiceClient = mlServiceClient;
        this.voiceStorageDir = Paths.get(voiceStorageDir).toAbsolutePath().normalize();
        this.maxAudioBytes = maxAudioBytes;
        this.confidenceThreshold = confidenceThreshold;
        try {
            Files.createDirectories(this.voiceStorageDir);
        } catch (IOException ex) {
            throw new RuntimeException("Could not initialize controlled voice storage directory", ex);
        }
    }

    public Map<String, Object> processVoiceRecording(MultipartFile audioFile, String existingText, String language) {
        return processVoiceRecording(audioFile, existingText, language, false);
    }

    public Map<String, Object> processVoiceRecording(MultipartFile audioFile, String existingText, String language, boolean realtime) {
        if (audioFile == null || audioFile.isEmpty() || audioFile.getSize() <= 0) {
            throw new BadRequestException("Recorded audio file is empty. Please record audio before submitting.");
        }
        if (audioFile.getSize() > maxAudioBytes) {
            throw new BadRequestException("Audio file exceeds maximum permitted size (" + (maxAudioBytes / (1024 * 1024)) + " MB).");
        }

        String originalName = StringUtils.cleanPath(audioFile.getOriginalFilename() != null ? audioFile.getOriginalFilename() : "recording.wav");
        if (originalName.contains("..")) {
            throw new BadRequestException("Invalid audio filename.");
        }
        int dotIdx = originalName.lastIndexOf('.');
        String ext = dotIdx >= 0 ? originalName.substring(dotIdx).toLowerCase(Locale.ROOT) : "";
        if (!ALLOWED_EXTENSIONS.contains(ext)) {
            throw new BadRequestException("Unsupported audio format '" + ext + "'. Allowed formats: .wav, .webm, .ogg, .mp3, .m4a.");
        }

        String contentType = audioFile.getContentType();
        if (contentType != null && !contentType.isBlank()) {
            String normalizedMime = contentType.split(";")[0].trim().toLowerCase(Locale.ROOT);
            if (!normalizedMime.startsWith("audio/") && !ALLOWED_CONTENT_TYPES.contains(normalizedMime)) {
                throw new BadRequestException("Unsupported audio MIME type: " + normalizedMime);
            }
        }

        byte[] audioBytes;
        try {
            audioBytes = audioFile.getBytes();
        } catch (IOException ex) {
            throw new BadRequestException("Failed to read uploaded audio stream.");
        }
        if (audioBytes.length == 0) {
            throw new BadRequestException("Recorded audio file is empty.");
        }

        // Persist cleanly under controlled, non-public storage using UUID filename during transcription
        String controlledFilename = "voice_" + UUID.randomUUID() + ext;
        Path targetPath = voiceStorageDir.resolve(controlledFilename).normalize();
        if (!targetPath.startsWith(voiceStorageDir)) {
            throw new BadRequestException("Invalid controlled storage target path.");
        }

        try {
            Files.write(targetPath, audioBytes);
            Map<String, Object> rawMlRes = realtime
                    ? mlServiceClient.transcribeVoice(audioBytes, controlledFilename, existingText, language, true)
                    : mlServiceClient.transcribeVoice(audioBytes, controlledFilename, existingText, language);
            Map<String, Object> result = new LinkedHashMap<>(rawMlRes);
            // If transcription succeeded without classification, run NLP classifier cleanly using configured threshold
            Object combinedObj = result.get("combinedText");
            String textToClassify = combinedObj != null ? combinedObj.toString() : (existingText != null ? existingText : "");
            if (result.get("classification") == null && !textToClassify.isBlank()) {
                result.put("classification", mlServiceClient.classifyComplaintText(textToClassify, confidenceThreshold));
            }
            result.put("audioStoredSafely", true);
            result.put("audioSizeBytes", audioBytes.length);
            log.info("Processed voice recording [file={}, bytes={}, status={}]",
                    controlledFilename, audioBytes.length, result.get("processingStatus"));
            return result;
        } catch (IOException ex) {
            throw new RuntimeException("Failed to store voice recording securely.", ex);
        } finally {
            // Remove temporary staged file after transcription completes
            try {
                Files.deleteIfExists(targetPath);
            } catch (IOException ignored) {}
        }
    }

    public Map<String, Object> classifyComplaint(String text) {
        if (text == null || text.trim().isEmpty()) {
            throw new BadRequestException("Complaint text must not be empty for NLP classification.");
        }
        return mlServiceClient.classifyComplaintText(text, confidenceThreshold);
    }
}
