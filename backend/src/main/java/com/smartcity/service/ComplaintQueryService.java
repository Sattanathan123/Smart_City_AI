package com.smartcity.service;

import com.smartcity.entity.Complaint;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.repository.ComplaintRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.format.DateTimeFormatter;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Secure, role-scoped complaint query service for the UrbanPulse AI Chatbot.
 */
@Service
public class ComplaintQueryService {

    private static final Pattern COMPLAINT_ID_PATTERN = Pattern.compile("(?:complaint\\s*#?|#)(\\d+)\\b", Pattern.CASE_INSENSITIVE);
    private static final DateTimeFormatter DATE_FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm");

    private final ComplaintRepository complaintRepository;

    public ComplaintQueryService(ComplaintRepository complaintRepository) {
        this.complaintRepository = complaintRepository;
    }

    public record ComplaintLookupResult(
            boolean found,
            boolean accessDenied,
            Complaint complaint,
            String message
    ) {}

    public Long extractComplaintId(String text) {
        if (text == null) return null;
        Matcher m = COMPLAINT_ID_PATTERN.matcher(text);
        if (m.find()) {
            try {
                return Long.parseLong(m.group(1));
            } catch (NumberFormatException ignored) {
                return null;
            }
        }
        return null;
    }

    @Transactional(readOnly = true)
    public ComplaintLookupResult findAuthorizedComplaintById(Long complaintId, User user, boolean isTamil) {
        if (complaintId == null || user == null) {
            return new ComplaintLookupResult(false, false, null, "Complaint ID is required.");
        }

        Optional<Complaint> opt = complaintRepository.findById(complaintId);
        if (opt.isEmpty()) {
            String msg = isTamil
                    ? "புகார் எண் #" + complaintId + " காணப்படவில்லை."
                    : "Complaint #" + complaintId + " was not found.";
            return new ComplaintLookupResult(false, false, null, msg);
        }

        Complaint complaint = opt.get();
        boolean isCitizen = user.getRole() == Role.CITIZEN;
        if (isCitizen && !Objects.equals(complaint.getUserId(), user.getId())) {
            String msg = isTamil
                    ? "அனுமதி மறுக்கப்பட்டது: உங்கள் கணக்கில் பதிவு செய்யப்பட்ட புகார்களை மட்டுமே பார்க்க முடியும்."
                    : "Access denied: you can only view complaints registered under your own UrbanPulse account.";
            return new ComplaintLookupResult(true, true, null, msg);
        }

        return new ComplaintLookupResult(true, false, complaint, formatComplaintSummary(complaint, isTamil));
    }

    @Transactional(readOnly = true)
    public List<Complaint> listAuthorizedComplaints(User user, String zone, String category, String status, boolean onlyOpen) {
        if (user == null) return List.of();
        boolean isCitizen = user.getRole() == Role.CITIZEN;
        List<Complaint> base = isCitizen
                ? complaintRepository.findByUserIdOrderByCreatedAtDesc(user.getId())
                : complaintRepository.findAllByOrderByCreatedAtDesc();

        return base.stream()
                .filter(c -> zone == null || containsIgnoreCase(c.getZone(), zone))
                .filter(c -> category == null || containsIgnoreCase(c.getCategory(), category))
                .filter(c -> !onlyOpen || !"RESOLVED".equalsIgnoreCase(c.getStatus()))
                .filter(c -> status == null || status.equalsIgnoreCase(c.getStatus()))
                .toList();
    }

    public String formatComplaintSummary(Complaint c, boolean isTamil) {
        String submitted = c.getCreatedAt() != null ? c.getCreatedAt().format(DATE_FMT) : "N/A";
        String stageHint = explainStatus(c.getStatus(), isTamil);
        if (isTamil) {
            return String.format(
                    "புகார் #%d (%s)\n• நிலை: %s (%d%%)\n• பதிவு தேதி: %s\n• விளக்கம்: %s",
                    c.getId(), safe(c.getCategory()), safe(c.getStatus()),
                    c.getProgress() != null ? c.getProgress() : 0, submitted, stageHint
            );
        }
        return String.format(
                "Complaint #%d (%s)\n• Status: %s (%d%% progress)\n• Submitted: %s\n• Details: %s",
                c.getId(), safe(c.getCategory()), safe(c.getStatus()),
                c.getProgress() != null ? c.getProgress() : 0, submitted, stageHint
        );
    }

    public String explainStatus(String status, boolean isTamil) {
        String s = status == null ? "" : status.toUpperCase(Locale.ROOT);
        if (isTamil) {
            return switch (s) {
                case "SUBMITTED" -> "உங்கள் புகார் பதிவு செய்யப்பட்டு ஆரம்ப பரிசீலனைக்காக உள்ளது.";
                case "UNDER_REVIEW" -> "துறை அதிகாரிகள் உங்கள் புகாரை ஆய்வு செய்து வருகின்றனர்.";
                case "ASSIGNED" -> "புகாரை சரிசெய்ய கள அதிகாரி நியமிக்கப்பட்டுள்ளார்.";
                case "IN_PROGRESS" -> "தற்போது சரிசெய்யும் பணி நடைபெற்று வருகிறது.";
                case "RESOLVED" -> "இந்தப் புகார் தீர்க்கப்பட்டு முடிக்கப்பட்டுள்ளது.";
                default -> "நிலை புதுப்பிப்பு: " + safe(status);
            };
        }
        return switch (s) {
            case "SUBMITTED" -> "Your complaint has been recorded and is awaiting initial department review.";
            case "UNDER_REVIEW" -> "Department staff are reviewing the complaint details.";
            case "ASSIGNED" -> "A field officer has been assigned to handle this issue.";
            case "IN_PROGRESS" -> "Field repair work is actively underway.";
            case "RESOLVED" -> "This complaint has been resolved and closed.";
            default -> "Current stage: " + safe(status);
        };
    }

    private boolean containsIgnoreCase(String field, String needle) {
        return field != null && needle != null && field.toLowerCase(Locale.ROOT).contains(needle.toLowerCase(Locale.ROOT));
    }

    private String safe(String val) {
        return val == null || val.isBlank() ? "N/A" : val;
    }
}
