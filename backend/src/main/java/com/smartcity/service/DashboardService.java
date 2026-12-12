package com.smartcity.service;

import com.smartcity.dto.DashboardResponse;
import com.smartcity.dto.ProjectResponse;
import com.smartcity.entity.Project;
import com.smartcity.repository.ProjectRepository;
import com.smartcity.util.ProjectMapper;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Set;

@Service
public class DashboardService {

    private static final Set<String> ACTIVE_STATUSES = Set.of("ACTIVE", "IN_PROGRESS", "APPROVED", "SANCTIONED");
    private static final Set<String> SANCTIONED_STATUSES = Set.of("ACTIVE", "IN_PROGRESS", "APPROVED", "SANCTIONED", "COMPLETED");

    private final ProjectRepository projectRepository;

    public DashboardService(ProjectRepository projectRepository) {
        this.projectRepository = projectRepository;
    }

    public DashboardResponse getDashboard() {
        List<Project> allProjects = projectRepository.findAll();
        long total = allProjects.size();
        long conflict = projectRepository.countConflictProjects();
        long high = projectRepository.countHighPriorityProjects();
        long medium = projectRepository.countMediumPriorityProjects();
        long low = projectRepository.countLowPriorityProjects();

        long active = allProjects.stream()
                .filter(p -> p.getStatus() != null && ACTIVE_STATUSES.contains(p.getStatus().toUpperCase()))
                .count();

        double totalBudget = allProjects.stream()
                .mapToDouble(p -> p.getBudgetLakhs() != null ? p.getBudgetLakhs() : 0.0)
                .sum();
        double sanctionedBudget = allProjects.stream()
                .filter(p -> p.getStatus() != null && SANCTIONED_STATUSES.contains(p.getStatus().toUpperCase()))
                .mapToDouble(p -> p.getBudgetLakhs() != null ? p.getBudgetLakhs() : 0.0)
                .sum();
        double utilization = totalBudget > 0.0
                ? Math.round((sanctionedBudget * 1000.0) / totalBudget) / 10.0
                : 0.0;

        List<ProjectResponse> latest = projectRepository
                .findAllByOrderByCreatedAtDesc(PageRequest.of(0, 5))
                .stream()
                .map(ProjectMapper::toResponse)
                .toList();

        return new DashboardResponse(
                total, conflict, high, medium, low,
                active, Math.round(totalBudget * 10.0) / 10.0,
                Math.round(sanctionedBudget * 10.0) / 10.0, utilization,
                latest
        );
    }
}
