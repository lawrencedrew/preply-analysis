"""
Preply Performance Dashboard — Flask web app

Provides a self-contained dashboard showing key KPIs,
pricing analysis, conversion metrics, and student insights.
"""

import os
import sys
from flask import Flask, render_template, jsonify

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from analysis.kpi_model import load_all_data, compute_kpis

app = Flask(__name__)

# Cache KPIs on first load
_kpis = None


def get_kpis():
    global _kpis
    if _kpis is None:
        rows = load_all_data()
        _kpis = compute_kpis(rows)
        print(f"Loaded {len(rows)} rows, computed KPIs")
    return _kpis


@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/kpis")
def api_kpis():
    return jsonify(get_kpis())


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)