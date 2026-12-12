package com.smartcity.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;

@Service
public class EmailService {

    private static final Logger log = LoggerFactory.getLogger(EmailService.class);

    private final JavaMailSender mailSender;

    @Value("${spring.mail.username:}")
    private String fromEmail;

    public EmailService(JavaMailSender mailSender) {
        this.mailSender = mailSender;
    }

    public boolean isSmtpConfigured() {
        return mailSender != null && fromEmail != null && !fromEmail.isBlank();
    }

    private boolean isEmailDispatchEnabled(String toEmail) {
        if (mailSender == null || fromEmail == null || fromEmail.isBlank()) {
            log.warn("SMTP email skipped for '{}' — SPRING_MAIL_USERNAME / SPRING_MAIL_PASSWORD environment variables are not configured.", toEmail);
            return false;
        }
        if (toEmail == null || toEmail.isBlank()) {
            log.warn("Recipient email is empty; skipping email dispatch.");
            return false;
        }
        return true;
    }

    private SimpleMailMessage createMessage(String toEmail, String subject, String body) {
        SimpleMailMessage message = new SimpleMailMessage();
        message.setFrom(fromEmail);
        message.setReplyTo(fromEmail);
        message.setTo(toEmail);
        message.setSubject(subject);
        message.setText(body);
        return message;
    }

    @Async
    public void sendWelcomeEmail(String toEmail, String userName, String role, String employeeId) {
        if (!isEmailDispatchEnabled(toEmail)) return;
        try {
            log.info("Sending Welcome SMTP Email to '{}' (Role: '{}')", toEmail, role);

            String empInfo = (employeeId != null && !employeeId.trim().isEmpty())
                ? "\nEmployee / Clearance ID: " + employeeId
                : "";

            String content = String.format(
                "Dear %s,\n\n" +
                "Congratulations! You have successfully become a member of URBAN PULSE.\n" +
                "All civic alerts, complaint updates, and platform notifications will be sent directly to your registered email (%s).\n\n" +
                "Account Summary:\n" +
                "- Registered Name: %s\n" +
                "- Registered Email: %s\n" +
                "- Account Role: %s%s\n" +
                "- Account Status: Active\n\n" +
                "Sign in to the UrbanPulse portal to submit grievances or view live updates.\n\n" +
                "Regards,\n" +
                "UrbanPulse Governance Team",
                userName,
                toEmail,
                userName,
                toEmail,
                role,
                empInfo
            );

            mailSender.send(createMessage(
                toEmail,
                "UrbanPulse Welcome - You Successfully Became a Member",
                content
            ));
            log.info("Successfully sent Welcome Email to '{}'", toEmail);

        } catch (Exception e) {
            log.error("SMTP Welcome Email to '{}' failed: {}", toEmail, e.getMessage(), e);
        }
    }

    @Async
    public void sendNotificationEmail(String toEmail, String recipientName, String title, String bodyText, String notificationType) {
        if (!isEmailDispatchEnabled(toEmail)) return;
        try {
            log.info("Sending Notification Email [{}] to '{}': {}", notificationType, toEmail, title);

            String safeName = (recipientName != null && !recipientName.isBlank()) ? recipientName : "Member";
            String safeType = (notificationType != null && !notificationType.isBlank()) ? notificationType : "SYSTEM";
            String content = String.format(
                "Hello %s,\n\n" +
                "%s\n\n" +
                "%s\n\n" +
                "Notification Type: %s\n" +
                "Sign in to your UrbanPulse dashboard for full details.\n\n" +
                "Regards,\n" +
                "UrbanPulse Governance Team",
                safeName,
                title != null ? title : "",
                bodyText != null ? bodyText : "",
                safeType
            );

            mailSender.send(createMessage(
                toEmail,
                "UrbanPulse Notification: " + (title != null ? title : "Update"),
                content
            ));
            log.info("Successfully sent Notification Email [{}] to '{}'", safeType, toEmail);
        } catch (Exception e) {
            log.error("SMTP Notification Email to '{}' failed: {}", toEmail, e.getMessage(), e);
        }
    }

    @Async
    public void sendComplaintTrackingEmail(String citizenEmail, Long trackingId, String category, String zone, String description, String assignedOfficer) {
        if (!isEmailDispatchEnabled(citizenEmail)) return;
        try {
            log.info("Sending Complaint Tracking Email to '{}' | ID: #{}", citizenEmail, trackingId);

            String content = String.format(
                "Hello,\n\n" +
                "Your civic infrastructure complaint has been registered in UrbanPulse.\n\n" +
                "Complaint Tracking Summary:\n" +
                "- Tracking ID: #%d\n" +
                "- Category: %s\n" +
                "- Municipal Zone: %s\n" +
                "- Status: SUBMITTED / UNDER REVIEW\n" +
                "- Assigned Department: %s\n\n" +
                "Details:\n%s\n\n" +
                "Sign in to your UrbanPulse Citizen Portal anytime to track resolution progress.\n\n" +
                "Regards,\n" +
                "UrbanPulse Control Center",
                trackingId,
                category,
                zone,
                category,
                description
            );

            mailSender.send(createMessage(
                citizenEmail,
                "UrbanPulse Complaint Registered - Tracking #" + trackingId,
                content
            ));
            log.info("Successfully sent Complaint Tracking Email for #{}", trackingId);

        } catch (Exception e) {
            log.error("SMTP Tracking Email for #{} failed: {}", trackingId, e.getMessage(), e);
        }
    }

    @Async
    public void sendOfficerNotificationEmail(String officerEmail, String officerName, Long trackingId, String category, String zone, String priority, String description) {
        if (!isEmailDispatchEnabled(officerEmail)) return;
        try {
            log.info("Sending Officer Alert Email to '{}' | Ticket #{}", officerEmail, trackingId);

            String content = String.format(
                "Hello Officer %s,\n\n" +
                "A new civic complaint requires your department's review.\n\n" +
                "Ticket Details:\n" +
                "- Ticket ID: #%d\n" +
                "- Department: %s\n" +
                "- Municipal Zone: %s\n" +
                "- Priority: %s\n\n" +
                "Description:\n%s\n\n" +
                "Please sign in to your UrbanPulse Officer Portal to inspect and update status.\n\n" +
                "Regards,\n" +
                "UrbanPulse Dispatch Team",
                officerName,
                trackingId,
                category,
                zone,
                priority,
                description
            );

            mailSender.send(createMessage(
                officerEmail,
                "UrbanPulse Officer Dispatch - Ticket #" + trackingId + " (" + priority + ")",
                content
            ));
            log.info("Successfully sent Officer Alert Email for Ticket #{}", trackingId);

        } catch (Exception e) {
            log.error("SMTP Officer Email for Ticket #{} failed: {}", trackingId, e.getMessage(), e);
        }
    }

    @Async
    public void sendAlertNotification(String toEmail, String subject, String alertTitle, String alertDescription) {
        if (!isEmailDispatchEnabled(toEmail)) return;
        try {
            String content = String.format(
                "Hello,\n\n" +
                "%s\n\n" +
                "%s\n\n" +
                "Sign in to your UrbanPulse dashboard for full details.\n\n" +
                "Regards,\n" +
                "UrbanPulse Governance Team",
                alertTitle,
                alertDescription
            );

            mailSender.send(createMessage(
                toEmail,
                "UrbanPulse Update: " + subject,
                content
            ));
        } catch (Exception e) {
            log.error("SMTP Alert Notification to '{}' failed: {}", toEmail, e.getMessage(), e);
        }
    }
}
