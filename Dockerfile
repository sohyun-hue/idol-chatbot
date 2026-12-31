FROM python:3.12-slim

WORKDIR /srv/idol
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/srv/idol/.venv/bin:$PATH" DB_DIR=/srv/idol/db PHOTO_DIR=/srv/idol/photos

RUN pip install --no-cache-dir uv==0.13.12
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY app/ ./app/
COPY data/ ./data/
RUN useradd --create-home --uid 10001 idol && mkdir -p /srv/idol/db /srv/idol/photos && chown -R idol:idol /srv/idol/db /srv/idol/photos
USER idol
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
