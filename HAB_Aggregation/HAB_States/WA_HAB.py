import requests
import pandas as pd
import logging
from datetime import datetime
from playwright.sync_api import sync_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class WAScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.nwtoxicalgae.org/"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            records = []

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()

                # Navigate to the page
                page.goto(self.source)
                page.wait_for_load_state('domcontentloaded')

                # Check if there are any lakes above guidelines
                no_lakes_above_guidelines = page.query_selector('text=/No lake is above guidelines/i')

                if no_lakes_above_guidelines:
                    logger.info("WA: No lakes currently above guidelines - no HAB data to extract")
                    # Return empty records - no HABs to report
                else:
                    # Wait for any table to load (with shorter timeout)
                    try:
                        page.wait_for_selector('table', timeout=5000)
                        # Extract data from the "Current lakes with values above guidelines" table
                        page_records = self._extract_table_data(page)
                        records.extend(page_records)
                    except Exception as e:
                        logger.warning(f"WA: Could not find HAB data table: {e}")
                        # Continue with empty records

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
        """Extract HAB data from the current lakes table"""
        records = []

        # Find the table under "Current lakes with values above guidelines"
        # Look for table that contains lakes with values above guidelines
        tables = page.query_selector_all('table')

        target_table = None
        for table in tables:
            # Check if this table contains "Echo Lake Beach" or similar current data
            if table.query_selector('a:has-text("Echo Lake Beach")') or \
               table.query_selector('a:has-text("Offutt Lake")') or \
               table.query_selector('a:has-text("Pass Lake")'):
                target_table = table
                break

        if not target_table:
            logger.warning("Could not find the current lakes table")
            return records

        # Get all table rows (skip header row)
        rows = target_table.query_selector_all('tbody tr')

        for row in rows:
            cells = row.query_selector_all('td')
            if len(cells) >= 2:  # Ensure we have location and date columns
                try:
                    # First cell contains location name (may have a link)
                    location_cell = cells[0]
                    waterbody = location_cell.text_content().strip()

                    # Second cell contains last sample date
                    date_cell = cells[1]
                    sample_date_str = date_cell.text_content().strip()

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

                    # Get coordinates (will need geocoding)
                    latitude, longitude = None, None
                    location_context = f"Washington, USA"
                    latitude, longitude = self.geocode_waterbody(waterbody, location_context)

                    if latitude is None or longitude is None:
                        latitude, longitude = self.geocode_waterbody_google(waterbody, location_context)

                    record = {
                        "Waterbody_Name": waterbody,
                        "Category": "Warning",  # Above guidelines indicates health risk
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
    scraper = WAScraper("Washington")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
