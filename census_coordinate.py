# script for getting census data from latitude/longitude

import requests
import json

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
    tiger_url = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/2/query"

    tract_radius = 0
    nearby_tracts = []
    while len(nearby_tracts) < 2:
        tract_radius += 10 # increment tract radius, starts at 10 initially
        nearby_tracts.clear() # clearing the list so no duplicate tracts 
        params = {
            "geometry": json.dumps({"x": lon, "y": lat}),
            "geometryType": "esriGeometryPoint", # sending a coordinate point as geometry info
            "inSR": 4326,  # spatial reference system (coordinate system) - WGS84 
            "spatialRel": "esriSpatialRelIntersects", # defines the spatial relationship 
            "distance": tract_radius, # can choose radius of the cluster, start at 10 then increment 
            "units": "esriSRUnit_Meter", # unit of measurement for distance
            "outFields": "GEOID",
            "returnGeometry": "false",
            "f": "json"
        }

        # appending the neighboring census tracts into a list
        tiger_info = requests.get(tiger_url, params=params).json()
        for f in tiger_info.get("features", []):
            if "attributes" in f and "GEOID" in f["attributes"]:
                nearby_tracts.append(f["attributes"]["GEOID"])
    
    info = [geo_id, nearby_tracts, state_str, state, county_str, county]
    print(info)

    return info

# add the code for coordinates -> census tract to google sheets to automate the process 
def census_coordinates(census_geoid, state, county):
    """
    uses ACS API to gather census data about given census tract 

    :param census_geoid: 11-digit GeoID as given by the geocode_census function 
    :param state: id representation of state 
    :param county: id representation of county
    :return: demographics (but can be varied based on what variables we pass into ACS API)
    """
    census_tract = census_geoid[5:] # converting 11-digit GeoID to just the 6-digit census tract code

    # column variable names of groups in ACS5
    variables = ["B02001_001E", "B02001_002E", "B02001_003E", "B02001_004E",
    "B02001_005E", "B02001_006E", "B02001_007E", "B02001_008E"]
    var_str = ",".join(variables)

    # using the GeoCoder API info for the ACS (acs5 for accuracy down to census tract)
    acs_url = f"https://api.census.gov/data/2023/acs/acs5?get={var_str}&for=tract:{census_tract}&in=state:{state}+county:{county}"
    # acs5 uses census tract, county, and state parameters and acs1 uses just county and state parameters
    acs_info = requests.get(acs_url).json()
    headers = acs_info[0]
    vals = acs_info[1]

    # combining the headers and population counts into a dictionary
    data = dict(zip(headers, list(map(int, vals))))
    total_population = int(data["B02001_001E"])
    demographics = {
        "White": data["B02001_002E"],
        "Black": data["B02001_003E"],
        "American Indian/Alaska Native": data["B02001_004E"],
        "Asian": data["B02001_005E"],
        "Native Hawaiian/Pacific Islander": data["B02001_006E"],
        "Some other race": data["B02001_007E"],
        "Two or more races": data["B02001_008E"]
    }

    # pretty print of all the data above
    print(f"Census Tract: {census_tract}, County: {county}, State: {state}")
    print(f"Total Population: {total_population}")
    print("Racial Demographics (%):")
    for race, count in demographics.items():
        print(f"  {race}: {count / total_population * 100:.2f}%")
    
    return demographics
    
 # example test coordinates
geocoded_ret = geocode_census(34.287651, -88.720831)
census_coordinates(geocoded_ret[0], geocoded_ret[3], geocoded_ret[5])