import { useEffect, useRef, useState } from "react";

const AUDIO_URL = "http://127.0.0.1:5001/api/audio";

// Change this one line when the Spring Boot backend takes over.
const CHATBOT_URL = "http://127.0.0.1:5001/api/chatbot";

const LANGUAGES = [
  { code: "", label: "Auto" },
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "mr", label: "मराठी" },
];

export default function Chatbot() {
  const [audioLoading, setAudioLoading] = useState(false);
  const [audioResult, setAudioResult] = useState(null);
  const [audioError, setAudioError] = useState("");

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [language, setLanguage] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const endRef = useRef(null);

  const [sessionId] = useState(() => {
    let id = localStorage.getItem("honeychain_session_id");

    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem("honeychain_session_id", id);
    }

    return id;
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);


  useEffect(() => {
  async function loadHistory() {
    try {
      const response = await fetch(
        `http://127.0.0.1:5001/api/history?session_id=${encodeURIComponent(sessionId)}`
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || "Could not load chat history.");
      }

      if (Array.isArray(data.messages)) {
        setMessages(data.messages);
      }
    } catch (error) {
      console.error("Chat history loading failed:", error);
    }
  }

  loadHistory();
}, [sessionId]);


  // WAV audio upload and queen-status prediction
  async function uploadAudio(event) {
    const file = event.target.files?.[0];
    if (!file) return;

    if (
      !file.name.toLowerCase().endsWith(".wav") ||
      file.size > 10_000_000
    ) {
      setAudioError("Please select a WAV file under 10 MB.");
      return;
    }

    setAudioLoading(true);
    setAudioError("");
    setAudioResult(null);

    try {
      const base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();

        reader.onload = () => {
          if (typeof reader.result !== "string") {
            reject(new Error("Could not read audio file."));
            return;
          }

          resolve(reader.result.split(",")[1]);
        };

        reader.onerror = () => {
          reject(new Error("Could not read audio file."));
        };

        reader.readAsDataURL(file);
      });

      const response = await fetch(AUDIO_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
        audio: base64,
        session_id: sessionId,
        file_name: file.name,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || "Audio upload failed.");
      }

     const prediction = data.prediction;

     setAudioResult(prediction);

setMessages((m) => [
  ...m,
  {
    role: "user",
    content: `🎙️ Hive audio uploaded: ${file.name}`,
  },
  {
    role: "assistant",
    content:
      `Audio analysis complete.\n\n` +
      `Queen status: ${prediction.queen_status}\n` +
      `Confidence: ${Math.round(prediction.confidence * 100)}%` +
      (prediction.confidence < 0.6
        ? "\n\n⚠️ Confidence is low. Please verify this result with a hive inspection."
        : ""),
  },
]);


    } catch (error) {
      setAudioError(error.message || "Audio upload failed.");
    } finally {
      setAudioLoading(false);
      event.target.value = "";
    }
  }

  // Chatbot message sending
  async function send() {
    const text = input.trim();

    if (!text || loading) return;

    setError("");

    const history = messages.map(({ role, content }) => ({
      role,
      content,
    }));

    setMessages((m) => [
      ...m,
      { role: "user", content: text },
    ]);

    setInput("");
    setLoading(true);

    try {
      const res = await fetch(CHATBOT_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message: text,
          audio_result: audioResult,
          language: language || null,
          history,
          session_id: sessionId,
        }),
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.error || "Something went wrong");
      }

      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          content: data.answer,
          pages: data.searchedPages,
          degraded: data.degraded,
        },
      ]);
    } catch (e) {
      setError(
        e instanceof TypeError
          ? "Cannot reach the helper service. Is server.py running?"
          : e.message
      );
    } finally {
      setLoading(false);
    }
  }

  const bubble = (role) => ({
    alignSelf: role === "user" ? "flex-end" : "flex-start",
    background: role === "user" ? "#fff3c4" : "#f1f1f1",
    color: "#222",
    padding: "8px 12px",
    borderRadius: 12,
    maxWidth: "85%",
    whiteSpace: "pre-wrap",
  });

  return (
    <div
      style={{
        maxWidth: 480,
        border: "1px solid #ddd",
        borderRadius: 12,
        padding: 12,
        fontFamily: "system-ui, sans-serif",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 8,
        }}
      >
        <strong>Training helper</strong>

        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          aria-label="Language"
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </select>
      </div>

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 8,
          minHeight: 200,
          maxHeight: 360,
          overflowY: "auto",
        }}
      >
        {messages.length === 0 && (
          <p style={{ color: "#666", fontSize: 14 }}>
            Ask about the KVIC Honey Mission: who can join, the
            training, tool kits, support. You can also ask about your hive.
          </p>
        )}

        {messages.map((m, i) => (
          <div key={i} style={bubble(m.role)}>
            {m.content}

            {m.role === "assistant" && m.degraded && (
              <div
                style={{
                  fontSize: 12,
                  color: "#8a6d00",
                  marginTop: 4,
                }}
              >
                The AI helper was busy, so this is plain search.
              </div>
            )}

            {m.role === "assistant" &&
              m.pages &&
              m.pages.length > 0 && (
                <div
                  style={{
                    fontSize: 12,
                    color: "#666",
                    marginTop: 4,
                  }}
                >
                  Pages searched: {m.pages.join(", ")}
                </div>
              )}
          </div>
        ))}

        {loading && (
          <div style={bubble("assistant")}>
            Thinking…
          </div>
        )}

        <div ref={endRef} />
      </div>

      {error && (
        <p style={{ color: "#b3261e", fontSize: 14 }}>
          {error}
        </p>
      )}

      <div
        style={{
          display: "flex",
          gap: 8,
          marginTop: 8,
        }}
      >
        <input
          style={{ flex: 1, padding: 8 }}
          value={input}
          maxLength={500}
          placeholder="Type your question"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
        />

        <button
          onClick={send}
          disabled={loading || !input.trim()}
        >
          Send
        </button>
      </div>

      {/* WAV audio upload */}
      <label style={{ cursor: "pointer", marginTop: 8 }}>
        {audioLoading
          ? "Analysing audio..."
          : "🎙️ Upload hive audio"}

        <input
          type="file"
          accept=".wav,audio/wav"
          onChange={uploadAudio}
          disabled={audioLoading}
          hidden
        />
      </label>

      {audioError && (
        <p style={{ color: "#b3261e", fontSize: 14 }}>
          {audioError}
        </p>
      )}

      

      <p
        style={{
          fontSize: 12,
          color: "#666",
          marginTop: 8,
        }}
      >
        Answers come only from the KVIC Honey Mission manual.
        This is a prototype using simulated hive data. It does
        not test honey and gives no medical advice.
      </p>
    </div>
  );
}