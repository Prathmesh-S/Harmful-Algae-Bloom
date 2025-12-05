#CSOAggregator.py
#This script downloads the latest EPA ECHO data, filters the data, and uploads it to a Google Sheet.
#This scripts is used to regularly update the Google Sheet with the latest EPA ECHO data automatically.


import requests
import zipfile
import os
import shutil
from pathlib import Path
import pandas as pd
import gspread

# Configuration
ZIP_URL = "https://echo.epa.gov/files/echodownloads/current_sewer_overflow_and_collection_systems_tables.zip"
DOWNLOAD_DIR = "downloaded_data"

#The Google Sheet Link ID for https://docs.google.com/spreadsheets/d/16JARUd3E5IpiKIMtDYHCzOBKNq6rBb3Xv5PVOaCljug/edit?gid=0#gid=0
SHEET_ID = "16JARUd3E5IpiKIMtDYHCzOBKNq6rBb3Xv5PVOaCljug" 
TARGET_FILES = [
    "sewer_overflow_bypass_report_events.csv",
    "sewer_overflow_bypass_receiving_waters.csv"
]

def download_zip(url, download_dir):
    """Download ZIP file"""
    print(f"Downloading from {url}...")
    Path(download_dir).mkdir(parents=True, exist_ok=True)
    
    zip_path = os.path.join(download_dir, "data.zip")
    response = requests.get(url, stream=True)
    response.raise_for_status()
    
    with open(zip_path, 'wb') as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)
    
    return zip_path

def extract_and_filter(zip_path, download_dir, target_files):
    """Extract ZIP and keep only target CSV files"""
    extract_dir = os.path.join(download_dir, "extracted")
    
    # Extract all files
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(extract_dir)
    
    # Move target files, delete others
    kept_files = []
    for root, dirs, files in os.walk(extract_dir):
        for file in files:
            file_path = os.path.join(root, file)
            if file in target_files:
                dest_path = os.path.join(download_dir, file)
                shutil.move(file_path, dest_path)
                kept_files.append(dest_path)
                print(f"Downloaded and temporarily stored this file: {file}")
    
    # Cleanup
    shutil.rmtree(extract_dir)
    os.remove(zip_path)
    
    return kept_files

def upload_ECHO_to_sheets(csv_files):
    """Upload merged CSV data to Google Sheets CSO Aggregation tab"""
    print("\nUploading to Google Sheets...")
    gc = gspread.service_account(filename="plenary-keel-391203-2a82558b5221.json")
    sheet = gc.open_by_key(SHEET_ID)

    # Join the events and waterbodies datasets for the "CSO Aggregation" tab
    events_path = [f for f in csv_files if "report_events" in f][0]
    waters_path = [f for f in csv_files if "receiving_waters" in f][0]

    events_df = pd.read_csv(events_path).fillna("N/A")
    waters_df = pd.read_csv(waters_path).fillna("N/A")

    waters_grouped = waters_df.groupby('sewer_overflow_bypass_event_key')['name_receiving_water'].apply(lambda x: ', '.join(x)).reset_index()
    waters_grouped.columns = ['sewer_overflow_bypass_event_key', 'affected_waterbodies']

    merged_df = events_df.merge(waters_grouped, on='sewer_overflow_bypass_event_key', how='left')
    merged_df['affected_waterbodies'] = merged_df['affected_waterbodies'].fillna("N/A")

    # Keep only relevant columns
    keep_cols = [
        'permit_identifier',
        'program_report_received_date',
        'program_report_start_date',
        'program_report_end_date',
        'sewer_overflow_bypass_description_text',
        'latitude_measure',
        'longitude_measure',
        'sewer_overflow_bypass_duration_hours',
        'sewer_overflow_bypass_discharge_volume_gallons',
        'collection_system_population',
        'affected_waterbodies'
    ]
    merged_df = merged_df[keep_cols]

    merged_df['program_report_received_date'] = pd.to_datetime(merged_df['program_report_received_date'])
    merged_df = merged_df.sort_values('program_report_received_date', ascending=False)
    merged_df['program_report_received_date'] = merged_df['program_report_received_date'].astype(str)

    worksheet = sheet.worksheet("CSO Aggregation")
    worksheet.clear()
    worksheet.update([merged_df.columns.values.tolist()] + merged_df.values.tolist())
    print(f"Uploaded merged dataset to 'CSO Aggregation'")

def main():
    """Main execution"""
    print("=== EPA ECHO Data Download Started ===\n")
    
    zip_path = download_zip(ZIP_URL, DOWNLOAD_DIR)
    csv_files = extract_and_filter(zip_path, DOWNLOAD_DIR, TARGET_FILES)
    upload_ECHO_to_sheets(csv_files)
    
    # Cleanup
    shutil.rmtree(DOWNLOAD_DIR)
    print("\n=== Complete ===")

if __name__ == "__main__":
    main()

