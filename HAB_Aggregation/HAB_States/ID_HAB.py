import requests
import pandas as pd
import logging
from datetime import datetime
from playwright.sync_api import sync_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class IDScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.deq.idaho.gov/water-quality/surface-water/cyanobacteria-harmful-algal-blooms/"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            records = []

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()

                # Navigate to the page
                page.goto(self.source)
                page.wait_for_load_state('networkidle')

                # Wait for the DataTables to fully load by checking for the status element
                page.wait_for_selector('div[role="status"]', timeout=15000)

                while True:
                    # Extract data from current page
                    page_records = self._extract_table_data(page)
                    records.extend(page_records)

                    # Check if there's a next page (DataTables pagination)
                    next_button = page.query_selector('.dt-paging-button.next')
                    if not next_button or next_button.get_attribute('disabled') or not next_button.is_enabled():
                        break

                    # Click next and wait for table to update
                    try:
                        next_button.click(timeout=5000)
                        page.wait_for_timeout(2000)  # Wait for table to update
                    except Exception:
                        # Button became disabled during click
                        break

                browser.close()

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

    def _extract_table_data(self, page):
        """Extract HAB data from the current table page"""
        records = []

        # Find all table rows (skip header row)
        rows = page.query_selector_all('table tbody tr')

        for row in rows:
            cells = row.query_selector_all('td')
            if len(cells) >= 4:  # Ensure we have enough columns
                try:
                    county = cells[0].text_content().strip()
                    waterbody = cells[1].text_content().strip()
                    sample_date_str = cells[2].text_content().strip()
                    threshold_level = cells[3].text_content().strip()

                    # Only process records where threshold is "Above"
                    if threshold_level == "Above":
                        # Parse sample date
                        sample_date = None
                        try:
                            # Try MM/DD/YYYY format
                            sample_date = datetime.strptime(sample_date_str, '%m/%d/%Y').strftime('%Y-%m-%d')
                        except ValueError:
                            try:
                                # Try other formats if needed
                                sample_date = datetime.strptime(sample_date_str, '%Y-%m-%d').strftime('%Y-%m-%d')
                            except ValueError:
                                logger.warning(f"Could not parse date: {sample_date_str} for {waterbody}")
                                continue

                        # Get coordinates (will need geocoding since not provided in table)
                        latitude, longitude = None, None
                        location_context = f"{county} County, Idaho, USA"
                        latitude, longitude = self.geocode_waterbody(waterbody, location_context)

                        if latitude is None or longitude is None:
                            latitude, longitude = self.geocode_waterbody_google(waterbody, location_context)

                        record = {
                            "Waterbody_Name": waterbody,
                            "Category": "Warning",  # Above threshold indicates health risk
                            "Bloom_Date": sample_date,
                            "longitude": longitude,
                            "latitude": latitude,
                            "State": self.state,
                            "Source": self.source
                        }
                        records.append(record)

                except Exception as e:
                    logger.warning(f"Error processing row: {str(e)}")
                    continue

        return records

if __name__ == "__main__":
    scraper = IDScraper("Idaho")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
