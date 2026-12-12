package com.smartcity;

import com.smartcity.config.SecurityConfig;
import com.smartcity.controller.ComplaintController;
import com.smartcity.dto.ComplaintRequest;
import com.smartcity.dto.ComplaintResponse;
import com.smartcity.entity.Role;
import com.smartcity.entity.User;
import com.smartcity.exception.BadRequestException;
import com.smartcity.exception.GlobalExceptionHandler;
import com.smartcity.ml.MlServiceClient;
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
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@WebMvcTest(controllers = ComplaintController.class)
@Import({SecurityConfig.class, JwtAuthFilter.class, JwtUtil.class, GlobalExceptionHandler.class, VoiceComplaintService.class})
@TestPropertySource(properties = {
        "jwt.secret=TestJwtSecretKeyForAutomatedVoiceAndNlpTests1234567890!",
        "jwt.expiration-ms=86400000",
        "voice.max-audio-bytes=1048576",
        "voice.storage-dir=target/test-voice-uploads",
        "nlp.classification.threshold=0.55"
})
class VoiceAndNlpComplaintTest {

    @Autowired private MockMvc mockMvc;
    @Autowired private JwtUtil jwtUtil;
    @Autowired private VoiceComplaintService voiceComplaintService;

    @MockBean private UserDetailsService userDetailsService;
    @MockBean private ComplaintService complaintService;
    @MockBean private MlServiceClient mlServiceClient;

    private String citizenToken;
    private String officerToken;

    @BeforeEach
    void setUp() {
        User citizen = new User();
        citizen.setId(5L);
        citizen.setName("Anita Desai");
        citizen.setEmail("citizen@gmail.com");
        citizen.setPassword("$2a$10$encoded");
        citizen.setRole(Role.CITIZEN);
        citizen.setDepartment("Citizen");

        User officer = new User();
        officer.setId(2L);
        officer.setName("Rajesh Kumar");
        officer.setEmail("road.officer@smartcity.gov.in");
        officer.setPassword("$2a$10$encoded");
        officer.setRole(Role.DEPARTMENT_OFFICER);
        officer.setDepartment("Road");

        when(userDetailsService.loadUserByUsername("citizen@gmail.com")).thenReturn(citizen);
        when(userDetailsService.loadUserByUsername("road.officer@smartcity.gov.in")).thenReturn(officer);

        citizenToken = jwtUtil.generateToken(citizen, Role.CITIZEN.name());
        officerToken = jwtUtil.generateToken(officer, Role.DEPARTMENT_OFFICER.name());
    }

