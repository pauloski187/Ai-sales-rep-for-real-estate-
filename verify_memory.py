import requests
import json

BASE_URL = "http://localhost:8000/api"
SESSION_ID = f"test_paul_{json.dumps(True)}" # Unique-ish session ID

def test_memory():
    print(f"--- Starting Memory Test for Session: {SESSION_ID} ---")
    
    # 1. First interaction: Introduce name
    msg1 = {"message": "Hi, I am Paul. I'm looking for a 3-bedroom villa in Lagos.", "session_id": SESSION_ID}
    print(f"Step 1: Sending -> {msg1['message']}")
    resp1 = requests.post(f"{BASE_URL}/chat", json=msg1)
    print(f"Step 1: Response -> {resp1.json().get('response')[:100]}...")
    
    # 2. Second interaction: Test recall
    msg2 = {"message": "What is my name and what am I looking for?", "session_id": SESSION_ID}
    print(f"\nStep 2: Sending -> {msg2['message']}")
    resp2 = requests.post(f"{BASE_URL}/chat", json=msg2)
    response_text = resp2.json().get('response')
    print(f"Step 2: Response -> {response_text}")
    
    if "Paul" in response_text and ("3-bedroom" in response_text or "villa" in response_text):
        print("\n✅ SUCCESS: Memory is working across turns!")
    else:
        print("\n❌ FAILURE: AI forgot context.")

    # 3. Third interaction: Test isolation
    msg3 = {"message": "Who was the previous user?", "session_id": "different_session"}
    print(f"\nStep 3: Sending to DIFFERENT SESSION -> {msg3['message']}")
    resp3 = requests.post(f"{BASE_URL}/chat", json=msg3)
    print(f"Step 3: Response -> {resp3.json().get('response')}")
    
    # 4. Fourth interaction: Test deletion
    print(f"\nStep 4: Clearing memory for {SESSION_ID}")
    del_resp = requests.delete(f"{BASE_URL}/chat/{SESSION_ID}")
    print(f"Step 4: DELETE Response -> {del_resp.json()}")
    
    msg4 = {"message": "What is my name?", "session_id": SESSION_ID}
    print(f"Step 4: Sending again after clearing -> {msg4['message']}")
    resp4 = requests.post(f"{BASE_URL}/chat", json=msg4)
    print(f"Step 4: Response -> {resp4.json().get('response')}")

if __name__ == "__main__":
    try:
        test_memory()
    except Exception as e:
        print(f"Error during test: {e}")
