#Dockerfile for the CSOAggregator.py script

#Steps to Execute: 
#1. Build the Docker image (docker build --platform linux/amd64 -t cso-aggregator .)
#2. Run the Docker container (docker run cso-aggregator)

#If using Google Cloud Run, make sure to Tag and push the image to Google Cloud. There, you can create a Cloud Run service and deploy the image.
#Ex. docker tag cso-aggregator gcr.io/xcc-473/cso-aggregator:latest
#Ex. docker push gcr.io/xcc-473/cso-aggregator:latest

#Note: To run the CSOAggregator.py script, one must have a service account JSON file with access to the Google Sheet.
#If the JSON files is lost, simply create a new GCP service account, generate a new JSON file, and replace the existing one in the Dockerfile.

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY CSOAggregator.py .
COPY PATH_TO_YOUR_SERVICE_ACCOUNT_JSON_FILE.json .
CMD ["python", "CSOAggregator.py"]

