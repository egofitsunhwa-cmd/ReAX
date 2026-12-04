# ReAx 배포 이미지: 화면(Next.js)과 백엔드(FastAPI)를 한 컨테이너에 담는다.
# 외부에는 화면 포트($PORT)만 열고, 백엔드는 컨테이너 안(127.0.0.1:8000)에서만 받는다.
FROM node:22-bookworm-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.13-slim-bookworm
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app
COPY backend/requirements.txt backend/requirements-b.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt -r backend/requirements-b.txt
COPY ai/ ai/
COPY backend/ backend/
COPY data/ data/
COPY scripts/ scripts/
COPY --from=web /app/frontend/ frontend/
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PYTHONUNBUFFERED=1 PORT=3000
RUN useradd --create-home reax && chown -R reax /app/frontend/.next data
USER reax
EXPOSE 3000
CMD ["bash", "scripts/start_server.sh"]
