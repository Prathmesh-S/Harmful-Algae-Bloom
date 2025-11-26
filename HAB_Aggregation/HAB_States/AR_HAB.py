import asyncio
import pandas as pd
import logging
from datetime import datetime
from playwright.async_api import async_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class ARScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.hab_url = "https://www.adeq.state.ar.us/water/planning/hab/"

    async def scrape_with_playwright(self):
        """Scrape HAB data using Playwright for table extraction"""
        async with async_playwright() as p:
            # Launch browser
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()

            try:
                # Navigate to the HAB page
                await page.goto(self.hab_url)
                await page.wait_for_load_state('networkidle')

                # Find the HAB advisories table
                table_locator = page.locator('table').filter(has_text='WATERBODY NAME')
                records = []

                if await table_locator.count() > 0:
                    # Get table rows (skip header row)
                    rows = table_locator.locator('tbody tr')

                    # Process each row
                    row_count = await rows.count()
                    for i in range(row_count):
                        row = rows.nth(i)
                        cells = await row.locator('td').all_text_contents()

                        if len(cells) >= 4:  # WATERBODY NAME, NEAREST AREA, AR COUNTY, DATE POSTED
                            waterbody_name = cells[0].strip()
                            nearest_area = cells[1].strip()
                            county = cells[2].strip()
                            date_posted_str = cells[3].strip()

                            # Parse the date
                            bloom_date = None
                            try:
                                # Date format appears to be "Month DD, YYYY" (e.g., "August 13, 2025")
                                bloom_date = datetime.strptime(date_posted_str, '%B %d, %Y').strftime('%Y-%m-%d')
                            except ValueError:
                                logger.warning(f"Could not parse date: {date_posted_str}")
                                # Try alternative formats
                                try:
                                    bloom_date = datetime.strptime(date_posted_str, '%m/%d/%Y').strftime('%Y-%m-%d')
                                except:
                                    pass

                            # Create location string for geocoding
                            # Use nearest area if available, otherwise county
                            # Note: StateScraper.geocode_waterbody automatically adds ", {state}, USA"
                            if nearest_area and nearest_area != waterbody_name:
                                # Extract just the city/area name (remove ", AR" if present)
                                location_for_geocoding = nearest_area.replace(", AR", "").strip()
                            else:
                                # Extract just the county name (remove " County" if present)
                                location_for_geocoding = county.replace(" County", "").strip()

                            # Get coordinates using geocoding
                            longitude, latitude = None, None

                            # Try free geocoding first (OpenStreetMap Nominatim)
                            latitude, longitude = self.geocode_waterbody(waterbody_name, location_for_geocoding)

                            # If free geocoding fails, try Google geocoding
                            if latitude is None or longitude is None:
                                latitude, longitude = self.geocode_waterbody_google(waterbody_name, location_for_geocoding)

                            if latitude is not None and longitude is not None:
                                logger.debug(f"Geocoded coordinates for {waterbody_name}: {latitude}, {longitude}")
                            else:
                                logger.debug(f"No coordinates available for {waterbody_name} in {county}")

                            # All current advisories are active HAB events
                            category = "Advisory"

                            record = {
                                "Waterbody_Name": waterbody_name,
                                "Category": category,
                                "Bloom_Date": bloom_date,
                                "longitude": longitude,
                                "latitude": latitude,
                                "State": self.state,
                                "Source": self.hab_url
                            }
                            records.append(record)

                # Convert to DataFrame
                df = pd.DataFrame(records)

                # Standardize and process the data
                if not df.empty:
                    df = self.standardize_data(df)

                return df

            except Exception as e:
                logger.error(f"Error scraping Arkansas HAB data: {str(e)}")
                return pd.DataFrame()
            finally:
                await browser.close()

    def scrape(self, existing_df=None):
        """Main scrape method - runs the async Playwright scraper"""
        try:
            logger.info("======= Fetching HAB data for Arkansas =======")

            # Run the async scraper
            df = asyncio.run(self.scrape_with_playwright())

            if not df.empty:
                # Log the actual number of unique HAB records after processing
                logger.info(f"---> Found {len(df)} unique HAB records")

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = ARScraper("Arkansas")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
