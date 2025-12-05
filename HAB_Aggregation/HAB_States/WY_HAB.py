import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class WYScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://storymaps.arcgis.com/stories/5449617036994efa8c227df3c97be27b"
        self.api_endpoint = "https://services6.arcgis.com/TtxLb6QYNGSSARuk/arcgis/rest/services/WebMap_WDEQ_WQD_ALL_HCB_Advisories/FeatureServer/0/query"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Query for all HAB advisory data
            params = {
                "f": "json",
                "where": "1=1",
                "outFields": "*",
                "returnGeometry": "false"  # We get lat/lon from attributes
            }

            response = requests.get(self.api_endpoint, params=params)
            response.raise_for_status()
            data = response.json()

            if "features" not in data:
                logger.error(f"---> Unexpected API response format")
                return pd.DataFrame()

            features = data.get("features", [])

            records = []
            # Process each waterbody record
            for feature in features:
                attrs = feature.get("attributes", {})

                waterbody_name = attrs.get("Waterbody_Name")
                if not waterbody_name or waterbody_name.strip() == "":
                    continue  # Skip records with no waterbody name

                latitude = attrs.get("Latitude")
                longitude = attrs.get("Longitude")

                # Process each year from 2017 to 2025
                for year in range(2017, 2026):
                    bloom_date_field = f"F{year}_Bloom_Advisory_Issued"
                    toxin_date_field = f"F{year}_Toxin_Advisory_Issued"
                    toxin_location_field = f"F{year}_Toxin_Advisory_Location_s_"

                    bloom_date_str = attrs.get(bloom_date_field)
                    toxin_date_str = attrs.get(toxin_date_field)
                    toxin_locations = attrs.get(toxin_location_field, "")

                    # Parse bloom advisory date
                    bloom_date = None
                    if bloom_date_str and bloom_date_str.strip():
                        bloom_date = self._parse_date(bloom_date_str.strip())

                    # Parse toxin advisory date
                    toxin_date = None
                    if toxin_date_str and toxin_date_str.strip():
                        toxin_date = self._parse_date(toxin_date_str.strip())

                    # Create record for bloom advisory if date exists
                    if bloom_date:
                        category = "Watch"  # Bloom advisory indicates potential cyanobacteria
                        record = {
                            "Waterbody_Name": waterbody_name.strip(),
                            "Category": category,
                            "Bloom_Date": bloom_date.strftime('%Y-%m-%d'),
                            "longitude": longitude,
                            "latitude": latitude,
                            "State": self.state,
                            "Source": self.source
                        }
                        records.append(record)

                    # Create record for toxin advisory if date exists
                    if toxin_date:
                        category = "Warning"  # Toxin advisory indicates confirmed toxin presence
                        # Include location info in waterbody name if available
                        waterbody_with_location = waterbody_name.strip()
                        if toxin_locations and toxin_locations.strip():
                            waterbody_with_location += f" ({toxin_locations.strip()})"

                        record = {
                            "Waterbody_Name": waterbody_with_location,
                            "Category": category,
                            "Bloom_Date": toxin_date.strftime('%Y-%m-%d'),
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

    def _parse_date(self, date_str):
        """Parse date strings from various formats used in Wyoming data"""
        try:
            # Clean up the date string first
            date_str = date_str.strip()

            # Handle complex date strings with multiple dates - extract the first valid date
            if "," in date_str or "and" in date_str.lower() or ";" in date_str:
                # Split on common separators and try each part
                parts = [p.strip() for p in date_str.replace(" and ", ",").replace(";", ",").split(",")]
                for part in parts:
                    # Remove parentheses and extra text
                    part = part.strip("()")
                    if "-Under Ice" in part or "-under ice" in part:
                        part = part.split("-")[0].strip()

                    result = self._parse_single_date(part)
                    if result:
                        return result

                # If no valid date found in parts, return None
                logger.warning(f"Could not parse any date from complex string: {date_str}")
                return None

            # Handle single date strings
            return self._parse_single_date(date_str)

        except Exception as e:
            logger.warning(f"Error parsing date '{date_str}': {str(e)}")
            return None

    def _parse_single_date(self, date_str):
        """Parse a single date string"""
        try:
            date_str = date_str.strip()

            # Handle different date formats
            if "/" in date_str:
                # Format like "9/15/2023" or "8/24/2017"
                try:
                    return datetime.strptime(date_str, '%m/%d/%Y')
                except ValueError:
                    # Try 2-digit year format
                    return datetime.strptime(date_str, '%m/%d/%y')
            elif "-" in date_str and len(date_str.split("-")) == 3:
                # Format like "2025-09-29"
                return datetime.strptime(date_str, '%Y-%m-%d')
            else:
                # Try to parse as just year
                try:
                    year = int(date_str)
                    if 2017 <= year <= 2025:
                        # If it's just a year, assume January 1st
                        return datetime(year, 1, 1)
                except ValueError:
                    pass

            return None

        except Exception:
            return None

if __name__ == "__main__":
    scraper = WYScraper("Wyoming")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
