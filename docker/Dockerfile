# DPR-Setu - Dockerfile (proposal). UNTESTED: no Docker engine was
# available in the development environment, so this image has NOT been built.
# Expected use once tested:
#   docker build -f docker/Dockerfile -t dpr-setu .
#   docker run --rm -v "$PWD/package:/data:ro" -v "$PWD/out:/out" dpr-setu
# It runs the checker (dpr-setu/run.py) on a mounted DPR package; the
# checker itself writes findings.json, the report and dashboard.html
# into the output directory.
FROM python:3.12-slim
WORKDIR /app
COPY dpr-setu/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY dpr-setu/ ./dpr-setu/
ENTRYPOINT ["python3", "dpr-setu/run.py", "--data", "/data", "--out", "/out"]
