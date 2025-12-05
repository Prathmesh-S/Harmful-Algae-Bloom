import importlib
import logging
import pandas as pd
import gspread
from typing import Dict, List

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Google Sheet configuration
SHEET_ID = "16JARUd3E5IpiKIMtDYHCzOBKNq6rBb3Xv5PVOaCljug"

class HABOrchestrator:
    def __init__(self):
        # State abbreviations mapping
        self.state_to_abbr: Dict[str, str] = {
            "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
            "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
            "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
            "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
            "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
            "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
            "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
            "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
            "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT",
            "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY"
        }
        
        # List of all states
        self.all_states = list(self.state_to_abbr.keys())

    def get_existing_data(self):
        """Pull existing data from Google Sheets for deduplication"""
        try:
            # Authenticate and open sheet
            gc = gspread.service_account(filename="plenary-keel-391203-2a82558b5221.json")
            sheet = gc.open_by_key(SHEET_ID)
            worksheet = sheet.worksheet("HAB Aggregation")

            # Get all data
            data = worksheet.get_all_records()
            if data:
                existing_df = pd.DataFrame(data)
                logger.info(f"Pulled {len(existing_df)} existing records from Google Sheets")
                return existing_df
            else:
                logger.info("No existing data found in Google Sheets")
                return pd.DataFrame()

        except Exception as e:
            logger.info(f"Could not pull existing data from Google Sheets: {str(e)}")
            return pd.DataFrame()

    def run_state_script(self, state, existing_df=None):
        """Run the scraper for a specific state"""
        try:
            abbr = self.state_to_abbr[state]
            module_name = f"{abbr}_HAB"

            try:
                module = importlib.import_module(f"HAB_States.{module_name}")
                scraper_class = getattr(module, f"{abbr}Scraper")
                scraper = scraper_class(state)
                df = scraper.scrape(existing_df)

                if not df.empty:
                    return df
                return pd.DataFrame()

            except ImportError:
                logger.info(f"{state}: not implemented, skipping")
                return pd.DataFrame()

        except Exception as e:
            logger.error(f"{state}: error - {str(e)}")
            return pd.DataFrame()
            
    def run_all_states(self):
        """Run scrapers for all states and combine results"""
        logger.info("Starting HAB Scraping")

        # Pull existing data once for deduplication
        existing_df = self.get_existing_data()

        all_new_data = []
        for state in self.all_states:
            df = self.run_state_script(state, existing_df)
            # Only include DataFrames that have actual data (not empty and not all NaN)
            if not df.empty and len(df) > 0 and not df.isna().all().all():
                all_new_data.append(df)

        if all_new_data:
            # Combine all new scraped data
            new_combined_df = pd.concat(all_new_data, ignore_index=True)

            # Combine existing data with new data (preserving historical records)
            if existing_df is not None and not existing_df.empty:
                combined_df = pd.concat([existing_df, new_combined_df], ignore_index=True)

                # Remove any duplicates that might have slipped through
                if 'Waterbody_Name' in combined_df.columns and 'Bloom_Date' in combined_df.columns and 'State' in combined_df.columns:
                    combined_df = combined_df.drop_duplicates(subset=['Waterbody_Name', 'Bloom_Date', 'State'])
            else:
                combined_df = new_combined_df

            logger.info(f"Completed HAB Scraping: {len(new_combined_df)} new records, {len(combined_df)} total records")
            return combined_df

        logger.info("Completed HAB Scraping: No data found")
        return existing_df if existing_df is not None else pd.DataFrame()
    
    def save_results(self, df, tab_name="HAB Aggregation"):
        """Append new records to Google Sheets"""
        if df is None or df.empty:
            logger.info("No new records to append")
            return False

        try:
            # Authenticate and open sheet
            gc = gspread.service_account(filename="plenary-keel-391203-2a82558b5221.json")
            sheet = gc.open_by_key(SHEET_ID)
            worksheet = sheet.worksheet(tab_name)

            # Sort by bloom date (most recent first)
            if 'Bloom_Date' in df.columns:
                df = df.copy()
                df['Bloom_Date'] = pd.to_datetime(df['Bloom_Date'], errors='coerce')
                df = df.sort_values('Bloom_Date', ascending=False)
                df['Bloom_Date'] = df['Bloom_Date'].dt.strftime('%Y-%m-%d')

            # Fill NaN values
            df = df.fillna("N/A")

            # Upload to specified tab
            worksheet = sheet.worksheet(tab_name)

            # Check if sheet is empty
            current_data = worksheet.get_all_values()
            if not current_data:
                # Empty sheet - add headers + data
                worksheet.update([df.columns.values.tolist()] + df.values.tolist())
                logger.info(f"Initialized sheet with {len(df)} HAB records")
            else:
                # Append to existing data
                values_to_add = df.values.tolist()
                next_row = len(current_data) + 1
                worksheet.insert_rows(values_to_add, next_row)

                # Sort by Bloom_Date column (most recent first)
                try:
                    # Find Bloom_Date column index (1-indexed for gspread)
                    headers = worksheet.row_values(1)
                    bloom_date_col = headers.index('Bloom_Date') + 1  # 1-indexed
                    worksheet.sort((bloom_date_col, 'des'))
                    logger.info(f"Appended {len(df)} new HAB records and sorted sheet by date")
                except Exception as sort_e:
                    logger.info(f"Appended {len(df)} new HAB records to '{tab_name}' tab (sort failed: {sort_e})")
            return True

        except Exception as e:
            logger.error(f"Failed to append to Google Sheets: {str(e)}")
            return False

if __name__ == "__main__":
    orchestrator = HABOrchestrator()

    # Get new scraped data
    new_results = orchestrator.run_all_states()

    # Get existing data from sheet
    old_results = orchestrator.get_existing_data()

    # Filter out records that already exist
    if not new_results.empty and old_results is not None and not old_results.empty:
        # Create sets of existing records for fast lookup
        existing_records = set()
        for _, row in old_results.iterrows():
            key = (row['Waterbody_Name'], row['Bloom_Date'], row['State'])
            existing_records.add(key)

        # Keep only new records
        new_records = []
        for _, row in new_results.iterrows():
            key = (row['Waterbody_Name'], row['Bloom_Date'], row['State'])
            if key not in existing_records:
                new_records.append(row)

        filtered_results = pd.DataFrame(new_records)
        logger.info(f"Filtered {len(new_results)} → {len(filtered_results)} new records")
    else:
        filtered_results = new_results

    # Append only new records
    success = orchestrator.save_results(filtered_results)
    if success:
        logger.info("HAB data aggregation completed successfully")
    else:
        logger.error("HAB data aggregation failed/did not update the sheet")