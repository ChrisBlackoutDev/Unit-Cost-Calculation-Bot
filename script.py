import pandas as pd
import gspread
from google.oauth2.service_account import Credentials

# Configurable constants (paths and identifiers deliberately set to EXAMPLE values for public sharing)
SHIPMENT_FILE_PATH = "EXAMPLE_shipment.csv"
PRODUCT_DIMENSIONS_PATH = "EXAMPLE_product_dimensions.csv"
SHIPMENT_WEIGHT_FILE_PATH = "EXAMPLE_weight.csv"
SERVICE_ACCOUNT_FILE = "EXAMPLE_service_account.json"
SHEET_NAME = "EXAMPLE_SHEET_NAME"
WORKSHEET_NAME = "EXAMPLE_WORKSHEET_NAME"
PART_NUMBER_COL_INDEX = 20  # Column U (0-based)
COST_COL_INDEX = 42  # Column AQ (0-based)
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]

def extract_item_id(order_line):
    """Extract item ID (number inside []) from order line."""
    start = order_line.find("[") + 1
    end = order_line.find("]")
    return order_line[start:end] if start > 0 and end > start else None

def load_data():
    """Load and preprocess all CSV data."""
    # Shipment data
    df_shipment = pd.read_csv(SHIPMENT_FILE_PATH)
    df_shipment['Display Name'] = df_shipment['Display Name'].ffill()
    
    # Group for shipments, quantities, and costs
    shipment_groups = df_shipment.groupby('Display Name')
    shipment_dict = shipment_groups['Packing/Purchase Order Line'].apply(
        lambda x: [extract_item_id(line) for line in x.dropna() if extract_item_id(line)]
    ).to_dict()
    quantity_dict = shipment_groups['Packing/Quantity'].apply(list).to_dict()
    cost_dict = shipment_groups['Planned Shipment Costs/Actual Amt'].first().to_dict()  # Unique per shipment
    
    # Product dimensions
    df_dimensions = pd.read_csv(PRODUCT_DIMENSIONS_PATH)
    volume_dict = dict(zip(df_dimensions['Barcode'], df_dimensions['Carton Volume']))
    weight_dict = dict(zip(df_dimensions['Barcode'], df_dimensions['Weight']))
    
    # Weight data
    df_weight = pd.read_csv(SHIPMENT_WEIGHT_FILE_PATH)
    df_weight['Display Name'] = df_weight['Display Name'].ffill()
    weight_groups = df_weight.groupby('Display Name')
    gross_weight_dict = weight_groups['Shipment Packages/Gross Weight'].apply(
        lambda x: [float(w) if pd.notna(w) else "N/A" for w in x]
    ).to_dict()
    volume_weight_dict = weight_groups['Shipment Packages/Volume Weight'].apply(
        lambda x: [float(vw) if pd.notna(vw) else "N/A" for vw in x]
    ).to_dict()
    chargeable_weight_dict = df_weight.drop_duplicates(subset=['Display Name']) \
        .set_index('Display Name')['Chargeable Weight'] \
        .apply(lambda x: float(x) if pd.notna(x) else "N/A").to_dict()
    
    # Total weights
    total_gross_weight_dict = {k: round(sum(w for w in v if w != "N/A"), 2) for k, v in gross_weight_dict.items()}
    total_volume_weight_dict = {k: round(sum(vw for vw in v if vw != "N/A"), 2) for k, v in volume_weight_dict.items()}
    
    return (shipment_dict, quantity_dict, cost_dict, volume_dict, weight_dict,
            gross_weight_dict, volume_weight_dict, chargeable_weight_dict,
            total_gross_weight_dict, total_volume_weight_dict)

def determine_charge_type(chargeable_weight_dict, total_gross_weight_dict, total_volume_weight_dict):
    """Determine charge type for each shipment."""
    charge_type_dict = {}
    for shipment_id, charge_weight in chargeable_weight_dict.items():
        gross = total_gross_weight_dict.get(shipment_id, "N/A")
        vol = total_volume_weight_dict.get(shipment_id, "N/A")
        
        try:
            charge_weight = float(charge_weight) if charge_weight != "N/A" else None
            gross = float(gross) if gross != "N/A" else None
            vol = float(vol) if vol != "N/A" else None
        except ValueError:
            charge_weight = gross = vol = None
        
        if charge_weight is None:
            charge_type = "N/A"
        elif gross is not None and round(charge_weight, 2) == round(gross, 2):
            charge_type = "Actual Weight"
        elif vol is not None and round(charge_weight, 2) == round(vol, 2):
            charge_type = "Volumetric Weight"
        else:
            charge_type = "Unknown"
        
        charge_type_dict[shipment_id] = charge_type
    return charge_type_dict

