import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class UTScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.arcgis.com/apps/View/index.html?appid=32380dfdeb014695b0c5a9b77a5aa90b"
        # Utah has multiple HAB-related layers
        self.hab_layers = [
            "HAB_HW_Test",      # Health Warnings (13 records)
            "Warning_HAB_Test", # Warning Advisories (16 records)
            "Danger_HAB_Test",  # Danger Advisories (0 records currently)
        ]

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            records = []

            # Query each HAB layer
            for layer_name in self.hab_layers:
                logger.info(f"Querying {layer_name} layer...")

                api_url = f"https://services2.arcgis.com/NnxP4LZ3zX8wWmP9/arcgis/rest/services/{layer_name}/FeatureServer/0/query"

                # Query the ArcGIS FeatureServer
                params = {
                    "f": "json",
                    "where": "1=1",
                    "outFields": "*",
                    "returnGeometry": "true",  # Include coordinates
                    "outSR": "4326",  # Return coordinates in WGS84 lat/lng
                    "resultRecordCount": 1000  # Get all records
                }

                response = requests.get(api_url, params=params)
                response.raise_for_status()
                data = response.json()

                if "features" in data:
                    logger.info(f"Found {len(data['features'])} records in {layer_name}")

                    for feature in data["features"]:
                        attributes = feature.get("attributes", {})
                        geometry = feature.get("geometry", {})

                        # Extract relevant fields
                        site_name = attributes.get("Site_Name")
                        waterbody = attributes.get("Waterbody")

                        # Handle None values
                        site_name = site_name.strip() if site_name else ""
                        waterbody = waterbody.strip() if waterbody else ""

                        # Prefer Waterbody name over Site_Name (Site_Name is the specific location within the waterbody)
                        location_name = waterbody if waterbody else site_name
                        if not location_name:
                            continue

                        # Get coordinates
                        latitude = None
                        longitude = None
                        if geometry and "x" in geometry and "y" in geometry:
                            longitude = geometry["x"]  # x is longitude in WGS84
                            latitude = geometry["y"]   # y is latitude in WGS84
                        else:
                            # Fallback to Lat/Long fields if geometry not available
                            latitude = attributes.get("Lat")
                            longitude = attributes.get("Long")

                        # Parse date - check multiple possible date fields (different layers use different field names)
                        sample_date = None
                        date_fields = ['Date', 'Advisory_Date']  # HAB_HW_Test uses 'Date', Warning_HAB_Test uses 'Advisory_Date'

                        for date_field in date_fields:
                            date_ms = attributes.get(date_field)
                            if date_ms:
                                try:
                                    # Convert from milliseconds to seconds
                                    sample_date = datetime.fromtimestamp(date_ms / 1000).strftime('%Y-%m-%d')
                                    break  # Use the first valid date found
                                except (ValueError, OSError) as e:
                                    logger.warning(f"Could not parse {date_field} {date_ms} for {location_name}: {e}")
                                    continue

                        # Get advisory information
                        advisory_notes = attributes.get("Advisory_Notes")
                        advisory_notes = advisory_notes.strip() if advisory_notes else ""

                        # Determine category based on layer name
                        category = "Warning"  # Default

                        # Check layer name for severity level
                        if "Danger" in layer_name:
                            category = "Warning"  # Danger = highest risk level
                        elif "Warning" in layer_name:
                            category = "Watch"    # Warning layer = moderate risk
                        # HAB_HW_Test layer defaults to Warning

                        record = {
                            "Waterbody_Name": location_name,
                            "Category": category,
                            "Bloom_Date": sample_date,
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
    scraper = UTScraper("Utah")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
