import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper
from pyproj import Transformer

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class SCScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://sc-dhec.maps.arcgis.com/apps/webappviewer/index.html?id=a34a994444df4234b4b3f87b55eeac54"
        self.api_endpoint = "https://services2.arcgis.com/XZg2efAbaieYAXmu/arcgis/rest/services/Algal_Monitoring_Stations_View/FeatureServer/1/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # First, get station data from Algal Monitoring Stations table
            stations_url = "https://services2.arcgis.com/XZg2efAbaieYAXmu/arcgis/rest/services/Algal_Monitoring_Stations_View/FeatureServer/0/query"
            stations_params = {
                "f": "json",
                "where": "1=1",
                "outFields": "STAT",
                "returnGeometry": "true"
            }

            stations_response = requests.get(stations_url, params=stations_params)
            stations_response.raise_for_status()
            stations_data = stations_response.json()

            # Create coordinate transformer for UTM to lat/lon
            utm_to_latlon = Transformer.from_crs('EPSG:26917', 'EPSG:4326')  # UTM zone 17N to WGS84

            # Create lookup dictionary: STAT -> (lat, lon)
            station_coords = {}
            for feature in stations_data.get("features", []):
                attrs = feature.get("attributes", {})
                geometry = feature.get("geometry", {})
                stat = attrs.get("STAT")

                if stat and geometry and 'x' in geometry and 'y' in geometry:
                    try:
                        # Convert UTM coordinates to lat/lon
                        x, y = geometry['x'], geometry['y']
                        lon_conv, lat_conv = utm_to_latlon.transform(x, y)
                        station_coords[stat] = (lat_conv, lon_conv)
                        logger.debug(f"Converted UTM coordinates for {stat}: {lat_conv}, {lon_conv}")
                    except Exception as e:
                        logger.warning(f"Failed to convert coordinates for {stat}: {e}")

            # Query for actual HAB assessments with Watch/Advisory status
            params = {
                "f": "json",
                "where": "HAB_Advisory_Tier IN ('Watch', 'Advisory')",
                "outFields": "STAT,Date_Time,HAB_Advisory_Tier,Algal_Species,Microcystins_ug_L,Cylindrospermopsin_ug_L",
                "returnGeometry": "false",  # Assessments table doesn't have geometry
                "orderByFields": "Date_Time DESC",
                "resultRecordCount": 500  # Increase limit to get all records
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

                # Format the assessment date
                bloom_date = None
                if attrs.get("Date_Time"):
                    try:
                        # Date_Time is in milliseconds since epoch
                        bloom_date = datetime.fromtimestamp(attrs["Date_Time"]/1000).strftime('%Y-%m-%d')
                    except:
                        pass

                # Get station ID
                station_id = attrs.get("STAT") or ""
                if isinstance(station_id, str):
                    station_id = station_id.strip()
                else:
                    station_id = str(station_id).strip()

                # Use station ID as waterbody name
                waterbody_name = station_id

                # Get coordinates from station lookup first
                longitude, latitude = None, None
                if station_id in station_coords:
                    latitude, longitude = station_coords[station_id]

                # If no coordinates from station lookup, try geocoding
                if latitude is None or longitude is None:
                    # Try free geocoding first (OpenStreetMap Nominatim)
                    location_context = "South Carolina, USA"  # Add state context for better results
                    latitude, longitude = self.geocode_waterbody(waterbody_name, location_context)

                    # If free geocoding fails, try Google geocoding
                    if latitude is None or longitude is None:
                        latitude, longitude = self.geocode_waterbody_google(waterbody_name, location_context)

                    if latitude is not None and longitude is not None:
                        logger.debug(f"Geocoded coordinates for {waterbody_name}: {latitude}, {longitude}")
                    else:
                        logger.debug(f"No coordinates available for {waterbody_name} (station: {station_id})")

                # Map HAB advisory tier to HAB category
                advisory_tier = attrs.get("HAB_Advisory_Tier", "")
                if advisory_tier == "Watch":
                    category = "Watch"
                elif advisory_tier == "Advisory":
                    category = "Advisory"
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
    scraper = SCScraper("South Carolina")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
