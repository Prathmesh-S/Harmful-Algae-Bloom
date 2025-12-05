import requests
import pandas as pd
import logging
from datetime import datetime
from playwright.sync_api import sync_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class ORScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.oregon.gov/oha/PH/HEALTHYENVIRONMENTS/RECREATION/HARMFULALGAEBLOOMS/Pages/Blue-GreenAlgaeAdvisories.aspx"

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

                # Wait for the table to load
                page.wait_for_selector('table', timeout=10000)

                # Extract data from the advisories table
                page_records = self._extract_table_data(page)
                records.extend(page_records)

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
        """Extract HAB data from the advisories table"""
        records = []

        # Find the main table with advisories
        tables = page.query_selector_all('table')

        target_table = None
        for table in tables:
            # Check if this table has rows with strong tags (waterbody names) - indicates the main advisories table
            strong_elements = table.query_selector_all('strong')
            if len(strong_elements) > 5:  # Should have many waterbody names
                target_table = table
                break

        if not target_table:
            logger.warning("Could not find the advisories table")
            return records

        # Get all table rows (skip header row)
        rows = target_table.query_selector_all('tbody tr')

        for row in rows:
            cells = row.query_selector_all('td')
            if len(cells) >= 4:  # Ensure we have waterbody, status, date/link, county columns
                try:
                    # First cell contains waterbody name (may have strong tag)
                    waterbody_cell = cells[0]
                    waterbody = waterbody_cell.text_content().strip()

                    # Second cell contains status (image + text)
                    status_cell = cells[1]
                    status_text = status_cell.text_content().strip()

                    # Skip if no status text
                    if not status_text:
                        continue

                    # Third cell contains date/link
                    date_cell = cells[2]
                    date_link_text = date_cell.text_content().strip()

                    # Fourth cell contains county
                    county_cell = cells[3]
                    county = county_cell.text_content().strip()

                    # Determine category based on status text
                    category = None
                    if "Advisory" in status_text and "Lifted" not in status_text and "Permanent" not in status_text:
                        category = "Warning"  # Active Advisory = Warning
                    elif "Precaution" in status_text and "Lifted" not in status_text:
                        category = "Watch"    # Active Precaution = Watch
                    elif ("Advisory" in status_text and "Lifted" in status_text) or \
                         ("Precaution" in status_text and "Lifted" in status_text):
                        # Include past advisories/precautions as requested
                        if "Advisory" in status_text:
                            category = "Warning"  # Past Advisory = Warning
                        elif "Precaution" in status_text:
                            category = "Watch"    # Past Precaution = Watch
                    elif "Permanent" in status_text and "Advisory" in status_text:
                        category = "Warning"  # Permanent Advisory = Warning

                    # Skip if we couldn't determine category
                    if not category:
                        continue

                    # Parse sample date from date/link cell
                    sample_date = None

                    # Handle special cases
                    if date_link_text.lower() in ['posted sign', 'permanent advisory']:
                        # For permanent advisories, use a placeholder date (could be the date it was first posted)
                        # Since we don't have the actual posting date, use a consistent placeholder
                        sample_date = '2020-01-01'  # Placeholder for permanent advisories
                    else:
                        try:
                            # Try MM/DD/YYYY format
                            sample_date = datetime.strptime(date_link_text, '%m/%d/%Y').strftime('%Y-%m-%d')
                        except ValueError:
                            try:
                                # Try other formats if needed
                                sample_date = datetime.strptime(date_link_text, '%Y-%m-%d').strftime('%Y-%m-%d')
                            except ValueError:
                                # If date parsing fails, use current date as fallback
                                logger.warning(f"Could not parse date: {date_link_text} for {waterbody}, using today")
                                sample_date = datetime.now().strftime('%Y-%m-%d')

                    # Get coordinates (will need geocoding)
                    latitude, longitude = None, None
                    location_context = f"{county} County, Oregon, USA"
                    latitude, longitude = self.geocode_waterbody(waterbody, location_context)

                    if latitude is None or longitude is None:
                        latitude, longitude = self.geocode_waterbody_google(waterbody, location_context)

                    record = {
                        "Waterbody_Name": waterbody,
                        "Category": category,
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
    scraper = ORScraper("Oregon")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
