import asyncio
import pandas as pd
import logging
import time
from datetime import datetime
from playwright.async_api import async_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class MAScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.mass.gov/lists/algae-information"
        self.algae_info_url = "https://www.mass.gov/lists/algae-information"
        self.deduplication_enabled = True  # MA needs deduplication for bloom start tracking

    async def scrape_with_playwright(self):
        """Scrape HAB data using Playwright for JavaScript handling"""
        async with async_playwright() as p:
            # Launch browser
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()

            try:
                # Step 1: Go to the main algae information page
                await page.goto(self.algae_info_url)
                await page.wait_for_load_state('networkidle')

                # Step 2: Find and click the HAB advisory button to expand it
                hab_button = page.locator('button').filter(has_text='Harmful Cyanobacterial Bloom Advisories in Massachusetts current as of')
                await hab_button.click()

                # Wait a moment for the content to expand
                await page.wait_for_timeout(1000)

                # Step 3: Extract the current advisory URL from the expanded content
                advisory_link = page.locator('a').filter(has_text='This list includes waterbodies that have been reported to DPH')
                href = await advisory_link.get_attribute('href')

                if not href:
                    logger.error("---> Could not find current HAB advisory link")
                    return pd.DataFrame()

                # Convert relative URL to absolute if needed
                if href.startswith('/'):
                    href = f"https://www.mass.gov{href}"

                # Remove fragment identifier if present
                advisory_url = href.split('#')[0]

                # Step 4: Navigate to the advisory page
                await page.goto(advisory_url)
                await page.wait_for_load_state('networkidle')

                # Step 5: Extract waterbody information
                waterbodies = await page.evaluate('''() => {
                    // Find the list of waterbodies in the main content
                    const listItems = document.querySelectorAll('main li');

                    const waterbodies = [];
                    listItems.forEach(item => {
                        const text = item.textContent.trim();
                        // Only extract items that look like waterbody names (contain comma and location)
                        if (text && text.includes(',') && !text.includes('http') && text.length < 100) {
                            // Split by comma to get waterbody name and location
                            const parts = text.split(',');
                            if (parts.length >= 2) {
                                const waterbodyName = parts[0].trim();
                                const location = parts.slice(1).join(',').trim();
                                waterbodies.push({
                                    waterbody: waterbodyName,
                                    location: location,
                                    full_text: text
                                });
                            }
                        }
                    });

                    return waterbodies;
                }''')

                await browser.close()

                # Step 6: Process the extracted data and geocode waterbodies
                records = []
                for wb in waterbodies:
                    # Geocode each waterbody to get coordinates
                    lat, lon = self.geocode_waterbody(wb['waterbody'], wb['location'])

                    # Add small delay to be respectful to Nominatim
                    time.sleep(0.1)

                    record = {
                        "Waterbody_Name": wb['waterbody'],
                        "Category": "Bloom Reported",  # All listed waterbodies have active advisories
                        "Bloom_Date": datetime.now().strftime('%Y-%m-%d'),  # Current date since it's the active advisory
                        "longitude": lon,
                        "latitude": lat,
                        "State": self.state,
                        "Source": advisory_url  # Use the actual advisory URL as source
                    }
                    records.append(record)

                df = pd.DataFrame(records)

                # Standardize and process the data
                df = self.standardize_data(df)

                if not df.empty:
                    # Log results
                    logger.info(f"---> Found {len(df)} HAB records for Massachusetts")

                return df

            except Exception as e:
                logger.error(f"---> Error during Playwright scraping: {str(e)}")
                await browser.close()
                return pd.DataFrame()

    def scrape(self, existing_df=None):
        """Main scrape method - runs the async Playwright scraper"""
        try:
            logger.info("======= Fetching HAB data for Massachusetts =======")

            # Run the async scraper
            df = asyncio.run(self.scrape_with_playwright())

            # Apply deduplication if enabled
            if self.deduplication_enabled and existing_df is not None:
                df = self.deduplicate_records(df, existing_df)

            return df

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

    def deduplicate_records(self, current_df, existing_df):
        """MA-specific deduplication: Only keep NEW blooms (not in previous batch)

        This tracks bloom START events, not ongoing status.
        Only waterbodies that appear in current scrape but not in previous batch are considered new.
        """
        if current_df is None or current_df.empty:
            return current_df

        if existing_df is None or existing_df.empty:
            logger.info(f"---> MA: No existing data found, treating all {len(current_df)} records as new blooms")
            return current_df

        # Get the most recent batch for MA
        previous_batch = self.get_previous_batch(existing_df)

        if previous_batch.empty:
            logger.info(f"---> MA: No previous batch found, treating all {len(current_df)} records as new blooms")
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

        logger.info(f"---> MA: Found {new_count} new blooms, {continuing_count} continuing blooms filtered out")

        return filtered_df

if __name__ == "__main__":
    scraper = MAScraper("Massachusetts")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} HAB records:")
        print(df.head())
    else:
        print("No HAB data found")
