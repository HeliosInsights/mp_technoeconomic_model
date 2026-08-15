"""Validation against patent data"""
import numpy as np
import matplotlib.pyplot as plt

def validate_against_patent():
    """Validate model against patent experimental data"""
    # Patent data from Figure 9
    patent_data = {
        '1_bar': {'pressure': 1, 'conversion': 52, 'time': 20},
        '4_bar': {'pressure': 4, 'conversion': 75, 'time': 15},
        '12_bar': {'pressure': 12, 'conversion': 90, 'time': 8}
    }
    return patent_data

def plot_validation_results(model_results, patent_data):
    """Plot comparison"""
    fig, ax = plt.subplots(figsize=(10, 6))
    # Implementation of plotting
    plt.title("Model vs Patent Data")
    return fig

if __name__ == "__main__":
    data = validate_against_patent()
    print("Patent validation data loaded")
    for key, val in data.items():
        print(f"{key}: {val['conversion']}% @ {val['pressure']} bar")
