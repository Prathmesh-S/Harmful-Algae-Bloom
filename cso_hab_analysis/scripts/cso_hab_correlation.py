import ssl
import os
import pandas as pd

# ---------------------------------------------------------------------
#  SETUP
# ---------------------------------------------------------------------

ssl._create_default_https_context = ssl._create_unverified_context

# Google Sheet IDs
SHEET_ID = "16JARUd3E5IpiKIMtDYHCzOBKNq6rBb3Xv5PVOaCljug"
CSO_GID = "425645292"
HAB_GID = "2100669297"

# Resolve base project directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGED_PATH = os.path.join(BASE_DIR, "data", "merged_cso_hab_new_england.csv")
OUTPUT_PATH = os.path.join(BASE_DIR, "output", "correlation_results_new_england.txt")

# ---------------------------------------------------------------------
#  LOAD RAW DATA
# ---------------------------------------------------------------------

cso_url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={CSO_GID}"
hab_url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={HAB_GID}"

df_cso = pd.read_csv(cso_url)
df_hab = pd.read_csv(hab_url)

print("Raw CSO Data (rows 1-5):")
print(df_cso.head().to_string(index=range(1, 6)))
print()

# ---------------------------------------------------------------------
#  CLEAN + FILTER COLUMNS
# ---------------------------------------------------------------------

cso_cols = [
    "program_report_start_date",
    "program_report_end_date",
    "latitude_measure",
    "longitude_measure",
    "sewer_overflow_bypass_duration_hours",
    "sewer_overflow_bypass_discharge_volume_gallons"
]

df_cso = df_cso[cso_cols].dropna(subset=["latitude_measure", "longitude_measure"])

print("Filtered CSO Data (rows 1-5):")
print(df_cso.head().to_string(index=range(1, 6)))
print()

hab_cols = ["longitude", "latitude", "Category"]
df_hab = df_hab[hab_cols].dropna(subset=["latitude", "longitude"])

print("Filtered HAB Data (rows 1-5):")
print(df_hab.head().to_string(index=range(1, 6)))
print()

# ---------------------------------------------------------------------
#  FILTER TO NEW ENGLAND REGION
# ---------------------------------------------------------------------

print("="*60)
print("FILTERING TO NEW ENGLAND REGION")
print("="*60)
print("Bounds:")
print("  Latitude:   41.0°N  → 47.5°N")
print("  Longitude: -73.5°W → -66.5°W")
print("  States: ME, NH, VT, MA, RI, CT\n")

df_cso_ne = df_cso[
    (df_cso['latitude_measure'].between(41.0, 47.5)) &
    (df_cso['longitude_measure'].between(-73.5, -66.5))
].copy()

df_hab_ne = df_hab[
    (df_hab['latitude'].between(41.0, 47.5)) &
    (df_hab['longitude'].between(-73.5, -66.5))
].copy()

print(f"CSO records in New England: {len(df_cso_ne)}")
print(f"HAB records in New England: {len(df_hab_ne)}\n")

print("CSO Coverage:")
print(f"  Lat range: {df_cso_ne['latitude_measure'].min():.2f} → {df_cso_ne['latitude_measure'].max():.2f}")
print(f"  Lon range: {df_cso_ne['longitude_measure'].min():.2f} → {df_cso_ne['longitude_measure'].max():.2f}\n")

print("HAB Coverage:")
print(f"  Lat range: {df_hab_ne['latitude'].min():.2f} → {df_hab_ne['latitude'].max():.2f}")
print(f"  Lon range: {df_hab_ne['longitude'].min():.2f} → {df_hab_ne['longitude'].max():.2f}\n")

# ---------------------------------------------------------------------
#  TEST LAT/LON PRECISION LEVELS
# ---------------------------------------------------------------------

print("="*60)
print("TESTING PRECISION LEVELS IN NEW ENGLAND")
print("="*60)

