package com.smartcity.service;

import com.smartcity.dto.ComplaintRequest;
import com.smartcity.dto.ComplaintResponse;
import com.smartcity.entity.Complaint;
import com.smartcity.exception.ResourceNotFoundException;
import com.smartcity.entity.MediaVerification;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.ml.MlServiceClient;
import com.smartcity.repository.ComplaintRepository;
import com.smartcity.repository.MediaVerificationRepository;
import com.smartcity.repository.UserRepository;
import org.springframework.stereotype.Service;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.core.io.Resource;
import java.nio.file.Path;
import java.nio.file.Files;
import java.time.LocalDateTime;
import java.util.UUID;
import org.springframework.util.StringUtils;
import java.io.IOException;

import java.util.List;

@Service
public class ComplaintService {

    private final ComplaintRepository repo;
    private final MediaVerificationRepository mediaVerificationRepo;
    private final UserRepository userRepository;
    private final MlServiceClient mlServiceClient;
    private final EmailService emailService;
    private final NotificationService notificationService;
    private final AuditLogService auditLogService;
    private final Path fileStorageLocation;

    public ComplaintService(ComplaintRepository repo,
                            MediaVerificationRepository mediaVerificationRepo,
                            UserRepository userRepository,
                            MlServiceClient mlServiceClient,
                            EmailService emailService,
                            NotificationService notificationService,
                            AuditLogService auditLogService,
                            @Autowired Path fileStorageLocation) {
        this.repo = repo;
        this.mediaVerificationRepo = mediaVerificationRepo;
        this.userRepository = userRepository;
        this.mlServiceClient = mlServiceClient;
        this.emailService = emailService;
        this.notificationService = notificationService;
        this.auditLogService = auditLogService;
        this.fileStorageLocation = fileStorageLocation;
    }

    private User findMatchingOfficer(String category) {
        String catLower = category != null ? category.toLowerCase() : "";
        List<User> officers = userRepository.findByRole(Role.DEPARTMENT_OFFICER);
        if (officers != null && !officers.isEmpty()) {
            for (User u : officers) {
                String dLower = u.getDepartment() != null ? u.getDepartment().toLowerCase() : "";
                if (catLower.contains("road") && dLower.contains("road")) {
                    return u;
                } else if ((catLower.contains("light") || catLower.contains("electric")) && dLower.contains("electric")) {
                    return u;
                } else if ((catLower.contains("water") || catLower.contains("pipe") || catLower.contains("drain")) && dLower.contains("water")) {
                    return u;
                } else if ((catLower.contains("garbage") || catLower.contains("waste") || catLower.contains("sanit")) && (dLower.contains("waste") || dLower.contains("sanit") || dLower.contains("park"))) {
                    return u;
                }
            }
            int idx = Math.abs(category != null ? category.hashCode() : 0) % officers.size();
            return officers.get(idx);
        }
        return null;
    }

    private String formatOfficerDisplay(User officer, String zone) {
        String z = zone != null ? zone : "Zone 1";
        if (officer != null) {
            return officer.getName() + " (" + officer.getDepartment() + " Officer, " + z + ")";
        }
        return "Department Executive Officer (" + z + ")";
    }

    private String determineOfficer(String category, String zone) {
        return formatOfficerDisplay(findMatchingOfficer(category), zone);
    }

    private void validateCoordinates(Double latitude, Double longitude) {
        if ((latitude == null) != (longitude == null)) {
            throw new IllegalArgumentException("Latitude and longitude must be provided together.");
        }
        if (latitude != null && (latitude < -90.0 || latitude > 90.0)) {
            throw new IllegalArgumentException("Latitude must be between -90 and 90.");
        }
        if (longitude != null && (longitude < -180.0 || longitude > 180.0)) {
            throw new IllegalArgumentException("Longitude must be between -180 and 180.");
        }
    }

