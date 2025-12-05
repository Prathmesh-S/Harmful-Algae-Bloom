import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class MTScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://gis.mtdeq.us/portal/apps/dashboards/10c34f5c7da24c4188b9ddc220d43970"
        self.api_endpoint = "https://gis.mtdeq.us/hosting/rest/services/Hosted/Harmful_Algal_Bloom_Survey_(Public_Web_Map)/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Query for all HAB observation data
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "*",
                "returnGeometry": "true",  # Get coordinates from geometry
                "orderByFields": "date_observed DESC",
                "resultRecordCount": 2000  # Get up to 2000 recent records
            }

            response = requests.get(self.api_endpoint, params=params)
            response.raise_for_status()
            data = response.json()

            if "features" not in data:
                logger.error(f"---> Unexpected API response format")
                return pd.DataFrame()

            features = data.get("features", [])

            records = []
            # Process each HAB observation record
            for feature in features:
                attrs = feature.get("attributes", {})

                waterbody_name = attrs.get("name")
                if not waterbody_name or waterbody_name.strip() == "":
                    continue  # Skip records with no waterbody name

                # Parse observation date (Unix timestamp in milliseconds)
                date_observed_ms = attrs.get("date_observed")
                if not date_observed_ms:
                    continue  # Skip records without observation date

                try:
                    # Convert from milliseconds to datetime
                    bloom_date = datetime.fromtimestamp(date_observed_ms / 1000).strftime('%Y-%m-%d')
                except (ValueError, TypeError):
                    logger.warning(f"Could not parse date_observed: {date_observed_ms} for {waterbody_name}")
                    continue

                # Get location information
                county = attrs.get("county", "")

                # Determine category based on advisory level (direct from Montana's system)
                advisory_lvl = attrs.get("advisory_lvl", "")

                # Skip records with "No Current Advisory" (NA) - only process actual advisories/observations
                if advisory_lvl == "NA" or advisory_lvl is None:
                    continue

                # Determine category based on Montana's advisory levels
                if advisory_lvl == "Closure":
                    category = "Warning"  # Highest risk level - requires closure
                elif advisory_lvl == "Caution":
                    category = "Watch"    # Moderate risk level - caution advised
                elif advisory_lvl == "Green Algae/Other":
                    category = "Bloom Reported"  # Algae observations (not HAB)
                else:
                    # Unknown advisory level - skip to be safe
                    continue

                # Get coordinates from geometry (already in WGS84 lat/lng)
                latitude, longitude = None, None
                geometry = feature.get("geometry")
                if geometry and 'x' in geometry and 'y' in geometry:
                    # x is longitude, y is latitude (WGS84)
                    longitude = geometry['x']
                    latitude = geometry['y']
                    logger.debug(f"Coordinates from geometry for {waterbody_name}: {latitude}, {longitude}")
                else:
                    # Fallback geocoding if no geometry
                    if county:
                        location_context = f"{county} County, Montana, USA"
                        latitude, longitude = self.geocode_waterbody(waterbody_name, location_context)

                        if latitude is None or longitude is None:
                            latitude, longitude = self.geocode_waterbody_google(waterbody_name, location_context)

                        if latitude is not None and longitude is not None:
                            logger.debug(f"Geocoded coordinates for {waterbody_name}: {latitude}, {longitude}")
                        else:
                            logger.debug(f"No coordinates available for {waterbody_name}")

                record = {
                    "Waterbody_Name": waterbody_name.strip(),
                    "Category": category,
                    "Bloom_Date": bloom_date,
                    "longitude": longitude,
                    "latitude": latitude,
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
    scraper = MTScraper("Montana")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
        print(f"Categories: {df['Category'].value_counts().to_dict()}")
    else:
        print("No data found")
