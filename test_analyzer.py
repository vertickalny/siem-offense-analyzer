import json
import sys
from fastapi.testclient import TestClient
from service import app

client = TestClient(app)


def test_analyze():
    try:
        with open("Offense", "r", encoding="utf-8") as f:
            offense_data = json.load(f)
    except FileNotFoundError:
        print("Test file 'Offense' not found.", file=sys.stderr)
        sys.exit(1)

    response = client.post("/analyze", json=offense_data)

    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"

    result = response.json()
    required = ["summary", "classification", "justification", "recommended_action", "confidence_score"]
    missing = [k for k in required if k not in result]
    assert not missing, f"Missing fields in response: {missing}"

    print("Test passed.")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    test_analyze()
