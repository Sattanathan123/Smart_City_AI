package com.smartcity.service;

import com.smartcity.dto.ProjectRequest;
import com.smartcity.dto.ProjectResponse;
import com.smartcity.entity.Prediction;
import com.smartcity.entity.Project;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.ml.MlServiceClient;
import com.smartcity.repository.AlertRepository;
import com.smartcity.repository.PredictionRepository;
import com.smartcity.repository.ProjectRepository;
import com.smartcity.repository.ProjectWeatherRiskRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class ProjectAndPredictionIntegrationTest {

    @Mock private ProjectRepository projectRepository;
    @Mock private PredictionRepository predictionRepository;
    @Mock private AlertRepository alertRepository;
    @Mock private EmailService emailService;
    @Mock private WeatherService weatherService;
    @Mock private ProjectWeatherRiskRepository weatherRiskRepository;
    @Mock private NotificationService notificationService;
    @Mock private AuditLogService auditLogService;

    private ProjectRequest buildRequest(String name, String dept, String zone) {
        ProjectRequest req = new ProjectRequest();
        req.setProjectName(name);
        req.setDepartment(dept);
        req.setProjectType("Road Expansion");
        req.setZone(zone);
        req.setBudgetLakhs(120.0);
        req.setDurationDays(45);
        req.setTrafficDensity(7);
        req.setWeatherRisk(5);
        req.setUtilityDependency(6);
        req.setPopulationDensity(8);
        req.setCriticalInfrastructure(7);
        req.setCitizenImpact(8);
        req.setResourceRequirement(7);
        req.setContractorAvailability(4);
        req.setStatus("PENDING");
        return req;
    }

    private Project buildProjectEntity(Long id, String name, String dept, String zone, String status) {
        Project p = new Project();
        p.setId(id);
        p.setProjectName(name);
        p.setDepartment(dept);
        p.setProjectType("Pipeline");
        p.setZone(zone);
        p.setBudgetLakhs(90.0);
        p.setDurationDays(40);
        p.setTrafficDensity(6);
        p.setWeatherRisk(4);
        p.setUtilityDependency(6);
        p.setPopulationDensity(7);
        p.setCriticalInfrastructure(6);
        p.setCitizenImpact(7);
        p.setResourceRequirement(6);
        p.setContractorAvailability(5);
        p.setStatus(status);
        return p;
    }

    @Test
    @SuppressWarnings("unchecked")
    void mlServiceClientExcludesSelfAndTerminalPeersAndForwardsConflictProb() {
        RestTemplate restTemplate = mock(RestTemplate.class);
        MlServiceClient client = new MlServiceClient(restTemplate, "http://localhost:8000");

        MlServiceClient.ConflictResult trainedConflict = new MlServiceClient.ConflictResult();
        trainedConflict.setConflictPrediction("Conflict");
        trainedConflict.setConflictProbability(0.87);
        trainedConflict.setUsingTrainedModel(true);
        trainedConflict.setPredictionSource("ML_MODEL");
        trainedConflict.setComparedProjectsCount(1);

        MlServiceClient.PriorityResult trainedPriority = new MlServiceClient.PriorityResult();
        trainedPriority.setPriorityPrediction("High");
        trainedPriority.setUsingTrainedModel(true);
        trainedPriority.setPredictionSource("ML_MODEL");

        when(restTemplate.postForObject(eq("http://localhost:8000/predict/conflict"), any(), eq(MlServiceClient.ConflictResult.class)))
                .thenReturn(trainedConflict);
        when(restTemplate.postForObject(eq("http://localhost:8000/predict/priority"), any(), eq(MlServiceClient.PriorityResult.class)))
                .thenReturn(trainedPriority);

        ProjectRequest req = buildRequest("New Arterial Road", "Road", "Zone 5");
        List<Project> allProjects = List.of(
                buildProjectEntity(10L, "Self Copy", "Road", "Zone 5", "IN_PROGRESS"),
                buildProjectEntity(11L, "Peer Water Pipe", "Water", "Zone 5", "APPROVED"),
                buildProjectEntity(12L, "Done Drain", "Drainage", "Zone 5", "COMPLETED")
        );

        MlServiceClient.ConflictResult conflictRes = client.predictConflict(req, 10L, allProjects);
        assertEquals("Conflict", conflictRes.getConflictPrediction());
        assertTrue(Boolean.TRUE.equals(conflictRes.getUsingTrainedModel()));

        ArgumentCaptor<Map<String, Object>> conflictPayloadCaptor = ArgumentCaptor.forClass(Map.class);
        verify(restTemplate).postForObject(eq("http://localhost:8000/predict/conflict"), conflictPayloadCaptor.capture(), eq(MlServiceClient.ConflictResult.class));
        List<Map<String, Object>> peersSent = (List<Map<String, Object>>) conflictPayloadCaptor.getValue().get("existingProjects");
        assertNotNull(peersSent);
        assertEquals(1, peersSent.size());
        assertEquals(11L, peersSent.get(0).get("id"));

        MlServiceClient.PriorityResult priorityRes = client.predictPriority(req, conflictRes.getConflictProbability());
        assertEquals("High", priorityRes.getPriorityPrediction());
        ArgumentCaptor<Map<String, Object>> priorityPayloadCaptor = ArgumentCaptor.forClass(Map.class);
        verify(restTemplate).postForObject(eq("http://localhost:8000/predict/priority"), priorityPayloadCaptor.capture(), eq(MlServiceClient.PriorityResult.class));
        assertEquals(0.87, priorityPayloadCaptor.getValue().get("conflictProbability"));
    }

    @Test
    void mlServiceClientFallbackClearlyMarksHeuristicMode() {
        RestTemplate restTemplate = mock(RestTemplate.class);
        when(restTemplate.postForObject(anyString(), any(), any()))
                .thenThrow(new RestClientException("ML offline"));
        MlServiceClient client = new MlServiceClient(restTemplate, "http://localhost:8000");

        ProjectRequest req = buildRequest("Zone 1 Park", "Parks", "Zone 1");
        MlServiceClient.ConflictResult conflict = client.predictConflict(req, 99L, List.of());
        assertFalse(Boolean.TRUE.equals(conflict.getUsingTrainedModel()));
        assertEquals("JAVA_HEURISTIC_FALLBACK", conflict.getPredictionSource());
        assertEquals("No Conflict", conflict.getConflictPrediction());

        MlServiceClient.PriorityResult priority = client.predictPriority(req, conflict.getConflictProbability());
        assertFalse(Boolean.TRUE.equals(priority.getUsingTrainedModel()));
        assertEquals("JAVA_HEURISTIC_FALLBACK", priority.getPredictionSource());
        assertNotNull(priority.getPriorityPrediction());
    }

    @Test
    void projectServiceCreateAndUpdateForwardCurrentIdAndExistingProjects() {
        MlServiceClient mlClient = mock(MlServiceClient.class);
        ProjectService service = new ProjectService(
                projectRepository, mlClient, alertRepository, emailService,
                weatherService, weatherRiskRepository, notificationService, auditLogService
        );

        User officer = new User();
        officer.setId(2L);
        officer.setEmail("road.officer@smartcity.gov.in");
        officer.setDepartment("Road");
        officer.setRole(Role.DEPARTMENT_OFFICER);

        ProjectRequest req = buildRequest("Ring Road Overlay", "Road", "Zone 4");
        Project peer = buildProjectEntity(20L, "Zone 4 Pipeline", "Water", "Zone 4", "APPROVED");

        when(projectRepository.save(any(Project.class))).thenAnswer(inv -> {
            Project saved = inv.getArgument(0);
            if (saved.getId() == null) {
                saved.setId(21L);
            }
            return saved;
        });
        when(projectRepository.findAll()).thenReturn(List.of(
                buildProjectEntity(21L, "Ring Road Overlay", "Road", "Zone 4", "DRAFT"),
                peer
        ));
        when(weatherService.getWeatherForZone("Zone 4")).thenReturn(Map.of("temperature", 30));
        when(mlClient.predictWeatherRisk(any(), any(), any())).thenReturn(Map.of(
                "workabilityScore", 85, "riskLevel", "LOW", "recommendedAction", "CONTINUE", "delayHours", 0,
                "reason", List.of("Clear"), "weatherSummary", "Clear"
        ));

        MlServiceClient.ConflictResult conflictRes = new MlServiceClient.ConflictResult();
        conflictRes.setConflictPrediction("Conflict");
        conflictRes.setConflictProbability(0.82);
        conflictRes.setUsingTrainedModel(true);
        conflictRes.setPredictionSource("ML_MODEL");
        conflictRes.setComparedProjectsCount(1);

        MlServiceClient.PriorityResult priorityRes = new MlServiceClient.PriorityResult();
        priorityRes.setPriorityPrediction("High");
        priorityRes.setUsingTrainedModel(true);
        priorityRes.setPredictionSource("ML_MODEL");

        when(mlClient.predictConflict(eq(req), eq(21L), anyList())).thenReturn(conflictRes);
        when(mlClient.predictPriority(eq(req), eq(0.82))).thenReturn(priorityRes);

        ProjectResponse created = service.create(req, officer);
        assertEquals(21L, created.getId());
        assertNotNull(created.getPrediction());
        assertEquals("Conflict", created.getPrediction().getConflictPrediction());
        assertEquals(0.82, created.getPrediction().getConflictProbability());
        assertEquals("High", created.getPrediction().getPriorityPrediction());

        Project existing = buildProjectEntity(21L, "Ring Road Overlay", "Road", "Zone 4", "DRAFT");
        Prediction existingPred = new Prediction();
        existingPred.setId(5L);
        existingPred.setProject(existing);
        existing.setPrediction(existingPred);
        when(projectRepository.findById(21L)).thenReturn(Optional.of(existing));

        ProjectRequest updateReq = buildRequest("Ring Road Overlay Updated", "Road", "Zone 2");
        MlServiceClient.ConflictResult lowConflict = new MlServiceClient.ConflictResult();
        lowConflict.setConflictPrediction("No Conflict");
        lowConflict.setConflictProbability(0.11);
        lowConflict.setUsingTrainedModel(true);
        lowConflict.setPredictionSource("ML_MODEL");
        lowConflict.setComparedProjectsCount(1);

        MlServiceClient.PriorityResult mediumPriority = new MlServiceClient.PriorityResult();
        mediumPriority.setPriorityPrediction("Medium");
        mediumPriority.setUsingTrainedModel(true);
        mediumPriority.setPredictionSource("ML_MODEL");

        when(mlClient.predictConflict(eq(updateReq), eq(21L), anyList())).thenReturn(lowConflict);
        when(mlClient.predictPriority(eq(updateReq), eq(0.11))).thenReturn(mediumPriority);

        ProjectResponse updated = service.update(21L, updateReq, officer);
        assertEquals("No Conflict", updated.getPrediction().getConflictPrediction());
        assertEquals(0.11, updated.getPrediction().getConflictProbability());
        assertEquals("Medium", updated.getPrediction().getPriorityPrediction());
    }

    @Test
    void predictionServicePredictForwardsSavedProjectIdAndExistingProjects() {
        MlServiceClient mlClient = mock(MlServiceClient.class);
        PredictionService predictionService = new PredictionService(
                projectRepository, predictionRepository, mlClient, alertRepository, emailService
        );

        ProjectRequest req = buildRequest("Stand-alone Predict", "Water", "Zone 7");
        when(projectRepository.save(any(Project.class))).thenAnswer(inv -> {
            Project saved = inv.getArgument(0);
            saved.setId(50L);
            return saved;
        });
        when(projectRepository.findAll()).thenReturn(List.of(
                buildProjectEntity(50L, "Stand-alone Predict", "Water", "Zone 7", "PENDING")
        ));
        when(predictionRepository.save(any(Prediction.class))).thenAnswer(inv -> {
            Prediction p = inv.getArgument(0);
            p.setId(9L);
            return p;
        });

        MlServiceClient.ConflictResult conflictRes = new MlServiceClient.ConflictResult();
        conflictRes.setConflictPrediction("No Conflict");
        conflictRes.setConflictProbability(0.14);
        conflictRes.setUsingTrainedModel(true);
        conflictRes.setPredictionSource("ML_MODEL");
        conflictRes.setComparedProjectsCount(0);

        MlServiceClient.PriorityResult priorityRes = new MlServiceClient.PriorityResult();
        priorityRes.setPriorityPrediction("Medium");
        priorityRes.setUsingTrainedModel(true);
        priorityRes.setPredictionSource("ML_MODEL");

        when(mlClient.predictConflict(eq(req), eq(50L), anyList())).thenReturn(conflictRes);
        when(mlClient.predictPriority(eq(req), eq(0.14))).thenReturn(priorityRes);

        ProjectResponse response = predictionService.predict(req);
        assertEquals(50L, response.getId());
        assertNotNull(response.getPrediction());
        assertEquals("No Conflict", response.getPrediction().getConflictPrediction());
        assertEquals("Medium", response.getPrediction().getPriorityPrediction());
        verify(mlClient).predictConflict(eq(req), eq(50L), anyList());
        verify(mlClient).predictPriority(eq(req), eq(0.14));
    }
}
