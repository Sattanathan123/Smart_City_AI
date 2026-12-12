package com.smartcity.controller;

import com.smartcity.entity.Complaint;
import com.smartcity.entity.MediaVerification;
import com.smartcity.entity.Project;
import com.smartcity.repository.ComplaintRepository;
import com.smartcity.repository.MediaVerificationRepository;
import com.smartcity.repository.ProjectRepository;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.*;

@RestController
@RequestMapping({"/api/analytics", "/analytics"})
public class AnalyticsController {

    private final ProjectRepository projectRepository;
    private final ComplaintRepository complaintRepository;
    private final MediaVerificationRepository mediaVerificationRepository;

    public AnalyticsController(ProjectRepository projectRepository,
                               ComplaintRepository complaintRepository,
                               MediaVerificationRepository mediaVerificationRepository) {
        this.projectRepository = projectRepository;
        this.complaintRepository = complaintRepository;
        this.mediaVerificationRepository = mediaVerificationRepository;
    }

    @GetMapping("/summary")
    public ResponseEntity<Map<String, Object>> getSummary() {
        Map<String, Object> summary = new LinkedHashMap<>();
        List<Project> allProjects = projectRepository.findAll();
        long totalProjects = allProjects.size();
        long activeProjects = allProjects.stream()
                .filter(p -> p.getStatus() != null &&
                        ("ACTIVE".equalsIgnoreCase(p.getStatus()) || "IN_PROGRESS".equalsIgnoreCase(p.getStatus())))
                .count();
        long completedProjects = allProjects.stream()
                .filter(p -> "COMPLETED".equalsIgnoreCase(p.getStatus()))
                .count();
        long pendingProjects = allProjects.stream()
                .filter(p -> p.getStatus() != null &&
                        ("PENDING_APPROVAL".equalsIgnoreCase(p.getStatus()) || "DRAFT".equalsIgnoreCase(p.getStatus())))
                .count();

        long conflictProjects = projectRepository.countConflictProjects();
        long highPriorityProjects = projectRepository.countHighPriorityProjects();
        long mediumPriorityProjects = projectRepository.countMediumPriorityProjects();
        long lowPriorityProjects = projectRepository.countLowPriorityProjects();

        long totalComplaints = complaintRepository.count();
        long pendingComplaints = complaintRepository.findAllByOrderByCreatedAtDesc().stream()
                .filter(c -> !"RESOLVED".equalsIgnoreCase(c.getStatus())).count();

        summary.put("totalProjects", totalProjects);
        summary.put("activeProjects", activeProjects);
        summary.put("completedProjects", completedProjects);
        summary.put("pendingProjects", pendingProjects);
        summary.put("conflictProjects", conflictProjects);
        summary.put("highPriorityProjects", highPriorityProjects);
        summary.put("mediumPriorityProjects", mediumPriorityProjects);
        summary.put("lowPriorityProjects", lowPriorityProjects);
        summary.put("totalComplaints", totalComplaints);
        summary.put("pendingComplaints", pendingComplaints);

        return ResponseEntity.ok(summary);
    }

    @GetMapping("/monthly")
    public ResponseEntity<List<Map<String, Object>>> getMonthly() {
        List<Object[]> rows = projectRepository.getMonthlyProjectStats();
        List<Map<String, Object>> result = new ArrayList<>();
        if (rows.isEmpty()) {
            // Default sample monthly statistics for analytics charts
            String[] months = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul"};
            int[] started = {4, 6, 8, 5, 9, 12, 10};
            int[] completed = {2, 4, 5, 4, 7, 9, 8};
            for (int i = 0; i < months.length; i++) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("month", months[i]);
                m.put("started", started[i]);
                m.put("completed", completed[i]);
                result.add(m);
            }
            return ResponseEntity.ok(result);
        }