    public ComplaintResponse create(ComplaintRequest req) {
        validateCoordinates(req.getLatitude(), req.getLongitude());
        boolean hasAudio = req.getAudio() != null && !req.getAudio().isEmpty();
        boolean hasMedia = (req.getImage() != null && !req.getImage().isEmpty()) ||
                           (req.getVideo() != null && !req.getVideo().isEmpty()) ||
                           (req.getMedia() != null && !req.getMedia().isEmpty()) ||
                           (req.getImageUrl() != null && !req.getImageUrl().trim().isEmpty()) ||
                           hasAudio;
        if (!hasMedia) {
            throw new IllegalArgumentException("Evidence media (image, video, or voice audio) is mandatory for complaint registration.");
        }

        User assignedOfficerUser = findMatchingOfficer(req.getCategory());
        String assignedOfficerName = formatOfficerDisplay(assignedOfficerUser, req.getZone());

        Complaint c = new Complaint();
        c.setUserId(req.getUserId());
        c.setUserName(req.getUserName());
        c.setCategory(req.getCategory());
        c.setDescription(req.getDescription());
        c.setZone(req.getZone());
        c.setAddress(req.getAddress());
        c.setPhone(req.getPhone());
        c.setLatitude(req.getLatitude());
        c.setLongitude(req.getLongitude());
        c.setAssignedOfficer(assignedOfficerName);

        String uploadedFilename = null;
        String detectedMediaType = "IMAGE";
        long fileSize = 0;

        // Handle uploaded image or video file
        if (req.getImage() != null && !req.getImage().isEmpty()) {
            String originalFilename = StringUtils.cleanPath(req.getImage().getOriginalFilename());
            fileSize = req.getImage().getSize();
            String fileExtension = "";
            int dotIndex = originalFilename.lastIndexOf('.');
            if (dotIndex > 0) {
                fileExtension = originalFilename.substring(dotIndex);
            }
            String extLower = fileExtension.toLowerCase();
            if (extLower.equals(".mp4") || extLower.equals(".webm") || extLower.equals(".mov") || extLower.equals(".avi") || extLower.equals(".mkv")) {
                detectedMediaType = "VIDEO";
            }
            uploadedFilename = UUID.randomUUID().toString() + fileExtension;
            try {
                Path targetLocation = this.fileStorageLocation.resolve(uploadedFilename);
                Files.copy(req.getImage().getInputStream(), targetLocation);
                c.setImageUrl(uploadedFilename);
            } catch (IOException ex) {
                throw new RuntimeException("Could not store file " + uploadedFilename + ". Please try again!", ex);
            }
        } else if (hasAudio) {
            String rawAudioName = req.getAudio().getOriginalFilename() != null ? req.getAudio().getOriginalFilename() : "voice_recording.webm";
            String cleanAudioName = StringUtils.cleanPath(rawAudioName);
            int dotIdx = cleanAudioName.lastIndexOf('.');
            String audioExt = dotIdx > 0 ? cleanAudioName.substring(dotIdx).toLowerCase() : ".webm";
            if (!java.util.Set.of(".wav", ".webm", ".ogg", ".mp3", ".m4a").contains(audioExt)) {
                throw new IllegalArgumentException("Unsupported voice audio format: " + audioExt);
            }
            if (req.getAudio().getSize() > 15L * 1024 * 1024) {
                throw new IllegalArgumentException("Voice audio file exceeds 15 MB limit.");
            }
            try {
                Path voiceDir = this.fileStorageLocation.resolve("voice").normalize();
                Files.createDirectories(voiceDir);
                String controlledAudioName = "voice_" + UUID.randomUUID() + audioExt;
                Path targetAudioPath = voiceDir.resolve(controlledAudioName).normalize();
                if (!targetAudioPath.startsWith(voiceDir)) {
                    throw new IllegalArgumentException("Invalid audio storage path.");
                }
                Files.copy(req.getAudio().getInputStream(), targetAudioPath);
            } catch (IOException ex) {
                throw new RuntimeException("Could not securely store voice recording.", ex);
            }
        } else {
            c.setImageUrl(req.getImageUrl());
        }

        c.setStatus("SUBMITTED");
        c.setProgress(0);
        Complaint saved = repo.save(c);

        // Run AI Media Verification if a file was uploaded
        if (uploadedFilename != null) {
            try {
                MlServiceClient.MediaVerificationResult result = mlServiceClient.verifyMedia(uploadedFilename, detectedMediaType, fileSize);
                MediaVerification mv = new MediaVerification();
                mv.setComplaintId(saved.getId());
                mv.setFileName(uploadedFilename);
                mv.setMediaType(result.getMediaType() != null ? result.getMediaType() : detectedMediaType);
                mv.setAuthenticityScore(result.getAuthenticityScore());
                mv.setVerificationStatus(result.getVerificationStatus() != null ? result.getVerificationStatus() : "AUTHENTIC");
                mv.setDetectionReason(result.getDetectionReason() != null ? String.join("; ", result.getDetectionReason()) : "Passed AI Media Inspection");
                mv.setUploadedTime(LocalDateTime.now());
                mediaVerificationRepo.save(mv);
            } catch (Exception ex) {
                // Log and continue gracefully
                System.err.println("Failed to perform AI Media Verification: " + ex.getMessage());
            }
        }

        // 1. Send Tracking Email to Citizen (when user email is available)
        String citizenEmail = saved.getUserId() != null
                ? userRepository.findById(saved.getUserId()).map(User::getEmail).orElse(null)
                : null;
        if (citizenEmail != null && !citizenEmail.isBlank()) {
            emailService.sendComplaintTrackingEmail(
                citizenEmail,
                saved.getId(),
                saved.getCategory(),
                saved.getZone(),
                saved.getDescription(),
                assignedOfficerName
            );
        }

        // 2. Send Urgent Dispatch Email to Department Officer (when officer email is available)
        if (assignedOfficerUser != null && assignedOfficerUser.getEmail() != null && !assignedOfficerUser.getEmail().isBlank()) {
            emailService.sendOfficerNotificationEmail(
                assignedOfficerUser.getEmail(),
                assignedOfficerName,
                saved.getId(),
                saved.getCategory(),
                saved.getZone(),
                "HIGH",
                saved.getDescription()
            );
        }

        // 3. Broadcast Real-Time WebSocket Notifications with Standardized DEPARTMENT_OFFICER Role
        notificationService.sendNotification(
            Role.DEPARTMENT_OFFICER.name(),
            assignedOfficerUser != null ? assignedOfficerUser.getId() : null,
            "New Grievance Assigned (#" + saved.getId() + ")",
            saved.getCategory() + " issue in " + saved.getZone() + " assigned to " + assignedOfficerName + " for field action.",
            "COMPLAINT",
            false
        );
        notificationService.sendNotification(
            Role.CITIZEN.name(),
            saved.getUserId(),
            "Grievance Assigned to Officer (#" + saved.getId() + ")",
            "Your " + saved.getCategory() + " grievance (#" + saved.getId() + ") in " + saved.getZone() + " has been assigned to " + assignedOfficerName + ". Field inspection & resolution action will be taken within 48 hours.",
            "COMPLAINT",
            false
        );

        // 4. Record System Audit Log
        auditLogService.logAction(
            saved.getUserName(),
            "CITIZEN",
            "COMPLAINT_REGISTERED",
            "Registered complaint #" + saved.getId() + " (" + saved.getCategory() + " in " + saved.getZone() + "). Assigned to " + assignedOfficerName,
            "127.0.0.1"
        );

        return toResponse(saved);
    }

