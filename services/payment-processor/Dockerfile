# syntax=docker/dockerfile:1
ARG PYTHON_IMAGE=docker.io/library/python:3.12-slim
FROM ${PYTHON_IMAGE} AS build
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM ${PYTHON_IMAGE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# UID arbitraire + groupe 0 : compatible avec le SCC restricted-v2 d'OpenShift.
RUN useradd --uid 10001 --gid 0 --no-create-home titan
COPY --from=build /install /usr/local
WORKDIR /app
COPY --chown=10001:0 processor ./processor
USER 10001
EXPOSE 9100
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:9100/metrics', timeout=2)"]
CMD ["python", "-m", "processor.main"]
