package com.smartcity;

import com.smartcity.config.SecurityConfig;
import com.smartcity.controller.*;
import com.smartcity.dto.AuthResponse;
import com.smartcity.dto.ComplaintResponse;
import com.smartcity.dto.DashboardResponse;
import com.smartcity.entity.Complaint;
import com.smartcity.entity.Notification;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.exception.GlobalExceptionHandler;
import com.smartcity.repository.*;
import com.smartcity.security.JwtAuthFilter;
import com.smartcity.security.JwtUtil;
import com.smartcity.service.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@WebMvcTest(controllers = {
        AuthController.class,
        AdminController.class,
        AuditLogController.class,
        OfficerController.class,
        ComplaintController.class,
        ReportController.class,
        ExportController.class,
        NotificationController.class,
        AnalyticsController.class,
        DashboardController.class,
        HotspotController.class
})
@Import({SecurityConfig.class, JwtAuthFilter.class, JwtUtil.class, GlobalExceptionHandler.class})
@TestPropertySource(properties = {
        "jwt.secret=TestJwtSecretKeyForAutomatedSecurityTests1234567890!",
        "jwt.expiration-ms=86400000",
        "file.upload-dir=uploads/complaints"
})
class SecurityAndGovernanceTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtUtil jwtUtil;

    @MockBean private UserDetailsService userDetailsService;
    @MockBean private AuthService authService;
    @MockBean private UserRepository userRepository;
    @MockBean private DashboardService dashboardService;
    @MockBean private AuditLogService auditLogService;
    @MockBean private ProjectRepository projectRepository;
    @MockBean private ComplaintRepository complaintRepository;
    @MockBean private MediaVerificationRepository mediaVerificationRepository;
    @MockBean private ComplaintService complaintService;
    @MockBean private VoiceComplaintService voiceComplaintService;
    @MockBean private PdfReportService pdfReportService;
    @MockBean private ExcelExportService excelExportService;
    @MockBean private NotificationService notificationService;
    @MockBean private HotspotService hotspotService;

    private User citizenUser;
    private User officerUser;
    private User adminUser;
    private String citizenToken;
    private String officerToken;
    private String adminToken;

    @BeforeEach
    void setUp() {
        citizenUser = buildUser(5L, "Anita Desai", "citizen@gmail.com", Role.CITIZEN, "Citizen");
        officerUser = buildUser(2L, "Rajesh Kumar", "road.officer@smartcity.gov.in", Role.DEPARTMENT_OFFICER, "Road");
        adminUser = buildUser(1L, "Admin Officer", "admin@smartcity.gov.in", Role.ADMIN, "Municipal Administration");

        when(userDetailsService.loadUserByUsername("citizen@gmail.com")).thenReturn(citizenUser);
        when(userDetailsService.loadUserByUsername("road.officer@smartcity.gov.in")).thenReturn(officerUser);
        when(userDetailsService.loadUserByUsername("admin@smartcity.gov.in")).thenReturn(adminUser);

        citizenToken = jwtUtil.generateToken(citizenUser, Role.CITIZEN.name());
        officerToken = jwtUtil.generateToken(officerUser, Role.DEPARTMENT_OFFICER.name());
        adminToken = jwtUtil.generateToken(adminUser, Role.ADMIN.name());
    }

    private User buildUser(Long id, String name, String email, Role role, String dept) {
        User u = new User();
        u.setId(id);
        u.setName(name);
        u.setEmail(email);
        u.setPassword("$2a$10$encoded");
        u.setRole(role);
        u.setDepartment(dept);
        return u;
    }

    @Test
    void publicRegisterAndLoginAreAccessibleWithoutToken() throws Exception {
        when(authService.register(any())).thenReturn(
                new AuthResponse(10L, "Citizen", "new@example.com", "9876543210", "PUBLIC", "CITIZEN", "tok", "Registration successful")
        );
        when(authService.login(any())).thenReturn(
                new AuthResponse(5L, "Anita Desai", "citizen@gmail.com", "9876543214", "Citizen", "CITIZEN", citizenToken, "Login successful")
        );

        mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"Citizen\",\"email\":\"new@example.com\",\"password\":\"secret123\",\"phone\":\"9876543210\",\"role\":\"citizen\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.role").value("CITIZEN"));

        mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"citizen@gmail.com\",\"password\":\"Citizen@123\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.token").exists());
    }

    @Test
    void unauthenticatedAccessToProtectedEndpointsIsRejected() throws Exception {
        mockMvc.perform(get("/api/admin/audit-logs")).andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/reports/analytics/monthly/pdf")).andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/export/complaints")).andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/complaints")).andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/dashboard")).andExpect(status().isUnauthorized());
        mockMvc.perform(post("/api/complaints/classify")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"Water pipe leaking\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void citizenAccessRestrictionsAreEnforced() throws Exception {
        mockMvc.perform(get("/api/admin/users").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/admin/audit-logs").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/officer/dashboard").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/export/complaints").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/reports/analytics/monthly/pdf").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/complaints").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/complaints/user/99").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(patch("/api/complaints/1/status")
                        .header("Authorization", "Bearer " + citizenToken)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"status\":\"RESOLVED\",\"progress\":100}"))
                .andExpect(status().isForbidden());

        when(complaintService.getByUser(5L)).thenReturn(List.of());
        mockMvc.perform(get("/api/complaints/user/5").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isOk());

        Complaint ownComplaint = new Complaint();
        ownComplaint.setId(1L);
        ownComplaint.setUserId(5L);
        when(complaintRepository.findById(1L)).thenReturn(Optional.of(ownComplaint));
        when(pdfReportService.generateComplaintPdf(1L)).thenReturn(new byte[]{1, 2, 3});
        mockMvc.perform(get("/api/reports/complaint/1/pdf").header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isOk());
    }

    @Test
    void officerAccessAndComplaintStatusUpdateAreEnforced() throws Exception {
        mockMvc.perform(get("/api/admin/users").header("Authorization", "Bearer " + officerToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/admin/audit-logs").header("Authorization", "Bearer " + officerToken))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/export/audit-logs").header("Authorization", "Bearer " + officerToken))
                .andExpect(status().isForbidden());

        when(projectRepository.findByDepartmentOrderByCreatedAtDesc("Road")).thenReturn(List.of());
        mockMvc.perform(get("/api/officer/dashboard").header("Authorization", "Bearer " + officerToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.department").value("Road"));

        ComplaintResponse updated = new ComplaintResponse(1L, 5L, "Anita Desai", "Road Damage",
                "Pothole", "Zone 1", "img.png", "IN_PROGRESS", 50, LocalDateTime.now());
        when(complaintService.updateStatus(1L, "IN_PROGRESS", 50)).thenReturn(updated);
        mockMvc.perform(patch("/api/complaints/1/status")
                        .header("Authorization", "Bearer " + officerToken)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"status\":\"IN_PROGRESS\",\"progress\":50}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("IN_PROGRESS"));
    }

    @Test
    void adminAccessAndNotificationsAndAnalyticsWork() throws Exception {
        when(auditLogService.getAllLogs(null)).thenReturn(List.of());
        mockMvc.perform(get("/api/admin/audit-logs").header("Authorization", "Bearer " + adminToken))
                .andExpect(status().isOk());

        when(excelExportService.exportAuditLogsToExcel()).thenReturn(new byte[]{1, 2, 3});
        mockMvc.perform(get("/api/export/audit-logs").header("Authorization", "Bearer " + adminToken))
                .andExpect(status().isOk());

        when(dashboardService.getDashboard()).thenReturn(
                new DashboardResponse(12, 6, 5, 4, 3, 2, 100.0, 80.0, 80.0, List.of())
        );
        mockMvc.perform(get("/api/dashboard").header("Authorization", "Bearer " + adminToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.activeProjects").value(2))
                .andExpect(jsonPath("$.budgetUtilizationPercent").value(80.0));

        Notification officerNotif = new Notification("DEPARTMENT_OFFICER", 2L, "New Grievance", "Assigned", "COMPLAINT");
        when(notificationService.getNotificationsForUser("DEPARTMENT_OFFICER", 2L)).thenReturn(List.of(officerNotif));
        mockMvc.perform(get("/api/notifications?role=DEPARTMENT_OFFICER")
                        .header("Authorization", "Bearer " + officerToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].recipientRole").value("DEPARTMENT_OFFICER"));
    }

    @Test
    void gisHotspotAccessIsRestrictedToAdminAndOfficer() throws Exception {
        when(hotspotService.analyze(any(), any(), any(), any(), any(), any()))
                .thenReturn(java.util.Map.of("clusters", List.of(), "complaintPoints", List.of()));

        mockMvc.perform(get("/api/gis/hotspots")
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isForbidden());

        mockMvc.perform(get("/api/gis/hotspots")
                        .header("Authorization", "Bearer " + officerToken))
                .andExpect(status().isOk());

        mockMvc.perform(get("/api/gis/hotspots")
                        .header("Authorization", "Bearer " + adminToken))
                .andExpect(status().isOk());
    }
}
