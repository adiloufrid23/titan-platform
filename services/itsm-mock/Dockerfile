ARG PYTHON_IMAGE=docker.io/library/python:3.12-slim
FROM ${PYTHON_IMAGE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --uid 10001 --gid 0 --no-create-home titan
WORKDIR /app
COPY --chown=10001:0 itsm ./itsm
USER 10001
EXPOSE 8090
HEALTHCHECK --interval=10s --timeout=3s CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8090), 2).close()"]
CMD ["python", "-m", "itsm.main"]
