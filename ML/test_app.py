import io
import os
import struct
import sys
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as ml_app
from services import speech_service
from app import app, reload_models, CONFLICT_FEATURES, PRIORITY_FEATURES


class MlServiceTests(unittest.TestCase):
    def setUp(self):
        reload_models()
        self.client = app.test_client()

    def tearDown(self):
        reload_models()

    def test_startup_loads_trained_models_from_workspace_directory(self):
        response = self.client.get('/health')
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body['status'], 'ok')
        self.assertTrue(body['modelsLoaded'])
        self.assertTrue(body['conflictModelLoaded'])
        self.assertTrue(body['priorityModelLoaded'])
        self.assertTrue(body['encodersLoaded'])
        self.assertEqual(body['activeMode'], 'ML_MODEL')
        self.assertEqual(body['errors'], [])
        self.assertEqual(len(CONFLICT_FEATURES), 26)
        self.assertEqual(len(PRIORITY_FEATURES), 14)

    def test_missing_model_directory_switches_to_explicit_fallback(self):
        non_existent = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'non_existent_models_dir')
        status = reload_models(non_existent)
        self.assertFalse(status['modelsLoaded'])
        self.assertEqual(status['activeMode'], 'HEURISTIC_FALLBACK')
        self.assertGreater(len(status['errors']), 0)

        conflict_res = self.client.post('/predict/conflict', json={
            'id': 1,
            'department': 'Road',
            'projectType': 'Construction',
            'zone': 'Zone 5',
            'budgetLakhs': 120,
            'durationDays': 30,
            'weatherRisk': 7,
            'utilityDependency': 4,
            'contractorAvailability': 3,
            'resourceRequirement': 4,
            'existingProjects': [
                {'id': 2, 'department': 'Water', 'projectType': 'Pipeline', 'zone': 'Zone 5', 'status': 'APPROVED'}
            ]
        })
        self.assertEqual(conflict_res.status_code, 200)
        c_body = conflict_res.get_json()
        self.assertFalse(c_body['usingTrainedModel'])
        self.assertEqual(c_body['predictionSource'], 'HEURISTIC_FALLBACK')

        priority_res = self.client.post('/predict/priority', json={
            'department': 'Road',
            'projectType': 'Infrastructure',
            'zone': 'Zone 5',
            'budgetLakhs': 120,
            'durationDays': 30,
            'trafficDensity': 7,
            'weatherRisk': 7,
            'utilityDependency': 4,
            'populationDensity': 6,
            'criticalInfrastructure': 8,
            'citizenImpact': 7,
            'resourceRequirement': 4,
            'contractorAvailability': 3,
        })
        self.assertEqual(priority_res.status_code, 200)
        p_body = priority_res.get_json()
        self.assertFalse(p_body['usingTrainedModel'])
        self.assertEqual(p_body['predictionSource'], 'HEURISTIC_FALLBACK')
        self.assertIn(p_body['priorityPrediction'], {'High', 'Medium', 'Low'})

    def test_trained_model_same_zone_conflict_vs_different_zone_no_conflict(self):
        same_zone_res = self.client.post('/predict/conflict', json={
            'id': 10,
            'projectName': 'Zone 5 Road Expansion',
            'department': 'Road',
            'projectType': 'Road Expansion',
            'zone': 'Zone 5',
            'budgetLakhs': 120,
            'durationDays': 45,
            'trafficDensity': 8,
            'weatherRisk': 6,
            'utilityDependency': 7,
            'citizenImpact': 8,
            'criticalInfrastructure': 7,
            'resourceRequirement': 8,
            'contractorAvailability': 4,
            'existingProjects': [
                {
                    'id': 11,
                    'projectName': 'Zone 5 Water Pipeline',
                    'department': 'Water',
                    'projectType': 'Pipeline',
                    'zone': 'Zone 5',
                    'budgetLakhs': 95,
                    'durationDays': 40,
                    'resourceRequirement': 8,
                    'contractorAvailability': 4,
                    'status': 'APPROVED',
                }
            ]
        })
        self.assertEqual(same_zone_res.status_code, 200)
        same_body = same_zone_res.get_json()
        self.assertTrue(same_body['usingTrainedModel'])
        self.assertEqual(same_body['predictionSource'], 'ML_MODEL')
        self.assertEqual(same_body['comparedProjectsCount'], 1)
        self.assertEqual(same_body['conflictPrediction'], 'Conflict')
        self.assertGreaterEqual(same_body['conflictProbability'], 0.7)
        self.assertEqual(len(same_body['conflictingProjects']), 1)

        diff_zone_res = self.client.post('/predict/conflict', json={
            'id': 10,
            'projectName': 'Zone 1 Park Development',
            'department': 'Parks',
            'projectType': 'Park Development',
            'zone': 'Zone 1',
            'budgetLakhs': 35,
            'durationDays': 30,
            'trafficDensity': 2,
            'weatherRisk': 2,
            'utilityDependency': 1,
            'citizenImpact': 5,
            'criticalInfrastructure': 2,
            'resourceRequirement': 3,
            'contractorAvailability': 8,
            'existingProjects': [
                {
                    'id': 12,
                    'projectName': 'Zone 6 Metro Line',
                    'department': 'Metro',
                    'projectType': 'Metro Line',
                    'zone': 'Zone 6',
                    'budgetLakhs': 500,
                    'durationDays': 180,
                    'resourceRequirement': 5,
                    'contractorAvailability': 5,
                    'status': 'ACTIVE',
                }
            ]
        })
        self.assertEqual(diff_zone_res.status_code, 200)
        diff_body = diff_zone_res.get_json()
        self.assertTrue(diff_body['usingTrainedModel'])
        self.assertEqual(diff_body['predictionSource'], 'ML_MODEL')
        self.assertEqual(diff_body['comparedProjectsCount'], 1)
        self.assertEqual(diff_body['conflictPrediction'], 'No Conflict')
        self.assertLess(diff_body['conflictProbability'], 0.7)
        self.assertEqual(diff_body['conflictingProjects'], [])

    def test_priority_prediction_uses_trained_model(self):
        response = self.client.post('/predict/priority', json={
            'department': 'Road',
            'projectType': 'Infrastructure',
            'zone': 'Zone 1',
            'budgetLakhs': 120,
            'durationDays': 30,
            'trafficDensity': 7,
            'weatherRisk': 7,
            'utilityDependency': 4,
            'populationDensity': 6,
            'criticalInfrastructure': 8,
            'citizenImpact': 7,
            'resourceRequirement': 4,
            'contractorAvailability': 3,
            'conflictProbability': 0.2,
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body['usingTrainedModel'])
        self.assertEqual(body['predictionSource'], 'ML_MODEL')
        self.assertIn(body['priorityPrediction'], {'High', 'Medium', 'Low'})
        self.assertEqual(body['conflictProbabilityUsed'], 0.2)

    def test_self_only_or_multiple_conflicting_projects_handled_correctly(self):
        self_only_res = self.client.post('/predict/conflict', json={
            'id': 99,
            'department': 'Road',
            'projectType': 'Construction',
            'zone': 'Zone 5',
            'budgetLakhs': 120,
            'durationDays': 60,
            'trafficDensity': 8,
            'weatherRisk': 8,
            'utilityDependency': 8,
            'resourceRequirement': 8,
            'contractorAvailability': 4,
            'existingProjects': [
                {'id': 99, 'department': 'Road', 'projectType': 'Construction', 'zone': 'Zone 5', 'status': 'IN_PROGRESS'}
            ]
        })
        self.assertEqual(self_only_res.status_code, 200)
        self_only_body = self_only_res.get_json()
        self.assertEqual(self_only_body['comparedProjectsCount'], 0)
        self.assertEqual(self_only_body['conflictPrediction'], 'No Conflict')
        self.assertLess(self_only_body['conflictProbability'], 0.5)
        self.assertEqual(self_only_body['conflictingProjects'], [])

        multi_res = self.client.post('/predict/conflict', json={
            'id': 100,
            'department': 'Road',
            'projectType': 'Road Expansion',
            'zone': 'Zone 3',
            'budgetLakhs': 150,
            'durationDays': 60,
            'trafficDensity': 9,
            'weatherRisk': 6,
            'utilityDependency': 8,
            'citizenImpact': 9,
            'criticalInfrastructure': 8,
            'resourceRequirement': 9,
            'contractorAvailability': 3,
            'existingProjects': [
                {'id': 100, 'department': 'Road', 'zone': 'Zone 3', 'status': 'ACTIVE'},
                {'id': 101, 'projectName': 'Peer Drain', 'department': 'Drainage', 'zone': 'Zone 3', 'budgetLakhs': 80, 'durationDays': 50, 'resourceRequirement': 7, 'status': 'APPROVED'},
                {'id': 102, 'projectName': 'Peer Water', 'department': 'Water', 'zone': 'Zone 3', 'budgetLakhs': 110, 'durationDays': 55, 'resourceRequirement': 8, 'status': 'IN_PROGRESS'},
                {'id': 103, 'projectName': 'Distant Park', 'department': 'Parks', 'zone': 'Zone 8', 'budgetLakhs': 25, 'durationDays': 20, 'resourceRequirement': 2, 'status': 'APPROVED'},
            ]
        })
        self.assertEqual(multi_res.status_code, 200)
        multi_body = multi_res.get_json()
        self.assertEqual(multi_body['comparedProjectsCount'], 3)
        self.assertEqual(multi_body['conflictPrediction'], 'Conflict')
        conflict_ids = [item.get('projectId') for item in multi_body['conflictingProjects']]
        self.assertNotIn(100, conflict_ids)
        self.assertIn(101, conflict_ids)
        self.assertIn(102, conflict_ids)
        self.assertNotIn(103, conflict_ids)

    def test_conflict_prediction_works_without_model_files(self):
        response = self.client.post('/predict/conflict', json={
            'department': 'Road',
            'projectType': 'Infrastructure',
            'zone': 'Zone 1',
            'budgetLakhs': 120,
            'durationDays': 30,
            'weatherRisk': 7,
            'utilityDependency': 4,
            'contractorAvailability': 3,
            'resourceRequirement': 4,
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('conflictPrediction', body)
        self.assertIn('conflictProbability', body)

    def test_priority_prediction_works_without_model_files(self):
        response = self.client.post('/predict/priority', json={
            'department': 'Road',
            'projectType': 'Infrastructure',
            'zone': 'Zone 1',
            'budgetLakhs': 120,
            'durationDays': 30,
            'trafficDensity': 7,
            'weatherRisk': 7,
            'utilityDependency': 4,
            'populationDensity': 6,
            'criticalInfrastructure': 8,
            'citizenImpact': 7,
            'resourceRequirement': 4,
            'contractorAvailability': 3,
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('priorityPrediction', body)

    def test_recommendations_model(self):
        response = self.client.post('/predict/recommendations', json={
            'department': 'Road',
            'zone': 'Zone 5',
            'conflictProbability': 0.85,
            'priorityPrediction': 'High',
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('explanations', body)
        self.assertIn('recommendations', body)
        self.assertTrue(len(body['recommendations']) > 0)

    def test_resource_optimization_model(self):
        response = self.client.post('/predict/resource-optimization', json={
            'department': 'Water',
            'zone': 'Zone 5',
            'budgetLakhs': 50,
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('optimizationCards', body)
        self.assertEqual(body['status'], 'OPTIMIZED')

    def test_conflict_comparison_excludes_current_project_and_terminal_projects(self):
        response = self.client.post('/predict/conflict', json={
            'id': 42,
            'department': 'Road',
            'projectType': 'Construction',
            'zone': 'Zone 5',
            'budgetLakhs': 120,
            'durationDays': 60,
            'trafficDensity': 8,
            'weatherRisk': 8,
            'utilityDependency': 8,
            'resourceRequirement': 8,
            'contractorAvailability': 4,
            'existingProjects': [
                {
                    'id': 42,
                    'department': 'Road',
                    'projectType': 'Construction',
                    'zone': 'Zone 5',
                    'status': 'IN_PROGRESS'
                },
                {
                    'id': 43,
                    'department': 'Water',
                    'projectType': 'Infrastructure',
                    'zone': 'Zone 5',
                    'budgetLakhs': 90,
                    'durationDays': 45,
                    'trafficDensity': 7,
                    'weatherRisk': 7,
                    'utilityDependency': 9,
                    'resourceRequirement': 8,
                    'contractorAvailability': 4,
                    'status': 'COMPLETED'
                },
                {
                    'id': 44,
                    'department': 'Water',
                    'projectType': 'Infrastructure',
                    'zone': 'Zone 5',
                    'budgetLakhs': 90,
                    'durationDays': 45,
                    'trafficDensity': 7,
                    'weatherRisk': 7,
                    'utilityDependency': 9,
                    'resourceRequirement': 8,
                    'contractorAvailability': 4,
                    'status': 'IN_PROGRESS'
                }
            ]
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body['comparedProjectsCount'], 1)
        self.assertNotIn(42, [item.get('projectId') for item in body['conflictingProjects']])

    def test_media_verification_model(self):
        # 1. Authentic Image Test
        res1 = self.client.post('/predict/media-verification', json={
            'fileName': 'pothole_evidence.png',
            'mediaType': 'IMAGE',
            'fileSize': 150000
        })
        self.assertEqual(res1.status_code, 200)
        body1 = res1.get_json()
        self.assertEqual(body1['verificationStatus'], 'AUTHENTIC')
        self.assertGreaterEqual(body1['authenticityScore'], 90)

        # 2. Authentic Video Test
        res2 = self.client.post('/predict/media-verification', json={
            'fileName': 'road_damage_recording.mp4',
            'mediaType': 'VIDEO',
            'fileSize': 15000000
        })
        self.assertEqual(res2.status_code, 200)
        body2 = res2.get_json()
        self.assertEqual(body2['mediaType'], 'VIDEO')
        self.assertEqual(body2['verificationStatus'], 'AUTHENTIC')

        # 3. Suspicious / Fake Image Test
        res3 = self.client.post('/predict/media-verification', json={
            'fileName': 'fake_ai_generated_pothole.png',
            'mediaType': 'IMAGE',
            'fileSize': 1200
        })
        self.assertEqual(res3.status_code, 200)
        body3 = res3.get_json()
        self.assertEqual(body3['verificationStatus'], 'SUSPICIOUS')
        self.assertLessEqual(body3['authenticityScore'], 50)

    def test_shap_explanation_model(self):
        res = self.client.post('/predict/shap-explanation', json={
            'modelType': 'conflict',
            'trafficDensity': 8,
            'timelineOverlap': 1,
            'locationOverlap': 1
        })
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIn('explanationSummary', body)
        self.assertIn('features', body)
        self.assertTrue(len(body['features']) > 0)

    def test_gis_conflict_analyzer_model(self):
        res = self.client.post('/predict/gis-conflict-analyzer', json={
            'projects': [
                {'id': 1, 'title': 'Road Paving', 'department': 'Road', 'zone': 'Zone 1', 'lat': 13.0827, 'lng': 80.2707, 'radiusMeters': 300},
                {'id': 2, 'title': 'Water Pipe Replacement', 'department': 'Water', 'zone': 'Zone 1', 'lat': 13.0830, 'lng': 80.2710, 'radiusMeters': 300}
            ]
        })
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIn('spatialConflicts', body)
        self.assertIn('heatmapPoints', body)
        self.assertGreater(body['totalConflicts'], 0)

    def test_dbscan_hotspots_with_synthetic_coordinates(self):
        res = self.client.post('/gis/hotspots', json={
            'epsMeters': 500,
            'minSamples': 2,
            'complaints': [
                {'id': 1, 'latitude': 13.0827, 'longitude': 80.2707, 'status': 'SUBMITTED'},
                {'id': 2, 'latitude': 13.0828, 'longitude': 80.2708, 'status': 'IN_PROGRESS'},
                {'id': 3, 'latitude': 13.0900, 'longitude': 80.2800, 'status': 'RESOLVED'},
            ],
        })
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body['validCoordinateCount'], 3)
        self.assertEqual(body['missingCoordinateCount'], 0)
        self.assertEqual(len(body['clusters']), 1)
        self.assertEqual(body['clusters'][0]['complaintCount'], 2)
        self.assertEqual(set(body['clusters'][0]['associatedComplaintIds']), {1, 2})
        self.assertIn(3, body['isolatedComplaints'])

    def test_nlp_complaint_classification_all_categories_and_low_confidence(self):
        cases = [
            ("Big potholes on main tar road near bus stand damaging bikes", "Road Damage"),
            ("Metro drinking water pipe leaking continuously on cross street", "Water Leakage"),
            ("LED street lights fused and entire colony road is dark at night", "Street Light Failure"),
            ("Garbage dustbin overflowing with rotten waste near market", "Garbage Issue"),
            ("Stormwater drain blocked and sewage gutter overflowing onto road", "Drainage Problem"),
        ]
        for text, expected_cat in cases:
            res = self.client.post('/nlp/classify-complaint', json={'text': text})
            self.assertEqual(res.status_code, 200)
            body = res.get_json()
            self.assertEqual(body['predictedCategory'], expected_cat, f"Failed on: {text} -> {body}")
            self.assertFalse(body['lowConfidence'])
            self.assertFalse(body['requiresManualSelection'])
            self.assertGreaterEqual(body['confidence'], body['threshold'])
            self.assertTrue(body['usingTrainedModel'])

        # Ambiguous / out-of-domain text triggers low-confidence manual selection fallback
        ambiguous = self.client.post('/nlp/classify-complaint', json={
            'text': 'Hello please check this general observation banana zebra piano'
        })
        self.assertEqual(ambiguous.status_code, 200)
        amb_body = ambiguous.get_json()
        self.assertIsNone(amb_body['predictedCategory'])
        self.assertTrue(amb_body['lowConfidence'])
        self.assertTrue(amb_body['requiresManualSelection'])
        self.assertEqual(amb_body['processingStatus'], 'LOW_CONFIDENCE_MANUAL_REQUIRED')

    def _make_wav_bytes(self, amplitude=8000, duration_sec=0.5, sample_rate=16000):
        buf = io.BytesIO()
        num_frames = int(duration_sec * sample_rate)
        with wave.open(buf, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            frames = b''.join(struct.pack('<h', amplitude if i % 2 == 0 else -amplitude) for i in range(num_frames))
            wf.writeframes(frames)
        return buf.getvalue()

    def test_voice_upload_validation_rejects_empty_silent_and_unsupported_audio(self):
        # 1. Unsupported extension
        bad_fmt = self.client.post('/voice/transcribe', data={
            'audio': (io.BytesIO(b'not-audio-bytes'), 'notes.txt'),
        }, content_type='multipart/form-data')
        self.assertEqual(bad_fmt.status_code, 400)
        self.assertEqual(bad_fmt.get_json()['processingStatus'], 'UNSUPPORTED_FORMAT')

        # 2. Empty recording (0 bytes)
        empty_res = self.client.post('/voice/transcribe', data={
            'audio': (io.BytesIO(b''), 'empty.wav'),
            'existingText': 'Existing draft text must stay intact.',
        }, content_type='multipart/form-data')
        self.assertEqual(empty_res.status_code, 400)
        empty_body = empty_res.get_json()
        self.assertEqual(empty_body['processingStatus'], 'EMPTY_AUDIO')
        self.assertEqual(empty_body['combinedText'], 'Existing draft text must stay intact.')

        # 3. Silent WAV recording
        silent_wav = self._make_wav_bytes(amplitude=0, duration_sec=0.4)
        silent_res = self.client.post('/voice/transcribe', data={
            'audio': (io.BytesIO(silent_wav), 'silent.wav'),
        }, content_type='multipart/form-data')
        self.assertEqual(silent_res.status_code, 200)
        self.assertEqual(silent_res.get_json()['processingStatus'], 'SILENT_AUDIO')

    def test_voice_transcription_success_and_failure_preserving_original_text(self):
        valid_wav = self._make_wav_bytes(amplitude=5000, duration_sec=0.5)

        # Success path with Indian English civic speech & original text preservation
        with patch.object(
            speech_service,
            'transcribe_file',
            return_value={
                'transcription': 'Water pipeline leaking near bus stand since morning',
                'detectedLanguage': 'en',
                'languageConfidence': 0.98,
                'asrEngine': 'faster-whisper-small',
                'processingStatus': 'COMPLETED',
            },
        ):
            ok_res = self.client.post('/api/ml/speech/transcribe', data={
                'audio': (io.BytesIO(valid_wav), 'complaint.wav'),
                'existingText': 'Near 2nd Cross Street.',
                'language': 'en-IN',
            }, content_type='multipart/form-data')
        self.assertEqual(ok_res.status_code, 200)
        ok_body = ok_res.get_json()
        self.assertEqual(ok_body['processingStatus'], 'COMPLETED')
        self.assertEqual(ok_body['detectedLanguage'], 'en')
        self.assertEqual(ok_body['transcription'], 'Water pipeline leaking near bus stand since morning')
        self.assertIn('Near 2nd Cross Street.', ok_body['combinedText'])
        self.assertIn('Water pipeline leaking', ok_body['combinedText'])
        self.assertTrue(ok_body['originalTextPreserved'])
        self.assertEqual(ok_body['classification']['predictedCategory'], 'Water Leakage')

        # Failure path when ASR fails -> preserves existingText and reports failure status
        with patch.object(
            speech_service,
            'transcribe_file',
            return_value={
                'transcription': '',
                'detectedLanguage': None,
                'asrEngine': 'faster-whisper-small',
                'processingStatus': 'TRANSCRIPTION_FAILED',
                'error': 'Acoustic decode timeout',
            },
        ):
            fail_res = self.client.post('/voice/transcribe', data={
                'audio': (io.BytesIO(valid_wav), 'complaint.wav'),
                'existingText': 'Street light not working near park gate',
            }, content_type='multipart/form-data')
        self.assertEqual(fail_res.status_code, 200)
        fail_body = fail_res.get_json()
        self.assertEqual(fail_body['processingStatus'], 'TRANSCRIPTION_FAILED')
        self.assertEqual(fail_body['combinedText'], 'Street light not working near park gate')
        self.assertTrue(fail_body['originalTextPreserved'])
        self.assertEqual(fail_body['classification']['predictedCategory'], 'Street Light Failure')

    def test_phase2c_health_and_multilingual_endpoint_aliases(self):
        health_res = self.client.get('/api/ml/phase2c/health')
        self.assertEqual(health_res.status_code, 200)
        health_body = health_res.get_json()
        self.assertTrue(health_body['nlpModelLoaded'])
        self.assertEqual(health_body['supportedLanguages'], ['en', 'ta'])

        ta_res = self.client.post('/api/ml/complaints/classify', json={
            'text': 'சாலை முழுவதும் பெரிய குழிகள் உள்ளன வாகனங்கள் செல்ல முடியவில்லை'
        })
        self.assertEqual(ta_res.status_code, 200)
        ta_body = ta_res.get_json()
        self.assertEqual(ta_body['predicted_category'], 'Road Damage')
        self.assertEqual(ta_body['language'], 'ta')

    def test_realtime_whisper_stream_chunk_triggers_live_nlp(self):
        valid_wav = self._make_wav_bytes(amplitude=5000, duration_sec=0.8)
        with patch.object(
            speech_service,
            'transcribe_file',
            return_value={
                'transcription': 'குப்பை மூன்று நாட்களாக எடுக்கவில்லை',
                'detectedLanguage': 'ta',
                'languageConfidence': 0.94,
                'asrEngine': 'faster-whisper-small',
                'realtime': True,
                'processingStatus': 'COMPLETED',
            },
        ):
            res = self.client.post('/api/ml/speech/stream-chunk', data={
                'audio': (io.BytesIO(valid_wav), 'live_chunk.wav'),
                'existingText': '',
                'language': 'auto',
            }, content_type='multipart/form-data')
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body['realtime'])
        self.assertEqual(body['detectedLanguage'], 'ta')
        self.assertEqual(body['processingStatus'], 'COMPLETED')
        self.assertEqual(body['classification']['predicted_category'], 'Garbage Issue')

    def test_dbscan_hotspots_handles_missing_and_invalid_coordinates(self):
        res = self.client.post('/gis/hotspots', json={
            'epsMeters': 500,
            'minSamples': 2,
            'complaints': [
                {'id': 1, 'status': 'SUBMITTED'},
                {'id': 2, 'latitude': 91.0, 'longitude': 80.2707, 'status': 'ASSIGNED'},
                {'id': 3, 'latitude': 13.0827, 'longitude': None, 'status': 'IN_PROGRESS'},
            ],
        })
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body['validCoordinateCount'], 0)
        self.assertEqual(body['missingCoordinateCount'], 2)
        self.assertEqual(body['invalidCoordinateCount'], 1)
        self.assertEqual(body['clusters'], [])


if __name__ == '__main__':
    unittest.main()
