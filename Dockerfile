FROM python:3.15-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Create the database on the volume the first time, then start the server
CMD python -c "import os, sqlite3; p = os.environ['DATABASE']; os.path.exists(p) or sqlite3.connect(p).executescript(open('schema.sql').read())" \
    && gunicorn --bind 0.0.0.0:8080 --workers 2 --timeout 120 app:app
