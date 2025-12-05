import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class NHScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.arcgis.com/apps/dashboards/8d84a6b03acb4efaab571b222c78447b"
        self.api_endpoint = "https://services1.arcgis.com/MAcUimSes4gPY4sM/arcgis/rest/services/Cyanobacteria_Bloom_Report___2025_HSM_VIEW/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")
            
            # Query all bloom reports
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "wb_name,date_bloom_observed,status",
                "returnGeometry": "true"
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
                geometry = feature.get("geometry", {})
                
                # Get latitude/longitude (already in degrees)
                lon, lat = None, None
                if geometry:
                    lon = geometry.get("x")
                    lat = geometry.get("y")
                
                # Format the bloom date
                bloom_date = None
                if attrs.get("date_bloom_observed"):
                    try:
                        bloom_date = datetime.fromtimestamp(attrs["date_bloom_observed"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass
                
                # Map status to a category name similar to the original API
                status = attrs.get("status", "")
                if status == "WARNING":
                    category = "Warning"
                elif status == "WATCH":
                    category = "Watch"
                else:
                    category = "Bloom Reported"
                
                record = {
                    "Waterbody_Name": attrs.get("wb_name"),
                    "Category": category,
                    "Bloom_Date": bloom_date,
                    "longitude": lon,
                    "latitude": lat,
                    "State": self.state,
                    "Source": self.source
                }
                records.append(record)
            
            df = pd.DataFrame(records)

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
    scraper = NHScraper("New Hampshire")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())