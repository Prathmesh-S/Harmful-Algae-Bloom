# add the code for coordinates -> census tract to google sheets to automate the process 
def acs_data(census_geoid, state, county):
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