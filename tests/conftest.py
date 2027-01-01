import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import pytest


@pytest.fixture(scope="session", autouse=True)
def risk_model_ready():
    """Retrains the RiskVault model once if this computer's libraries differ from the ones the saved model was built with."""
    from creditpilot import components
    components.riskvault_ensure()
