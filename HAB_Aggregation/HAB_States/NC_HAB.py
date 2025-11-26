import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class NCScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://ncdenr.maps.arcgis.com/apps/dashboards/7543be4dc8194e6e9c215079d976e716"
        self.api_endpoint = "https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/CitizenProblems/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Query all citizen problem reports
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "*",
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

                # Only process algal bloom reports (AlgalBloom or BothFKAB categories)
                category = attrs.get("category", "")
                if category not in ["AlgalBloom", "BothFKAB"]:
                    continue

                # Get latitude/longitude from Web Mercator coordinates
                lon, lat = None, None
                if geometry and "x" in geometry and "y" in geometry:
                    # Convert Web Mercator to degrees
                    lon, lat = self.convert_to_degrees(geometry["x"], geometry["y"])

                # Format the report date (use CreationDate for when the report was submitted)
                bloom_date = None
                if attrs.get("CreationDate"):
                    try:
                        # CreationDate is in milliseconds since epoch
                        bloom_date = datetime.fromtimestamp(attrs["CreationDate"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Get waterbody name from the API
                waterbody_name = attrs.get("Waterbody") or ""
                if isinstance(waterbody_name, str):
                    waterbody_name = waterbody_name.strip()
                else:
                    waterbody_name = str(waterbody_name).strip()

                # Map category to HAB category
                hab_category = "Bloom Reported"

                record = {
                    "Waterbody_Name": waterbody_name,
                    "Category": hab_category,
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
    scraper = NCScraper("North Carolina")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
