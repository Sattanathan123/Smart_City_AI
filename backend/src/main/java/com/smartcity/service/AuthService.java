package com.smartcity.service;

import com.smartcity.dto.AuthResponse;
import com.smartcity.dto.LoginRequest;
import com.smartcity.dto.RegisterRequest;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.exception.BadRequestException;
import com.smartcity.exception.ResourceNotFoundException;
import com.smartcity.repository.UserRepository;
import com.smartcity.security.JwtUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

@Service
public class AuthService {

    private final UserRepository userRepository;
    private final PasswordEncoder passwordEncoder;
    private final JwtUtil jwtUtil;
    private final EmailService emailService;
    private final NotificationService notificationService;

    @Autowired
    public AuthService(UserRepository userRepository, PasswordEncoder passwordEncoder, JwtUtil jwtUtil, EmailService emailService, NotificationService notificationService) {
        this.userRepository = userRepository;
        this.passwordEncoder = passwordEncoder;
        this.jwtUtil = jwtUtil;
        this.emailService = emailService;
        this.notificationService = notificationService;
    }

    public AuthService(UserRepository userRepository, PasswordEncoder passwordEncoder, JwtUtil jwtUtil, EmailService emailService) {
        this(userRepository, passwordEncoder, jwtUtil, emailService, null);
    }

    public AuthResponse register(RegisterRequest req) {
        String normalizedEmail = req.getEmail() != null ? req.getEmail().trim() : "";
        if (userRepository.existsByEmail(normalizedEmail)) {
            throw new BadRequestException("Email already registered: " + normalizedEmail);
        }

        Role targetRole = Role.fromValue(req.getRole());

        if ((targetRole == Role.DEPARTMENT_OFFICER || targetRole == Role.ADMIN) &&
            (req.getEmployeeId() == null || req.getEmployeeId().trim().isEmpty())) {
            throw new BadRequestException("Employee ID (Emp ID) / Admin Clearance Code is required for " + targetRole.name() + " registration.");
        }

        User user = new User();
        user.setName(req.getName() != null ? req.getName().trim() : "");
        user.setEmail(normalizedEmail);
        user.setPassword(passwordEncoder.encode(req.getPassword()));
        user.setDepartment(req.getDepartment());
        user.setEmployeeId(req.getEmployeeId());
        user.setPhone(req.getPhone());
        user.setRole(targetRole);
        User saved = userRepository.save(user);

        // Send immediate Welcome / Membership Confirmation SMTP Email & In-App Notification
        emailService.sendWelcomeEmail(saved.getEmail(), saved.getName(), saved.getRole().name(), saved.getEmployeeId());
        if (notificationService != null) {
            notificationService.sendNotification(
                saved.getRole().name(),
                saved.getId(),
                "Welcome to UrbanPulse - Membership Confirmed",
                "Congratulations " + saved.getName() + "! You have successfully become a member of UrbanPulse. All notifications will be delivered to your registered email (" + saved.getEmail() + ").",
                "ACCOUNT",
                false
            );
        }

        String token = jwtUtil.generateToken(saved, saved.getRole().name());
        return new AuthResponse(saved.getId(), saved.getName(), saved.getEmail(),
                saved.getPhone(), saved.getDepartment(), saved.getRole().name(), token, "Registration successful");
    }

    public AuthResponse login(LoginRequest req) {
        String normalizedEmail = req.getEmail() != null ? req.getEmail().trim() : "";
        User user = userRepository.findByEmail(normalizedEmail)
                .orElseThrow(() -> new ResourceNotFoundException("User not found: " + normalizedEmail));
        if (!passwordEncoder.matches(req.getPassword(), user.getPassword())) {
            throw new BadRequestException("Invalid credentials");
        }
        String token = jwtUtil.generateToken(user, user.getRole().name());
        return new AuthResponse(user.getId(), user.getName(), user.getEmail(),
                user.getPhone(), user.getDepartment(), user.getRole().name(), token, "Login successful");
    }
}
