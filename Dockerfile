# Google Maps Scraper — GUI deployment image
# Build:  docker build -t gmaps-scraper .
# Run:    docker run -p 8501:8501 gmaps-scraper
# Open:   http://localhost:8501

FROM mcr.microsoft.com/playwright/python:v1.48.0-jammy

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Browser binaries are already included in the base image, but this is a
# harmless no-op safety net in case the base image version drifts.
RUN playwright install chromium

COPY . .

EXPOSE 8501

HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health || exit 1

ENTRYPOINT ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