for decimal_places in [2, 1, 0]:
    df_cso_temp = df_cso_ne.copy()
    df_hab_temp = df_hab_ne.copy()

    df_cso_temp["lat_round"] = df_cso_temp["latitude_measure"].round(decimal_places)
    df_cso_temp["lon_round"] = df_cso_temp["longitude_measure"].round(decimal_places)
    df_hab_temp["lat_round"] = df_hab_temp["latitude"].round(decimal_places)
    df_hab_temp["lon_round"] = df_hab_temp["longitude"].round(decimal_places)

    df_cso_temp["loc"] = df_cso_temp["lat_round"].astype(str) + "," + df_cso_temp["lon_round"].astype(str)
    df_hab_temp["loc"] = df_hab_temp["lat_round"].astype(str) + "," + df_hab_temp["lon_round"].astype(str)

    cso_locs = set(df_cso_temp["loc"])
    hab_locs = set(df_hab_temp["loc"])
    overlap = cso_locs.intersection(hab_locs)

    radius_km = [1.1, 11, 111][decimal_places]

    print(f"\n{decimal_places} decimal place(s) (~{radius_km} km):")
    print(f"  CSO locations: {len(cso_locs)}")
    print(f"  HAB locations: {len(hab_locs)}")
    print(f"  Overlapping locations: {len(overlap)}")

    if 0 < len(overlap) <= 20:
        print(f"  Matches: {sorted(overlap)}")

# ---------------------------------------------------------------------
#  APPLY BEST PRECISION (0 DECIMAL PLACES)
# ---------------------------------------------------------------------

best_decimal = 0
print(f"\n✓ Using {best_decimal} decimal place(s) for final analysis\n")

df_cso_ne["lat_round"] = df_cso_ne["latitude_measure"].round(best_decimal)
df_cso_ne["lon_round"] = df_cso_ne["longitude_measure"].round(best_decimal)
df_hab_ne["lat_round"] = df_hab_ne["latitude"].round(best_decimal)
df_hab_ne["lon_round"] = df_hab_ne["longitude"].round(best_decimal)

df_cso_ne["loc"] = df_cso_ne["lat_round"].astype(str) + "," + df_cso_ne["lon_round"].astype(str)
df_hab_ne["loc"] = df_hab_ne["lat_round"].astype(str) + "," + df_hab_ne["lon_round"].astype(str)

# ---------------------------------------------------------------------
#  SUMMARIZE CSOs + HABs
# ---------------------------------------------------------------------

cso_summary = df_cso_ne.groupby("loc").agg({
    "program_report_start_date": "count",
    "sewer_overflow_bypass_duration_hours": "sum",
    "sewer_overflow_bypass_discharge_volume_gallons": "sum"
}).rename(columns={
    "program_report_start_date": "total_CSOs",
    "sewer_overflow_bypass_duration_hours": "total_duration_hours",
    "sewer_overflow_bypass_discharge_volume_gallons": "total_volume_gallons"
}).reset_index()

df_hab_ne["Category"] = df_hab_ne["Category"].str.lower()
hab_summary = df_hab_ne.groupby("loc").size().reset_index(name="total_HABs")
hab_severity = df_hab_ne.groupby(["loc", "Category"]).size().unstack(fill_value=0).reset_index()

# Merge CSO + HAB summaries
merged = cso_summary.merge(hab_summary, on="loc", how="inner")

if len(hab_severity) > 0:
    merged = merged.merge(hab_severity, on="loc", how="left")

# ---------------------------------------------------------------------
#  SAVE MERGED DATA
# ---------------------------------------------------------------------

merged.to_csv(MERGED_PATH, index=False)
print(f"✓ Saved merged dataset to: {MERGED_PATH}\n")

# ---------------------------------------------------------------------
#  CORRELATION ANALYSIS
# ---------------------------------------------------------------------

print("="*60)
print("NEW ENGLAND CORRELATION ANALYSIS")
print("="*60)
print(f"Overlap count: {merged.shape[0]}")
print(f"Precision: {best_decimal} decimal place(s)\n")

