## Unit Cost Calculation Bot

Created this script for an internship a while ago to help the logistics team understand what parts cost the most and least to ship.


This project contains a small Python script that:

- **Reads shipment, product dimension, and weight data from CSV files**
- **Calculates per-part unit costs based on volumetric or actual weight**
- **Optionally updates a Google Sheet with the resulting averaged unit costs**

All file paths, sheet names, and credential references in the script have been replaced with **EXAMPLE** or dummy values so that this repository is safe to share publicly.

### Requirements

- Python 3.9+ (other recent versions will likely work)
- Packages listed in `requirements.txt`
- Your own CSV files containing:
  - Shipment data
  - Product dimensions (including barcode, volume, and weight)
  - Shipment weight data
- A Google Cloud service account JSON key with access to the target Google Sheet (not included in this repo).

### Installation

1. **Create and activate a virtual environment (optional but recommended):**

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. **Install dependencies:**

```bash
pip install -r requirements.txt
```

### Configuration

Open `Revision4.py` and update the configurable constants at the top of the file:

- **`SHIPMENT_FILE_PATH`**: path to your shipment CSV file  
- **`PRODUCT_DIMENSIONS_PATH`**: path to your product dimensions CSV file  
- **`SHIPMENT_WEIGHT_FILE_PATH`**: path to your shipment weight CSV file  
- **`SERVICE_ACCOUNT_FILE`**: path to your Google service account JSON key file  
- **`SHEET_NAME`**: name of the Google Spreadsheet  
- **`WORKSHEET_NAME`**: name of the worksheet (tab) containing the BOM data  

These are currently set to EXAMPLE values and will not work until you replace them with your own.

### Running the Script

After configuring the paths and names:

```bash
python Revision4.py
```

The script will:

- Load and preprocess the shipment and product data
- Determine whether each shipment is charged by **actual** or **volumetric** weight
- Compute unit costs per part
- Print the averaged unit costs
- Attempt to update the specified Google Sheet with those costs

### Notes on Sensitive Data

- Original CSV files and credential JSON files are **not** included in this repository.
- All hard-coded, environment-specific paths and identifiers have been replaced with dummy or `EXAMPLE_*` values.
- For your own use, keep any real CSVs and credential files out of version control (see `.gitignore`).


