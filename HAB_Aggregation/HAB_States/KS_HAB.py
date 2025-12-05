import asyncio
import pandas as pd
import logging
from datetime import datetime
from playwright.async_api import async_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class KSScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.hab_url = "https://www.kdhe.ks.gov/777/Harmful-Algal-Blooms"
        self.deduplication_enabled = True  # KS needs deduplication to avoid duplicate blooms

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
                table_locator = page.locator('table').filter(has_text='Body of Water')
                records = []

                if await table_locator.count() > 0:
                    # Get the update date
                    update_date = None
                    try:
                        date_text = await page.locator('text=/Updated:/i').text_content()
                        if date_text:
                            # Extract date from "Updated: Nov, 20 2025" or "Updated: Oct. 31, 2025"
                            date_str = date_text.replace('Updated:', '').strip()
                            # Try both possible formats (with comma or with period)
                            try:
                                update_date = datetime.strptime(date_str, '%b, %d %Y').strftime('%Y-%m-%d')
                            except ValueError:
                                try:
                                    update_date = datetime.strptime(date_str, '%b. %d, %Y').strftime('%Y-%m-%d')
                                except ValueError:
                                    logger.warning(f"Could not parse update date: {date_str}")
                                    update_date = None
                    except Exception as e:
                        logger.warning(f"Could not parse update date: {e}")

                    # Get table rows (skip header row)
                    rows = table_locator.locator('tbody tr')

                    # Process each row
                    row_count = await rows.count()
                    for i in range(row_count):
                        row = rows.nth(i)
                        cells = await row.locator('td').all_text_contents()

                        if len(cells) >= 3:  # Body of Water, County, Level
                            waterbody_name = cells[0].strip()
                            county = cells[1].strip()
                            level = cells[2].strip()

                            # Skip if no valid data
                            if not waterbody_name or not county or not level:
                                continue

                            # Create location string for geocoding
                            location_for_geocoding = f"{county} County"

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

                            # Map HAB level to category
                            level_lower = level.lower()
                            if level_lower == "warning":
                                category = "Warning"
                            elif level_lower == "watch":
                                category = "Watch"
                            elif level_lower == "hazard":
                                category = "Hazard"
                            else:
                                category = "Bloom Reported"

                            record = {
                                "Waterbody_Name": waterbody_name,
                                "Category": category,
                                "Bloom_Date": update_date,  # Use the table update date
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
                logger.error(f"Error scraping Kansas HAB data: {str(e)}")
                return pd.DataFrame()
            finally:
                await browser.close()

    def deduplicate_records(self, current_df, existing_df):
        """KS-specific deduplication: Only keep NEW blooms (not in previous batch)

        This tracks bloom START events, not ongoing status.
        Only waterbodies that appear in current scrape but not in previous batch are considered new.
        """
        if current_df is None or current_df.empty:
            return current_df

        if existing_df is None or existing_df.empty:
            logger.info(f"---> KS: No existing data found, treating all {len(current_df)} records as new blooms")
            return current_df

        # Get the most recent batch for KS
        previous_batch = self.get_previous_batch(existing_df)

        if previous_batch.empty:
            logger.info(f"---> KS: No previous batch found, treating all {len(current_df)} records as new blooms")
            return current_df

        # Get waterbody names from previous batch
        previous_waterbodies = set(previous_batch['Waterbody_Name'].str.lower().str.strip())

        # Filter current records to only include waterbodies NOT in previous batch
        original_count = len(current_df)
        new_records = []

        for _, record in current_df.iterrows():
            waterbody_name = record['Waterbody_Name'].lower().strip()
            if waterbody_name not in previous_waterbodies:
                new_records.append(record)

        filtered_df = pd.DataFrame(new_records)

        new_count = len(filtered_df)
        continuing_count = original_count - new_count

        logger.info(f"---> KS: Found {new_count} new blooms, {continuing_count} continuing blooms filtered out")

        return filtered_df

    def scrape(self, existing_df=None):
        """Main scrape method - runs the async Playwright scraper"""
        try:
            logger.info("======= Fetching HAB data for Kansas =======")

            # Run the async scraper
            df = asyncio.run(self.scrape_with_playwright())

            # Apply deduplication if enabled
            if self.deduplication_enabled and existing_df is not None:
                df = self.deduplicate_records(df, existing_df)

            if not df.empty:
                # Log the actual number of unique HAB records after processing
                logger.info(f"---> Found {len(df)} unique HAB records")

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = KSScraper("Kansas")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
