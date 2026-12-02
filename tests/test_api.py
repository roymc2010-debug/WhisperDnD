"""Unit tests for FastAPI backend endpoints."""

import asyncio
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

try:
    import fastapi
    from src.api.server import (
        app,
        serve_index,
        transcribe_youtube,
        YouTubeTranscribeRequest,
        start_recording,
        StartRecordingRequest,
        get_audio_devices_endpoint,
        test_audio_level as _test_audio_level,
        get_recording_status,
        stop_and_process,
        StopAndProcessRequest,
        PlayerMetadata,
        export_to_drive,
        DriveExportRequest,
        get_drive_status,
        connect_drive,
        get_task_status_endpoint,
        update_task_progress,
        check_api_keys,
        drive_login,
        drive_callback,
        delete_recording_audio,
        DeleteAudioRequest,
        set_task_error,
        format_human_error,
        switch_summary_language,
        SwitchLanguageRequest,
        reprocess_campaign,
        ReprocessCampaignRequest,
        download_transcript_txt,
        download_audio_file,
        get_campaign_session_endpoint,
    )
    from fastapi import HTTPException
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False


SAMPLE_NOTE_MD = (
    "# 🎓 BRIEFING EJECUTIVO Y GUÍA DE ESTUDIO PROFUNDA: Test Topic\n\n"
    "## 1. Resumen Ejecutivo y Conceptos Fundamentales\n"
    "Las redes neuronales artificiales constituyen un paradigma de aprendizaje automático inspirado en los circuitos neuronales biológicos del córtex cerebral humano. "
    "A través de capas densamente interconectadas compuestas por neuronas matemáticas, funciones de activación continuas no lineales y optimización de hiperparámetros mediante descenso de gradiente estocástico, los modelos son capaces de generalizar y abstraer representaciones semánticas de gran complejidad.\n\n"
    "## 2. Propagación Hacia Adelante y Hacia Atrás (Backpropagation)\n"
    "Durante el paso hacia adelante, las entradas vectoriales se multiplican secuencialmente por matrices de pesos entrenables y se suman con términos de sesgo o bias. "
    "Posteriormente, las salidas se evalúan mediante funciones de costo diferenciables. La fase de retropropagación aplica de manera iterativa la regla de la cadena multivariada para propagar el gradiente del error analítico hacia las primeras capas de la arquitectura, garantizando una convergencia estable hacia mínimos locales óptimos del espacio latente multidimensional."
)


