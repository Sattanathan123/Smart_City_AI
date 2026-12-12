package com.smartcity;

import com.smartcity.dto.AuthResponse;
import com.smartcity.dto.RegisterRequest;
import com.smartcity.entity.Notification;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.repository.NotificationRepository;
import com.smartcity.repository.UserRepository;
import com.smartcity.security.JwtUtil;
import com.smartcity.service.AuthService;
import com.smartcity.service.EmailService;
import com.smartcity.service.NotificationService;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.messaging.simp.SimpMessagingTemplate;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.test.util.ReflectionTestUtils;

import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.*;

class EmailAndNotificationTest {

    @Test
    void registrationSendsImmediateWelcomeEmailAndMembershipNotification() {
        UserRepository userRepo = mock(UserRepository.class);
        NotificationRepository notifRepo = mock(NotificationRepository.class);
        SimpMessagingTemplate ws = mock(SimpMessagingTemplate.class);
        JavaMailSender mailSender = mock(JavaMailSender.class);

        EmailService emailService = new EmailService(mailSender);
        ReflectionTestUtils.setField(emailService, "fromEmail", "noreply@urbanpulse.local");

        NotificationService notificationService = new NotificationService(notifRepo, ws, userRepo, emailService);
        JwtUtil jwtUtil = new JwtUtil();
        ReflectionTestUtils.setField(jwtUtil, "secret", "TestSecretKeyForEmailAndNotificationTests123456!");
        ReflectionTestUtils.setField(jwtUtil, "expirationMs", 86400000L);

        AuthService authService = new AuthService(userRepo, new BCryptPasswordEncoder(), jwtUtil, emailService, notificationService);

        when(userRepo.existsByEmail("newcitizen@example.com")).thenReturn(false);
        when(userRepo.save(any(User.class))).thenAnswer(inv -> {
            User u = inv.getArgument(0);
            u.setId(42L);
            return u;
        });
        when(notifRepo.save(any(Notification.class))).thenAnswer(inv -> inv.getArgument(0));

        RegisterRequest req = new RegisterRequest();
        req.setName("Karthik Raja");
        req.setEmail("newcitizen@example.com");
        req.setPassword("Pass@12345");
        req.setDepartment("Citizen");
        req.setRole("CITIZEN");

        AuthResponse resp = authService.register(req);
        assertEquals("newcitizen@example.com", resp.email);

        // 1. Immediate welcome email sent to registered mail ID
        ArgumentCaptor<SimpleMailMessage> mailCaptor = ArgumentCaptor.forClass(SimpleMailMessage.class);
        verify(mailSender, times(1)).send(mailCaptor.capture());
        SimpleMailMessage sent = mailCaptor.getValue();
        assertArrayEquals(new String[]{"newcitizen@example.com"}, sent.getTo());
        assertTrue(sent.getSubject().contains("You Successfully Became a Member"));
        assertTrue(sent.getText().contains("successfully become a member of URBAN PULSE"));
        assertTrue(sent.getText().contains("newcitizen@example.com"));

        // 2. Immediate in-app & WebSocket notification created for that user
        ArgumentCaptor<Notification> notifCaptor = ArgumentCaptor.forClass(Notification.class);
        verify(notifRepo, times(1)).save(notifCaptor.capture());
        Notification savedNotif = notifCaptor.getValue();
        assertEquals(42L, savedNotif.getRecipientUserId());
        assertEquals("ACCOUNT", savedNotif.getType());
        assertTrue(savedNotif.getMessage().contains("successfully become a member of UrbanPulse"));
        verify(ws, atLeastOnce()).convertAndSend(anyString(), any(Notification.class));
    }

    @Test
    void notificationsAreDispatchedToRegisteredEmailAddressesAndSkippedGracefullyWhenUnconfigured() {
        UserRepository userRepo = mock(UserRepository.class);
        NotificationRepository notifRepo = mock(NotificationRepository.class);
        SimpMessagingTemplate ws = mock(SimpMessagingTemplate.class);
        JavaMailSender mailSender = mock(JavaMailSender.class);

        EmailService configuredEmail = new EmailService(mailSender);
        ReflectionTestUtils.setField(configuredEmail, "fromEmail", "alerts@urbanpulse.local");
        assertTrue(configuredEmail.isSmtpConfigured());

        NotificationService notificationService = new NotificationService(notifRepo, ws, userRepo, configuredEmail);

        User target = new User();
        target.setId(9L);
        target.setName("Priya Nair");
        target.setEmail("priya@example.com");
        target.setRole(Role.CITIZEN);
        when(userRepo.findById(9L)).thenReturn(Optional.of(target));
        when(notifRepo.save(any(Notification.class))).thenAnswer(inv -> inv.getArgument(0));

        notificationService.sendNotification("CITIZEN", 9L, "Water Supply Alert", "Valve repair tonight.", "ALERT");

        ArgumentCaptor<SimpleMailMessage> mailCaptor = ArgumentCaptor.forClass(SimpleMailMessage.class);
        verify(mailSender, times(1)).send(mailCaptor.capture());
        SimpleMailMessage sent = mailCaptor.getValue();
        assertArrayEquals(new String[]{"priya@example.com"}, sent.getTo());
        assertTrue(sent.getSubject().contains("Water Supply Alert"));
        assertTrue(sent.getText().contains("Valve repair tonight."));

        // Role-level / ALL broadcast emails each distinct registered email address
        User officer = new User();
        officer.setId(2L);
        officer.setName("Officer One");
        officer.setEmail("officer@example.com");
        officer.setRole(Role.DEPARTMENT_OFFICER);
        when(userRepo.findByRole(Role.DEPARTMENT_OFFICER)).thenReturn(List.of(officer));

        notificationService.sendNotification("DEPARTMENT_OFFICER", null, "Road Review", "Check Zone 3", "PROJECT");
        verify(mailSender, times(2)).send(any(SimpleMailMessage.class));

        // Unconfigured SMTP skips gracefully without throwing
        EmailService unconfigured = new EmailService(mailSender);
        ReflectionTestUtils.setField(unconfigured, "fromEmail", "");
        assertFalse(unconfigured.isSmtpConfigured());
        unconfigured.sendWelcomeEmail("nobody@example.com", "Test", "CITIZEN", null);
        verify(mailSender, times(2)).send(any(SimpleMailMessage.class));
    }
}
