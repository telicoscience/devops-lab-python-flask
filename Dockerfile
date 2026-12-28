FROM python:3.12-slim

EXPOSE 5000

WORKDIR /app

COPY requirements.txt .

RUN pip install -r requirements.txt

COPY wsgi.py . config.py . application application/ ./


CMD [ "python", "wsgi.py" ]