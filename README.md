# SPARK JMCL: MISI Sewage and Algae Blooms Project

**Team:** Prathmesh Sonawane (CS '26), Riddhi Kasralikar (CS '27), Shrey Jain (CS '26), Srushti Karve (DS '27), Sukie Zhang (CS '26)

![Algae Project Poster](/Images/AlgaePoster.png)

## 🌊 Project Mission

The long-term goal of this initiative is to build a comprehensive warning system for **Harmful Algae Blooms (HABs)** by tracking their relationship with **Combined Sewer Overflows (CSOs)** and nonpoint source pollution. 

However, before a real-time warning system could be deployed, our team needed to build the necessary data infrastructure and analytical tools to understand the underlying patterns. **We did not build the final detector; rather, we built the suite of tools required to create it.**

Our work this semester focused on three foundational pillars:
1.  **Data Infrastructure:** Solving the problem of federal data fragmentation by automating the aggregation of disparate state and federal datasets.
2.  **Correlation Research:** Trying to bridge the gap between understanding if CSOs lead to HABs, and if so, creating connections between past CSOs and HABs.
3.  **Environmental Justice Context:** Analyzing demographic data to ensure future warning systems prioritize communities that are disproportionately affected by CSOs and HABs

---

## 📂 Deliverables & Tools

We developed a modular suite of tools handling data aggregation, spatial analysis, and detection.

### 1. Federal Data Aggregation Pipeline (Infrastructure)
**Lead:** Prathmesh Sonawane

There is no single federal API for real-time HAB data. Thus, we build our very own solution. 
* **What it does:** Daily automation scripts scrape HAB data from ~22 state websites (using ArcGIS API Endpoints and Playwright) and push federal CSO data (via EPA Echo) to a central Google Sheet database.
* **Tech:** Python, Docker, Google Cloud Run (Scheduled daily at 9:00 AM EST).
* **Result:** A continuously updated dataset that serves as the "source of truth" for the rest of the project's analysis tools.

### 2. CSO/HAB Correlation Tool (Research)
**Lead:** Riddhi Kasralikar

A statistical tool designed to determine if sewage overflows are a reliable predictor of algae blooms in the New England region.
* **Methodology:** The tool cleanses data and matches CSO locations to HAB events using a ~111 km radius (0 decimal place precision) to account for watershed flow (upstream/downstream effects).
* **Capabilities:**
    * Aggregates CSO events by count, duration, and volume.
    * Generates correlation matrices and scatter plots with trend lines.
* **Key Findings:** We found a strong correlation (**0.897**) between the *frequency* of CSO events and HABs, but a weak correlation (**0.252**) regarding the *volume* of discharge. This suggests frequency is the more critical metric for future warning systems.

### 3. Demographic & Environmental Justice Workflow (Context)
**Lead:** Srushti Karve & Sukie Zhang

A data analysis workflow to determine *who* is being affected by these environmental hazards.
* **Census Extraction Tool (Sukie):** An automation script that takes raw Lat/Long coordinates from our database and maps them to specific Census Tracts.
* **Analysis Notebook (Srushti):** Pulls American Community Survey (ACS) 5-year data to compare HAB-affected tracts against state averages. It analyzes variables such as race, income, poverty, and language.
* **Insight:** The tool highlighted that reported HABs appear mostly in wealthy, white, English-speaking areas (Median Income: ~$120k vs $98k). We interpret this not as biological reality, but as possibly a **reporting bias**—wealthier communities have the resources to test their water, while vulnerable communities may be suffering from undetected blooms. Even then, as only half of the states report HAB data, with many of those being incomplete data sets, our analysis may be statistically insignificant due to a small number of HAB records. 

### 4. HAB Analysis CLI (Detection Tooling)
**Lead:** Shrey Jain

A command-line interface (CLI) tool designed to help future researchers detect blooms using satellite imagery without relying solely on state reporting.
* **What it does:** Automates the retrieval of Sentinel-2 satellite imagery for specific coordinates and dates.
* **Analysis:** Utilizes **CyFi's machine learning models** to predict cyanobacteria density and classify severity based on WHO guidelines.
* **Output:** Generates time-series visualizations of bloom progression, allowing users to verify if a bloom occurred in a specific water body remotely.

---

## 🛠 Tech Stack

* **Languages:** Python
* **Cloud & DevOps:** Docker, Google Cloud Run
* **Data Science:** Pandas, NumPy, Matplotlib, Seaborn
* **APIs & Libraries:**
    * **Scraping:** Playwright, ArcGIS API
    * **ML/Satellite:** CyFi, Sentinel-2
    * **Demographics:** U.S. Census Bureau GeoCoder, ACS API

---

## 🔮 Future Work

This project is transferred to the next cohort with the following recommendations:
1.  **Expand the Correlation Model:** Apply the correlation tool to regions outside of New England to see if the CSO/HAB relationship holds federally.
2.  **Expand State HAB Aggregation:** As more states decide to publish their HAB data, the HAB aggregator should be ammended to include them.
4.  **Real-Time Alerting/Monitoring:** Create a pipeline that routinely monitors the location of new CSOs (that are already being collected) using our HAB Analysis CLI. If this pipeline finds increasing amounts of algae concentration, it may automatically alert the area as being prone to a HAB formation.
5.  **Create a Website** Create a map UI interface that presents all of our CSO/HAB data using their lat/long cords.

See the **Knowledge Transfer Sheet** here:  
[Knowledge Transfer Sheet](https://docs.google.com/document/d/1KaFLLust9WRe3DXIckw1D9ZCZ0iOcnBqg2HzKA8pfNQ/edit?tab=t.0)


---

## 👥 Team & Stakeholders

* **Clients:** Andrew Botolino, Anthony Chamberas, Brooke Williams
* **Project Manager:** Madison Marchionna
* **Organization:** BU Spark! Justice Media Co-Lab