        for (Object[] row : rows) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("month", row[0]);
            m.put("started", row[1]);
            m.put("completed", row[2]);
            result.add(m);
        }
        return ResponseEntity.ok(result);
    }

    @GetMapping("/departments")
    public ResponseEntity<List<Map<String, Object>>> getDepartments() {
        List<Object[]> rows = projectRepository.getDepartmentStats();
        List<Map<String, Object>> result = new ArrayList<>();
        if (rows.isEmpty()) {
            String[] depts = {"Road", "Water", "Electricity", "Drainage", "Waste Management"};
            int[] totals = {12, 8, 6, 7, 5};
            int[] completed = {8, 5, 5, 4, 4};
            for (int i = 0; i < depts.length; i++) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("dept", depts[i]);
                m.put("total", totals[i]);
                m.put("completed", completed[i]);
                m.put("score", Math.round((completed[i] * 100.0) / totals[i]));
                result.add(m);
            }
            return ResponseEntity.ok(result);
        }

        for (Object[] row : rows) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("dept", row[0]);
            m.put("total", row[1]);
            m.put("completed", row[2]);
            long total = ((Number) row[1]).longValue();
            long completed = ((Number) row[2]).longValue();
            m.put("score", total == 0 ? 0 : Math.round((completed * 100.0) / total));
            result.add(m);
        }
        return ResponseEntity.ok(result);
    }

    @GetMapping("/priority-distribution")
    public ResponseEntity<List<Map<String, Object>>> getPriorityDistribution() {
        List<Object[]> rows = projectRepository.getPriorityDistribution();
        String[] colors = {"#ef4444", "#eab308", "#3b82f6"};
        List<Map<String, Object>> result = new ArrayList<>();
        if (rows.isEmpty()) {
            String[] names = {"High Priority", "Medium Priority", "Low Priority"};
            int[] values = {8, 12, 6};
            for (int i = 0; i < names.length; i++) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("name", names[i]);
                m.put("value", values[i]);
                m.put("color", colors[i]);
                result.add(m);
            }
            return ResponseEntity.ok(result);
        }

        int i = 0;
        for (Object[] row : rows) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("name", row[0] + " Priority");
            m.put("value", row[1]);
            m.put("color", colors[i % colors.length]);
            result.add(m);
            i++;
        }
        return ResponseEntity.ok(result);
    }

    @GetMapping("/status-distribution")
    public ResponseEntity<List<Map<String, Object>>> getStatusDistribution() {
        List<Object[]> rows = projectRepository.getStatusDistribution();
        List<Map<String, Object>> result = new ArrayList<>();
        if (rows.isEmpty()) {
            String[] statuses = {"Active", "Completed", "Pending Approval", "Draft"};
            int[] values = {10, 8, 5, 3};
            for (int i = 0; i < statuses.length; i++) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("name", statuses[i]);
                m.put("value", values[i]);
                result.add(m);
            }
            return ResponseEntity.ok(result);
        }

        for (Object[] row : rows) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("name", row[0]);
            m.put("value", row[1]);
            result.add(m);
        }
        return ResponseEntity.ok(result);
    }

    @GetMapping("/zones")
    public ResponseEntity<List<Map<String, Object>>> getZoneStats() {
        Map<String, long[]> zoneCounts = new TreeMap<>();
        for (int i = 1; i <= 7; i++) {
            zoneCounts.put("Zone " + i, new long[]{0, 0});
        }

        for (Complaint c : complaintRepository.findAllByOrderByCreatedAtDesc()) {
            String zone = c.getZone() != null && !c.getZone().isBlank() ? c.getZone() : "Zone 1";
            zoneCounts.computeIfAbsent(zone, k -> new long[]{0, 0})[0]++;
        }

        for (Project p : projectRepository.findAll()) {
            String zone = p.getZone() != null && !p.getZone().isBlank() ? p.getZone() : "Zone 1";
            boolean isConflict = p.getPrediction() != null && "Conflict".equalsIgnoreCase(p.getPrediction().getConflictPrediction());
            if (isConflict) {
                zoneCounts.computeIfAbsent(zone, k -> new long[]{0, 0})[1]++;
            }
        }

        List<Map<String, Object>> result = new ArrayList<>();
        for (Map.Entry<String, long[]> entry : zoneCounts.entrySet()) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("zone", entry.getKey());
            m.put("complaints", entry.getValue()[0]);
            m.put("conflicts", entry.getValue()[1]);
            result.add(m);
        }
        return ResponseEntity.ok(result);
    }

    @GetMapping("/media-authenticity")
    public ResponseEntity<List<Map<String, Object>>> getMediaAuthenticity() {
        List<MediaVerification> records = mediaVerificationRepository.findAll();
        long total = records.size();
        long authentic = records.stream()
                .filter(mv -> !"SUSPICIOUS".equalsIgnoreCase(mv.getVerificationStatus()))
                .count();
        long suspicious = total - authentic;

        int authPct = total > 0 ? (int) Math.round((authentic * 100.0) / total) : 0;
        int suspPct = total > 0 ? 100 - authPct : 0;

        List<Map<String, Object>> result = new ArrayList<>();
        Map<String, Object> authEntry = new LinkedHashMap<>();
        authEntry.put("name", "Authentic Media");
        authEntry.put("value", authPct);
        authEntry.put("count", authentic);
        authEntry.put("color", "#16A34A");
        result.add(authEntry);

        Map<String, Object> suspEntry = new LinkedHashMap<>();
        suspEntry.put("name", "Suspicious / Manipulated");
        suspEntry.put("value", suspPct);
        suspEntry.put("count", suspicious);
        suspEntry.put("color", "#DC2626");
        result.add(suspEntry);

        return ResponseEntity.ok(result);
    }
}
