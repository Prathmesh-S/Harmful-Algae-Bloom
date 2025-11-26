from abc import ABC, abstractmethod
import logging
import pandas as pd
import math
import requests
import os

# Get logger without reconfiguring (avoid duplicate handlers)
logger = logging.getLogger(__name__)

class StateScraper(ABC):
    def __init__(self, state):
        self.state = state
        self.deduplication_enabled = False  # Override in subclasses that need deduplication
    
    @abstractmethod
    def scrape(self, existing_df=None):
        """Scrape HAB data from state source

        Args:
            existing_df (pandas.DataFrame, optional): Existing data for deduplication

        Returns:
            pandas.DataFrame: DataFrame containing HAB data
        """
        pass
    
    def convert_to_degrees(self, x, y):
        """Convert Web Mercator coordinates (EPSG:3857) to WGS84 degrees (EPSG:4326)
        
        Args:
            x: Web Mercator x-coordinate (longitude)
            y: Web Mercator y-coordinate (latitude)
            
        Returns:
            tuple: (longitude_degrees, latitude_degrees)
        """
        if x is None or y is None:
            return None, None
            
        # Constants
        earth_radius = 6378137.0  # Earth radius in meters
        
        # Convert longitude from Web Mercator to degrees
        lon_degrees = (x * 180) / (math.pi * earth_radius)
        
        # Convert latitude from Web Mercator to degrees
        lat_radians = math.atan(math.sinh(y / earth_radius))
        lat_degrees = math.degrees(lat_radians)
        
        # Round to 6 decimal places (about 10 cm precision)
        lon_degrees = round(lon_degrees, 6)
        lat_degrees = round(lat_degrees, 6)
        
        return lon_degrees, lat_degrees

    def get_previous_batch(self, existing_df):
        """Get the most recent batch of data for this state

        Args:
            existing_df (pandas.DataFrame): All existing data

        Returns:
            pandas.DataFrame: Most recent batch for this state
        """
        if existing_df is None or existing_df.empty:
            return pd.DataFrame()

        # Filter to this state's data (make explicit copy to avoid SettingWithCopyWarning)
        state_data = existing_df[existing_df['State'] == self.state].copy()

        if state_data.empty:
            return pd.DataFrame()

        # Find the most recent date and get that batch
        if 'Bloom_Date' in state_data.columns:
            state_data.loc[:, 'Bloom_Date'] = pd.to_datetime(state_data['Bloom_Date'], errors='coerce')
            most_recent_date = state_data['Bloom_Date'].max()
            previous_batch = state_data[state_data['Bloom_Date'] == most_recent_date]
            return previous_batch

        return pd.DataFrame()

    def deduplicate_records(self, current_df, existing_df):
        """Remove duplicate records based on state-specific logic

        Args:
            current_df (pandas.DataFrame): Newly scraped data
            existing_df (pandas.DataFrame): Existing data from sheets

        Returns:
            pandas.DataFrame: Filtered data with duplicates removed
        """
        if not self.deduplication_enabled or current_df is None or current_df.empty:
            return current_df

        if existing_df is None or existing_df.empty:
            return current_df

        # Default implementation: no deduplication
        # Subclasses should override for custom logic
        return current_df

    def geocode_waterbody(self, name, location):
        """Geocode a waterbody using OpenStreetMap Nominatim (free, no API key)

        Args:
            name (str): Waterbody name
            location (str): Location/city/town

        Returns:
            tuple: (latitude, longitude) or (None, None) if geocoding fails
        """
        try:
            query = f"{name}, {location}, {self.state}, USA"
            url = "https://nominatim.openstreetmap.org/search"

            params = {
                'q': query,
                'format': 'json',
                'limit': 1,
                'countrycodes': 'us'
            }

            # Add user agent to comply with Nominatim usage policy
            headers = {
                'User-Agent': 'HAB-Data-Aggregation-Project/1.0'
            }

            response = requests.get(url, params=params, headers=headers, timeout=10)
            response.raise_for_status()

            data = response.json()
            if data:
                lat = float(data[0]['lat'])
                lon = float(data[0]['lon'])
                logger.debug(f"Geocoded {name}, {location}, {self.state}: {lat}, {lon}")
                return lat, lon
            else:
                return None, None

        except Exception as e:
            logger.info(f"---> Geocoding error for {name}, {location}, {self.state}: {str(e)}")
            return None, None

    def geocode_waterbody_google(self, name, location):
        """Geocode a waterbody using Google Geocoding API (premium service)

        Args:
            name (str): Waterbody name
            location (str): Location/city/town

        Returns:
            tuple: (latitude, longitude) or (None, None) if geocoding fails
        """
        try:
            api_key = os.getenv('GOOGLE_GEOCODE_API_KEY')
            if not api_key:
                logger.warning("GOOGLE_GEOCODE_API_KEY environment variable not set")
                return None, None

            query = f"{name}, {location}, {self.state}, USA"
            url = "https://maps.googleapis.com/maps/api/geocode/json"

            params = {
                'address': query,
                'key': api_key,
                'region': 'us'
            }

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()

            if data.get('status') == 'OK' and data.get('results'):
                location_data = data['results'][0]['geometry']['location']
                lat = float(location_data['lat'])
                lon = float(location_data['lng'])
                logger.debug(f"Google geocoded {name}, {location}, {self.state}: {lat}, {lon}")
                return lat, lon
            else:
                logger.info(f"Google geocoding failed for {name}, {location}, {self.state}: {data.get('status', 'Unknown error')}")
                return None, None

        except Exception as e:
            logger.info(f"---> Google geocoding error for {name}, {location}, {self.state}: {str(e)}")
            return None, None

    def standardize_data(self, df):
        """Standardize HAB data format - shared processing for all state scrapers"""
        if df is None or df.empty:
            return df

        # Standardize waterbody names
        df["Waterbody_Name"] = df["Waterbody_Name"].str.title()

        # Ensure date column is properly formatted
        df["Bloom_Date"] = pd.to_datetime(df["Bloom_Date"], errors="coerce")

        # Sort by date (most recent first)
        df = df.sort_values(by="Bloom_Date", ascending=False)

        # Keep one record for each unique (waterbody, date) combination
        df = df.drop_duplicates(subset=["Waterbody_Name", "Bloom_Date"])

        # Convert back to string format for consistency
        df["Bloom_Date"] = df["Bloom_Date"].dt.strftime('%Y-%m-%d')

        return df

    def save_data(self, df, output_file=None):
        """Save data to CSV file"""
        if df is None or df.empty:
            logger.info(f"No data found for {self.state}")
            return False
            
        if output_file is None:
            output_file = f"{self.state.replace(' ', '_')}_HAB_data.csv"
                
        df.to_csv(output_file, index=False)
        logger.info(f"Data saved to {output_file}")
        return True