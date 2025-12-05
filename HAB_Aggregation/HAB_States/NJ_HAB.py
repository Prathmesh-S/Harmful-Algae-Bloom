import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class NJScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://njdep.maps.arcgis.com/apps/dashboards/49190166531d4e5a811c9a91e4a41677"
        self.api_endpoint = "https://services1.arcgis.com/QWdNfRs7lkPq4g4Q/arcgis/rest/services/NJDEP_Production_HAB_Sampling_2021_public/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info("======= Fetching HAB data for New Jersey =======")

            # Query recent records (like the dashboard does)
            params = {
                "f": "json",
                "where": "sitevisitdate > timestamp '2025-01-01 00:00:00'",
                "outFields": "*",
                "returnGeometry": "true",
                "orderByFields": "sitevisitdate DESC",
                "resultRecordCount": 100000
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

                # Filter for HAB issues - exclude "HAB Not Present" and "Watch"
                advisory_tier = attrs.get("advisorytier", "")
                if advisory_tier in ["HAB Not Present", "Watch"]:
                    continue

                # Get waterbody name
                waterbody_name = attrs.get("watbodnm", "Unknown")

                # Get coordinates
                lat = attrs.get("latitude")
                lon = attrs.get("longitude")

                # Get sample date
                bloom_date = None
                if attrs.get("sitevisitdate"):
                    try:
                        # Convert timestamp to date string (sitevisitdate is already in milliseconds)
                        bloom_date = datetime.fromtimestamp(attrs["sitevisitdate"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Determine category based on advisory tier
                category = "Bloom Reported"
                if advisory_tier == "Advisory":
                    category = "Advisory"
                elif advisory_tier == "Warning":
                    category = "Warning"
                elif advisory_tier == "Watch":
                    category = "Watch"

                # Check for toxin presence (using microcystins as indicator)
                has_toxins = (
                    (attrs.get("microcystins") is not None and attrs.get("microcystins") > 0) or
                    (attrs.get("cylindrospermopsin") is not None and attrs.get("cylindrospermopsin") > 0) or
                    (attrs.get("anatoxin") is not None and attrs.get("anatoxin") > 0) or
                    (attrs.get("saxitoxin") is not None and attrs.get("saxitoxin") > 0)
                )

                if has_toxins:
                    category = f"{category}"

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
    scraper = NJScraper("New Jersey")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} HAB records:")
        print(df.head())
    else:
        print("No HAB records found")
