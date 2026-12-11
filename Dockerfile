FROM python:3.11-slim
WORKDIR /opt/prefetchgate
COPY src/ src/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/prefetchgate/src
USER 65534:65534
CMD ["python", "-m", "prefetchgate", "--db", "/tmp/prefetchgate.sqlite", "serve", "--host", "0.0.0.0", "--port", "23461"]
