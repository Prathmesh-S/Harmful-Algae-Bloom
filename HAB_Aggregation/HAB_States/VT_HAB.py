import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class VTScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.healthvermont.gov/environment/tracking/cyanobacteria-blue-green-algae-tracker"
        self.api_endpoint = "https://maps.healthvermont.gov/arcgis/rest/services/VDH/EnvHealthCyanobacteria_View/MapServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Query all bloom reports
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "OBJECTID,ReportDate,Waterbody,Municipality,SiteName,Status_Web,Lat,Long",
                "returnGeometry": "false"
            }

            response = requests.get(self.api_endpoint, params=params)
            response.raise_for_status()
            data = response.json()

            if "features" not in data:
                logger.error(f"---> Unexpected API response format")
                return pd.DataFrame()

            features = data.get("features", [])

            records = []
            for feature in features:
                attrs = feature.get("attributes", {})

                # Format the report date
                bloom_date = None
                if attrs.get("ReportDate"):
                    try:
                        # Convert timestamp to date string
                        bloom_date = datetime.fromtimestamp(attrs["ReportDate"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Map status to category name (similar to NH structure)
                status = attrs.get("Status_Web", "")
                if status == "High Alert":
                    category = "Bloom Reported"  # Convert to Bloom Reported
                elif status == "Low Alert":
                    category = "Bloom Reported"  # Convert to Bloom Reported
                elif status == "Generally Safe":
                    category = "Generally Safe"  # Will be filtered out later
                else:
                    category = "Bloom Reported"

                record = {
                    "Waterbody_Name": attrs.get("SiteName", attrs.get("Waterbody", "Unknown")),
                    "Category": category,
                    "Bloom_Date": bloom_date,
                    "longitude": attrs.get("Long"),
                    "latitude": attrs.get("Lat"),
                    "State": self.state,
                    "Source": self.source
                }
                records.append(record)

            df = pd.DataFrame(records)

            # Filter out "Generally Safe" records - only keep actual blooms
            if not df.empty:
                df = df[df["Category"] != "Generally Safe"]

                # Standardize and process the data
                df = self.standardize_data(df)

                if not df.empty:
                    # Log the actual number of unique HAB records after processing
                    logger.info(f"---> Found {len(df)} unique HAB records")

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = VTScraper("Vermont")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
