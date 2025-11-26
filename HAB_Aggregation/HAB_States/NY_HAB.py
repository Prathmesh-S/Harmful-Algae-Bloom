import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class NYScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://experience.arcgis.com/experience/e5dec19912454731a308bbb7af605fb3/page/Page?views=Filter-Reports#data_s=id%3AdataSource_4-Archived_HAB_Reports_446%3A38779"
        self.api_endpoint = "https://services6.arcgis.com/DZHaqZm9cxOD4CWM/arcgis/rest/services/Current_HAB_Reports_7_3_19/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info("======= Fetching HAB data for New York =======")

            # Query all current HAB reports
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "objectid,water_name,county,date_time,HAB_STATUS",
                "returnGeometry": "true"
            }

            response = requests.get(self.api_endpoint, params=params)
            response.raise_for_status()
            data = response.json()

            if "features" not in data:
                logger.error("---> Unexpected API response format")
                return pd.DataFrame()

            features = data.get("features", [])

            records = []
            for feature in features:
                attrs = feature.get("attributes", {})
                geometry = feature.get("geometry", {})

                # NY API appears to only return current HAB reports, so no status filtering needed
                # All records have HAB_STATUS = "Confirmed"

                # Get waterbody name
                waterbody_name = attrs.get("water_name", "Unknown")

                # Get county (already full names, no codes to convert)
                county = attrs.get("county", "")

                # Get coordinates (already in lat/lng, no conversion needed)
                lon, lat = None, None
                if geometry:
                    lon = geometry.get("x")
                    lat = geometry.get("y")

                # Get observation date
                bloom_date = None
                if attrs.get("date_time"):
                    try:
                        # Convert timestamp to date string
                        bloom_date = datetime.fromtimestamp(attrs["date_time"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                record = {
                    "Waterbody_Name": waterbody_name,
                    "Category": "Bloom Reported",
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
                logger.info(f"---> Found {len(df)} current HAB reports")

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = NYScraper("New York")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} current HAB reports:")
        print(df.head())
    else:
        print("No current HAB reports found")