def calculate_volumetric_unit_costs(shipment_dict, quantity_dict, cost_dict, volume_dict, charge_type_dict):
    """Calculate unit costs for volumetric shipments."""
    unit_costs = {}
    for shipment_id, parts in shipment_dict.items():
        if charge_type_dict.get(shipment_id) != "Volumetric Weight":
            continue
        quantities = quantity_dict.get(shipment_id, [])
        shipment_cost = cost_dict.get(shipment_id, "N/A")
        volumes = [volume_dict.get(part, 0) for part in parts]
        total_volumes = [round(q * v, 2) for q, v in zip(quantities, volumes)]
        total_shipment_volume = sum(total_volumes)
        
        if total_shipment_volume <= 0 or shipment_cost == "N/A" or len(parts) != len(quantities):
            continue
        
        percentages = [round((tv / total_shipment_volume) * 100, 2) for tv in total_volumes]
        for i, part in enumerate(parts):
            cost = round(((percentages[i] / 100) * shipment_cost) / quantities[i], 2) if quantities[i] > 0 else "N/A"
            unit_costs.setdefault(part, []).append(cost)
    return unit_costs

def calculate_actual_weight_unit_costs(shipment_dict, quantity_dict, cost_dict, weight_dict, charge_type_dict):
    """Calculate unit costs for actual weight shipments."""
    unit_costs = {}
    for shipment_id, parts in shipment_dict.items():
        if charge_type_dict.get(shipment_id) != "Actual Weight":
            continue
        quantities = quantity_dict.get(shipment_id, [])
        shipment_cost = cost_dict.get(shipment_id, "N/A")
        weights = [weight_dict.get(part, "N/A") for part in parts]
        total_weights = [round(w * q, 2) if w != "N/A" else "N/A" for w, q in zip(weights, quantities)]
        total_shipment_weight = sum(tw for tw in total_weights if tw != "N/A")
        
        if total_shipment_weight <= 0 or shipment_cost == "N/A" or len(parts) != len(quantities):
            continue
        
        percentages = [round((tw / total_shipment_weight) * 100, 2) if tw != "N/A" else "N/A" for tw in total_weights]
        part_costs = [round((p / 100) * shipment_cost, 2) if p != "N/A" else "N/A" for p in percentages]
        for i, part in enumerate(parts):
            cost = round(part_costs[i] / quantities[i], 2) if part_costs[i] != "N/A" and quantities[i] > 0 else "N/A"
            unit_costs.setdefault(part, []).append(cost)
    return unit_costs

def average_unit_costs(volumetric_costs, actual_costs):
    """Combine and average unit costs per part."""
    combined = {}
    for part, costs in {**volumetric_costs, **actual_costs}.items():
        valid_costs = [c for c in costs if c != "N/A"]
        avg = round(sum(valid_costs) / len(valid_costs), 2) if valid_costs else "N/A"
        combined[part] = avg
    return combined

def update_google_sheet(averaged_costs):
    """Update Google Sheet with averaged costs."""
    creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    client = gspread.authorize(creds)
    worksheet = client.open(SHEET_NAME).worksheet(WORKSHEET_NAME)
    data = worksheet.get_all_values()
    
    updates = []
    for row_index, row in enumerate(data[1:], start=2):
        sheet_part = row[PART_NUMBER_COL_INDEX][:9]
        cost = averaged_costs.get(sheet_part, None)
        if cost is not None:
            cell = f"{chr(65 + COST_COL_INDEX)}{row_index}"  # e.g., 'AQ2'
            updates.append({"range": cell, "values": [[cost]]})
    
    if updates:
        worksheet.batch_update(updates)
        print(f"Updated {len(updates)} part numbers in batch mode.")
    else:
        print("No updates found.")

# Main execution
if __name__ == "__main__":
    (shipment_dict, quantity_dict, cost_dict, volume_dict, weight_dict,
     gross_weight_dict, volume_weight_dict, chargeable_weight_dict,
     total_gross_weight_dict, total_volume_weight_dict) = load_data()
    
    charge_type_dict = determine_charge_type(chargeable_weight_dict, total_gross_weight_dict, total_volume_weight_dict)
    
    volumetric_unit_costs = calculate_volumetric_unit_costs(shipment_dict, quantity_dict, cost_dict, volume_dict, charge_type_dict)
    actual_unit_costs = calculate_actual_weight_unit_costs(shipment_dict, quantity_dict, cost_dict, weight_dict, charge_type_dict)
    
    averaged_costs = average_unit_costs(volumetric_unit_costs, actual_unit_costs)
    
    print("Averaged Unit Costs (By Part Number):")
    for part, cost in averaged_costs.items():
        print(f"{part}: {cost}")
    
    update_google_sheet(averaged_costs)
    print("All matching part numbers have been updated successfully.")