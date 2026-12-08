# DPR-Setu - Dockerfile (proposal). UNTESTED: no Docker engine was
# available in the development environment, so this image has NOT been built.
# Expected use once tested:
#   docker build -f docker/Dockerfile -t dpr-setu .
#   docker run --rm -v "$PWD/package:/data:ro" -v "$PWD/out:/out" dpr-setu
# It runs the checker (dpr-setu/run.py) on a mounted DPR package, then
# regenerates the dashboard from the resulting findings.json.
FROM python:3.12-slim
WORKDIR /app
COPY dpr-setu/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY dpr-setu/ ./dpr-setu/
COPY round5/ws-e/build_dashboard_v5.py ./build_dashboard_v5.py
ENTRYPOINT ["sh", "-c", "python3 dpr-setu/run.py --data /data --out /out && python3 build_dashboard_v5.py --findings /out/findings.json --out /out/dashboard.html"]
