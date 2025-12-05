import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class PAScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.arcgis.com/apps/dashboards/9b653809b2724ff299dc1b5b3d1c546b"
        self.api_endpoint = "https://services1.arcgis.com/Nifc7wlHaBPig3Q3/arcgis/rest/services/HABS2018_2021_FIXED/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info("======= Fetching HAB data for Pennsylvania =======")

            # Query all records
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
                logger.error("---> Unexpected API response format")
                return pd.DataFrame()

            features = data.get("features", [])

            records = []
            for feature in features:
                attrs = feature.get("attributes", {})

                # Filter for HAB issues - exclude "No HAB issue detected"
                response_level = attrs.get("Response_Level", "")
                if response_level == "No HAB issue detected":
                    continue

                # Also check if cyanobacteria colony count indicates bloom (>1000?)
                cyano_count = attrs.get("Cyano_BOL_c1st", 0)
                if cyano_count and cyano_count < 100:  # Skip very low counts
                    continue

                # Get waterbody name
                waterbody_name = attrs.get("Waterbody", "Unknown")

                # Get coordinates (already in lat/lng format)
                lat = attrs.get("Latitude")
                lon = attrs.get("Longitude")

                # Get sample date
                bloom_date = None
                if attrs.get("dateobs"):
                    try:
                        # Convert timestamp to date string (dateobs is already in milliseconds)
                        bloom_date = datetime.fromtimestamp(attrs["dateobs"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Determine category based on response level and toxin levels
                category = "Bloom Reported"
                if "Advisory" in response_level:
                    category = "Advisory"
                elif "Avoid Contact" in response_level:
                    category = "Closed Water Body"
                elif "Warning" in response_level:
                    category = "Warning"
                elif "Closure" in response_level:
                    category = "Closed Water Body"

                # Check for toxin presence
                has_toxins = (
                    attrs.get("Anatoxin_A_C1st_BoL", 0) > 0 or
                    attrs.get("Cylindrospermopsin_c1st_BOL", 0) > 0 or
                    attrs.get("Microcystin_C1st_BOL", 0) > 0 or
                    attrs.get("Saxitoxin_C1st_BoL", 0) > 0
                )

                if has_toxins:
                    category = f"{category} (Toxic)"

                record = {
                    "Waterbody_Name": waterbody_name,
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
                logger.info(f"---> Found {len(df)} HAB records")

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = PAScraper("Pennsylvania")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} HAB records:")
        print(df.head())
    else:
        print("No HAB records found")
