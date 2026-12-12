package com.smartcity.service;

import com.smartcity.entity.Complaint;
import com.smartcity.entity.Project;
import com.smartcity.ml.MlServiceClient;
import com.smartcity.repository.ComplaintRepository;
import com.smartcity.repository.ProjectRepository;
import org.springframework.stereotype.Service;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.*;

@Service
public class HotspotService {

    private final ComplaintRepository complaintRepository;
    private final ProjectRepository projectRepository;
    private final MlServiceClient mlServiceClient;

    public HotspotService(ComplaintRepository complaintRepository,
                          ProjectRepository projectRepository,
                          MlServiceClient mlServiceClient) {
        this.complaintRepository = complaintRepository;
        this.projectRepository = projectRepository;
        this.mlServiceClient = mlServiceClient;
    }

    public Map<String, Object> analyze(String department, String category, LocalDate dateFrom,
                                       LocalDate dateTo, Integer epsMeters, Integer minSamples) {
        List<Map<String, Object>> complaintPoints = new ArrayList<>();
        for (Complaint complaint : complaintRepository.findAllByOrderByCreatedAtDesc()) {
            if (!matchesDate(complaint.getCreatedAt(), dateFrom, dateTo)) continue;
            if (category != null && !category.isBlank() && !"ALL".equalsIgnoreCase(category)
                    && !category.equalsIgnoreCase(complaint.getCategory())) continue;
            if (department != null && !department.isBlank() && !"ALL".equalsIgnoreCase(department)
                    && !department.equalsIgnoreCase(departmentForCategory(complaint.getCategory()))) continue;

            Map<String, Object> point = new LinkedHashMap<>();
            point.put("id", complaint.getId());
            point.put("category", complaint.getCategory());
            point.put("zone", complaint.getZone());
            point.put("status", complaint.getStatus());
            point.put("latitude", complaint.getLatitude());
            point.put("longitude", complaint.getLongitude());
            point.put("createdAt", complaint.getCreatedAt());
            complaintPoints.add(point);
        }

        List<Map<String, Object>> projectPoints = new ArrayList<>();
        for (Project project : projectRepository.findAll()) {
            if (department != null && !department.isBlank() && !"ALL".equalsIgnoreCase(department)
                    && !department.equalsIgnoreCase(project.getDepartment())) continue;
            if (!matchesDate(project.getCreatedAt(), dateFrom, dateTo)) continue;

            Map<String, Object> point = new LinkedHashMap<>();
            point.put("id", project.getId());
            point.put("projectName", project.getProjectName());
            point.put("department", project.getDepartment());
            point.put("projectType", project.getProjectType());
            point.put("zone", project.getZone());
            point.put("status", project.getStatus());
            point.put("latitude", project.getLatitude());
            point.put("longitude", project.getLongitude());
            point.put("createdAt", project.getCreatedAt());
            projectPoints.add(point);
        }

        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("complaints", complaintPoints);
        payload.put("projects", projectPoints);
        payload.put("epsMeters", epsMeters != null ? epsMeters : 500);
        payload.put("minSamples", minSamples != null ? minSamples : 2);

        Map<String, Object> response = mlServiceClient.getHotspots(payload);
        response.put("complaintPoints", complaintPoints);
        response.put("projectPoints", projectPoints);
        return response;
    }

    private boolean matchesDate(LocalDateTime value, LocalDate dateFrom, LocalDate dateTo) {
        if (value == null || (dateFrom == null && dateTo == null)) return true;
        if (dateFrom != null && value.toLocalDate().isBefore(dateFrom)) return false;
        if (dateTo != null && value.toLocalDate().isAfter(dateTo)) return false;
        return true;
    }

    private String departmentForCategory(String category) {
        if (category == null) return null;
        String normalized = category.toLowerCase(Locale.ROOT);
        if (normalized.contains("road")) return "Road";
        if (normalized.contains("water")) return "Water";
        if (normalized.contains("light")) return "Electricity";
        if (normalized.contains("garbage")) return "Waste Management";
        if (normalized.contains("drain")) return "Drainage";
        return null;
    }
}
