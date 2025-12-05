import requests
import pandas as pd
import logging
from datetime import datetime
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class OHScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://publicapps.odh.ohio.gov/beachguardpublic/"
        self.api_endpoint = "https://publicapps.odh.ohio.gov/beachguardpublic/api/advisorieslist"

    def scrape(self, existing_df=None):
        try:
            logger.info("======= Fetching HAB data for Ohio =======")

            # Query current advisories (like the website does)
            params = {
                "includeLookups": "true",
                "includeMetadataInResponse": "true",
                "loadChildren": "true",
                "queryParams": '{"filter":{"isCurrentAdvisory":"true"}}'
            }

            response = requests.get(self.api_endpoint, params=params)
            response.raise_for_status()
            data = response.json()

            if "queryResults" not in data:
                logger.error("---> Unexpected API response format")
                return pd.DataFrame()

            advisories = data.get("queryResults", [])

            records = []
            for advisory in advisories:
                # Filter for HAB-related advisories
                reason_type = advisory.get("reasonTypeText", "")
                type_id = advisory.get("typeId", "")

                # Only process algal bloom/toxin advisories
                if "Algal Bloom" not in reason_type and not type_id.startswith("HAB_"):
                    continue

                # Get waterbody/beach name
                beach_name = advisory.get("beachName", "Unknown")
                waterbody_name = advisory.get("waterBodyName", beach_name)

                # Get coordinates
                lat = advisory.get("latitudeCenter")
                lon = advisory.get("longitudeCenter")

                # Get start date
                start_date_str = advisory.get("startDate")
                bloom_date = None
                if start_date_str:
                    try:
                        # Parse date format like "08/20/2025 3:05 PM"
                        bloom_date = datetime.strptime(start_date_str, '%m/%d/%Y %I:%M %p').strftime('%Y-%m-%d')
                    except:
                        pass

                # Determine category based on advisory type
                category = "Bloom Reported"
                if type_id == "HAB_WARNING_ADV":
                    category = "Warning"
                elif type_id == "HAB_WATCH_ADV":
                    category = "Watch"
                elif type_id == "HAB_CAUTION":
                    category = "Caution"

                # Check if this is specifically a HAB advisory
                is_hab_advisory = (
                    type_id.startswith("HAB_") or
                    "Algal Bloom" in reason_type
                )

                if not is_hab_advisory:
                    continue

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
    scraper = OHScraper("Ohio")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} HAB records:")
        print(df.head())
    else:
        print("No HAB records found")
