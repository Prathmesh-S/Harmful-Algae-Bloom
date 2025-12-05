import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class RIScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.arcgis.com/apps/dashboards/d5780051f06f4c1b906bb692ccd7309a"
        self.api_endpoint = "https://services1.arcgis.com/HAt3zp2GOzn12Lxk/arcgis/rest/services/Cyanobacteria_Advisories_WFL1/FeatureServer/0/query"

        # Town code to name mapping from the API domain
        self.town_codes = {
            "1": "Barrington", "2": "Bristol", "3": "Central Falls", "4": "Charlestown",
            "5": "Coventry", "6": "Cranston", "7": "Cumberland", "8": "East Greenwich",
            "9": "East Providence", "10": "Exeter", "11": "Foster", "12": "Hopkinton",
            "13": "Jamestown", "14": "Johnston", "15": "Lincoln", "16": "Little Compton",
            "17": "Middletown", "18": "Narragansett", "19": "Newport", "20": "North Kingstown",
            "21": "North Providence", "22": "North Smithfield", "23": "Pawtucket",
            "24": "Portsmouth", "25": "Providence", "26": "Smithfield", "27": "Tiverton",
            "28": "Warren", "29": "Warwick", "30": "West Greenwich", "31": "West Warwick",
            "32": "Westerly", "33": "Woonsocket", "34": "Glocester", "35": "Burrillville",
            "36": "South Kingstown", "37": "New Shoreham", "38": "Richmond", "39": "Scituate"
        }

    def scrape(self, existing_df=None):
        try:
            logger.info("======= Fetching HAB data for Rhode Island =======")

            # Query all advisories
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "OBJECTID,WaterbodyN,Town,SecMun,F2024_Advis,AdvisoryPo,AdvisoryL",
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

                # Only include current advisories
                advisory_status = attrs.get("F2024_Advis", "")
                if advisory_status != "C":  # Only "Current Advisory"
                    continue

                # Get waterbody name
                waterbody_name = attrs.get("WaterbodyN", "Unknown")

                # Get primary town - handle both codes and town names
                town_value = attrs.get("Town", "")
                if str(town_value).isdigit():
                    # It's a code, look it up
                    town_name = self.town_codes.get(str(town_value), str(town_value))
                else:
                    # It's already a town name
                    town_name = str(town_value)

                # Get secondary municipality if present
                sec_mun_value = attrs.get("SecMun")
                if sec_mun_value:
                    if str(sec_mun_value).isdigit():
                        # It's a code, look it up
                        sec_town_name = self.town_codes.get(str(sec_mun_value), str(sec_mun_value))
                    else:
                        # It's already a town name
                        sec_town_name = str(sec_mun_value)
                    location = f"{town_name}/{sec_town_name}"
                else:
                    location = town_name

                # Get coordinates and convert from Web Mercator to lat/lng
                lon, lat = None, None
                if geometry:
                    x = geometry.get("x")
                    y = geometry.get("y")
                    if x is not None and y is not None:
                        lon, lat = self.convert_to_degrees(x, y)

                # Get advisory posted date
                bloom_date = None
                if attrs.get("AdvisoryPo"):
                    try:
                        # Convert timestamp to date string
                        bloom_date = datetime.fromtimestamp(attrs["AdvisoryPo"]/1000).strftime('%Y-%m-%d')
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
                logger.info(f"---> Found {len(df)} current HAB advisories")

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = RIScraper("Rhode Island")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} current HAB advisories:")
        print(df.head())
    else:
        print("No current HAB advisories found")
