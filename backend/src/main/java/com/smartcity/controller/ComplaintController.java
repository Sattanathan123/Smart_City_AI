package com.smartcity.controller;

import com.smartcity.dto.ComplaintRequest;
import com.smartcity.dto.ComplaintResponse;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.service.ComplaintService;
import com.smartcity.service.VoiceComplaintService;
import jakarta.validation.Valid;
import org.springframework.web.multipart.MultipartFile;

import org.springframework.http.MediaType;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping({"/api/complaints", "/complaints"})
public class ComplaintController {

    private final ComplaintService service;
    private final VoiceComplaintService voiceComplaintService;

    public ComplaintController(ComplaintService service, VoiceComplaintService voiceComplaintService) {
        this.service = service;
        this.voiceComplaintService = voiceComplaintService;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<ComplaintResponse> create(@Valid @ModelAttribute ComplaintRequest req,
                                                    @AuthenticationPrincipal User currentUser) {
        bindCitizenIdentity(req, currentUser);
        return ResponseEntity.status(HttpStatus.CREATED).body(service.create(req));
    }

    @PostMapping(consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<ComplaintResponse> createJson(@Valid @RequestBody ComplaintRequest req,
                                                        @AuthenticationPrincipal User currentUser) {
        bindCitizenIdentity(req, currentUser);
        return ResponseEntity.status(HttpStatus.CREATED).body(service.create(req));
    }

    @PostMapping(value = "/voice/transcribe", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<Map<String, Object>> transcribeVoice(
            @RequestPart(value = "audio", required = false) MultipartFile audio,
            @RequestParam(value = "existingText", required = false, defaultValue = "") String existingText,
            @RequestParam(value = "language", required = false, defaultValue = "auto") String language,
            @RequestParam(value = "realtime", required = false, defaultValue = "false") boolean realtime) {
        return ResponseEntity.ok(voiceComplaintService.processVoiceRecording(audio, existingText, language, realtime));
    }

    @PostMapping(value = "/voice/stream-chunk", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<Map<String, Object>> streamVoiceChunk(
            @RequestPart(value = "audio", required = false) MultipartFile audio,
            @RequestParam(value = "existingText", required = false, defaultValue = "") String existingText,
            @RequestParam(value = "language", required = false, defaultValue = "auto") String language) {
        return ResponseEntity.ok(voiceComplaintService.processVoiceRecording(audio, existingText, language, true));
    }

    @PostMapping(value = "/classify", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<Map<String, Object>> classifyComplaint(@RequestBody Map<String, String> body) {
        return ResponseEntity.ok(voiceComplaintService.classifyComplaint(body.get("text")));
    }

    @GetMapping
    @PreAuthorize("hasAnyRole('ADMIN', 'DEPARTMENT_OFFICER')")
    public ResponseEntity<List<ComplaintResponse>> getAll() {
        return ResponseEntity.ok(service.getAll());
    }

    @GetMapping("/user/{userId}")
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<List<ComplaintResponse>> getByUser(@PathVariable Long userId,
                                                             @AuthenticationPrincipal User currentUser) {
        if (currentUser != null && currentUser.getRole() == Role.CITIZEN && !currentUser.getId().equals(userId)) {
            throw new AccessDeniedException("Citizens can only view their own complaints.");
        }
        return ResponseEntity.ok(service.getByUser(userId));
    }

    @GetMapping("/{id}")
    @PreAuthorize("hasAnyRole('CITIZEN', 'DEPARTMENT_OFFICER', 'ADMIN')")
    public ResponseEntity<ComplaintResponse> getById(@PathVariable Long id,
                                                     @AuthenticationPrincipal User currentUser) {
        ComplaintResponse response = service.getById(id);
        if (currentUser != null && currentUser.getRole() == Role.CITIZEN
                && (response.userId == null || !response.userId.equals(currentUser.getId()))) {
            throw new AccessDeniedException("Citizens can only access their own complaints.");
        }
        return ResponseEntity.ok(response);
    }

    @PatchMapping("/{id}/status")
    @PreAuthorize("hasAnyRole('ADMIN', 'DEPARTMENT_OFFICER')")
    public ResponseEntity<ComplaintResponse> updateStatus(
            @PathVariable Long id,
            @RequestBody Map<String, Object> body) {
        String status = (String) body.get("status");
        Object rawProgress = body.get("progress");
        Integer progress = rawProgress instanceof Number n ? n.intValue() : null;
        return ResponseEntity.ok(service.updateStatus(id, status, progress));
    }

    private void bindCitizenIdentity(ComplaintRequest req, User currentUser) {
        if (currentUser != null && currentUser.getRole() == Role.CITIZEN) {
            req.setUserId(currentUser.getId());
            req.setUserName(currentUser.getName());
        }
    }
}
