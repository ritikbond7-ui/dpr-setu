# DPR-Setu - Dockerfile. VERIFIED: GitHub Actions run #3
# (https://github.com/ritikbond7-ui/dpr-setu/actions/runs/48220848803,
# 2026-12-09) built this image from this Dockerfile, ran the test suite
# inside the container and passed a fixture smoke run (43 s; run artifact
# "dpr-setu-ci-logs").
# Expected use:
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
