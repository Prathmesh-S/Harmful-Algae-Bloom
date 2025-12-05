#Dockerfile for the HAB aggregation scripts

#Steps to Execute:
#1. Build the Docker image (docker build --platform linux/amd64 -t hab-aggregator .)
#2. Run the Docker container (docker run hab-aggregator)

#If using Google Cloud Run, make sure to Tag and push the image to Google Cloud. There, you can create a Cloud Run service and deploy the image.
#Ex. docker tag hab-aggregator gcr.io/xcc-473/hab-aggregator:latest
#Ex. docker push gcr.io/xcc-473/hab-aggregator:latest

#Note: To run the HAB aggregation scripts, one must have a service account JSON file with access to the Google Sheet that the script updates. 
#If the JSON file is lost, simply create a new GCP service account, share the Google Sheet with the service account, generate a new JSON file, and replace the path in the Dockerfile.

#You will also require a Google Geocode API key. You can get one by creating a new project in the Google Cloud Console, enabling the Geocoding API, and creating a new API key.

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install --with-deps chromium
COPY HABOrchestrator.py .
COPY StateScraper.py .
COPY HAB_States/ ./HAB_States/
COPY PATH_TO_YOUR_SERVICE_ACCOUNT_JSON_FILE.json .
ENV GOOGLE_GEOCODE_API_KEY=YOUR_API_KEY_HERE
CMD ["python", "HABOrchestrator.py"]