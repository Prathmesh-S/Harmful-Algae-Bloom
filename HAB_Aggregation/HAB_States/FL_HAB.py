import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class FLScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://fdep.maps.arcgis.com/apps/webappviewer/index.html?id=5dadfdf93a1a41718240d6f31554db46"
        self.api_endpoint = "https://services1.arcgis.com/nRHtyn3uE1kyzoYc/arcgis/rest/services/AlgalBloom_Final_View/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Query for HAB events (algal blooms observed)
            params = {
                "f": "json",
                "where": "BloomObserved = 'Yes'",
                "outFields": "SampleDateTime,County,MonitoringGroupPublicFacing,BloomObserved,CyanobacteriaDominant,Microcystin,locationString",
                "returnGeometry": "true",  # Get coordinates from geometry
                "orderByFields": "SampleDateTime DESC",
                "resultRecordCount": 100000  # Get recent records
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

                # Format the sample date
                bloom_date = None
                if attrs.get("SampleDateTime"):
                    try:
                        # SampleDateTime is in milliseconds since epoch
                        bloom_date = datetime.fromtimestamp(attrs["SampleDateTime"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Get location information
                county = attrs.get("County", "")
                location_string = attrs.get("locationString", "")
                monitoring_group = attrs.get("MonitoringGroupPublicFacing", "")

                # Create waterbody name from available location info
                if location_string and location_string.strip():
                    waterbody_name = location_string.strip()
                elif county:
                    waterbody_name = f"{county} County"
                else:
                    waterbody_name = f"Florida HAB Site ({monitoring_group})"

                # Get coordinates from geometry (already in WGS84)
                longitude, latitude = None, None
                if geometry and 'x' in geometry and 'y' in geometry:
                    longitude = geometry['x']
                    latitude = geometry['y']

                # If no geometry coordinates, try geocoding
                if latitude is None or longitude is None:
                    # Try free geocoding first (OpenStreetMap Nominatim)
                    location_context = f"{county}, Florida, USA" if county else "Florida, USA"
                    latitude, longitude = self.geocode_waterbody(waterbody_name, location_context)

                    # If free geocoding fails, try Google geocoding
                    if latitude is None or longitude is None:
                        latitude, longitude = self.geocode_waterbody_google(waterbody_name, location_context)

                    if latitude is not None and longitude is not None:
                        logger.debug(f"Geocoded coordinates for {waterbody_name}: {latitude}, {longitude}")
                    else:
                        logger.debug(f"No coordinates available for {waterbody_name}")

                # Determine HAB category based on cyanobacteria dominance and toxin levels
                cyanobacteria_dominant = attrs.get("CyanobacteriaDominant", "")
                microcystin = attrs.get("Microcystin", "")

                # Classify as Watch if cyanobacteria dominant or microcystin detected
                if cyanobacteria_dominant == "Yes" or (microcystin and microcystin != "not detected" and microcystin != "0"):
                    category = "Watch"
                else:
                    category = "Bloom Reported"

                record = {
                    "Waterbody_Name": waterbody_name,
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
    scraper = FLScraper("Florida")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
