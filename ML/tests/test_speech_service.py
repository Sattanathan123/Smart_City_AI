"""
Unit tests for UrbanPulse Phase 2C speech service validation, original-text preservation,
error handling, and mock ASR transcription without calling external network services.
"""

import io
import os
import struct
import sys
import unittest
import wave

ML_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

from services.speech_service import transcribe_audio_bytes, validate_audio_bytes


def _make_wav_bytes(duration_sec: float = 0.5, amplitude: int = 8000, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    nframes = int(duration_sec * rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = b"".join(struct.pack("<h", amplitude if (i % 40) < 20 else -amplitude) for i in range(nframes))
        wf.writeframes(frames)
    return buf.getvalue()


class SpeechServiceTests(unittest.TestCase):
    def test_rejects_unsupported_and_empty_audio(self):
        bad_fmt = validate_audio_bytes(b"hello world 1234", "notes.txt")
        self.assertFalse(bad_fmt["valid"])
        self.assertEqual(bad_fmt["status"], "UNSUPPORTED_FORMAT")

        empty = transcribe_audio_bytes(b"", "clip.wav", existing_text="Original citizen text")
        self.assertEqual(empty["processingStatus"], "EMPTY_AUDIO")
        self.assertTrue(empty["originalTextPreserved"])
        self.assertEqual(empty["combinedText"], "Original citizen text")

    def test_rejects_silent_wav_and_corrupt_header(self):
        silent = _make_wav_bytes(duration_sec=0.5, amplitude=0)
        res_silent = transcribe_audio_bytes(silent, "silent.wav", existing_text="Existing note")
        self.assertEqual(res_silent["processingStatus"], "SILENT_AUDIO")
        self.assertEqual(res_silent["combinedText"], "Existing note")

        corrupt = transcribe_audio_bytes(b"NOT_A_VALID_RIFF_WAV_HEADER", "bad.wav", existing_text="Existing note")
        self.assertEqual(corrupt["processingStatus"], "INVALID_AUDIO")
        self.assertEqual(corrupt["combinedText"], "Existing note")

    def test_transcription_success_and_failure_preserve_original_text(self):
        valid_wav = _make_wav_bytes(duration_sec=0.5, amplitude=5000)

        def ok_transcriber(path, language):
            self.assertTrue(os.path.isfile(path))
            return {
                "transcription": "குடிநீர் குழாய் உடைப்பு உள்ளது",
                "detectedLanguage": "ta",
                "languageConfidence": 0.96,
                "asrEngine": "faster-whisper-small",
                "processingStatus": "COMPLETED",
            }

        ok_res = transcribe_audio_bytes(
            valid_wav,
            "voice.wav",
            existing_text="Ward 12 main street",
            language="ta",
            transcriber_fn=ok_transcriber,
        )
        self.assertEqual(ok_res["processingStatus"], "COMPLETED")
        self.assertEqual(ok_res["detectedLanguage"], "ta")
        self.assertTrue(ok_res["originalTextPreserved"])
        self.assertIn("Ward 12 main street", ok_res["combinedText"])
        self.assertIn("குடிநீர் குழாய் உடைப்பு உள்ளது", ok_res["combinedText"])

        def fail_transcriber(path, language):
            return {
                "transcription": "",
                "detectedLanguage": None,
                "processingStatus": "TRANSCRIPTION_FAILED",
                "error": "Simulated ASR engine error",
            }

        fail_res = transcribe_audio_bytes(
            valid_wav,
            "voice.wav",
            existing_text="Existing manual draft",
            transcriber_fn=fail_transcriber,
        )
        self.assertEqual(fail_res["processingStatus"], "TRANSCRIPTION_FAILED")
        self.assertTrue(fail_res["originalTextPreserved"])
        self.assertEqual(fail_res["combinedText"], "Existing manual draft")

    def test_realtime_flag_propagates_and_mono16k_wav_decodes_cleanly(self):
        from services.speech_service import _decode_wav_mono16k
        import tempfile
        valid_wav = _make_wav_bytes(duration_sec=0.5, amplitude=4000, rate=16000)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tf.write(valid_wav)
            tmp_path = tf.name
        try:
            pcm = _decode_wav_mono16k(tmp_path)
            self.assertIsNotNone(pcm)
            self.assertEqual(len(pcm), 8000)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

        live_res = transcribe_audio_bytes(
            valid_wav,
            "live_chunk.wav",
            realtime=True,
            transcriber_fn=lambda path, lang: {
                "transcription": "Overflowing sewage drain",
                "detectedLanguage": "en",
                "languageConfidence": 0.99,
                "asrEngine": "faster-whisper-small",
                "processingStatus": "COMPLETED",
            },
        )
        self.assertTrue(live_res["realtime"])
        self.assertEqual(live_res["processingStatus"], "COMPLETED")

    def test_tamil_eval_normalization_preserves_tamil_diacritics(self):
        from scripts.evaluate_speech_recognition import normalize_for_eval
        raw = "தமிழ் குடிநீர் குழாய், உடைப்பு!"
        self.assertEqual(normalize_for_eval(raw), "தமிழ் குடிநீர் குழாய் உடைப்பு")


if __name__ == "__main__":
    unittest.main()