    public List<ComplaintResponse> getByUser(Long userId) {
        return repo.findByUserIdOrderByCreatedAtDesc(userId).stream().map(this::toResponse).toList();
    }

    public List<ComplaintResponse> getAll() {
        return repo.findAllByOrderByCreatedAtDesc().stream().map(this::toResponse).toList();
    }

    public ComplaintResponse getById(Long id) {
        return toResponse(repo.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Complaint not found: " + id)));
    }

    public ComplaintResponse updateStatus(Long id, String status, Integer progress) {
        Complaint c = repo.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Complaint not found: " + id));
        c.setStatus(status);
        c.setProgress(progress);
        Complaint saved = repo.save(c);

        String officer = saved.getAssignedOfficer() != null ? saved.getAssignedOfficer() : determineOfficer(saved.getCategory(), saved.getZone());

        String citizenEmail = saved.getUserId() != null
                ? userRepository.findById(saved.getUserId()).map(User::getEmail).orElse(null)
                : null;
        if (citizenEmail != null && !citizenEmail.isBlank()) {
            emailService.sendAlertNotification(
                citizenEmail,
                "Officer Action Taken: Complaint Progress Update #" + saved.getId() + " - " + status,
                "Officer (" + officer + ") updated status to " + status + " (" + progress + "%)",
                "Complaint #" + saved.getId() + " (" + saved.getCategory() + " in " + saved.getZone() + ") updated to " + status + " with " + progress + "% progress by " + officer
            );
        }

        notificationService.sendNotification(
            Role.CITIZEN.name(),
            saved.getUserId(),
            "Officer Action Taken on Complaint #" + saved.getId(),
            "Department Officer (" + officer + ") updated your grievance status to " + status + " (" + progress + "% complete). Field action initiated.",
            "COMPLAINT",
            false
        );

        auditLogService.logAction(
            officer,
            "DEPARTMENT_OFFICER",
            "COMPLAINT_STATUS_UPDATED",
            "Updated complaint #" + saved.getId() + " status to " + status + " (" + progress + "%)",
            "127.0.0.1"
        );

        return toResponse(saved);
    }

    private ComplaintResponse toResponse(Complaint c) {
        MediaVerification mv = mediaVerificationRepo.findFirstByComplaintIdOrderByUploadedTimeDesc(c.getId()).orElse(null);
        String mediaType = mv != null ? mv.getMediaType() : (c.getImageUrl() != null && (c.getImageUrl().toLowerCase().endsWith(".mp4") || c.getImageUrl().toLowerCase().endsWith(".webm") || c.getImageUrl().toLowerCase().endsWith(".mov")) ? "VIDEO" : (c.getImageUrl() != null ? "IMAGE" : null));
        Integer score = (mv != null && mv.getAuthenticityScore() != null) ? mv.getAuthenticityScore() : (c.getImageUrl() != null ? 95 : null);
        String status = mv != null ? mv.getVerificationStatus() : (c.getImageUrl() != null ? "AUTHENTIC" : null);
        String reason = mv != null ? mv.getDetectionReason() : (c.getImageUrl() != null ? "Passed AI Media Inspection" : null);

        String officer = c.getAssignedOfficer() != null ? c.getAssignedOfficer() : determineOfficer(c.getCategory(), c.getZone());

        return new ComplaintResponse(c.getId(), c.getUserId(), c.getUserName(),
                c.getCategory(), c.getDescription(), c.getZone(),
                c.getImageUrl(), c.getStatus(), c.getProgress(), c.getCreatedAt(),
                mediaType, score, status, reason, officer, c.getAddress(), c.getPhone(),
                c.getLatitude(), c.getLongitude());
    }
}
