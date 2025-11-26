import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper
from pyproj import Transformer

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class MOScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://modnr.maps.arcgis.com/apps/webappviewer/index.html?id=6add04e559bd431388ca0b7b8bc0a795"
        self.api_endpoint = "https://gis.dnr.mo.gov/host/rest/services/wqm/HAB_SUBMIT_POINTS/MapServer/6/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Query for HAB events including dissipated ones (confirmed HABs)
            params = {
                "f": "json",
                "where": "BloomStat IN ('advise', 'notice', 'report', 'dissap')",
                "outFields": "WBName,BloomStat,HABODat,HABCo,HABSize,HABAppr,HABDesc,CaseStatus",
                "returnGeometry": "true",  # Get coordinates from geometry
                "orderByFields": "HABODat DESC",
                "resultRecordCount": 100000  # Get all records
            }

            response = requests.get(self.api_endpoint, params=params)
            response.raise_for_status()
            data = response.json()

            if "features" not in data:
                logger.error(f"---> Unexpected API response format")
                return pd.DataFrame()

            features = data.get("features", [])

            records = []
            # Create coordinate transformer for UTM Zone 15N to WGS84
            utm_to_latlon = Transformer.from_crs('EPSG:26915', 'EPSG:4326')

            for feature in features:
                attrs = feature.get("attributes", {})
                geometry = feature.get("geometry", {})

                # Format the HAB observation date
                bloom_date = None
                if attrs.get("HABODat"):
                    try:
                        # HABODat is in milliseconds since epoch
                        bloom_date = datetime.fromtimestamp(attrs["HABODat"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Get waterbody name
                waterbody_name = attrs.get("WBName", "").strip()
                if not waterbody_name:
                    waterbody_name = "Unknown Waterbody"

                # Get coordinates from geometry and convert from UTM Zone 15N to WGS84
                longitude, latitude = None, None
                if geometry and 'x' in geometry and 'y' in geometry:
                    try:
                        # Convert UTM coordinates to lat/lon
                        x, y = geometry['x'], geometry['y']
                        lon_conv, lat_conv = utm_to_latlon.transform(x, y)
                        longitude, latitude = lon_conv, lat_conv
                    except Exception as e:
                        logger.warning(f"Failed to convert coordinates for {waterbody_name}: {e}")

                # If no geometry coordinates, try geocoding
                if latitude is None or longitude is None:
                    # Try free geocoding first (OpenStreetMap Nominatim)
                    location_context = f"{attrs.get('HABCo', '')}, Missouri, USA" if attrs.get('HABCo') else "Missouri, USA"
                    latitude, longitude = self.geocode_waterbody(waterbody_name, location_context)

                    # If free geocoding fails, try Google geocoding
                    if latitude is None or longitude is None:
                        latitude, longitude = self.geocode_waterbody_google(waterbody_name, location_context)

                    if latitude is not None and longitude is not None:
                        logger.debug(f"Geocoded coordinates for {waterbody_name}: {latitude}, {longitude}")
                    else:
                        logger.debug(f"No coordinates available for {waterbody_name}")

                # Map HAB status to category
                bloom_status = attrs.get("BloomStat", "").lower()
                if bloom_status == "advise":
                    category = "Advisory"
                elif bloom_status == "notice":
                    category = "Watch"
                elif bloom_status == "report":
                    category = "Bloom Reported"
                elif bloom_status == "dissap":
                    category = "Bloom Reported"  # Dissipated but was a confirmed HAB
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
    scraper = MOScraper("Missouri")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
