FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY application/*.py ./application/
COPY application/templates/*.html ./application/templates/
COPY application/static/*.js ./application/static/
COPY config.py wsgi.py ./
USER 10001:10001
EXPOSE 5000
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "2", "--error-logfile", "-", "wsgi:app"]
