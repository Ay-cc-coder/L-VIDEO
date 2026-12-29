FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai \
    PUID=1000 \
    PGID=1000 \
    VIDEO_GID=44 \
    RENDER_GID=105

# Debian bookworm 的 ffmpeg 包含 VAAPI / QSV / CUDA 硬件加速、
# h264_nvenc / h264_vaapi / h264_qsv 与 libbluray；具体可用性由设备权限决定。
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates \
        ffmpeg \
        gosu \
        libbluray2 \
        i965-va-driver \
        intel-media-va-driver \
        mesa-va-drivers \
        passwd \
        poppler-utils \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY server.py /app/server.py
COPY static /app/static
COPY docker-entrypoint.sh /usr/local/bin/lvideo-entrypoint

RUN chmod +x /usr/local/bin/lvideo-entrypoint \
    && mkdir -p /config /library

EXPOSE 18888
VOLUME ["/config"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:18888/api/health', timeout=3)" || exit 1

ENTRYPOINT ["/usr/local/bin/lvideo-entrypoint"]
CMD ["python3", "server.py", "--root", "/library", "--cache-dir", "/config", "--host", "0.0.0.0", "--port", "18888"]
