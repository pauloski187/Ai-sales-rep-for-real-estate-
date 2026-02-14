import requests
import json

BASE_URL = "http://localhost:8000/api"
SESSION_ID = "test_property_knowledge"

def test_property_knowledge():
    print(f"--- Starting Property Knowledge Test ---")
    
    # 1. Query by criteria
    msg1 = {"message": "Show me 3-bedroom homes under $500k", "session_id": SESSION_ID}
    print(f"Step 1: Sending -> {msg1['message']}")
    resp1 = requests.post(f"{BASE_URL}/chat", json=msg1)
    print(f"Step 1: Response -> {resp1.json().get('response')}\n")
    
    # 2. Specific feature check
    msg2 = {"message": "Does 123 Maple Street have a pool?", "session_id": SESSION_ID}
    print(f"Step 2: Sending -> {msg2['message']}")
    resp2 = requests.post(f"{BASE_URL}/chat", json=msg2)
    print(f"Step 2: Response -> {resp2.json().get('response')}\n")
    
    # 3. Neighborhood check
    msg3 = {"message": "Tell me about properties in West Austin", "session_id": SESSION_ID}
    print(f"Step 3: Sending -> {msg3['message']}")
    resp3 = requests.post(f"{BASE_URL}/chat", json=msg3)
    print(f"Step 3: Response -> {resp3.json().get('response')}\n")

if __name__ == "__main__":
    try:
        test_property_knowledge()
    except Exception as e:
        print(f"Error during test: {e}")
