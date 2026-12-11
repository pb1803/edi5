FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/ ./
RUN npm install && npm run build
FROM python:3.11-slim
WORKDIR /app
COPY requirements*.txt ./
ARG WITH_CODEBERT=0
RUN pip install --no-cache-dir -r requirements.txt && if [ "$WITH_CODEBERT" = 1 ]; then pip install --no-cache-dir -r requirements-model.txt --extra-index-url https://download.pytorch.org/whl/cpu; fi
COPY src ./src
# Build-time release gate: verify architecture extraction before replacing live service.
COPY tests/test_system_architecture.py /tmp/test_system_architecture.py
RUN PYTHONPATH=/app python -m pytest -q /tmp/test_system_architecture.py && rm -f /tmp/test_system_architecture.py
COPY api ./api
COPY docs ./docs
COPY demo-models ./demo-models
ENV PREFLIGHT_ARTIFACT_DIR=/app/demo-models PREFLIGHT_ENABLE_LLM=0 PREFLIGHT_PUBLIC_DEMO=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
COPY frontend ./frontend
COPY --from=frontend /build/dist ./frontend/dist
RUN useradd --create-home preflight && chown -R preflight:preflight /app
USER preflight
EXPOSE 8000
CMD ["sh","-c","exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
