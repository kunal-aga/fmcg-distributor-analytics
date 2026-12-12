"""
audio_transcriber.py — Azure OpenAI STT + Azure Blob audio persistence.

transcribe_audio()    — calls /audio/transcriptions API, returns transcript text
upload_audio_to_blob() — fire-and-forget upload; swallows all errors (non-critical)

Model is controlled by AZURE_OPENAI_STT_DEPLOYMENT env var (default: gpt-4o-mini-transcribe).
Swap to "whisper" for GA fallback, "gpt-4o-transcribe" for max accuracy.
"""

from __future__ import annotations

import io
import logging
import uuid
import wave
from datetime import datetime, timezone

import config

logger = logging.getLogger(__name__)

# Domain vocabulary seed — improves STT recognition of business-specific terms.
# app.py extends this at startup with base_product_name values and account_name_cleansed values from the DB
# (see load_stt_vocab() in app.py).  This static list is the fallback.
_STT_VOCAB_SEED = (
    # Showcase copy: the real list held the shop's top brands, bank and UPI accounts, and its key suppliers and
    # customers by name. These fictional entries keep its shape.
    "sales", "invoice", "stock", "HSN", "CTN",
    "ledger", "dispatch", "customer", "debit note", "credit note", "FY",
    "quarter", "Brand A", "Brand B", "Brand C", "Brand D", "Brand E",
    # Bank & Ledger Accounts
    "Bank 1", "Google Pay", "G Pay",
    # Key Suppliers
    "SUPPLIER A AGENCIES", "SUPPLIER B TRADERS",
    # Key Customers
    "CUSTOMER A PLATFORM", "CORNER STORE B",
    # Generic
    "account", "supplier", "vendor", "balance", "outstanding", "payment"
)

# MIME type → file extension mapping for the audio transcriptions API
_EXT_MAP = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "mp4",
    "audio/m4a": "mp4",
    "audio/flac": "flac",
}

# Magic bytes for detecting container formats from raw bytes
_FORMAT_MAGIC: list[tuple[int, bytes, str]] = [
    (0, b"\x1a\x45\xdf\xa3", "audio/webm"),   # WebM / Matroska EBML
    (0, b"RIFF", "audio/wav"),                  # WAV
    (0, b"OggS", "audio/ogg"),                  # OGG
    (0, b"fLaC", "audio/flac"),                 # FLAC
    (0, b"ID3", "audio/mpeg"),                  # MP3 with ID3 tag
    (0, b"\xff\xfb", "audio/mpeg"),             # MP3 frame sync
    (0, b"\xff\xf3", "audio/mpeg"),
    (0, b"\xff\xf2", "audio/mpeg"),
    (4, b"ftyp", "audio/mp4"),                  # MP4/M4A (offset 4)
]


def _detect_mime(audio_bytes: bytes) -> str | None:
    """Detect MIME type from magic bytes. Returns None if unknown (raw PCM)."""
    for offset, magic, mime in _FORMAT_MAGIC:
        if audio_bytes[offset: offset + len(magic)] == magic:
            return mime
    return None


