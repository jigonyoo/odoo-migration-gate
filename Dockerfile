FROM python:3.11-slim

WORKDIR /app

# No runtime dependencies -- requirements.txt only pulls in pytest, and only
# because the image also runs the test suite. The gate itself is stdlib only.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The gate never makes a network call. docker-compose.yml pins this with
# network_mode: none; this ENV is just a documented breadcrumb for anyone
# running the image directly with `docker run`.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

CMD ["python3", "run_demo.py"]
