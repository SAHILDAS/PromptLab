FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PROMPTLAB_DATABASE_URL=sqlite:////data/promptlab.db
WORKDIR /app

COPY backend/requirements.txt backend/constraints.txt ./backend/
RUN pip install --no-cache-dir --timeout 60 -c backend/constraints.txt -r backend/requirements.txt \
    && groupadd --gid 10001 promptlab \
    && useradd --uid 10001 --gid promptlab --no-create-home --shell /usr/sbin/nologin promptlab \
    && install -d -o promptlab -g promptlab /data

COPY backend/app ./backend/app
COPY backend/alembic.ini ./backend/
COPY backend/alembic ./backend/alembic
COPY datasets ./datasets

USER promptlab
EXPOSE 8000
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000"]