def _pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    """Wrap raw signed 16-bit PCM bytes in a WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit = 2 bytes per sample
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str = "audio/webm",
    vocab_hint: list[str] | None = None,
    transcription_language: str = "hi",
) -> str:
    """Transcribe audio bytes using Azure OpenAI STT. Returns transcript text.

    Chainlit's push-to-talk captures audio via WebAudio API and sends raw PCM16
    chunks regardless of the reported mimeType. We detect the actual format from
    magic bytes; if unrecognised we treat it as PCM16 mono 24 kHz and wrap it in
    a WAV container before sending to Azure.

    Args:
        audio_bytes: Raw audio bytes (from Chainlit InputAudioChunk buffer).
        mime_type:   MIME type reported by the browser (informational only).
        vocab_hint:  List of domain-specific words/phrases (e.g. brand names from
                 the product master) to prime the STT model. Combined with
                 _STT_VOCAB_SEED. Truncated to fit the ~224-token prompt limit.
        transcription_language: BCP-47 language code hint for STT (e.g. "hi", "en").

    Returns:
        Transcript string. Empty string if the model returns nothing.
    """
    from openai import AzureOpenAI

    # Detect actual format; fall back to PCM→WAV conversion
    detected = _detect_mime(audio_bytes)
    if detected:
        actual_mime = detected
        audio_data = audio_bytes
        logger.debug("Audio format detected: %s (browser said: %s, size: %d B)",
                     actual_mime, mime_type, len(audio_bytes))
    else:
        logger.info("Audio format unknown (browser=%s, size=%d B) — treating as PCM16→WAV",
                    mime_type, len(audio_bytes))
        actual_mime = "audio/wav"
        audio_data = _pcm16_to_wav(audio_bytes)

    # Build STT prompt: static seed + dynamic brand names (capped at ~900 chars
    # to stay within the ~224-token limit of the transcriptions API).
    seed_str = ", ".join(_STT_VOCAB_SEED)
    if vocab_hint:
        extra = ", ".join(vocab_hint)
        combined = seed_str + ", " + extra
    else:
        combined = seed_str
    stt_prompt = combined[:900]  # hard cap — API silently truncates anyway

    # Strip codec parameters (e.g. "audio/webm;codecs=opus" → "audio/webm")
    clean_mime = actual_mime.split(";")[0].strip()
    ext = _EXT_MAP.get(clean_mime, "wav")

    client = AzureOpenAI(
        azure_endpoint=config.AZURE_OPENAI_ENDPOINT,
        api_key=config.AZURE_OPENAI_API_KEY,
        api_version=config.AZURE_OPENAI_API_VERSION,
    )

    result = client.audio.transcriptions.create(
        model=config.AZURE_OPENAI_STT_DEPLOYMENT,
        file=(f"audio.{ext}", io.BytesIO(audio_data), clean_mime),
        language=transcription_language,
        prompt=stt_prompt,
    )
    return result.text.strip()


def translate_to_english(text: str) -> str:
    """Translate a Hindi/Hinglish transcript to English using the agent's chat LLM.

    Uses OPENAI_BASE_URL + AZURE_OPENAI_API_KEY + LLM_MODEL (same as the agent) so there
    is no extra service or credential required. If the text is already English the
    model returns it unchanged.

    Returns:
        English translation. Falls back to the original text on any error.
    """
    from openai import OpenAI

    if not config.OPENAI_BASE_URL or not config.OPENAI_API_KEY:
        logger.warning("translate_to_english: OPENAI_BASE_URL/OPENAI_API_KEY not set — skipping translation")
        return text

    try:
        client = OpenAI(base_url=config.OPENAI_BASE_URL, api_key=config.OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=config.LLM_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You translate Hindi or Hinglish business queries to English. "
                        "Preserve proper nouns and business terms (CTN, HSN, invoice, "
                        "ledger, dispatch, debit note, credit note, FY, quarter) exactly as-is. "
                        "Output ONLY the English translation — no explanation, no quotes."
                    ),
                },
                {"role": "user", "content": text},
            ],
            temperature=0,
            max_completion_tokens=200,
        )
        return (response.choices[0].message.content or text).strip()
    except Exception:
        logger.warning("translate_to_english failed — using raw transcript", exc_info=True)
        return text


def upload_audio_to_blob(audio_bytes: bytes, blob_name: str | None = None) -> None:
    """Upload audio bytes to Azure Blob Storage. Non-blocking — swallows all errors.

    Args:
        audio_bytes: Raw audio bytes to store.
        blob_name:   Optional blob filename. Auto-generated timestamp+uuid if None.
    """
    conn_str = config.AZURE_BLOB_STORAGE_CONNECTION_STRING
    if not conn_str:
        return
    try:
        from azure.storage.blob import BlobServiceClient

        if blob_name is None:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            blob_name = f"{ts}_{uuid.uuid4().hex[:8]}.webm"

        client = BlobServiceClient.from_connection_string(conn_str)
        container = client.get_container_client(config.AZURE_BLOB_AUDIO_CONTAINER)
        container.upload_blob(name=blob_name, data=audio_bytes, overwrite=True)
        logger.debug("Audio uploaded to blob: %s", blob_name)
    except Exception:
        logger.debug("Audio blob upload failed (non-critical)", exc_info=True)


def synthesize_speech(text: str) -> bytes:
    """Synthesize speech from text using Azure OpenAI TTS. Returns MP3 bytes.

    Uses the same Azure OpenAI resource (AZURE_OPENAI_ENDPOINT + AZURE_OPENAI_API_KEY).
    Voice and deployment are controlled by AZURE_OPENAI_TTS_VOICE and
    AZURE_OPENAI_TTS_DEPLOYMENT env vars.

    Called from ui/app.py only when:
    - Voice Output is toggled On in Chat Settings
    - Response length ≤ 600 chars (table-heavy answers are skipped)

    Returns:
        MP3 bytes to be sent as a cl.Audio element.

    Raises:
        Exception on API failure — caller is responsible for swallowing.
    """
    from openai import AzureOpenAI

    client = AzureOpenAI(
        azure_endpoint=config.AZURE_OPENAI_ENDPOINT,
        api_key=config.AZURE_OPENAI_API_KEY,
        api_version=config.AZURE_OPENAI_API_VERSION,
    )
    response = client.audio.speech.create(
        model=config.AZURE_OPENAI_TTS_DEPLOYMENT,
        voice=config.AZURE_OPENAI_TTS_VOICE,  # type: ignore[arg-type]
        input=text,
        response_format="mp3",
    )
    return response.content
