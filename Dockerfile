FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COQUI_TOS_AGREED=1 \
    HF_HUB_DISABLE_XET=1 \
    VOICE_CLONE_MODEL=tts_models/multilingual/multi-dataset/your_tts \
    HOME=/home/user \
    TTS_HOME=/home/user/.local/share/tts \
    XDG_CACHE_HOME=/home/user/.cache \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    nginx \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 user

WORKDIR /app
COPY requirements.txt requirements-local.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.2.0" "torchaudio>=2.2.0" && \
    pip install --no-cache-dir -r requirements-local.txt

# Pre-download YourTTS model into /home/user so Hugging Face Spaces (UID 1000) cold starts are fast
RUN mkdir -p /home/user/.local/share/tts /home/user/.cache && \
    python -c "from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/your_tts')" && \
    chown -R 1000:1000 /home/user /app

COPY --chown=1000:1000 app.py streamlit_app.py start.sh ./
RUN sed -i 's/\r$//' /app/start.sh && chmod +x /app/start.sh

USER 1000
EXPOSE 7860
CMD ["./start.sh"]
