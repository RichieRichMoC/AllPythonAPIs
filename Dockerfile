FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COQUI_TOS_AGREED=1 \
    HF_HUB_DISABLE_XET=1 \
    VOICE_CLONE_MODEL=tts_models/multilingual/multi-dataset/your_tts \
    PORT=8005

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    nginx \
    && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled/default

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.2.0" "torchaudio>=2.2.0" && \
    pip install --no-cache-dir -r requirements.txt

# Pre-download YourTTS model into the image so container cold starts are fast
RUN python -c "from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/your_tts')"

COPY app.py streamlit_app.py start.sh ./
RUN sed -i 's/\r$//' /app/start.sh && chmod +x /app/start.sh

EXPOSE 8005
CMD ["./start.sh"]
