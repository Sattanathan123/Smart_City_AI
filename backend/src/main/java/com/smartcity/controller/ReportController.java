package com.smartcity.controller;

import com.smartcity.entity.Complaint;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.exception.ResourceNotFoundException;
import com.smartcity.repository.ComplaintRepository;
import com.smartcity.service.PdfReportService;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping({"/api/reports", "/reports"})
public class ReportController {

    private final PdfReportService pdfReportService;
    private final ComplaintRepository complaintRepository;

    public ReportController(PdfReportService pdfReportService,
                            ComplaintRepository complaintRepository) {
        this.pdfReportService = pdfReportService;
        this.complaintRepository = complaintRepository;
    }

    @GetMapping("/complaint/{id}/pdf")
    @PreAuthorize("hasAnyRole('ADMIN', 'DEPARTMENT_OFFICER', 'CITIZEN')")
    public ResponseEntity<byte[]> downloadComplaintPdf(@PathVariable Long id,
                                                       @AuthenticationPrincipal User currentUser) {
        if (currentUser != null && currentUser.getRole() == Role.CITIZEN) {
            Complaint c = complaintRepository.findById(id)
                    .orElseThrow(() -> new ResourceNotFoundException("Complaint not found: " + id));
            if (c.getUserId() == null || !c.getUserId().equals(currentUser.getId())) {
                throw new AccessDeniedException("Citizens can only download PDF reports for their own complaints.");
            }
        }
        byte[] pdf = pdfReportService.generateComplaintPdf(id);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=URBAN_PULSE_Complaint_" + id + ".pdf")
                .contentType(MediaType.APPLICATION_PDF)
                .body(pdf);
    }

    @GetMapping("/project/{id}/pdf")
    @PreAuthorize("hasAnyRole('ADMIN', 'DEPARTMENT_OFFICER')")
    public ResponseEntity<byte[]> downloadProjectPdf(@PathVariable Long id) {
        byte[] pdf = pdfReportService.generateProjectPdf(id);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=URBAN_PULSE_Project_" + id + ".pdf")
                .contentType(MediaType.APPLICATION_PDF)
                .body(pdf);
    }

    @GetMapping("/analytics/monthly/pdf")
    @PreAuthorize("hasAnyRole('ADMIN', 'DEPARTMENT_OFFICER')")
    public ResponseEntity<byte[]> downloadAnalyticsPdf(@RequestParam(required = false, defaultValue = "30d") String timeRange) {
        byte[] pdf = pdfReportService.generateAnalyticsPdf(timeRange);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=URBAN_PULSE_Executive_Analytics.pdf")
                .contentType(MediaType.APPLICATION_PDF)
                .body(pdf);
    }
}
