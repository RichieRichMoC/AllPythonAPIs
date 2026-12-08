#!/usr/bin/env sh
set -eu

PUBLIC_PORT="${PORT:-7860}"
API_PORT="8006"
UI_PORT="8501"

export VOICE_API_URL="http://127.0.0.1:${API_PORT}"

mkdir -p /tmp/nginx_client_body /tmp/nginx_proxy /tmp/nginx_fastcgi /tmp/nginx_uwsgi /tmp/nginx_scgi

cat > /tmp/nginx.conf <<EOF
worker_processes 1;
pid /tmp/nginx.pid;
error_log /tmp/nginx_error.log warn;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    access_log /tmp/nginx_access.log;

    client_body_temp_path /tmp/nginx_client_body;
    proxy_temp_path /tmp/nginx_proxy;
    fastcgi_temp_path /tmp/nginx_fastcgi;
    uwsgi_temp_path /tmp/nginx_uwsgi;
    scgi_temp_path /tmp/nginx_scgi;

    server {
        listen 0.0.0.0:${PUBLIC_PORT};
        server_name _;

        client_max_body_size 50M;
        proxy_connect_timeout 30s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;

        location = / {
            return 302 /ui/;
        }

        location /ui {
            proxy_pass http://127.0.0.1:${UI_PORT};
            proxy_http_version 1.1;
            proxy_set_header Upgrade \$http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host \$http_host;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
            proxy_read_timeout 86400;
        }

        location / {
            proxy_pass http://127.0.0.1:${API_PORT};
            proxy_http_version 1.1;
            proxy_set_header Host \$http_host;
            proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto \$scheme;
        }
    }
}
EOF

uvicorn app:app --host 127.0.0.1 --port "${API_PORT}" &
UVICORN_PID=$!

streamlit run streamlit_app.py \
    --server.address 127.0.0.1 \
    --server.port "${UI_PORT}" \
    --server.baseUrlPath /ui \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false &
STREAMLIT_PID=$!

cleanup() {
    kill "${UVICORN_PID}" "${STREAMLIT_PID}" 2>/dev/null || true
}
trap cleanup INT TERM

nginx -c /tmp/nginx.conf -g "daemon off;" &
NGINX_PID=$!

while kill -0 "${UVICORN_PID}" 2>/dev/null && kill -0 "${STREAMLIT_PID}" 2>/dev/null && kill -0 "${NGINX_PID}" 2>/dev/null; do
    sleep 2
done

cleanup
kill "${NGINX_PID}" 2>/dev/null || true
exit 1
