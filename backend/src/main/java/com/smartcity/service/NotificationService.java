package com.smartcity.service;

import com.smartcity.entity.Notification;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.repository.NotificationRepository;
import com.smartcity.repository.UserRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.messaging.simp.SimpMessagingTemplate;
import org.springframework.stereotype.Service;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

@Service
public class NotificationService {

    private final NotificationRepository repo;
    private final SimpMessagingTemplate messagingTemplate;
    private final UserRepository userRepository;
    private final EmailService emailService;

    @Autowired
    public NotificationService(
            NotificationRepository repo,
            SimpMessagingTemplate messagingTemplate,
            UserRepository userRepository,
            EmailService emailService) {
        this.repo = repo;
        this.messagingTemplate = messagingTemplate;
        this.userRepository = userRepository;
        this.emailService = emailService;
    }

    public NotificationService(NotificationRepository repo, SimpMessagingTemplate messagingTemplate) {
        this(repo, messagingTemplate, null, null);
    }

    public static String normalizeRole(String role) {
        if (role == null || role.isBlank()) {
            return "CITIZEN";
        }
        String upper = role.trim().toUpperCase();
        if ("OFFICER".equals(upper)) {
            return "DEPARTMENT_OFFICER";
        }
        return upper;
    }

    public Notification sendNotification(String recipientRole, Long recipientUserId, String title, String message, String type) {
        return sendNotification(recipientRole, recipientUserId, title, message, type, true);
    }

    public Notification sendNotification(String recipientRole, Long recipientUserId, String title, String message, String type, boolean dispatchEmail) {
        String normalizedRole = normalizeRole(recipientRole);
        Notification notification = new Notification(normalizedRole, recipientUserId, title, message, type);
        Notification saved = repo.save(notification);

        try {
            // Broadcast live via WebSocket
            messagingTemplate.convertAndSend("/topic/notifications", saved);
            if (normalizedRole != null) {
                messagingTemplate.convertAndSend("/topic/" + normalizedRole.toLowerCase() + "-notifications", saved);
            }
        } catch (Exception ex) {
            System.err.println("Failed to broadcast WebSocket notification: " + ex.getMessage());
        }

        if (dispatchEmail && emailService != null && userRepository != null) {
            dispatchEmailToRecipients(normalizedRole, recipientUserId, title, message, type);
        }

        return saved;
    }

    private void dispatchEmailToRecipients(String normalizedRole, Long recipientUserId, String title, String message, String type) {
        try {
            if (recipientUserId != null) {
                userRepository.findById(recipientUserId).ifPresent(user -> {
                    if (user.getEmail() != null && !user.getEmail().isBlank()) {
                        emailService.sendNotificationEmail(user.getEmail(), user.getName(), title, message, type);
                    }
                });
                return;
            }

            List<User> targets;
            if ("ALL".equalsIgnoreCase(normalizedRole)) {
                targets = userRepository.findAll();
            } else {
                try {
                    Role roleEnum = Role.fromValue(normalizedRole);
                    targets = userRepository.findByRole(roleEnum);
                } catch (IllegalArgumentException ex) {
                    targets = List.of();
                }
            }

            Set<String> seenEmails = new LinkedHashSet<>();
            for (User u : targets) {
                if (u.getEmail() != null && !u.getEmail().isBlank()) {
                    String normalizedEmail = u.getEmail().trim().toLowerCase();
                    if (!normalizedEmail.endsWith("@smartcity.gov.in") && seenEmails.add(normalizedEmail)) {
                        emailService.sendNotificationEmail(u.getEmail(), u.getName(), title, message, type);
                    }
                }
            }
        } catch (Exception ex) {
            System.err.println("Failed to dispatch notification emails: " + ex.getMessage());
        }
    }

    public List<Notification> getNotificationsForUser(String role, Long userId) {
        String normalizedRole = normalizeRole(role);
        return repo.findForUser(normalizedRole, userId);
    }

    public Notification getById(Long notificationId) {
        return repo.findById(notificationId).orElse(null);
    }

    public void markAsRead(Long notificationId) {
        repo.findById(notificationId).ifPresent(n -> {
            n.setRead(true);
            repo.save(n);
        });
    }
}