@unittest.skipUnless(FASTAPI_AVAILABLE, "FastAPI is not installed yet")
class TestAPIEndpoints(unittest.TestCase):
    def setUp(self):
        self.temp_in_dir = tempfile.mkdtemp()
        self.temp_out_dir = tempfile.mkdtemp()
        self.temp_camp_dir = tempfile.mkdtemp()
        self.env_patcher = patch.dict(
            "os.environ",
            {
                "WHISPER_INPUT_DIR": self.temp_in_dir,
                "WHISPER_OUTPUT_DIR": self.temp_out_dir,
                "WHISPER_CAMPAIGNS_DIR": self.temp_camp_dir,
                "WHISPER_ENV": "test",
                "TESTING": "1",
            },
        )
        self.env_patcher.start()

    def tearDown(self):
        self.env_patcher.stop()
        shutil.rmtree(self.temp_in_dir, ignore_errors=True)
        shutil.rmtree(self.temp_out_dir, ignore_errors=True)
        shutil.rmtree(self.temp_camp_dir, ignore_errors=True)

    def test_serve_index(self):
        response = asyncio.run(serve_index())
        self.assertEqual(response.status_code, 200)
        self.assertIn("WhisperDnD", response.body.decode("utf-8"))

    @patch("src.api.server.download_youtube_audio")
    @patch("src.api.server.LocalWhisperTranscriber")
    def test_transcribe_youtube_endpoint(self, mock_transcriber_class, mock_download):
        downloaded = Path(self.temp_in_dir) / "downloaded.mp3"
        downloaded.write_bytes(b"synthetic downloaded audio")
        mock_download.return_value = str(downloaded)
        mock_instance = MagicMock()
        mock_instance.transcribe.return_value = {
            "text": "Hello world from YouTube",
            "segments": [{"start": 0.0, "end": 2.0, "text": "Hello world"}],
            "language": {"code": "en", "probability": 0.99},
            "language_code": "en",
            "duration": 15.0,
        }
        mock_transcriber_class.return_value = mock_instance

        request_payload = YouTubeTranscribeRequest(
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            model_size="base",
            engine="local",
        )

        response = asyncio.run(transcribe_youtube(request_payload))
        self.assertEqual(response.text, "Hello world from YouTube")
        self.assertEqual(response.language, "en")
        self.assertEqual(response.duration, 15.0)
        self.assertEqual(len(response.segments), 1)
        self.assertTrue(response.file_path)

    @patch("src.api.server.download_youtube_audio")
    @patch("src.api.server.LocalWhisperTranscriber")
    @patch("src.api.server.GeminiTTRPGSummarizer")
    def test_transcribe_youtube_work_and_study_mode(self, mock_summarizer_class, mock_transcriber_class, mock_download):
        downloaded = Path(self.temp_in_dir) / "downloaded.mp3"
        downloaded.write_bytes(b"synthetic downloaded audio")
        mock_download.return_value = str(downloaded)
        mock_instance = MagicMock()
        mock_instance.transcribe.return_value = {
            "text": "Bienvenidos a la clase magistral de Física Cuántica.",
            "segments": [{"start": 0.0, "end": 2.0, "text": "Bienvenidos a la clase"}],
            "language": {"code": "es", "probability": 0.99},
            "language_code": "es",
            "duration": 60.0,
        }
        mock_transcriber_class.return_value = mock_instance

        mock_summarizer_instance = MagicMock()
        mock_summarizer_instance.generate_academic_notes.return_value = "# Guía de Estudio: Física Cuántica\n\nContenido teórico..."
        mock_summarizer_class.return_value = mock_summarizer_instance

        request_payload = YouTubeTranscribeRequest(
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            model_size="base",
            workspace="work_and_study",
            topic="Física Cuántica",
            engine="local",
        )

        response = asyncio.run(transcribe_youtube(request_payload))
        self.assertEqual(response.recording_mode, "class")
        self.assertEqual(response.topic, "Física Cuántica")
        self.assertTrue(response.file_path)
        self.assertIn("Física Cuántica", response.chronicle)
        mock_summarizer_instance.generate_academic_notes.assert_called_once()

    @patch("src.api.server.GoogleDriveStorage")
    def test_export_to_drive_endpoint(self, mock_storage_class):
        # Create a dummy file in temp output
        test_file = Path(self.temp_out_dir) / "test_api_drive_doc.docx"
        test_file.write_text("dummy docx content")

        try:
            mock_storage_instance = MagicMock()
            mock_storage_instance.upload_file.return_value = {
                "file_id": "api_file_123",
                "file_name": "test_api_drive_doc.docx",
                "web_view_link": "https://drive.google.com/file/d/api_file_123/view",
            }
            mock_storage_class.return_value = mock_storage_instance

            req = DriveExportRequest(file_path=str(test_file))
            res = asyncio.run(export_to_drive(req))

            self.assertEqual(res.status, "success")
            self.assertEqual(res.file_id, "api_file_123")
            self.assertEqual(res.file_name, "test_api_drive_doc.docx")
            self.assertIn("drive.google.com", res.web_view_link)
            mock_storage_instance.upload_file.assert_called_once_with(str(test_file.resolve()))
        finally:
            if test_file.is_file():
                test_file.unlink()

    @patch("src.api.server.active_recorder")
    def test_recording_lifecycle_endpoints(self, mock_recorder):
        mock_recorder.start.return_value = "session_test.wav"
        mock_recorder.get_status.return_value = {
            "is_recording": True,
            "duration_seconds": 12.5,
            "file_path": "session_test.wav",
        }

        # Start recording endpoint
        start_res = asyncio.run(start_recording())
        self.assertEqual(start_res["status"], "recording")

        # Status endpoint
        status_res = asyncio.run(get_recording_status())
        self.assertTrue(status_res["is_recording"])
        self.assertEqual(status_res["duration_seconds"], 12.5)

    @patch("src.api.server.export_chronicle_docx")
    @patch("src.api.server.GeminiTTRPGSummarizer")
    @patch("src.api.server.LocalWhisperTranscriber")
    @patch("src.api.server.active_recorder")
    def test_stop_and_process_endpoint(
        self, mock_recorder, mock_transcriber_class, mock_summarizer_class, mock_docx_export
    ):
        mock_recorder.is_recording = True
        dummy_wav = Path(__file__).resolve()  # pass is_file check
        mock_recorder.stop.return_value = str(dummy_wav)

        mock_transcriber = MagicMock()
        mock_transcriber.transcribe.return_value = {
            "text": "El grupo entró a la mazmorra.",
            "segments": [{"start": 0.0, "end": 3.0, "text": "El grupo entró a la mazmorra."}],
            "language": {"code": "es", "probability": 0.98},
            "language_code": "es",
            "duration": 3.0,
        }
        mock_transcriber_class.return_value = mock_transcriber

        mock_summarizer = MagicMock()
        mock_summarizer.generate_chronicle.return_value = "# Crónica de Sesión\n\nLos héroes triunfaron."
        mock_summarizer_class.return_value = mock_summarizer

        payload = StopAndProcessRequest(
            roster=[
                PlayerMetadata(
                    player_name="Roymc89",
                    role="Guerrero (Fighter)",
                    character_name="Markus Veyl",
                    species="Humano",
                    subclass="Battle Master",
                )
            ],
            model_size="base",
            engine="local",
            task_id="test_task_123",
        )

        response = asyncio.run(stop_and_process(payload))
        self.assertEqual(response["status"], "completed")
        self.assertIn("Los héroes triunfaron", response["chronicle"])
        self.assertEqual(response["transcript"], "El grupo entró a la mazmorra.")
        self.assertTrue(response["docx_filename"].startswith("cronica_sesion_"))

        # Verify task progress was tracked
        task_st = asyncio.run(get_task_status_endpoint(task_id="test_task_123"))
        self.assertEqual(task_st["percent"], 100)
        self.assertEqual(task_st["status"], "completed")

    @patch("src.api.server.GoogleDriveStorage")
    def test_drive_status_endpoint(self, mock_storage_cls):
        mock_storage = MagicMock()
        mock_storage.credentials_path.is_file.return_value = True
        mock_storage.is_connected.return_value = True
        mock_storage_cls.return_value = mock_storage

        res = asyncio.run(get_drive_status())
        self.assertTrue(res["connected"])
        self.assertTrue(res["has_credentials"])
        self.assertEqual(res["message"], "Google Drive conectado")

    @patch("src.api.server.GoogleDriveStorage")
    def test_drive_connect_endpoint(self, mock_storage_cls):
        mock_storage = MagicMock()
        mock_storage.credentials_path.is_file.return_value = True
        mock_storage.authenticate.return_value = MagicMock()
        mock_storage_cls.return_value = mock_storage

        res = asyncio.run(connect_drive())
        self.assertEqual(res["status"], "success")
        self.assertTrue(res["connected"])

    def test_task_status_endpoint_returns_data(self):
        update_task_progress("task_abc", 50, "Descargando audio de YouTube...")
        res = asyncio.run(get_task_status_endpoint("task_abc"))
        self.assertEqual(res["percent"], 50)
        self.assertEqual(res["step"], "Descargando audio de YouTube...")

    @patch("src.api.server.export_academic_notes_docx")
    @patch("src.api.server.GeminiTTRPGSummarizer")
    @patch("src.api.server.LocalWhisperTranscriber")
    @patch("src.api.server.active_recorder")
    def test_stop_and_process_class_mode(
        self, mock_recorder, mock_transcriber_class, mock_summarizer_class, mock_docx_export
    ):
        mock_recorder.is_recording = True
        dummy_wav = Path(__file__).resolve()
        mock_recorder.stop.return_value = str(dummy_wav)

        mock_transcriber = MagicMock()
        mock_transcriber.transcribe.return_value = {
            "text": "La estabilidad de Nyquist se evalúa en el plano complejo.",
            "segments": [{"start": 0.0, "end": 4.0, "text": "La estabilidad de Nyquist."}],
            "language": {"code": "es", "probability": 0.99},
            "language_code": "es",
            "duration": 4.0,
        }
        mock_transcriber_class.return_value = mock_transcriber

        mock_summarizer = MagicMock()
        mock_summarizer.generate_academic_notes.return_value = (
            "# 🎓 Guía de Estudio y Análisis Profundo: Criterio de Nyquist\n\n"
            "## 1. Resumen Ejecutivo y Fundamentos del Criterio de Nyquist\n"
            "El criterio de estabilidad de Nyquist en sistemas de control en lazo cerrado permite determinar rigurosamente la estabilidad absoluta analizando el diagrama polar de la función de transferencia en lazo abierto. "
            "Mediante el contorno de Nyquist en el semiplano derecho y el principio del argumento de Cauchy, el número de rodeos alrededor del punto crítico (-1, 0) indica si existen polos en lazo cerrado en el semiplano inestable.\n\n"
            "## 2. Márgenes de Ganancia y Fase en el Dominio Frecuencial\n"
            "Los márgenes de estabilidad cuantifican la robustez del sistema ante incertidumbres paramétricas y retardos puros de tiempo. "
            "El margen de ganancia mide el factor por el cual puede incrementarse la ganancia estática antes de alcanzar la inestabilidad marginal, mientras que el margen de fase representa el desfase adicional permitido antes del cruce por la frecuencia crítica del sistema."
        )
        mock_summarizer_class.return_value = mock_summarizer

        payload = StopAndProcessRequest(
            recording_mode="class",
            subject="Sistemas de Control",
            topic="Criterio de Nyquist",
            model_size="base",
            engine="local",
            task_id="test_task_class_1",
        )

        response = asyncio.run(stop_and_process(payload))
        self.assertEqual(response["status"], "completed")
        self.assertEqual(response["recording_mode"], "class")
        self.assertEqual(response["subject"], "Sistemas de Control")
        self.assertEqual(response["topic"], "Criterio de Nyquist")
        self.assertIn("Guía de Estudio", response["chronicle"])
        self.assertTrue(response["docx_filename"].startswith("apuntes_"))

        # Verify task progress
        task_st = asyncio.run(get_task_status_endpoint(task_id="test_task_class_1"))
        self.assertEqual(task_st["percent"], 100)
        self.assertEqual(task_st["status"], "completed")

    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_test123", "GEMINI_API_KEY": "AIzaSyTest123", "GEMINI_MODEL": "modelo-de-prueba"})
    @patch("src.api.server.GoogleDriveStorage")
    def test_check_api_keys_success(self, mock_storage_cls):
        mock_storage = MagicMock()
        mock_storage.is_connected.return_value = True
        mock_storage_cls.return_value = mock_storage

        with patch("groq.Client") as mock_groq_cls, patch("google.genai.Client") as mock_gemini_cls:
            mock_groq = MagicMock()
            mock_groq_cls.return_value = mock_groq
            mock_gemini = MagicMock()
            mock_gemini.models.list.return_value = [MagicMock()]
            mock_gemini_cls.return_value = mock_gemini

            res = asyncio.run(check_api_keys())
            self.assertTrue(res["groq"])
            self.assertTrue(res["gemini"])
            self.assertTrue(res["drive"])
            self.assertIn("operativa", res["groq_message"])
            self.assertIn("operativa", res["gemini_message"])
            self.assertEqual(res["drive_message"], "Google Drive conectado.")
            self.assertEqual(res["gemini_model"], "modelo-de-prueba")

    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_timeout_test", "GEMINI_API_KEY": "timeout-test-key"})
    @patch("src.api.server.GoogleDriveStorage")
    def test_check_api_keys_timeout_explains_what_to_do(self, mock_storage_cls):
        mock_storage_cls.return_value.is_connected.return_value = False
        mock_storage_cls.return_value.credentials_path.is_file.return_value = False
        with patch("groq.Client") as groq_cls, patch("google.genai.Client") as gemini_cls:
            groq_cls.return_value.models.list.side_effect = TimeoutError()
            gemini_cls.return_value.models.list.side_effect = TimeoutError()
            result = asyncio.run(check_api_keys())
        for provider in ("groq", "gemini"):
            self.assertFalse(result[provider])
            self.assertIn("tiempo", result[provider + "_message"].lower())
            self.assertIn("conexión", result[provider + "_message"].lower())

    @patch.dict("os.environ", {"GROQ_API_KEY": "", "GEMINI_API_KEY": ""})
    @patch("src.api.server.GoogleDriveStorage")
    def test_check_api_keys_missing(self, mock_storage_cls):
        mock_storage = MagicMock()
        mock_storage.is_connected.return_value = False
        mock_storage.credentials_path.is_file.return_value = False
        mock_storage_cls.return_value = mock_storage

        res = asyncio.run(check_api_keys())
        self.assertFalse(res["groq"])
        self.assertFalse(res["gemini"])
        self.assertFalse(res["drive"])
        self.assertIn("no configurada", res["groq_message"])
        self.assertIn("no configurada", res["gemini_message"])
        self.assertIn("Falta credentials.json", res["drive_message"])

    @patch("src.api.server.GoogleDriveStorage")
    def test_drive_login_endpoint(self, mock_storage_cls):
        mock_storage = MagicMock()
        mock_storage.get_authorization_url.return_value = "https://accounts.google.com/o/oauth2/auth?test=1"
        mock_storage_cls.return_value = mock_storage

        res = asyncio.run(drive_login())
        self.assertEqual(res["auth_url"], "https://accounts.google.com/o/oauth2/auth?test=1")

    @patch("src.api.server.GoogleDriveStorage")
    def test_drive_callback_success(self, mock_storage_cls):
        mock_storage = MagicMock()
        mock_storage.exchange_code_for_token.return_value = MagicMock()
        mock_storage.token_path = Path("/dummy/nonexistent/token.json")
        mock_storage_cls.return_value = mock_storage

        res = asyncio.run(drive_callback(code="test_auth_code", state="synthetic-state"))
        self.assertEqual(res.status_code, 303)
        self.assertEqual(res.headers["location"], "/?drive_connected=true")
        self.assertNotIn("gdrive_auth_token", res.body.decode("utf-8"))

    def test_drive_callback_errors(self):
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(drive_callback(error="access_denied"))
        self.assertEqual(ctx.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(drive_callback(code=None))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_delete_recording_audio_success(self):
        test_audio = Path(self.temp_in_dir) / "test_recording_to_delete.wav"
        test_audio.write_bytes(b"RIFF dummy wav data")

        try:
            req = DeleteAudioRequest(filename=test_audio.name)
            res = asyncio.run(delete_recording_audio(req))
            self.assertEqual(res["status"], "success")
            self.assertIn("eliminado correctamente", res["message"])
            self.assertFalse(test_audio.is_file())
        finally:
            if test_audio.is_file():
                test_audio.unlink()

    def test_delete_recording_audio_not_found(self):
        req = DeleteAudioRequest(filename="non_existent_audio_file.wav")
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(delete_recording_audio(req))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_task_error_tracking(self):
        test_task_id = "test_err_task_123"
        err_msg = "Error 429: Límite de tasa de Groq superado."
        set_task_error(test_task_id, err_msg)

        res = asyncio.run(get_task_status_endpoint(test_task_id))
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["error_message"], err_msg)

    def test_format_human_error(self):
        self.assertIn("Rate Limit", format_human_error(Exception("groq rate_limit_exceeded 429")))
        self.assertIn("Cuota", format_human_error(Exception("gemini RESOURCE_EXHAUSTED quota exceeded")))
        self.assertIn("FFmpeg", format_human_error(Exception("ffmpeg executable not found")))
        self.assertIn("Fallo genérico", format_human_error(Exception("Fallo genérico")))

    @patch("src.api.server.export_academic_notes_docx")
    @patch("src.api.server.GeminiTTRPGSummarizer")
    def test_switch_summary_language_class_mode(self, mock_summarizer_class, mock_export_docx):
        mock_summarizer = MagicMock()
        mock_summarizer.generate_academic_notes.return_value = "# 🎓 Study Guide: Control Systems\n\n## 1. Summary\nNyquist stability."
        mock_summarizer_class.return_value = mock_summarizer

        req = SwitchLanguageRequest(
            transcript_text="La estabilidad de Nyquist en el plano complejo.",
            target_language="en",
            recording_mode="class",
            subject="Control Systems",
            topic="Nyquist Stability",
        )
        res = asyncio.run(switch_summary_language(req))
        self.assertEqual(res.target_language, "en")
        self.assertIn("Study Guide", res.chronicle)
        mock_summarizer.generate_academic_notes.assert_called_once()
        self.assertEqual(mock_summarizer.generate_academic_notes.call_args.kwargs["target_language"], "en")

    @patch("src.api.server.process_session_for_campaign")
    def test_switch_summary_language_roleplay_mode(self, mock_process_camp):
        mock_process_camp.return_value = {
            "chronicle": "# 📜 Comprehensive Report\n\n## 1. Adventure Chronicle",
            "campaign_state": {"campaign_name": "Test Camp", "last_session": 1},
            "docx_filename": "Grimorio_Test_en.docx",
            "md_filename": "Grimorio_Test_en.md",
            "file_path": str(Path(self.temp_out_dir) / "Grimorio_Test_en.docx"),
        }

        req = SwitchLanguageRequest(
            transcript_text="Hicimos una tirada de iniciativa contra los orcos.",
            target_language="en",
            recording_mode="roleplay",
            campaign_name="Test Camp",
            session_number=1,
            roster=[PlayerMetadata(player_name="Rodrigo", character_name="Markus Veyl", role="Guerrero")],
        )
        res = asyncio.run(switch_summary_language(req))
        self.assertEqual(res.target_language, "en")
        self.assertIn("Comprehensive Report", res.chronicle)
        mock_process_camp.assert_called_once()
        self.assertEqual(mock_process_camp.call_args.kwargs["target_language"], "en")

    @patch("src.api.server.process_session_for_campaign")
    def test_reprocess_campaign_roleplay(self, mock_process_camp):
        mock_process_camp.return_value = {
            "chronicle": "## 1. Crónica Narrativa y Combates\nLuchamos contra goblins.\n\n## 2. Cierre\nDescanso.\n\n## 3. 🎙️ Guion para abrir la Sesión #3\nA ver gente...",
            "campaign_state": {"campaign_name": "Campaña Principal", "last_session": 2},
            "session_chapter": {"title": "Sesión #2"},
            "updated_quests": [{"id": "q1", "title": "Salvar al herrero"}],
            "updated_npcs": [{"name": "Toblen", "role": "Posadero"}],
            "detected_npc_names": ["Toblen"],
            "docx_filename": "Grimorio_Campaña_Principal.docx",
            "md_filename": "Grimorio_Campaña_Principal.md",
            "file_path": str(Path(self.temp_out_dir) / "Grimorio_Campaña_Principal.docx"),
        }

        req = ReprocessCampaignRequest(
            transcript_text="Encontramos a Toblen en la posada.",
            campaign_name="Campaña Principal",
            session_number=2,
            target_language="es",
            recording_mode="roleplay",
        )
        res = asyncio.run(reprocess_campaign(req))
        self.assertEqual(res.engine_used, "gemini-reprocess")
        self.assertEqual(res.session_chapter["title"], "Sesión #2")
        self.assertEqual(len(res.updated_quests), 1)
        self.assertEqual(len(res.updated_npcs), 1)
        self.assertEqual(res.detected_npc_names, ["Toblen"])
        self.assertIn("Crónica Narrativa", res.chronicle)
        mock_process_camp.assert_called_once()

    def test_reprocess_campaign_empty_transcript_raises(self):
        req = ReprocessCampaignRequest(
            transcript_text="   ",
            campaign_name="Campaña Principal",
        )
        with self.assertRaises(HTTPException):
            asyncio.run(reprocess_campaign(req))

    @patch("src.api.server.process_session_for_campaign")
    def test_reprocess_campaign_returns_detected_party(self, mock_process_camp):
        detected = [
            {"player_name": "StreamerA", "character_name": "Gorg", "species": "Goliath", "role": "Bárbaro", "subclass": "Berserker"}
        ]
        mock_process_camp.return_value = {
            "chronicle": "Crónica de la sesión.",
            "campaign_state": {"campaign_name": "Caoz con todo", "last_session": 1},
            "session_chapter": {"title": "Sesión #1"},
            "updated_quests": [],
            "updated_npcs": [],
            "detected_npc_names": [],
            "detected_party": detected,
            "docx_filename": "Caoz_con_todo_Grimorio.docx",
            "md_filename": "Caoz_con_todo_Grimorio.md",
            "file_path": str(Path(self.temp_out_dir) / "Caoz_con_todo_Grimorio.docx"),
        }

        req = ReprocessCampaignRequest(
            transcript_text="Gorg atacó al jefe con su hacha.",
            campaign_name="Caoz con todo",
            session_number=1,
            target_language="es",
            recording_mode="roleplay",
        )
        res = asyncio.run(reprocess_campaign(req))
        self.assertEqual(res.detected_party, detected)
        self.assertEqual(res.detected_party[0]["character_name"], "Gorg")

    @patch("src.api.server.GeminiTTRPGSummarizer")
    @patch("src.api.server.CampaignManager")
    @patch("src.api.server.export_living_journal_docx")
    @patch("src.api.server.export_living_journal_md")
    def test_process_session_for_campaign_youtube_omits_reflection(
        self, mock_md, mock_docx, mock_mgr_cls, mock_sum_cls
    ):
        from src.api.server import process_session_for_campaign

        mock_mgr = MagicMock()
        mock_mgr.get_active_context.return_value = {
            "session_number": 1,
            "all_quests": [],
            "known_npcs": [],
            "roster": [],
        }
        mock_mgr.record_session.return_value = {"campaign_name": "YouTube Camp"}
        mock_mgr_cls.return_value = mock_mgr

        mock_sum = MagicMock()
        mock_sum.model_name = "offline-model"
        mock_sum.generate_campaign_session.return_value = {
            "session_chapter": {
                "title": "Sesión #1",
                "chronicle_text": "Vencieron al dragón.",
                "closing_expectations": "Repartir el tesoro.",
                "user_coaching": "",
                "next_session_script": "",
                "episode_synopsis": "Los héroes derrotaron al dragón tras una intensa batalla y aseguraron la reliquia.",
            },
            "detected_pcs": [{"jugador": "Player1", "personaje": "Hero1", "especie": "Elfo", "clase": "Mago"}],
            "detected_party": [{"player_name": "Player1", "character_name": "Hero1", "species": "Elfo", "role": "Mago", "subclass": "-"}],
            "updated_quests": [],
            "updated_npcs": [],
            "detected_npc_names": [],
        }
        mock_sum_cls.return_value = mock_sum
        mock_docx.return_value = str(Path(self.temp_out_dir) / "dummy.docx")
        mock_md.return_value = str(Path(self.temp_out_dir) / "dummy.md")

        # Call with is_youtube=True
        res = process_session_for_campaign(
            campaign_name="YouTube Camp",
            transcript_text="Texto del video de youtube.",
            roster_dicts=[{"player_name": "Roy", "character_name": "Markus", "is_user_character": True}],
            is_youtube=True,
        )

        # Confirm user_character was forced to None for Gemini
        sum_call_kwargs = mock_sum.generate_campaign_session.call_args.kwargs
        self.assertIsNone(sum_call_kwargs.get("user_character"))
        self.assertTrue(sum_call_kwargs.get("is_youtube"))

        # Confirm chronicle does NOT contain reflection
        self.assertNotIn("Reflexión de Rol y Compañerismo", res["chronicle"])
        # Confirm chronicle does NOT contain read-aloud script for YouTube
        self.assertNotIn("🎙️ Guion para abrir la Sesión", res["chronicle"])
        # Confirm chronicle contains executive episode synopsis
        self.assertIn("📌 Sinopsis Ejecutiva del Episodio", res["chronicle"])
        self.assertIn("Los héroes derrotaron al dragón", res["chronicle"])
        # Confirm detected_pcs is returned
        self.assertEqual(len(res["detected_pcs"]), 1)
        self.assertEqual(res["detected_pcs"][0]["personaje"], "Hero1")

    def test_get_audio_devices_endpoint(self):
        with patch("src.api.server.get_audio_devices") as mock_get_devs:
            mock_get_devs.return_value = {
                "microphones": [{"id": "mic1", "name": "Test Mic"}],
                "speakers": [{"id": "spk1", "name": "Test Speaker"}],
                "default_mic_id": "mic1",
                "default_speaker_id": "spk1",
            }
            res = asyncio.run(get_audio_devices_endpoint())
            self.assertEqual(len(res["microphones"]), 1)
            self.assertEqual(res["microphones"][0]["name"], "Test Mic")
            self.assertEqual(res["default_speaker_id"], "spk1")

    def test_test_audio_level_endpoint(self):
        with patch("src.api.server.get_audio_levels") as mock_get_levels:
            mock_get_levels.return_value = {
                "mic_rms": 0.042,
                "speaker_rms": 0.018,
                "is_recording": False,
            }
            res = asyncio.run(_test_audio_level(mic_id="mic1", speaker_id="spk1"))
            self.assertEqual(res["mic_rms"], 0.042)
            self.assertEqual(res["speaker_rms"], 0.018)
            mock_get_levels.assert_called_once_with(mic_id="mic1", speaker_id="spk1")

    def test_start_recording_with_devices(self):
        with patch("src.api.server.active_recorder.start") as mock_start:
            mock_start.return_value = str(Path(self.temp_in_dir) / "session_test.wav")
            payload = StartRecordingRequest(
                mode="roleplay",
                mic_id="custom-mic-id",
                speaker_id="custom-spk-id",
            )
            res = asyncio.run(start_recording(payload))
            self.assertEqual(res["status"], "recording")
            self.assertEqual(res["mode"], "roleplay")
            self.assertEqual(res["mic_id"], "custom-mic-id")
            self.assertEqual(res["speaker_id"], "custom-spk-id")
            mock_start.assert_called_once_with(
                mode="roleplay",
                mic_id="custom-mic-id",
                speaker_id="custom-spk-id",
                campaign_name=None,
            )

    def test_download_transcript_txt(self):
        # Create a transcript file in output dir
        txt_path = Path(self.temp_out_dir) / "test_campaign_sesion_1_transcripcion.txt"
        txt_path.write_text("[00:00:00 -> 00:00:05] [Tu / Markus]: Hola mundo.\n", encoding="utf-8")

        response = asyncio.run(download_transcript_txt("test_campaign_sesion_1_transcripcion.txt"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.media_type, "text/plain; charset=utf-8")
        self.assertIn("attachment", response.headers.get("content-disposition", ""))

    def test_download_audio_file(self):
        # Create audio file in input dir
        audio_path = Path(self.temp_in_dir) / "session_recording.wav"
        audio_path.write_bytes(b"RIFFdummywavdata")

        response = asyncio.run(download_audio_file("session_recording.wav"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.media_type, "audio/wav")
        self.assertIn("attachment", response.headers.get("content-disposition", ""))

    @patch("src.api.server.CampaignManager")
    def test_get_campaign_session_txt_handling(self, mock_mgr_cls):
        mock_mgr = MagicMock()
        mock_mgr.sanitize_name.return_value = "Camp1"
        mock_mgr.load_campaign.return_value = {
            "name": "Camp1",
            "sessions": [
                {
                    "session_number": 1,
                    "title": "Sesión 1",
                    "chronicle_markdown": "# Cronica",
                    "raw_transcript": "[00:00:01 -> 00:00:05] [Tu]: Accion",
                }
            ],
            "quests": [],
            "npcs": [],
            "roster": [],
        }
        mock_mgr_cls.return_value = mock_mgr

        res = asyncio.run(get_campaign_session_endpoint("Camp1", 1))
        self.assertEqual(res["txt_filename"], "Camp1_sesion_1_transcripcion.txt")
        self.assertEqual(res["raw_transcript"], "[00:00:01 -> 00:00:05] [Tu]: Accion")
        # Ensure file was created in output dir
        out_txt = Path(self.temp_out_dir) / "Camp1_sesion_1_transcripcion.txt"
        self.assertTrue(out_txt.is_file())
        self.assertEqual(out_txt.read_text(encoding="utf-8"), "[00:00:01 -> 00:00:05] [Tu]: Accion")

    @patch("src.transcription.discord_rpc.discord_tracker")
    def test_get_discord_participants(self, mock_tracker):
        from src.api.server import get_discord_participants_endpoint
        mock_tracker.get_active_participants.return_value = {
            "connected": True,
            "channel_id": "123456789",
            "channel_name": "Partida D&D",
            "participants": [
                {"user_id": "111", "username": "Beta", "display_name": "BetaDM"},
                {"user_id": "222", "username": "Acher08", "display_name": "Selen"},
            ],
        }

        res = asyncio.run(get_discord_participants_endpoint())
        self.assertTrue(res["connected"])
        self.assertEqual(res["channel_name"], "Partida D&D")
        self.assertEqual(len(res["participants"]), 2)
        self.assertEqual(res["participants"][1]["user_id"], "222")
        mock_tracker.ensure_running.assert_called_once()

    def test_list_and_get_academic_notes(self):
        from src.api.server import list_academic_notes, get_academic_note
        out_dir = Path(self.temp_out_dir)
        note_md = out_dir / "apuntes_Test_Topic_es_20260924_120000.md"
        note_md.write_text(SAMPLE_NOTE_MD, encoding="utf-8")
        note_docx = out_dir / "apuntes_Test_Topic_es_20260924_120000.docx"
        note_docx.write_bytes(b"PK fake docx")

        res = asyncio.run(list_academic_notes())
        self.assertIn("notes", res)
        self.assertTrue(any(n["filename"] == note_md.name for n in res["notes"]))
        found = next(n for n in res["notes"] if n["filename"] == note_md.name)
        self.assertEqual(found["title"], "Test Topic")
        detail = asyncio.run(get_academic_note(note_md.name))
        self.assertEqual(detail["filename"], note_md.name)
        self.assertIn("Resumen Ejecutivo", detail["content"])
        self.assertEqual(detail["docx_filename"], note_docx.name)

    def test_save_academic_note_endpoint(self):
        from src.api.server import save_academic_note_endpoint, SaveAcademicNoteRequest
        payload = SaveAcademicNoteRequest(
            subject="Inteligencia Artificial",
            topic="Redes Neuronales",
            content=SAMPLE_NOTE_MD,
            transcript="Transcripción de la clase de prueba con suficiente contexto...",
        )
        res = asyncio.run(save_academic_note_endpoint(payload))
        self.assertTrue(res["success"])
        self.assertEqual(res["status"], "saved")
        self.assertTrue(res["filename"].startswith("apuntes_Inteligencia_Artificial_"))
        self.assertTrue(res["filename"].endswith(".md"))

        out_dir = Path(self.temp_out_dir)
        saved_md = out_dir / res["filename"]
        self.assertTrue(saved_md.is_file())
        self.assertIn("Backpropagation", saved_md.read_text(encoding="utf-8"))

        txt_name = res["filename"].replace(".md", "_transcripcion.txt")
        saved_txt = out_dir / txt_name
        self.assertTrue(saved_txt.is_file())
        self.assertEqual(saved_txt.read_text(encoding="utf-8"), "Transcripción de la clase de prueba con suficiente contexto...")

    def test_save_academic_note_rejects_empty(self):
        from src.api.server import save_academic_note_endpoint, SaveAcademicNoteRequest
        from fastapi import HTTPException
        payload = SaveAcademicNoteRequest(
            subject="Curso Vacio",
            content="   \n  \t  ",
        )
        with self.assertRaises(HTTPException) as cm:
            asyncio.run(save_academic_note_endpoint(payload))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("vacío", cm.exception.detail)

    def test_download_academic_note_docx(self):
        from src.api.server import download_academic_note_docx
        out_dir = Path(self.temp_out_dir)
        test_docx = out_dir / "apuntes_Test_Docx_Download.docx"
        test_docx.write_bytes(b"PK fake docx content")

        resp = asyncio.run(download_academic_note_docx("apuntes_Test_Docx_Download.docx"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("apuntes_Test_Docx_Download.docx", resp.headers.get("content-disposition", ""))

    def test_creative_session_title_in_campaign(self):
        from src.storage.campaign_manager import CampaignManager
        mgr = CampaignManager(campaigns_dir=self.temp_camp_dir)
        state = mgr.record_session(
            name="Campaña Creativa",
            session_chapter={
                "session_title": "Sesión #1: Cucharas, runas y sangre en las alturas",
                "title": "Sesión #1: Cucharas, runas y sangre en las alturas",
                "chronicle_text": "Texto de crónica",
            },
            session_number=1,
        )
        sess = state["sessions"][0]
        # Verify prefix duplication was stripped
        self.assertEqual(sess["session_title"], "Cucharas, runas y sangre en las alturas")
        self.assertEqual(sess["title"], "Cucharas, runas y sangre en las alturas")

    def test_extract_academic_sections_with_section_5(self):
        from src.api.server import extract_academic_sections
        sample_md = """
# 🎓 BRIEFING EJECUTIVO Y GUÍA DE ESTUDIO PROFUNDA: Cálculo Avanzado
## 📌 Tema: Series de Fourier

# 1. Introducción y Contexto
Introducción a la transformada ortogonal.

# 2. Conceptos Teóricos Fundamentales y Terminología
- **Serie de Fourier**: Descomposición en armónicos ortogonales.
- **Convergencia de Dirichlet**: Condiciones de continuidad.

# 3. Recorrido Temático Detallado
Desarrollo paso a paso...

# 4. Ejemplos Resueltos y Casos Prácticos
Cálculo de onda cuadrada...

# 5. Avisos Relevantes, Tareas y Próximos Pasos
- Entregar ejercicios 3, 5 y 9 antes del viernes.
- [ ] Revisar el teorema de Parseval en el libro guía.
- Examen final programado para el 20 de Noviembre.

# 6. Conclusiones Clave, Métricas y Acciones
* Coeficientes decrecen como 1/n.
"""
        action_items, key_points = extract_academic_sections(sample_md)
        self.assertEqual(len(action_items), 3)
        self.assertIn("Entregar ejercicios 3, 5 y 9 antes del viernes.", action_items)
        self.assertIn("Revisar el teorema de Parseval en el libro guía.", action_items)
        self.assertIn("Examen final programado para el 20 de Noviembre.", action_items)
        self.assertIn("Serie de Fourier", key_points)
        self.assertNotIn("Conclusiones Clave", key_points)

    def test_extract_academic_sections_fallback_section_6(self):
        from src.api.server import extract_academic_sections
        sample_md = """
# 🎓 BRIEFING EJECUTIVO: Machine Learning
## 📌 Tema: Redes Convolucionales

# 1. Introducción y Contexto
Visión por computadora moderna.

# 2. Conceptos Teóricos Fundamentales y Terminología
- **Kernels**: Filtros de convolución espacial.

# 3. Recorrido Temático
Capas conv2d y pooling...

# 6. Conclusiones Clave, Métricas y Acciones
* Precisión del 98.5% en CIFAR-10.
Tareas y acuerdos de acción:
- Configurar entorno de PyTorch en Google Colab
- Entrenar modelo ResNet con data augmentation
"""
        action_items, key_points = extract_academic_sections(sample_md)
        self.assertEqual(len(action_items), 2)
        self.assertIn("Configurar entorno de PyTorch en Google Colab", action_items)
        self.assertIn("Entrenar modelo ResNet con data augmentation", action_items)
        self.assertIn("Kernels", key_points)

    def test_extract_academic_sections_no_tasks(self):
        from src.api.server import extract_academic_sections
        sample_md = """
# 🎓 BRIEFING EJECUTIVO: Historia de la Filosofía
## 📌 Tema: Epistemología

# 1. Introducción y Contexto
El problema del conocimiento.

# 2. Conceptos Teóricos Fundamentales y Terminología
- **Empirismo**: Conocimiento a través de la experiencia.

# 6. Conclusiones Clave, Métricas y Acciones
* Preguntas de reflexión.
"""
        action_items, key_points = extract_academic_sections(sample_md)
        self.assertEqual(action_items, [])
        self.assertIn("Empirismo", key_points)

    def test_extract_academic_sections_new_structure_with_tasks(self):
        from src.api.server import extract_academic_sections
        sample_md = """
# 🎓 BRIEFING EJECUTIVO Y GUÍA DE ESTUDIO PROFUNDA: Biología Celular
## 📌 Tema: Mitocondrias y Respiración Celular

# 1. Introducción y Contexto
Metabolismo aerobio y generación de ATP.

# 2. Conceptos Teóricos Fundamentales y Glosario
### 📖 Glosario Conceptual
- **Fosforilación Oxidativa**: Síntesis de ATP acoplada al gradiente de protones.

### 🛠️ Técnicas, Métodos y Cuándo se Usan
- **Centrifugación Fraccionada**: Separación de orgánulos celulares.

# 3. Recorrido Temático Detallado
Cadena de transporte de electrones...

# 4. Ejemplos Resueltos y Casos Prácticos
Balance energético glucosa a CO2...

# 5. Conclusiones Clave, Métricas y Acciones
* Rendimiento de ~30 a 32 moles de ATP por mol de glucosa.
* Potencial de membrana interno de ~180 mV.

# 6. Avisos Relevantes, Tareas y Entregables
- Resolver problema 4 del seminario antes del lunes.
- Traer bata y microscopio para la práctica 3.
"""
        action_items, key_points = extract_academic_sections(sample_md)
        self.assertEqual(len(action_items), 2)
        self.assertIn("Resolver problema 4 del seminario antes del lunes.", action_items)
        self.assertIn("Traer bata y microscopio para la práctica 3.", action_items)
        self.assertIn("Fosforilación Oxidativa", key_points)
        self.assertIn("Centrifugación Fraccionada", key_points)
        self.assertNotIn("Conclusiones Clave", key_points)

    def test_extract_academic_sections_new_structure_without_section_6(self):
        from src.api.server import extract_academic_sections
        sample_md = """
# 🎓 BRIEFING EJECUTIVO Y GUÍA DE ESTUDIO PROFUNDA: Literatura Clásica
## 📌 Tema: La Ilíada

# 1. Introducción y Contexto
La cólera de Aquiles en la épica homérica.

# 2. Conceptos Teóricos Fundamentales y Glosario
### 📖 Glosario Conceptual
- **Aristeia**: Momento culminante de gloria militar de un guerrero.

# 3. Recorrido Temático Detallado
Estructura de cantos...

# 4. Ejemplos Resueltos y Casos Prácticos
Análisis del escudo de Aquiles...

# 5. Conclusiones Clave, Métricas y Acciones
* Metro hexámetro dactílico con fórmulas orales.
"""
        action_items, key_points = extract_academic_sections(sample_md)
        self.assertEqual(action_items, [])
        self.assertIn("Aristeia", key_points)
        self.assertNotIn("Conclusiones Clave", key_points)

    def test_normalize_academic_sections(self):
        from src.api.server import normalize_academic_sections
        # Case 1: Inverted sections (5 was tasks, 6 was conclusions) -> Swaps them
        inverted_md = """# 1. Intro\n# 4. Ejemplos\n# 5. Avisos Relevantes y Tareas\n- Entregar tarea 1\n# 6. Conclusiones Clave y Métricas\n- Resumen clave\n"""
        norm1 = normalize_academic_sections(inverted_md)
        self.assertIn("# 5. Conclusiones Clave y Métricas", norm1)
        self.assertIn("# 6. Avisos Relevantes y Tareas", norm1)

        # Case 2: Skipped section 5 (jumped from 4 to 6 conclusions) -> Renumbers 6 to 5
        skipped_md = """# 1. Intro\n# 4. Ejemplos\n# 6. Conclusiones Clave\n- Resumen clave\n"""
        norm2 = normalize_academic_sections(skipped_md)
        self.assertIn("# 5. Conclusiones Clave", norm2)
        self.assertNotIn("# 6.", norm2)

        # Case 3: Empty avisos -> Dropped completely
        empty_tasks_md = """# 1. Intro\n# 5. Conclusiones Clave\n- Resumen\n# 6. Avisos Relevantes\nNo se anunciaron tareas para esta clase.\n"""
        norm3 = normalize_academic_sections(empty_tasks_md)
        self.assertIn("# 5. Conclusiones Clave", norm3)
        self.assertNotIn("# 6.", norm3)

        # Case 4: Strips non-formula dollar signs like $40x$ and $10x$
        formula_md = "Aumentos ópticos a $40x$ y zoom a $10x$ con 50% de error."
        norm4 = normalize_academic_sections(formula_md)
        self.assertIn("40x", norm4)
        self.assertNotIn("$40x$", norm4)
        self.assertIn("10x", norm4)
        self.assertNotIn("$10x$", norm4)

    def test_extract_client_api_keys_prioritizes_headers(self):
        from src.api.server import extract_client_api_keys
        req = MagicMock()
        req.headers = {
            "X-Groq-Api-Key": "client_groq_123",
            "X-Gemini-Api-Key": "client_gemini_456",
        }
        with patch.dict("os.environ", {"GROQ_API_KEY": "env_groq", "GEMINI_API_KEY": "env_gemini"}):
            groq_k, gemini_k = extract_client_api_keys(req)
            self.assertEqual(groq_k, "client_groq_123")
            self.assertEqual(gemini_k, "client_gemini_456")

    def test_extract_client_api_keys_falls_back_to_env(self):
        from src.api.server import extract_client_api_keys
        req = MagicMock()
        req.headers = {}
        with patch.dict("os.environ", {"GROQ_API_KEY": "env_groq", "GEMINI_API_KEY": "env_gemini"}):
            groq_k, gemini_k = extract_client_api_keys(req)
            self.assertEqual(groq_k, "env_groq")
            self.assertEqual(gemini_k, "env_gemini")

    def test_extract_client_api_keys_none_when_empty(self):
        from src.api.server import extract_client_api_keys
        req = MagicMock()
        req.headers = {}
        with patch.dict("os.environ", {"GROQ_API_KEY": "", "GEMINI_API_KEY": ""}):
            groq_k, gemini_k = extract_client_api_keys(req)
            self.assertIsNone(groq_k)
            self.assertIsNone(gemini_k)

    def test_validate_api_keys_or_raise_401(self):
        from src.api.server import validate_api_keys_or_raise
        req = MagicMock()
        with self.assertRaises(HTTPException) as ctx:
            validate_api_keys_or_raise(req, groq_key=None, gemini_key=None, require_gemini=True)
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(ctx.exception.detail.get("error"), "API_KEYS_REQUIRED")
        self.assertIn("Ajustes", ctx.exception.detail.get("message", ""))

    def test_validate_api_keys_or_raise_passes_with_keys(self):
        from src.api.server import validate_api_keys_or_raise
        req = MagicMock()
        # Should not raise exception
        validate_api_keys_or_raise(req, groq_key="key1", gemini_key="key2", require_gemini=True)

    def test_get_oauth_redirect_uri_render_env(self):
        from src.api.server import get_oauth_redirect_uri
        with patch.dict("os.environ", {"RENDER_EXTERNAL_URL": "https://whisperdnd.onrender.com"}):
            uri = get_oauth_redirect_uri()
            self.assertEqual(uri, "https://whisperdnd.onrender.com/oauth2callback")

    def test_get_oauth_redirect_uri_request_headers(self):
        from src.api.server import get_oauth_redirect_uri
        from starlette.requests import Request
        req = Request({"type":"http", "scheme":"https", "server":("myapp.run.app",443),
                       "path":"/api/auth/drive/callback", "query_string":b"",
                       "headers":[(b"host",b"myapp.run.app"),(b"x-forwarded-host",b"unrelated.example")]})
        with patch.dict("os.environ", {"RENDER_EXTERNAL_URL": ""}):
            uri = get_oauth_redirect_uri(req)
            self.assertEqual(uri, "https://myapp.run.app/api/auth/drive/callback")

    def test_get_oauth_redirect_uri_custom_override(self):
        from src.api.server import get_oauth_redirect_uri
        uri = get_oauth_redirect_uri(custom_redirect="https://custom.domain.com/callback")
        self.assertEqual(uri, "https://custom.domain.com/callback")

    def test_transcribe_endpoint_rejects_missing_keys_with_401(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        with patch.dict("os.environ", {"GROQ_API_KEY": "", "GEMINI_API_KEY": ""}):
            res = client.post("/api/process-youtube", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"})
            self.assertEqual(res.status_code, 401)
            data = res.json()
            self.assertEqual(data.get("error"), "API_KEYS_REQUIRED")
            self.assertIn("Ajustes", data.get("message", ""))

    def test_transcribe_endpoint_accepts_client_headers(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        with patch.dict("os.environ", {"GROQ_API_KEY": "", "GEMINI_API_KEY": ""}):
            with patch("src.api.server.download_youtube_audio", return_value="/tmp/test.mp3"):
                with patch("src.api.server.transcribe_audio_pipeline") as mock_pipeline:
                    mock_pipeline.return_value = {
                        "text": "test audio text",
                        "segments": [],
                        "language": "es",
                        "duration": 5.0,
                    }
                    with patch("src.api.server.GeminiTTRPGSummarizer") as mock_summarizer_cls:
                        mock_sum = MagicMock()
                        mock_sum.generate_academic_notes.return_value = SAMPLE_NOTE_MD
                        mock_summarizer_cls.return_value = mock_sum
                        res = client.post(
                            "/api/process-youtube",
                            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "recording_mode": "class"},
                            headers={
                                "X-Groq-Api-Key": "custom-groq-key",
                                "X-Gemini-Api-Key": "custom-gemini-key",
                            }
                        )
                        self.assertEqual(res.status_code, 200)
                        mock_summarizer_cls.assert_called_with(api_key="custom-gemini-key")
                        _, kwargs = mock_pipeline.call_args
                        self.assertEqual(kwargs.get("groq_api_key"), "custom-groq-key")

    def test_ensure_google_credentials_file_from_env(self):
        from src.storage.drive_client import ensure_google_credentials_file
        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_root = Path(tmp_dir)
            fake_json = '{"installed":{"client_id":"test-client-id"}}'
            with patch.dict("os.environ", {"GOOGLE_CREDENTIALS_JSON": fake_json}):
                cred_path = ensure_google_credentials_file(project_root=temp_root)
                self.assertTrue(cred_path.is_file())
                self.assertEqual(cred_path.read_text(encoding="utf-8"), fake_json)

    def test_ensure_google_token_file_from_env(self):
        from src.storage.drive_client import ensure_google_token_file
        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_root = Path(tmp_dir)
            fake_token = '{"token":"test-token","refresh_token":"test-refresh"}'
            with patch.dict("os.environ", {"GOOGLE_TOKEN_JSON": fake_token}):
                token_path = ensure_google_token_file(project_root=temp_root)
                self.assertTrue(token_path.is_file())
                self.assertEqual(token_path.read_text(encoding="utf-8"), fake_token)

    def test_drive_sync_endpoint_not_connected(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        with patch("src.api.server.GoogleDriveStorage") as mock_storage_cls:
            mock_storage = MagicMock()
            mock_storage.is_connected.return_value = False
            mock_storage_cls.return_value = mock_storage

            res = client.post("/api/drive/sync")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data.get("status"), "not_connected")
            self.assertEqual(data.get("synced_campaigns"), 0)

    def test_drive_sync_endpoint_success(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        with patch("src.api.server.GoogleDriveStorage") as mock_storage_cls:
            mock_storage = MagicMock()
            mock_storage.is_connected.return_value = True
            mock_storage.sync_from_google_drive.return_value = {
                "status": "success",
                "downloaded_campaigns": 2,
                "uploaded_campaigns": 1,
                "downloaded_notes": 3,
                "synced_campaigns": 3,
                "synced_notes": 3,
            }
            mock_storage_cls.return_value = mock_storage

            res = client.post("/api/drive/sync")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data.get("status"), "success")
            self.assertEqual(data.get("downloaded_campaigns"), 2)
            self.assertEqual(data.get("uploaded_campaigns"), 1)
            self.assertEqual(data.get("synced_notes"), 3)

    def test_sync_from_google_drive_method(self):
        from src.storage.drive_client import GoogleDriveStorage
        with patch.object(GoogleDriveStorage, "is_connected", return_value=True):
            storage = GoogleDriveStorage(credentials_path="dummy_cred.json", token_path="dummy_tok.json")
            mock_service = MagicMock()
            storage._service = mock_service

            # Simulate list calls:
            # 1. Folder queries return folder WhisperDnD
            # 2. Files queries inside folder return campaign_test.json
            def mock_list(q="", **kwargs):
                req = MagicMock()
                if "application/vnd.google-apps.folder" in q and "in parents" not in q:
                    req.execute.return_value = {
                        "files": [{"id": "fld_1", "name": "WhisperDnD", "mimeType": "application/vnd.google-apps.folder"}]
                    }
                elif "trashed = false" in q:
                    req.execute.return_value = {
                        "files": [
                            {"id": "file_camp_1", "name": "campaign_dragons.json", "mimeType": "application/json"}
                        ]
                    }
                else:
                    req.execute.return_value = {"files": []}
                return req

            mock_service.files().list.side_effect = mock_list

            with patch.object(storage, "download_file_bytes") as mock_download:
                mock_download.return_value = b'{"campaign_name": "Dragons of Stormwreck", "universal_pcs": [], "sessions": []}'
                camp_dir = Path(self.temp_camp_dir) / "campaigns"
                out_dir = Path(self.temp_out_dir)

                result = storage.sync_from_google_drive(campaigns_dir=camp_dir, output_dir=out_dir)
                self.assertEqual(result.get("status"), "success")
                self.assertEqual(result.get("downloaded_campaigns"), 1)

                from src.storage.campaign_manager import CampaignManager
                manager = CampaignManager(campaigns_dir=str(camp_dir))
                downloaded_file = manager.get_campaign_path("Dragons of Stormwreck")
                self.assertTrue(downloaded_file.is_file())
                self.assertIn("Dragons of Stormwreck", downloaded_file.read_text(encoding="utf-8"))
                self.assertEqual(manager.load_modular("Dragons of Stormwreck")["sessions"], [])

    def test_campaign_export_not_found(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        res = client.get("/api/campaigns/NonExistentCampaign999/export")
        self.assertEqual(res.status_code, 404)

    def test_campaign_export_and_import_zip_bundle(self):
        import io
        import json
        import zipfile
        from fastapi.testclient import TestClient
        from src.storage.campaign_manager import CampaignManager
        client = TestClient(app)

        # 1. Create a campaign on disk with sessions, roster, and output files
        camp_name = "Curse of Strahd"
        manager = CampaignManager(campaigns_dir=self.temp_camp_dir)
        camp_data = {
            "campaign_name": camp_name,
            "campaign_id": "curse_of_strahd",
            "dm_name": "Matt Mercer",
            "dm_discord_id": "123456789",
            "roster": [
                {"role": "Dungeon Master (DM)", "character_name": "(DM)", "player_name": "Matt Mercer", "discord_id": "123456789"},
                {"role": "Jugador", "character_name": "Grog", "player_name": "Travis", "character_class": "Barbarian"}
            ],
            "universal_pcs": [
                {"name": "Grog", "character_name": "Grog", "player_name": "Travis", "character_class": "Barbarian"}
            ],
            "npcs": [
                {"name": "Strahd von Zarovich", "role": "Vampire Lord", "location": "Castle Ravenloft"}
            ],
            "quests": [
                {"title": "Find the Sunsword", "status": "in_progress"}
            ],
            "sessions": [
                {
                    "session_number": 1,
                    "chapter_title": "Arrival in Barovia",
                    "chronicle_markdown": "# Capítulo 1: Barovia\nLlegaron al valle brumoso.",
                    "raw_transcript": "[00:00:01] Bienvenidos a Barovia."
                }
            ]
        }
        manager.save_campaign(camp_data)

        # Write output files in self.temp_out_dir
        safe_name = manager.sanitize_name(camp_name)
        out_dir = Path(self.temp_out_dir)
        (out_dir / f"{safe_name}_grimorio.md").write_text("# Grimorio Curse of Strahd", encoding="utf-8")
        (out_dir / f"{safe_name}_sesion_1_transcripcion.txt").write_text("[00:00:01] Bienvenidos a Barovia.", encoding="utf-8")

        # 2. Test export endpoint
        res = client.get(f"/api/campaigns/{camp_name}/export")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("content-type"), "application/zip")
        self.assertIn("filename=", res.headers.get("content-disposition", ""))
        self.assertIn("Campana_Curse_of_Strahd", res.headers.get("content-disposition", ""))

        # Verify ZIP contents
        zip_bytes = res.content
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            namelist = zf.namelist()
            self.assertIn("campaign.json", namelist)
            self.assertIn("manifest.json", namelist)
            self.assertIn(f"outputs/{safe_name}_grimorio.md", namelist)

            extracted_camp = json.loads(zf.read("campaign.json").decode("utf-8"))
            self.assertEqual(extracted_camp.get("campaign_name"), camp_name)
            self.assertEqual(extracted_camp.get("dm_name"), "Matt Mercer")

            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            self.assertEqual(manifest.get("campaign_name"), camp_name)
            self.assertEqual(manifest.get("sessions_count"), 1)

        # 3. Test import endpoint into a fresh directory
        shutil.rmtree(self.temp_camp_dir, ignore_errors=True)
        shutil.rmtree(self.temp_out_dir, ignore_errors=True)
        os.makedirs(self.temp_camp_dir, exist_ok=True)
        os.makedirs(self.temp_out_dir, exist_ok=True)

        files = {"file": ("Campana_Curse_of_Strahd_2026-09-25.zip", zip_bytes, "application/zip")}
        import_res = client.post("/api/campaigns/import", files=files)
        self.assertEqual(import_res.status_code, 200)
        import_data = import_res.json()
        self.assertEqual(import_data.get("status"), "success")
        self.assertEqual(import_data.get("campaign_name"), camp_name)
        self.assertEqual(import_data.get("sessions_count"), 1)

        # Verify restored files on disk
        restored_json = Path(self.temp_camp_dir) / f"{safe_name}.json"
        self.assertTrue(restored_json.is_file())
        restored_data = json.loads(restored_json.read_text(encoding="utf-8"))
        self.assertEqual(restored_data.get("dm_name"), "Matt Mercer")
        self.assertEqual(len(restored_data.get("universal_pcs", [])), 1)

        # Verify restored output files
        self.assertTrue((Path(self.temp_out_dir) / f"{safe_name}_grimorio.md").is_file())
        self.assertTrue((Path(self.temp_out_dir) / f"{safe_name}_sesion_1_transcripcion.txt").is_file())

    def test_campaign_import_json_file(self):
        import json
        from fastapi.testclient import TestClient
        client = TestClient(app)

        camp_payload = {
            "campaign_name": "Lost Mine of Phandelver",
            "campaign_id": "lost_mine",
            "dm": "Chris Perkins",
            "sessions": [
                {"session_number": 1, "chapter_title": "Goblin Ambush", "raw_transcript": "Flechas vuelan."}
            ],
            "universal_pcs": [
                {"character_name": "Sildar", "player_name": "NPC"}
            ],
            "npcs": [
                {"name": "Klarg", "role": "Bugbear Leader"}
            ]
        }
        json_bytes = json.dumps(camp_payload).encode("utf-8")
        files = {"file": ("lost_mine.json", json_bytes, "application/json")}

        res = client.post("/api/campaigns/import", files=files)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data.get("status"), "success")
        self.assertEqual(data.get("campaign_name"), "Lost Mine of Phandelver")

        # Verify on disk
        target_file = Path(self.temp_camp_dir) / "lost_mine_of_phandelver.json"
        self.assertTrue(target_file.is_file())

    def test_keep_alive_ping_endpoint(self):
        """Verify /api/ping returns 200 OK with alive status to prevent Render container spindown."""
        from fastapi.testclient import TestClient
        client = TestClient(app)
        res = client.get("/api/ping")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data.get("status"), "alive")
        self.assertIn("timestamp", data)
        self.assertIsInstance(data["timestamp"], (int, float))

    def test_academic_note_import_md(self):
        """Verify POST /api/academic-notes/import correctly imports markdown study notes."""
        from fastapi.testclient import TestClient
        client = TestClient(app)

        note_content = (
            "# 🎓 GUÍA DE ESTUDIO: Álgebra Lineal y Espacios Vectoriales\n\n"
            "## 1. Espacios Vectoriales y Combinaciones Lineales\n"
            "Un espacio vectorial sobre un cuerpo conmutativo es un conjunto no vacío dotado de dos operaciones internas y externas que satisfacen los axiomas de clausura, asociatividad, elemento neutro e inverso aditivo. "
            "Cualquier vector dentro de dicho subespacio puede expresarse de manera única como una combinación lineal de los vectores que conforman una base linealmente independiente en el espacio vectorial euclídeo.\n\n"
            "## 2. Transformaciones Lineales y Diagonalización de Matrices\n"
            "Las transformaciones lineales preservan las operaciones fundamentales de adición vectorial y multiplicación por escalares. "
            "El cálculo de valores y vectores propios permite encontrar matrices de cambio de base que diagonalizan operadores simétricos, facilitando el desacoplamiento de sistemas diferenciales lineales multivariados y la reducción dimensional en aprendizaje automático y física teórica."
        ).encode("utf-8")
        files = {"file": ("apuntes_algebra_lineal.md", note_content, "text/markdown")}

        res = client.post("/api/academic-notes/import", files=files)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data.get("status"), "success")
        self.assertGreaterEqual(data.get("imported_notes", 0), 1)

        # Verify note is listed
        list_res = client.get("/api/academic-notes")
        self.assertEqual(list_res.status_code, 200)
        notes = list_res.json().get("notes", [])
        self.assertTrue(any("algebra" in n.get("filename", "").lower() for n in notes))

    def test_academic_notes_list_self_heals_from_historial(self):
        """Verify GET /api/academic-notes self-heals missing .md files from apuntes_historial.json in isolated dir."""
        from fastapi.testclient import TestClient
        client = TestClient(app)

        out_dir = Path(self.temp_out_dir)
        historial_file = out_dir / "apuntes_historial.json"

        cuantica_long = (
            "# 🎓 GUÍA DE ESTUDIO: Mecánica Cuántica\n\n"
            "## 1. Principio de Incertidumbre y Dualidad Onda-Partícula\n"
            "El principio de incertidumbre de Heisenberg establece un límite fundamental e infranqueable para la precisión simultánea con la que es posible determinar pares de variables canónicamente conjugadas, tales como la posición espacial y el momento lineal de una partícula subatómica en un instante dado.\n\n"
            "## 2. Ecuación de Schrödinger y Colapso de la Función de Onda\n"
            "La formulación ondulatoria permite describir probabilísticamente la distribución espacial de los estados energéticos en sistemas cerrados microscópicos. "
            "Al efectuarse un proceso de medición macroscópico, el paquete de ondas colapsa de forma no unitaria hacia uno de los estados propios del observable asociado, conservando en todo momento la normalización integral en el espacio de Hilbert continuo."
        )

        historial_payload = {
            "total_notes": 1,
            "notes": [
                {
                    "filename": "apuntes_mecanica_cuantica_selfheal.md",
                    "title": "Mecánica Cuántica",
                    "content": cuantica_long,
                }
            ]
        }
        historial_file.write_text(json.dumps(historial_payload), encoding="utf-8")

        res = client.get("/api/academic-notes")
        self.assertEqual(res.status_code, 200)
        notes = res.json().get("notes", [])
        self.assertTrue(any(n.get("filename") == "apuntes_mecanica_cuantica_selfheal.md" for n in notes))

    @patch("src.storage.drive_client.GoogleDriveStorage.restore_from_client_token")
    @patch("src.storage.drive_client.GoogleDriveStorage.is_connected")
    def test_restore_gdrive_session_endpoint(self, mock_connected, mock_restore):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        mock_restore.return_value = True
        mock_connected.return_value = True

        res = client.post(
            "/api/auth/gdrive/restore",
            json={"token_data": {"token": "test_token_123", "refresh_token": "refresh_123"}},
        )
        self.assertEqual(res.status_code, 410)
        mock_restore.assert_not_called()

    def test_get_drive_token_endpoint(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        res = client.get("/api/drive/token")
        self.assertEqual(res.status_code, 410)
        self.assertNotIn("token", res.json())

    def test_get_notes_alias_endpoint(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        res = client.get("/api/notes")
        self.assertEqual(res.status_code, 200)
        self.assertIn("notes", res.json())

    def test_discard_transcription_endpoint(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        # Create dummy transcript file in output dir
        txt_path = Path(self.temp_out_dir) / "test_session_transcripcion.txt"
        txt_path.write_text("Raw transcript text to be discarded.", encoding="utf-8")
        self.assertTrue(txt_path.is_file())

        res = client.post(
            "/api/transcription/discard",
            json={"filename": "test_session_transcripcion.txt"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json().get("status"), "success")
        self.assertFalse(txt_path.is_file())

    def test_get_notes_lists_markdown_files_from_outputs(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        test_note = Path(self.temp_out_dir) / "apuntes_calculo_avanzado.md"
        test_note.write_text(
            "# 🎓 GUÍA DE ESTUDIO: Calculo Avanzado\n\n"
            "## 1. Integrales Triples y Coordenadas Cilíndricas\n"
            "El cálculo de integrales múltiples sobre regiones tridimensionales generales requiere la transformación de variables mediante el jacobiano del mapeo de coordenadas curvilíneas. "
            "En coordenadas cilíndricas y esféricas, las simetrías axiales o radiales simplifican notablemente el cálculo analítico de volúmenes, centros de masa e hipervolúmenes en espacios euclídeos continuos.\n\n"
            "## 2. Campos Conservativos y Teorema de la Divergencia\n"
            "Cuando el rotacional de un campo vectorial se anula idénticamente en una región simplemente conexa, el campo deriva de un potencial escalar y las integrales de línea son estrictamente independientes de la trayectoria elegida entre dos puntos de referencia coordenados.",
            encoding="utf-8",
        )

        res = client.get("/api/notes")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("notes", data)
        self.assertTrue(any("calculo" in n.get("filename", "").lower() for n in data["notes"]))

    def test_is_academic_study_note_filter(self):
        from src.api.server import is_academic_study_note

        # Valid academic notes
        self.assertTrue(is_academic_study_note("apuntes_This_Paradox_Splits_Smart_People_5050_en_20260924_154157.md"))
        self.assertTrue(is_academic_study_note("apuntes_algebra.md"))
        self.assertTrue(is_academic_study_note("lecture_notes.md", "# 🎓 EXECUTIVE BRIEFING & DEEP STUDY GUIDE: Machine Learning"))
        self.assertTrue(is_academic_study_note("custom_doc.md", "## Resumen Ejecutivo\nConceptos clave y glosario de términos."))

        # D&D Grimorio and campaign files (must be False)
        self.assertFalse(is_academic_study_note("Candlekeep_Grimorio.md"))
        self.assertFalse(is_academic_study_note("Candlekeep_2.0_Grimorio.md"))
        self.assertFalse(is_academic_study_note("Critical_Role_4_Grimorio.md"))
        self.assertFalse(is_academic_study_note("sesion_1.md"))
        self.assertFalse(is_academic_study_note("sesion_1_transcripcion.txt"))
        self.assertFalse(is_academic_study_note("cronica_sesion_1.md"))
        self.assertFalse(is_academic_study_note("campana_dragonlance.md"))
        self.assertFalse(is_academic_study_note("manifest.md"))
        self.assertFalse(is_academic_study_note("notes.md", "# 📜 Grimorio de Campaña: Candlekeep\n*Diario Vivo de Campaña*"))
        self.assertFalse(is_academic_study_note("session_doc.md", "# Crónica Narrativa de la Sesión #1"))
        self.assertFalse(is_academic_study_note("random.md", "Plain random text with no academic study metadata."))

    def test_extract_clean_note_title_deduplication(self):
        from src.api.server import extract_clean_note_title

        # Briefing prefix removal
        t1 = extract_clean_note_title(
            "apuntes_This_Paradox.md",
            "# 🎓 EXECUTIVE BRIEFING & DEEP STUDY GUIDE: This Paradox Splits Smart People 50/50"
        )
        self.assertEqual(t1, "This Paradox Splits Smart People 50/50")

        # Nested topic prefix removal
        t2 = extract_clean_note_title(
            "apuntes_This_Paradox.md",
            "# 🎓 EXECUTIVE BRIEFING & DEEP STUDY GUIDE: Topic: This Paradox Splits Smart People 50/50"
        )
        self.assertEqual(t2, "This Paradox Splits Smart People 50/50")

        # Repeated duplicate colon segments
        t3 = extract_clean_note_title(
            "apuntes_This_Paradox.md",
            "# 🎓 EXECUTIVE BRIEFING & DEEP STUDY GUIDE: This Paradox Splits Smart People 50/50: This Paradox Splits Smart People 50/50"
        )
        self.assertEqual(t3, "This Paradox Splits Smart People 50/50")

        # Spanish briefing prefix
        t4 = extract_clean_note_title(
            "apuntes_Fisica.md",
            "# 🎓 BRIEFING EJECUTIVO Y GUÍA DE ESTUDIO PROFUNDA: Termodinámica Estadística"
        )
        self.assertEqual(t4, "Termodinámica Estadística")

    def test_notes_endpoints_strictly_exclude_dnd_grimorios(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        out_dir = Path(self.temp_out_dir)

        # Place legitimate academic note
        academic_file = out_dir / "apuntes_calculo_avanzado.md"
        academic_file.write_text(
            "# 🎓 GUÍA DE ESTUDIO: Calculo Avanzado\n\n"
            "## 1. Integrales Triples y Coordenadas Cilíndricas\n"
            "El cálculo de integrales múltiples sobre regiones tridimensionales generales requiere la transformación de variables mediante el jacobiano del mapeo de coordenadas curvilíneas. "
            "En coordenadas cilíndricas y esféricas, las simetrías axiales o radiales simplifican notablemente el cálculo analítico de volúmenes, centros de masa e hipervolúmenes en espacios euclídeos continuos.\n\n"
            "## 2. Campos Conservativos y Teorema de la Divergencia\n"
            "Cuando el rotacional de un campo vectorial se anula idénticamente en una región simplemente conexa, el campo deriva de un potencial escalar y las integrales de línea son estrictamente independientes de la trayectoria elegida entre dos puntos de referencia coordenados.",
            encoding="utf-8",
        )

        # Place D&D Grimorio files in outputs/
        grimorio_file = out_dir / "Candlekeep_Grimorio.md"
        grimorio_file.write_text(
            "# 📜 Grimorio de Campaña: Candlekeep\n"
            "*Diario Vivo de Campaña &bull; Última Sesión: #1*\n\n"
            "## 🛡️ ZONA UNIVERSAL: Directorio Universal de Aventureros (PCs)\n"
            "| Personaje | Jugador | Especie / Raza | Clase | Subclase |\n"
            "| Markus Veyl | Roy | Humano | Guerrero | Battle Master |\n"
            "Lideró el rastreo nocturno de Atou en el bosque y absorbió el embate del dragón.",
            encoding="utf-8",
        )

        grimorio_2 = out_dir / "Critical_Role_4_Grimorio.md"
        grimorio_2.write_text(
            "# 📜 Grimorio de Campaña: Critical Role 4\n"
            "*Diario Vivo de Campaña &bull; Última Sesión: #5*\n\n"
            "Detalles de la campaña de rol crítico.",
            encoding="utf-8",
        )

        # Query GET /api/notes and GET /api/academic-notes
        for endpoint in ["/api/notes", "/api/academic-notes"]:
            res = client.get(endpoint)
            self.assertEqual(res.status_code, 200)
            notes = res.json().get("notes", [])
            fnames = [n.get("filename") for n in notes]

            self.assertIn("apuntes_calculo_avanzado.md", fnames)
            self.assertNotIn("Candlekeep_Grimorio.md", fnames)
            self.assertNotIn("Critical_Role_4_Grimorio.md", fnames)

            for note in notes:
                self.assertNotIn("grimorio", note.get("filename", "").lower())
                self.assertNotIn("grimorio", note.get("title", "").lower())

        # Single note GET /api/notes/{filename} must return 404 for D&D Grimorio
        res_grim = client.get("/api/notes/Candlekeep_Grimorio.md")
        self.assertEqual(res_grim.status_code, 404)

        # Single note DELETE /api/notes/{filename} must be rejected for D&D Grimorio
        res_del = client.delete("/api/notes/Candlekeep_Grimorio.md")
        self.assertEqual(res_del.status_code, 400)

        # Download .docx endpoint must return 404 for D&D Grimorio
        res_dl = client.get("/api/notes/download/Candlekeep_Grimorio.docx")
        self.assertEqual(res_dl.status_code, 404)

    @patch("src.api.server.trigger_drive_sync_background")
    @patch("src.api.server.process_session_for_campaign")
    @patch("src.api.server.transcribe_audio_pipeline")
    def test_upload_with_telemetry_roleplay_success(self, mock_transcribe, mock_process, mock_sync):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        mock_transcribe.return_value = {
            "text": "Ataquemos por la izquierda. De acuerdo.",
            "formatted_transcript": "[00:00:01 -> 00:00:03] [Gorg (StreamerA)]: Ataquemos por la izquierda.\n[00:00:04 -> 00:00:06] [Tu / Markus]: De acuerdo.",
            "segments": [
                {
                    "start": 1.0,
                    "end": 3.0,
                    "speaker": "[Gorg (StreamerA)]",
                    "text": "Ataquemos por la izquierda.",
                    "formatted_line": "[00:00:01 -> 00:00:03] [Gorg (StreamerA)]: Ataquemos por la izquierda.",
                },
                {
                    "start": 4.0,
                    "end": 6.0,
                    "speaker": "[Tu / Markus]",
                    "text": "De acuerdo.",
                    "formatted_line": "[00:00:04 -> 00:00:06] [Tu / Markus]: De acuerdo.",
                },
            ],
            "duration": 6.0,
            "language_code": "es",
            "engine_used": "groq",
        }

        mock_process.return_value = {
            "campaign_state": {"campaign_name": "Test Campaign", "sessions": []},
            "session_chapter": {"session_number": 2, "session_title": "La Cripta Olvidada"},
            "updated_quests": [{"name": "Buscar la reliquia", "status": "active"}],
            "updated_npcs": [{"name": "Gorg", "role": "Aliado"}],
            "detected_npc_names": ["Gorg"],
            "detected_party": [],
            "detected_pcs": [],
            "docx_filename": "sesion_2.docx",
            "md_filename": "sesion_2.md",
            "txt_filename": "sesion_2_transcripcion.txt",
            "file_path": str(Path(self.temp_out_dir) / "sesion_2.docx"),
            "chronicle": "# Crónica de la Sesión 2\n\nEl grupo asaltó la cripta.",
        }

        # Create dummy audio file
        dummy_wav = io.BytesIO(b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x02\x00\x80>\x00\x00\x00}\x00\x00\x04\x00\x10\x00data\x00\x00\x00\x00")

        telemetry_payload = {
            "version": "1.0",
            "events": [
                {"start": 1.0, "end": 3.0, "speaker": "StreamerA", "user_id": "999888"},
            ],
            "participants": [
                {"user_id": "999888", "username": "StreamerA", "display_name": "Gorg The Barbarian"},
            ],
        }
        dummy_events = io.BytesIO(json.dumps(telemetry_payload).encode("utf-8"))

        roster = [
            {"player_name": "StreamerA", "character_name": "Gorg", "role": "Bárbaro"},
            {"player_name": "Roy", "character_name": "Markus", "is_user_character": True},
        ]

        files = {
            "audio_file": ("test_stereo.wav", dummy_wav, "audio/wav"),
            "events_file": ("discord_events.json", dummy_events, "application/json"),
        }
        data = {
            "campaign_name": "Test Campaign",
            "session_number": "2",
            "roster_json": json.dumps(roster),
            "recording_mode": "roleplay",
            "target_language": "es",
            "engine": "groq",
        }
        headers = {
            "X-Gemini-Key": "dummy-gemini-key",
            "X-Groq-Key": "dummy-groq-key",
        }

        res = client.post("/api/sessions/upload-with-telemetry", files=files, data=data, headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        resp_json = res.json()

        self.assertEqual(resp_json["session_title"], "La Cripta Olvidada")
        self.assertEqual(resp_json["session_number"], 2)
        self.assertEqual(resp_json["telemetry_events_count"], 1)
        self.assertIn("Gorg (StreamerA)", resp_json["text"])
        self.assertEqual(resp_json["docx_filename"], "sesion_2.docx")

        # Verify transcribe_audio_pipeline was called with speaking_log and auto-matched roster
        self.assertTrue(mock_transcribe.called)
        call_kwargs = mock_transcribe.call_args.kwargs
        self.assertEqual(len(call_kwargs["speaking_log"]), 1)
        self.assertEqual(call_kwargs["speaking_log"][0]["user_id"], "999888")

        # Verify Gorg was auto-matched with discord_user_id 999888
        matched_roster = call_kwargs["roster"]
        gorg_item = next(r for r in matched_roster if r["character_name"] == "Gorg")
        self.assertEqual(gorg_item.get("discord_user_id"), "999888")

        # Verify process_session_for_campaign received the pre-tagged transcript
        self.assertTrue(mock_process.called)
        proc_kwargs = mock_process.call_args.kwargs
        self.assertIn("[Gorg (StreamerA)]", proc_kwargs["transcript_text"])

    @patch("src.api.server.GeminiTTRPGSummarizer")
    @patch("src.api.server.transcribe_audio_pipeline")
    def test_upload_with_telemetry_class_mode(self, mock_transcribe, mock_summarizer_cls):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        mock_transcribe.return_value = {
            "text": "Hoy veremos la primera ley de la termodinámica.",
            "formatted_transcript": "Hoy veremos la primera ley de la termodinámica.",
            "segments": [
                {"start": 0.0, "end": 4.0, "text": "Hoy veremos la primera ley de la termodinámica."}
            ],
            "duration": 4.0,
            "language_code": "es",
            "engine_used": "groq",
        }

        mock_summarizer = MagicMock()
        mock_summarizer.generate_academic_notes.return_value = (
            "# 🎓 GUÍA DE ESTUDIO: Física Termodinámica\n\n"
            "## 1. Resumen Ejecutivo y Conceptos Fundamentales\n"
            "La primera ley establece que la energía no se crea ni se destruye, solo se transforma.\n\n"
            "## 5. Tareas y Próximos Pasos\n"
            "- Resolver ejercicios del capítulo 4."
        )
        mock_summarizer_cls.return_value = mock_summarizer

        dummy_wav = io.BytesIO(b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00")
        files = {
            "audio_file": ("clase_fisica.wav", dummy_wav, "audio/wav"),
        }
        data = {
            "recording_mode": "class",
            "subject": "Física",
            "topic": "Termodinámica",
            "discord_events": json.dumps({"events": []}),
        }
        headers = {
            "X-Gemini-Key": "dummy-gemini-key",
            "X-Groq-Key": "dummy-groq-key",
        }

        res = client.post("/api/sessions/upload-with-telemetry", files=files, data=data, headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        resp_json = res.json()
        self.assertEqual(resp_json["recording_mode"], "class")
        self.assertEqual(resp_json["subject"], "Física")
        self.assertIn("Física", resp_json["md_filename"])
        self.assertTrue(len(resp_json.get("action_items", [])) > 0)

    def test_upload_with_telemetry_missing_audio(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)

        headers = {
            "X-Gemini-Key": "dummy-gemini-key",
            "X-Groq-Key": "dummy-groq-key",
        }
        res = client.post("/api/sessions/upload-with-telemetry", data={"campaign_name": "Test"}, headers=headers)
        self.assertEqual(res.status_code, 400)

    def test_shutdown_endpoint(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        # Test mode should return 200 without exiting process
        res = client.post("/api/shutdown")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("status", data)
        self.assertEqual(data["status"], "shutdown_simulated")

    def test_list_characters_endpoint(self):
        from fastapi.testclient import TestClient
        client = TestClient(app)
        with patch("src.api.server.CampaignManager") as mock_cm_cls:
            mock_cm = MagicMock()
            mock_cm_cls.return_value = mock_cm
            mock_cm.get_all_characters.return_value = [
                {
                    "character_name": "Markus Veyl",
                    "campaign_name": "Candlekeep 2.0",
                    "player_name": "Roy",
                    "is_user_character": True,
                    "has_backstory": True,
                    "backstory": "CLASE / ROL: Guardia...",
                }
            ]
            res = client.get("/api/characters")
            self.assertEqual(res.status_code, 200)
            chars = res.json()
            self.assertIsInstance(chars, list)
            self.assertEqual(len(chars), 1)
            self.assertEqual(chars[0]["character_name"], "Markus Veyl")
            self.assertTrue(chars[0]["is_user_character"])
            self.assertTrue(chars[0]["has_backstory"])

    def test_update_character_backstory_with_character_name(self):
        from fastapi.testclient import TestClient
        from unittest.mock import patch, MagicMock
        client = TestClient(app)

        with patch("src.api.server.CampaignManager") as mock_cm_cls, \
             patch("src.api.server.trigger_drive_sync_background"):
            mock_cm = MagicMock()
            mock_cm_cls.return_value = mock_cm
            mock_cm.set_character_backstory.return_value = {
                "user_character_backstory": "Test backstory",
                "roster": [{"character_name": "Valeros", "is_user_character": True}]
            }
            mock_cm.get_campaign_path.return_value = "dummy_path.json"

            payload = {
                "backstory": "Test backstory",
                "character_name": "Valeros"
            }
            res = client.put("/api/campaigns/TestCampaign/character-backstory", json=payload)
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["status"], "success")
            self.assertEqual(data["backstory"], "Test backstory")
            mock_cm.set_character_backstory.assert_called_once_with("TestCampaign", "Test backstory", character_name="Valeros", is_user_character=True)


if __name__ == "__main__":
    unittest.main()




