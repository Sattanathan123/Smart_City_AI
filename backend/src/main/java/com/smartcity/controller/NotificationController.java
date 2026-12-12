package com.smartcity.controller;

import com.smartcity.entity.Notification;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.service.NotificationService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping({"/api/notifications", "/notifications"})
public class NotificationController {

    private final NotificationService notificationService;

    public NotificationController(NotificationService notificationService) {
        this.notificationService = notificationService;
    }

    @GetMapping
    public ResponseEntity<List<Notification>> getNotifications(
            @RequestParam(required = false, defaultValue = "CITIZEN") String role,
            @RequestParam(required = false) Long userId,
            @AuthenticationPrincipal User currentUser) {
        if (currentUser != null) {
            String effectiveRole = currentUser.getRole() == Role.ADMIN
                    ? NotificationService.normalizeRole(role != null ? role : currentUser.getRole().name())
                    : currentUser.getRole().name();
            Long effectiveUserId = currentUser.getRole() == Role.ADMIN && userId != null
                    ? userId
                    : currentUser.getId();
            return ResponseEntity.ok(notificationService.getNotificationsForUser(effectiveRole, effectiveUserId));
        }
        return ResponseEntity.ok(notificationService.getNotificationsForUser(role, userId));
    }

    @PutMapping("/{id}/read")
    public ResponseEntity<Void> markAsRead(@PathVariable Long id,
                                           @AuthenticationPrincipal User currentUser) {
        if (currentUser != null && currentUser.getRole() != Role.ADMIN) {
            Notification existing = notificationService.getById(id);
            if (existing != null) {
                boolean matchesUser = existing.getRecipientUserId() != null && existing.getRecipientUserId().equals(currentUser.getId());
                boolean matchesRole = existing.getRecipientUserId() == null &&
                        ("ALL".equalsIgnoreCase(existing.getRecipientRole()) ||
                         currentUser.getRole().name().equalsIgnoreCase(NotificationService.normalizeRole(existing.getRecipientRole())));
                if (!matchesUser && !matchesRole) {
                    throw new AccessDeniedException("You are not authorized to modify this notification.");
                }
            }
        }
        notificationService.markAsRead(id);
        return ResponseEntity.ok().build();
    }
}