    @Test
    void voiceAndClassifyEndpointsRequireAuthentication() throws Exception {
        MockMultipartFile wav = new MockMultipartFile("audio", "test.wav", "audio/wav", "RIFF1234WAVEtest".getBytes());

        mockMvc.perform(multipart("/api/complaints/voice/transcribe").file(wav))
                .andExpect(status().isUnauthorized());

        mockMvc.perform(multipart("/api/complaints/voice/stream-chunk").file(wav))
                .andExpect(status().isUnauthorized());

        mockMvc.perform(post("/api/complaints/classify")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"Pothole on main road\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void audioUploadValidationRejectsEmptyUnsupportedAndOversizedFiles() throws Exception {
        // 1. Empty audio
        MockMultipartFile emptyWav = new MockMultipartFile("audio", "empty.wav", "audio/wav", new byte[0]);
        mockMvc.perform(multipart("/api/complaints/voice/transcribe")
                        .file(emptyWav)
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("Recorded audio file is empty. Please record audio before submitting."));

        // 2. Unsupported file format
        MockMultipartFile badFmt = new MockMultipartFile("audio", "payload.exe", "application/octet-stream", "MZ123456".getBytes());
        mockMvc.perform(multipart("/api/complaints/voice/transcribe")
                        .file(badFmt)
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isBadRequest());

        // 3. Oversized audio (> 1 MB configured for tests)
        byte[] tooBig = new byte[1048577];
        MockMultipartFile bigWav = new MockMultipartFile("audio", "big.wav", "audio/wav", tooBig);
        mockMvc.perform(multipart("/api/complaints/voice/transcribe")
                        .file(bigWav)
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isBadRequest());
    }

    @Test
    void voiceTranscriptionSuccessAndFailurePreserveOriginalText() throws Exception {
        byte[] sampleBytes = "RIFF0000WAVEfmt testbytes".getBytes();
        MockMultipartFile validWav = new MockMultipartFile("audio", "voice.wav", "audio/wav", sampleBytes);

        // Success response from ML service
        when(mlServiceClient.transcribeVoice(any(), anyString(), eq("Existing user note."), eq("en-IN")))
                .thenReturn(Map.of(
                        "transcription", "Water pipeline broken near bus stop",
                        "combinedText", "Existing user note.\nWater pipeline broken near bus stop",
                        "originalTextPreserved", true,
                        "processingStatus", "COMPLETED",
                        "classification", Map.of(
                                "predictedCategory", "Water Leakage",
                                "confidence", 0.91,
                                "lowConfidence", false,
                                "requiresManualSelection", false
                        )
                ));

        mockMvc.perform(multipart("/api/complaints/voice/transcribe")
                        .file(validWav)
                        .param("existingText", "Existing user note.")
                        .param("language", "en-IN")
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.processingStatus").value("COMPLETED"))
                .andExpect(jsonPath("$.transcription").value("Water pipeline broken near bus stop"))
                .andExpect(jsonPath("$.originalTextPreserved").value(true))
                .andExpect(jsonPath("$.classification.predictedCategory").value("Water Leakage"));

        // Failure response (ASR unavailable) preserves existing text
        when(mlServiceClient.transcribeVoice(any(), anyString(), eq("Street light dark near park"), eq("en-IN")))
                .thenReturn(Map.of(
                        "transcription", "",
                        "combinedText", "Street light dark near park",
                        "originalTextPreserved", true,
                        "processingStatus", "ASR_UNAVAILABLE",
                        "error", "No Python ASR backend installed"
                ));
        when(mlServiceClient.classifyComplaintText(eq("Street light dark near park"), eq(0.55)))
                .thenReturn(Map.of(
                        "predictedCategory", "Street Light Failure",
                        "confidence", 0.88,
                        "lowConfidence", false,
                        "requiresManualSelection", false
                ));

        mockMvc.perform(multipart("/api/complaints/voice/transcribe")
                        .file(validWav)
                        .param("existingText", "Street light dark near park")
                        .param("language", "en-IN")
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.processingStatus").value("ASR_UNAVAILABLE"))
                .andExpect(jsonPath("$.combinedText").value("Street light dark near park"))
                .andExpect(jsonPath("$.classification.predictedCategory").value("Street Light Failure"));

        // Live real-time Whisper stream-chunk forwards realtime=true and attaches live NLP classification
        when(mlServiceClient.transcribeVoice(any(), anyString(), eq(""), eq("auto"), eq(true)))
                .thenReturn(Map.of(
                        "transcription", "குப்பை எடுக்கவில்லை",
                        "combinedText", "குப்பை எடுக்கவில்லை",
                        "detectedLanguage", "ta",
                        "realtime", true,
                        "originalTextPreserved", true,
                        "processingStatus", "COMPLETED",
                        "classification", Map.of(
                                "predictedCategory", "Garbage Issue",
                                "confidence", 0.78,
                                "lowConfidence", false,
                                "requiresManualSelection", false
                        )
                ));

        mockMvc.perform(multipart("/api/complaints/voice/stream-chunk")
                        .file(validWav)
                        .param("existingText", "")
                        .param("language", "auto")
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.realtime").value(true))
                .andExpect(jsonPath("$.detectedLanguage").value("ta"))
                .andExpect(jsonPath("$.processingStatus").value("COMPLETED"))
                .andExpect(jsonPath("$.classification.predictedCategory").value("Garbage Issue"));
    }

    @Test
    void nlpClassifySupportsPredictedCategoryAndLowConfidenceFallback() throws Exception {
        when(mlServiceClient.classifyComplaintText(eq("Large pothole on main road near junction"), eq(0.55)))
                .thenReturn(Map.of(
                        "predictedCategory", "Road Damage",
                        "confidence", 0.87,
                        "threshold", 0.55,
                        "lowConfidence", false,
                        "requiresManualSelection", false,
                        "processingStatus", "CLASSIFIED"
                ));

        mockMvc.perform(post("/api/complaints/classify")
                        .header("Authorization", "Bearer " + citizenToken)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"Large pothole on main road near junction\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.predictedCategory").value("Road Damage"))
                .andExpect(jsonPath("$.lowConfidence").value(false));

        Map<String, Object> lowConfResult = new java.util.LinkedHashMap<>();
        lowConfResult.put("predictedCategory", null);
        lowConfResult.put("suggestedCategory", "Road Damage");
        lowConfResult.put("confidence", 0.31);
        lowConfResult.put("threshold", 0.55);
        lowConfResult.put("lowConfidence", true);
        lowConfResult.put("requiresManualSelection", true);
        lowConfResult.put("processingStatus", "LOW_CONFIDENCE_MANUAL_REQUIRED");

        when(mlServiceClient.classifyComplaintText(eq("Need urgent check here"), eq(0.55)))
                .thenReturn(lowConfResult);

        mockMvc.perform(post("/api/complaints/classify")
                        .header("Authorization", "Bearer " + officerToken)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"Need urgent check here\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.predictedCategory").doesNotExist())
                .andExpect(jsonPath("$.lowConfidence").value(true))
                .andExpect(jsonPath("$.requiresManualSelection").value(true));
    }

    @Test
    void existingTextAndImageComplaintRegistrationRegressionStillWorks() throws Exception {
        MockMultipartFile photo = new MockMultipartFile("image", "pothole.png", "image/png", new byte[]{1, 2, 3, 4});
        ComplaintResponse created = new ComplaintResponse(
                77L, 5L, "Anita Desai", "Road Damage",
                "Deep potholes on 2nd Main Road", "Zone 1",
                "uuid.png", "SUBMITTED", 0, LocalDateTime.now()
        );
        when(complaintService.create(any(ComplaintRequest.class))).thenReturn(created);

        mockMvc.perform(multipart("/api/complaints")
                        .file(photo)
                        .param("category", "Road Damage")
                        .param("zone", "Zone 1")
                        .param("description", "Deep potholes on 2nd Main Road")
                        .header("Authorization", "Bearer " + citizenToken))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value(77))
                .andExpect(jsonPath("$.category").value("Road Damage"))
                .andExpect(jsonPath("$.userId").value(5));
    }

    @Test
    void complaintServiceSupportsBothImageAndAudioEvidenceWhileValidatingTextAndAudio() throws Exception {
        ComplaintRepository compRepo = mock(ComplaintRepository.class);
        MediaVerificationRepository mvRepo = mock(MediaVerificationRepository.class);
        UserRepository userRepo = mock(UserRepository.class);
        MlServiceClient ml = mock(MlServiceClient.class);
        EmailService email = mock(EmailService.class);
        NotificationService notif = mock(NotificationService.class);
        AuditLogService audit = mock(AuditLogService.class);

        Path tempStorage = Files.createTempDirectory("complaint-test-storage");
        ComplaintService realService = new ComplaintService(
                compRepo, mvRepo, userRepo, ml, email, notif, audit, tempStorage
        );

        when(userRepo.findByRole(Role.DEPARTMENT_OFFICER)).thenReturn(List.of());
        when(userRepo.findById(5L)).thenReturn(Optional.empty());
        when(mvRepo.findFirstByComplaintIdOrderByUploadedTimeDesc(anyLong())).thenReturn(Optional.empty());
        when(compRepo.save(any())).thenAnswer(inv -> {
            com.smartcity.entity.Complaint c = inv.getArgument(0);
            c.setId(101L);
            return c;
        });

        // Voice complaint with audio file works cleanly without throwing
        ComplaintRequest audioReq = new ComplaintRequest();
        audioReq.setUserId(5L);
        audioReq.setUserName("Anita Desai");
        audioReq.setCategory("Water Leakage");
        audioReq.setZone("Zone 5");
        audioReq.setDescription("Pipeline burst near bus stop");
        audioReq.setAudio(new MockMultipartFile("audio", "voice.webm", "audio/webm", new byte[]{0x1a, 0x45, (byte) 0xdf, (byte) 0xa3, 1, 2, 3}));

        ComplaintResponse res = realService.create(audioReq);
        assertEquals(101L, res.id);
        assertEquals("Water Leakage", res.category);

        // MlServiceClient offline classification fallback honestly reports usingTrainedModel=false
        RestTemplate failingRest = mock(RestTemplate.class);
        when(failingRest.postForObject(anyString(), any(), any())).thenThrow(new RestClientException("offline"));
        MlServiceClient offlineMl = new MlServiceClient(failingRest, "http://localhost:8000");
        Map<String, Object> offlineCls = offlineMl.classifyComplaintText("hello world unknown input", 0.55);
        assertEquals(false, offlineCls.get("usingTrainedModel"));
        assertEquals(true, offlineCls.get("lowConfidence"));
    }
}
