
# HoneyChain chatbot service
# POST /api/chatbot, POST /api/audio, GET /health

import base64
import json
import os
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer

from ai.audio_service import predict_queen_status

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)

from agent import ask
from memory import (
    initialize_memory,
    save_message,
    get_recent_messages,
    save_audio_prediction,
    get_latest_audio_prediction,
)


initialize_memory()

HOST = os.getenv("CHATBOT_HOST", "127.0.0.1")
PORT = int(os.getenv("CHATBOT_PORT", "5001"))

ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
}

MAX_MESSAGE = 500
MAX_BODY = 20000
MAX_AUDIO_BODY = 15_000_000
MAX_AUDIO_FILE = 10_000_000
LANGUAGES = {"en", "hi", "mr"}


def clean_history(raw):
    out = []

    if isinstance(raw, list):
        for item in raw[-6:]:
            if (
                isinstance(item, dict)
                and item.get("role") in ("user", "assistant")
                and isinstance(item.get("content"), str)
            ):
                out.append({
                    "role": item["role"],
                    "content": item["content"][: MAX_MESSAGE * 2],
                })

    return out


class Handler(BaseHTTPRequestHandler):

    def _cors(self):
        origin = self.headers.get("Origin")

        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _send(self, status, payload):
        body = json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8")

        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header(
            "Access-Control-Allow-Methods",
            "POST, GET, OPTIONS"
        )
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type"
        )
        self.end_headers()

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ok"})

        if self.path.startswith("/api/history"):
            from urllib.parse import urlparse, parse_qs

            query = parse_qs(urlparse(self.path).query)
            session_id = query.get("session_id", [""])[0].strip()

            if not session_id:
                return self._send(400, {
                    "error": "Valid session_id is required"
                })

            session_id = session_id[:100]

            try:
               history = get_recent_messages(session_id, limit=50)
               return self._send(200, {
                "messages": history
            })

            except Exception as e:
                print("history error:", repr(e))
                return self._send(500, {
                   "error": "Could not load chat history"
            })

        return self._send(404, {"error": "Not found"})


    def handle_audio(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)

            if length <= 0 or length > MAX_AUDIO_BODY:
                return self._send(413, {
                    "error": "Audio request must be under 15 MB"
                })

            data = json.loads(
                self.rfile.read(length).decode("utf-8")
            )

            if not isinstance(data, dict):
                return self._send(400, {
                    "error": "Body must be a JSON object"
                })

            audio_b64 = data.get("audio")

            if not isinstance(audio_b64, str) or not audio_b64:
                return self._send(400, {
                    "error": "Audio data is required"
                })

            audio_bytes = base64.b64decode(
                audio_b64,
                validate=True
            )

            if len(audio_bytes) > MAX_AUDIO_FILE:
                return self._send(413, {
                    "error": "Audio file must be under 10 MB"
                })

            temp_path = None

            try:
                with tempfile.NamedTemporaryFile(
                    suffix=".wav",
                    delete=False
                ) as temp:
                    temp.write(audio_bytes)
                    temp_path = temp.name

                result = predict_queen_status(temp_path)

                session_id = data.get("session_id")

                if not isinstance(session_id, str) or not session_id.strip():
                    return self._send(400, {
                        "error": "Valid session_id is required for audio memory"
                    })

                file_name = data.get("file_name", "hive_audio.wav")

                if not isinstance(file_name, str):
                    file_name = "hive_audio.wav"

                file_name = os.path.basename(file_name)[:255]

                save_audio_prediction(
                    session_id.strip()[:100],
                    file_name,
                    result
                )

                return self._send(200, {
                    "prediction": result
                })

            finally:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)

        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return self._send(400, {
                "error": "Invalid audio request"
            })

        except Exception as e:
            print("audio prediction error:", repr(e))
            return self._send(400, {
                "error": "Could not process audio. Please upload a valid WAV file."
            })

    def do_POST(self):

        if self.path == "/api/audio":
            return self.handle_audio()

        if self.path != "/api/chatbot":
            return self._send(404, {"error": "Not found"})

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0

        if length <= 0:
            return self._send(400, {"error": "Empty request"})

        if length > MAX_BODY:
            return self._send(413, {"error": "Request too large"})

        try:
            data = json.loads(
                self.rfile.read(length).decode("utf-8")
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send(400, {
                "error": "Body must be valid JSON"
            })

        if not isinstance(data, dict):
            return self._send(400, {
                "error": "Body must be a JSON object"
            })

        message = data.get("message")

        if not isinstance(message, str) or not message.strip():
            return self._send(400, {
                "error": "message is required"
            })

        message = message.strip()

        if len(message) > MAX_MESSAGE:
            return self._send(400, {
                "error": f"message must be at most {MAX_MESSAGE} characters"
            })

        language = data.get("language")

        if language not in LANGUAGES:
            language = None

        session_id = data.get("session_id")

        if not isinstance(session_id, str) or not session_id.strip():
            return self._send(400, {
                "error": "Valid session_id is required"
            })

        session_id = session_id.strip()[:100]

        try:
            save_message(session_id, "user", message)

            history = get_recent_messages(
                session_id,
                limit=50
            )
            history = history[:-1]
            print("DEBUG AUDIO_RESULT:", data.get("audio_result"))

            audio_memory = get_latest_audio_prediction(session_id)
            print("DEBUG SAVED AUDIO MEMORY:", audio_memory)
            audio_result = data.get("audio_result")

            if not isinstance(audio_result, dict) and audio_memory:
                audio_result = audio_memory.get("prediction")

            agent_message = message

            audio_followup_terms = (
                "audio", "queen", "prediction", "confidence",
                "recording", "sound", "hive status"
            )

            if (
                isinstance(audio_result, dict)
                and any(term in message.lower() for term in audio_followup_terms)
            ):
                queen_status = audio_result.get("queen_status")
                confidence = audio_result.get("confidence")

                if (
                    isinstance(queen_status, str)
                    and isinstance(confidence, (int, float))
                    and not isinstance(confidence, bool)
                ):
                    confidence = max(0.0, min(1.0, float(confidence)))

                    audio_context = (
                        "Latest saved hive audio model prediction "
                        "(uncertain; not a confirmed diagnosis):\n"
                        f"Queen status: {queen_status}\n"
                        f"Confidence: {confidence * 100:.0f}%\n"
                        "Explain the prediction cautiously. Suggest physical hive checks. "
                        "Never present an uncertain model prediction as confirmed fact.\n\n"
                    )

                    agent_message = audio_context + "User's question: " + message
                if (
                    isinstance(queen_status, str)
                    and isinstance(confidence, (int, float))
                    and not isinstance(confidence, bool)
                ):
                    confidence = max(0.0, min(1.0, float(confidence)))

                    audio_context = (
                        "Latest hive audio model prediction "
                        "(uncertain; not a confirmed diagnosis):\n"
                        f"Queen status: {queen_status}\n"
                        f"Confidence: {confidence * 100:.0f}%\n"
                        "Treat this as uncertain model output, not a fact. "
                        "Explain the limitations and suggest physical hive checks.\n\n"
                    )

                    agent_message = audio_context + "User's question: " + message

            r = ask(agent_message, language, history)

            save_message(
                session_id,
                "assistant",
                r["answer"]
            )

        except Exception as e:
            print("chatbot error:", repr(e))
            return self._send(500, {
                "error": "The helper had a problem. Please try again."
            })

        return self._send(200, {
            "answer": r["answer"],
            "toolsUsed": r["tools_used"],
            "searchedPages": r["pages"],
            "degraded": bool(r.get("error")),
        })


if __name__ == "__main__":
    print(
        f"Chatbot service on http://{HOST}:{PORT} "
        "(POST /api/chatbot, POST /api/audio, GET /health)"
    )

    HTTPServer((HOST, PORT), Handler).serve_forever()
