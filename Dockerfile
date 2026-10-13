# Stage 1: validate content and build the pygbag web bundle
FROM python:3.12-slim AS gamebuild
WORKDIR /src
COPY game/requirements.txt game/requirements.txt
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r game/requirements.txt -r backend/requirements.txt
COPY pygbag.ini pygbag.ini
COPY data data
COPY backend/app backend/app
COPY game game
RUN python data/validate.py && python game/build_web.py     # build venv has no black (build_web.py aborts otherwise)

# Stage 2: runtime
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production \
    DATA_DIR=/app/data GAME_BUILD_DIR=/app/game_web DATABASE_URL=sqlite:////app/var/bando.db
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m -u 10001 app && mkdir -p /app/var && chown app /app/var
COPY backend/app app
COPY backend/templates templates
COPY backend/static static
COPY data data
COPY --from=gamebuild /src/game/build/web game_web
USER app
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers --workers 1"]
