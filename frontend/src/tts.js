/**
 * tts.js — TTS helper for Kirana VoiceDesk
 *
 * Calls the FastAPI /api/tts/synthesize endpoint and plays
 * the returned MP3 audio in the browser.
 */

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

/**
 * Synthesize and play speech via the backend TTS endpoint.
 *
 * @param {string} text      - Text to convert to speech.
 * @param {string} language  - BCP-47 language tag (default: "hi-IN").
 * @returns {Promise<HTMLAudioElement>} The playing audio element.
 */
export async function speak(text, language = "hi-IN") {
  const response = await fetch(`${API_BASE}/api/tts/synthesize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, language }),
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail ?? `TTS failed with status ${response.status}`);
  }

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);

  const audio = new Audio(url);
  audio.onended = () => URL.revokeObjectURL(url);
  audio.play();

  return audio;
}

/**
 * Transcribe an audio Blob using the backend STT endpoint.
 *
 * @param {Blob} audioBlob  - Raw audio data (webm / ogg / wav).
 * @returns {Promise<string>} Transcribed text.
 */
export async function transcribe(audioBlob) {
  const formData = new FormData();

  const extension = audioBlob.type.includes("mp4")
    ? "m4a"
    : audioBlob.type.includes("wav")
      ? "wav"
      : audioBlob.type.includes("ogg")
        ? "ogg"
        : "webm";

  formData.append("audio", audioBlob, `recording.${extension}`);

  const response = await fetch(`${API_BASE}/api/voice/transcribe`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(
      err.detail ?? `Transcription failed with status ${response.status}`
    );
  }

  const data = await response.json();
  return data.transcript ?? "";
}

/**
 * Send an audio Blob for a full voice order-preview cycle
 * (STT → parse → TTS).
 *
 * @param {Blob} audioBlob - Raw audio data.
 * @returns {Promise<Object>} Full order-preview response from the backend.
 */

export async function voiceOrderPreview(audioBlob, sessionId) {
  const formData = new FormData();

  formData.append("audio", audioBlob, "recording.webm");
  formData.append("session_id", sessionId);

  const response = await fetch(`${API_BASE}/api/voice/order-preview`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(
      err.detail ?? `Voice order preview failed with status ${response.status}`
    );
  }

  return response.json();
}