correlation_matrix = merged[
    ["total_CSOs", "total_HABs", "total_volume_gallons", "total_duration_hours"]
].corr()

# ---------------------------------------------------------------------
#  SAVE CORRELATION REPORT
# ---------------------------------------------------------------------

if merged.shape[0] > 0:

    with open(OUTPUT_PATH, "w") as f:
        f.write("CSO-HAB CORRELATION ANALYSIS - NEW ENGLAND REGION\n")
        f.write("="*50 + "\n\n")
        f.write("Analysis Date: 2025-12-01\n")
        f.write("Region: New England (ME, NH, VT, MA, RI, CT)\n")
        f.write("Precision: 0 decimal place(s) (~111 km radius)\n")
        f.write(f"Overlapping locations: {merged.shape[0]}\n")
        f.write(f"Total CSO events: {merged['total_CSOs'].sum()}\n")
        f.write(f"Total HAB events: {merged['total_HABs'].sum()}\n\n")

        f.write("CORRELATION MATRIX\n")
        f.write("-"*50 + "\n")
        f.write(str(correlation_matrix))
        f.write("\n\nINTERPRETATION:\n")
        f.write("- Values range from -1 to 1\n")
        f.write("- Positive correlation → variables rise together\n")
        f.write("- Values near 0 → weak/no linear relationship\n\n")

        f.write("KEY FINDINGS:\n")
        f.write(f"- CSO count ↔ HAB count: {merged['total_CSOs'].corr(merged['total_HABs']):.3f}\n")
        f.write(f"- CSO volume ↔ HAB count: {merged['total_volume_gallons'].corr(merged['total_HABs']):.3f}\n")

    print(f"✓ Saved correlation results to: {OUTPUT_PATH}\n")

else:
    print("⚠ No overlapping locations — no correlation report saved.")
    
# ---------------------------------------------------------------------
#  SCATTER PLOTS (SAVE TO output/plots/)
# ---------------------------------------------------------------------

import matplotlib.pyplot as plt
import numpy as np

# Create plots directory
PLOT_DIR = os.path.join(BASE_DIR, "output", "plots")
os.makedirs(PLOT_DIR, exist_ok=True)

def make_scatter(x, y, xlabel, ylabel, title, filename):
    plt.figure(figsize=(7, 5))
    plt.scatter(
        merged[x],
        merged[y],
        color="#1f77b4",
        edgecolor="black",
        linewidth=0.7,
        alpha=0.8
    )

    # Regression line
    m, b = np.polyfit(merged[x], merged[y], 1)
    plt.plot(merged[x], m * merged[x] + b, color="red", linewidth=1.5, label="Trend line")

    # Labels + styles
    plt.xlabel(xlabel, fontsize=12)
    plt.ylabel(ylabel, fontsize=12)
    plt.title(title, fontsize=14, weight="bold")
    plt.grid(alpha=0.3, linestyle="--")
    plt.legend()

    # Save
    save_path = os.path.join(PLOT_DIR, filename)
    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()

    print(f"✓ Saved plot: {save_path}")

# ---------------------------------------------------------------------
#  GENERATE ALL SCATTER PLOTS
# ---------------------------------------------------------------------

make_scatter(
    x="total_CSOs",
    y="total_HABs",
    xlabel="Total CSO Events",
    ylabel="Total HAB Events",
    title="CSO Count vs HAB Count (New England)",
    filename="cso_count_vs_hab_count.png"
)

make_scatter(
    x="total_volume_gallons",
    y="total_HABs",
    xlabel="Total CSO Volume (gallons)",
    ylabel="Total HAB Events",
    title="CSO Volume vs HAB Count (New England)",
    filename="cso_volume_vs_hab.png"
)

make_scatter(
    x="total_duration_hours",
    y="total_HABs",
    xlabel="Total CSO Duration (hours)",
    ylabel="Total HAB Events",
    title="CSO Duration vs HAB Count (New England)",
    filename="cso_duration_vs_hab.png"
)

print("\n✓ All scatter plots saved successfully\n")