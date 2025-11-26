import requests
import pandas as pd
import logging
from datetime import datetime, timedelta
from StateScraper import StateScraper

# Get logger without reconfiguring (avoid conflicts with other modules)
logger = logging.getLogger(__name__)

class CAScraper(StateScraper):
    def __init__(self, state):
        super().__init__(state)
        self.source = "https://mywaterquality.ca.gov/habs/resources/reports-map/"
        # Generate URL with current date
        today = datetime.now().strftime('%Y-%m-%d')
        self.csv_url = f"https://data.ca.gov/dataset/ab672540-aecd-42f1-9b05-9aad326f97ec/resource/c6a36b91-ad38-4611-8750-87ee99e497dd/download/bloom-report_{today}.csv"

    def scrape(self, existing_df=None):
        try:
            logger.info(f"======= Fetching HAB data for {self.state} =======")

            # Download the CSV data
            logger.info(f"Downloading HAB data from California Open Data Portal...")
            response = requests.get(self.csv_url)
            response.raise_for_status()

            # Parse CSV data
            df = pd.read_csv(pd.io.common.StringIO(response.text))

            records = []

            for _, row in df.iterrows():
                try:
                    # Extract relevant fields
                    waterbody_name = str(row.get('Water_Body_Name', '')).strip()
                    if not waterbody_name or waterbody_name.lower() == 'nan':
                        continue

                    county = str(row.get('County', '')).strip()
                    latitude = row.get('Bloom_Latitude')
                    longitude = row.get('Bloom_Longitude')

                    # Parse date - prefer past dates, use most recent valid date
                    sample_date = None
                    past_dates = []
                    future_dates = []

                    # Try all date fields and collect valid dates, separating past and future
                    date_fields = ['Observation_Date', 'Bloom_Date_Created', 'Advisory_Date', 'Case_Start_Date']
                    for date_field in date_fields:
                        date_str = str(row.get(date_field, '')).strip()
                        if date_str and date_str.lower() not in ('nan', 'none', ''):
                            try:
                                # Parse the date
                                if '/' in date_str:
                                    # MM/DD/YYYY format
                                    if len(date_str.split()) > 1:
                                        parsed_date = datetime.strptime(date_str, '%m/%d/%Y %I:%M:%S %p')
                                    else:
                                        parsed_date = datetime.strptime(date_str, '%m/%d/%Y')
                                else:
                                    # YYYY-MM-DD format or other
                                    parsed_date = datetime.strptime(date_str.split()[0], '%Y-%m-%d')

                                # Filter out obviously invalid dates (year > 2030 or year < 2000)
                                if parsed_date.year > 2030 or parsed_date.year < 2000:
                                    continue

                                # Separate past and future dates (within 7 days is considered current)
                                today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                                if parsed_date <= today + timedelta(days=7):
                                    past_dates.append(parsed_date)
                                else:
                                    # Allow future dates but mark them separately
                                    future_dates.append(parsed_date)

                            except ValueError:
                                continue

                    # Prefer past dates, but use future dates if no past dates available
                    if past_dates:
                        most_recent_date = max(past_dates)
                        sample_date = most_recent_date.strftime('%Y-%m-%d')
                    elif future_dates:
                        # Use the earliest future date (most likely to be correct)
                        earliest_future_date = min(future_dates)
                        sample_date = earliest_future_date.strftime('%Y-%m-%d')
                        logger.info(f"Using future date for {waterbody_name}: {sample_date}")
                    else:
                        logger.warning(f"No valid dates found for {waterbody_name}")
                        continue  # Skip records without valid dates

                    # Determine category based on advisory information
                    category = None

                    # Check both Advisory_Recommended and Reported_Advisory_Types fields
                    advisory_recommended = str(row.get('Advisory_Recommended', '')).strip()
                    reported_advisory = str(row.get('Reported_Advisory_Types', '')).strip()

                    # Combine both fields for checking
                    all_advisory_text = f"{advisory_recommended} {reported_advisory}".lower()

                    if 'danger' in all_advisory_text:
                        category = "Warning"  # Danger = highest risk level
                    elif 'warning' in all_advisory_text or 'closure' in all_advisory_text:
                        category = "Warning"  # Warning/Closure = high risk
                    elif 'caution' in all_advisory_text:
                        category = "Watch"    # Caution = moderate risk

                    # Only include records with advisories
                    if not category:
                        continue

                    # Get coordinates (use provided coordinates or attempt geocoding)
                    if pd.isna(latitude) or pd.isna(longitude) or str(latitude).strip() == '' or str(longitude).strip() == '':
                        # Attempt geocoding if coordinates not available
                        location_context = f"{county} County, California, USA" if county else "California, USA"
                        latitude, longitude = self.geocode_waterbody(waterbody_name, location_context)

                        if latitude is None or longitude is None:
                            latitude, longitude = self.geocode_waterbody_google(waterbody_name, location_context)

                    record = {
                        "Waterbody_Name": waterbody_name,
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

            df_result = pd.DataFrame(records)

            # Standardize and process the data
            df_result = self.standardize_data(df_result)

            if not df_result.empty:
                # Log the actual number of unique HAB records after processing
                logger.info(f"---> Found {len(df_result)} unique HAB records")

            return df_result

        except Exception as e:
            logger.error(f"---> Error scraping data for {self.state}: {str(e)}")
            return pd.DataFrame()

if __name__ == "__main__":
    scraper = CAScraper("California")
    df = scraper.scrape()
    if not df.empty:
        print(df.head())
        print(f"\nTotal records: {len(df)}")
        coords_count = df[['latitude', 'longitude']].notna().all(axis=1).sum()
        print(f"Records with coordinates: {coords_count} ({coords_count/len(df)*100:.1f}%)")
    else:
        print("No data found")
