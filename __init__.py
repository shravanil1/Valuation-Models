"""
models/__init__.py

Model registry. To add a new valuation model:
  1. Create models/your_model.py
  2. Make sure it exposes: get_assumptions(), run(), print_results(), analyse_history()
  3. Import it below and add an entry to REGISTRY

main.py doesn't need to change — it just looks up the model by number.
"""

from models.dcf import DCFModel

REGISTRY = {
    "1": DCFModel,
    # Future models:
    # "2": CCAModel,
    # "3": EVMultiplesModel,
    # "4": PEModel,
    # "5": ReverseDCFModel,
}

MENU = """
  Select a valuation model:
  [1] DCF — Discounted Cash Flow        (available)
  [2] CCA — Comparable Company Analysis (coming soon)
  [3] EV/EBITDA Multiples               (coming soon)
  [4] P/E Valuation                     (coming soon)
  [5] Reverse DCF                       (coming soon)
"""
