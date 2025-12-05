import asyncio
import pandas as pd
import logging
import time
from datetime import datetime
from playwright.async_api import async_playwright
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class INScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://www.in.gov/idem/algae/indiana-reservoir-and-lake-sampling-update/"
        self.deduplication_enabled = True  # IN needs deduplication for bloom start tracking

    async def scrape_with_playwright(self):
        """Scrape HAB data using Playwright for JavaScript handling"""
        async with async_playwright() as p:
            # Launch browser
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()

            try:
                # Step 1: Go to the main algae information page
                await page.goto(self.source)
                await page.wait_for_load_state('domcontentloaded')

                # Step 2: Extract beach advisory data from the "Beach Advisory Alert Level" section
                beaches = await page.evaluate('''() => {
                    // Find the "Beach Advisory Alert Level" section
                    const headings = document.querySelectorAll('h4');
                    let advisoryHeading = null;

                    headings.forEach(heading => {
                        if (heading.textContent.trim() === 'Sampling Results - Beach Advisory Alert Level') {
                            advisoryHeading = heading;
                        }
                    });

                    if (!advisoryHeading) {
                        return [];
                    }

                    // Find the list that follows this heading
                    let list = advisoryHeading.nextElementSibling;
                    while (list && list.tagName !== 'UL') {
                        list = list.nextElementSibling;
                    }

                    if (!list) {
                        return [];
                    }

                    // Extract the text from each list item
                    const beaches = [];
                    const listItems = list.querySelectorAll('li');

                    listItems.forEach(item => {
                        const text = item.textContent.trim();
                        if (text && text !== 'None') {
                            beaches.push(text);
                        }
                    });

                    return beaches;
                }''')

                await browser.close()

                # Step 3: Process the extracted data and geocode waterbodies
                records = []
                for beach_text in beaches:
                    # Keep the full beach name as waterbody (each beach is distinct)
                    waterbody_name = beach_text.strip()

                    # Try geocoding with the full beach text first
                    lat, lon = self.geocode_waterbody(waterbody_name, "Indiana")

                    # If that fails, try just the lake name part
                    if lat is None and lon is None and ' - ' in beach_text:
                        lake_name = beach_text.split(' - ', 1)[0].strip()
                        lat, lon = self.geocode_waterbody(lake_name, "Indiana")

                    # If free geocoding fails, try Google API as fallback (premium service)
                    if lat is None and lon is None:
                            # Try Google with full beach text
                            lat, lon = self.geocode_waterbody_google(waterbody_name, "Indiana")

                    # Add small delay to be respectful to free APIs (Google API has its own rate limits)
                    time.sleep(0.1)

                    record = {
                        "Waterbody_Name": waterbody_name,
                        "Category": "Bloom Reported",  # All listed beaches have active advisories
                        "Bloom_Date": datetime.now().strftime('%Y-%m-%d'),  # Current date since it's the active advisory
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
                    # Log results
                    logger.info(f"---> Found {len(df)} HAB records for Indiana")

                return df

            except Exception as e:
                logger.error(f"---> Error during Playwright scraping: {str(e)}")
                await browser.close()
                return pd.DataFrame()

    def scrape(self, existing_df=None):
        """Main scrape method - runs the async Playwright scraper"""
        try:
            logger.info("======= Fetching HAB data for Indiana =======")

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
        """IN-specific deduplication: Only keep NEW blooms (not in previous batch)

        This tracks bloom START events, not ongoing status.
        Only waterbodies that appear in current scrape but not in previous batch are considered new.
        """
        if current_df is None or current_df.empty:
            return current_df

        if existing_df is None or existing_df.empty:
            logger.info(f"---> IN: No existing data found, treating all {len(current_df)} records as new blooms")
            return current_df

        # Get the most recent batch for IN
        previous_batch = self.get_previous_batch(existing_df)

        if previous_batch.empty:
            logger.info(f"---> IN: No previous batch found, treating all {len(current_df)} records as new blooms")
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

        logger.info(f"---> IN: Found {new_count} new blooms, {continuing_count} continuing blooms filtered out")

        return filtered_df

if __name__ == "__main__":
    scraper = INScraper("Indiana")
    df = scraper.scrape()
    if not df.empty:
        print(f"Found {len(df)} HAB records:")
        print(df.head())
    else:
        print("No HAB data found")
