# script for getting census data from latitude/longitude

import requests
import json
import gspread 
import pandas as pd 
from time import sleep

#The Google Sheet Link ID for https://docs.google.com/spreadsheets/d/16JARUd3E5IpiKIMtDYHCzOBKNq6rBb3Xv5PVOaCljug/edit?gid=0#gid=0
SHEET_ID = "16JARUd3E5IpiKIMtDYHCzOBKNq6rBb3Xv5PVOaCljug" 
TAB_NAME = "SUKIE HAB AGGREGATION"

def geocode_census(lat, lon):
    """
    uses GeoCoder API to gather information about coordinates
    :param lat: latitude of coordinate
    :param lon: longitude of coordinate 
    :return: list of information about the coordinate (see below)
        list[0] = full 11-digit GeoID of the coordinate
        list[1] = list of nearby neighboring census tract GeoIDs
        list[2] = string representation of state
        list[3] = ID representation of state 
        list[4] = string representation of county 
        list[5] = ID representation of county
    """
    # grabbing census tract, state, and county info from the GeoCoder API
    geocode_url = f"https://geocoding.geo.census.gov/geocoder/geographies/coordinates?x={lon}&y={lat}&benchmark=Public_AR_Census2020&vintage=Census2020_Census2020&format=json"
    geocoded_info = requests.get(geocode_url).json()
    
    geo_id = geocoded_info['result']['geographies']['Census Tracts'][0]['GEOID'] # full 11-digit geoid
    census_tract = geocoded_info['result']['geographies']['Census Tracts'][0]['TRACT'] # just census tract
    state = geocoded_info['result']['geographies']['Counties'][0]['STATE'] # just state code
    state_str = geocoded_info['result']['geographies']['States'][0]['BASENAME'] # string version of state
    county = geocoded_info['result']['geographies']['Counties'][0]['COUNTY'] # just county code
    county_str = geocoded_info['result']['geographies']['Counties'][0]['BASENAME'] # string version of county

    # tiger query for finding neighboring census tracts
    tiger_url = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/1/query"

    search_radius = 1000 # start with radius of 1000
    radius_incr = 500 # increment by 500 each iteration
    max_radius = 100000 
    neighboring_tract_set = set() # set to make sure there are no duplicate census tracts

    while len(neighboring_tract_set) < 2 and search_radius < max_radius:
        params = {
            "geometry": json.dumps({"x": lon, "y": lat}),
            "geometryType": "esriGeometryPoint",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", 
            "distance": search_radius, 
            "units": "esriSRUnit_Meter", 
            "outFields": "GEOID",
            "returnGeometry": "false",
            "f": "json"
        }

        try:
            tiger_info = requests.get(tiger_url, params=params).json()
            
            # process returns features (11-digit tracts or 15-digit blocks)
            for f in tiger_info.get("features", []):
                if "attributes" in f and "GEOID" in f["attributes"]:
                    full_geoid = f["attributes"]["GEOID"]
                    
                    # truncate to the 11-digit Census Tract GEOID
                    # this handles both 11-digit tract and 15-digit block IDs
                    if len(full_geoid) >= 11:
                        tract_geoid = full_geoid[:11] 
                        
                        # only add it to the set if it is not the starting tract
                        if tract_geoid != geo_id:
                            neighboring_tract_set.add(tract_geoid)
        except Exception as e:
            print(f"Error fetching data at radius {search_radius}m: {e}")
            # if there's an error, break the loop 
            break
        
        search_radius += radius_incr
    
    nearby_tracts = list(neighboring_tract_set)
    
    info = [geo_id, nearby_tracts, state_str, state, county_str, county]
    print(info)

    return info
    
 # example test coordinates
geocode_census(34.287651, -88.720831)

def update_sheet_with_census():
    gc = gspread.service_account(filename="plenary-keel-391203-2a82558b5221.json")
    sheet = gc.open_by_key(SHEET_ID)
    ws = sheet.worksheet(TAB_NAME)

    df = pd.DataFrame(ws.get_all_records())

    new_cols = ["census_geoid", "neighboring_tracts", "county"]

    for col in new_cols:
        if col not in df.columns:
            df[col] = ""
    
    rows_processed = 0
    max_rows = 20 # cap for testing

    for idx, row in df.iterrows():
        if rows_processed >= max_rows:
            break
        if row.get("census_geoid") not in (None, "", "N/A"):
            continue

        lat = row["latitude"]
        lon = row["longitude"]

        # skip empty coords
        if lat in ("", "N/A", None) or lon in ("", "N/A", None):
            continue 

        try:
            geo_id, neighbors, state_str, state, county_str, county = geocode_census(lat, lon)
            df.at[idx, "census_geoid"] = geo_id 
            df.at[idx, "neighboring_tracts"] = ", ".join(neighbors)
            df.at[idx, "county"] = county_str 
            rows_processed += 1
        except Exception as e:
            continue

        sleep(0.4)

    ws.clear()
    ws.update([df.columns.values.tolist()] + df.values.tolist())

if __name__ == "__main__":
    update_sheet_with_census()
    