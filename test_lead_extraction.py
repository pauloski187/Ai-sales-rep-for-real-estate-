"""Test lead extraction from conversations"""
import sys
import os

# Add the project root to sys.path to allow imports from 'backend'
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.services.lead_service import LeadExtractor
import json

# Initialize extractor
extractor = LeadExtractor()

print("🧪 Testing Lead Extraction Service\n")
print("=" * 70)

# Test 1: Hot Lead (has everything)
print("\n1️⃣ TEST: HOT LEAD")
print("-" * 70)
conversation1 = [
    {"role": "user", "content": "Hi, I'm Sarah Johnson, sarah.j@email.com, 512-555-0100"},
    {"role": "assistant", "content": "Hello Sarah! How can I help you today?"},
    {"role": "user", "content": "I need a 3-bedroom house under $500k in Central Austin. I need to move ASAP, like this month."},
    {"role": "assistant", "content": "Great! Let me find some properties for you."}
]

extracted1 = extractor.extract_lead_info(conversation1)
score1 = extractor.score_lead(extracted1)

print("📝 Extracted Data:")
print(json.dumps(extracted1, indent=2))
print(f"\n🔥 Lead Score: {score1.upper()}")
print(f"✅ Expected: HOT (has contact, budget, ready now)")

# Test 2: Warm Lead (some info, medium timeline)
print("\n" + "=" * 70)
print("\n2️⃣ TEST: WARM LEAD")
print("-" * 70)
conversation2 = [
    {"role": "user", "content": "I'm looking for a home with a pool and garage"},
    {"role": "assistant", "content": "Great! What's your budget?"},
    {"role": "user", "content": "Around $600k. Planning to buy in about 4-5 months. My email is john@test.com"},
]

extracted2 = extractor.extract_lead_info(conversation2)
score2 = extractor.score_lead(extracted2)

print("📝 Extracted Data:")
print(json.dumps(extracted2, indent=2))
print(f"\n🟡 Lead Score: {score2.upper()}")
print(f"✅ Expected: WARM (has email, budget, 3-6 month timeline)")

# Test 3: Cold Lead (just browsing, minimal info)
print("\n" + "=" * 70)
print("\n3️⃣ TEST: COLD LEAD")
print("-" * 70)
conversation3 = [
    {"role": "user", "content": "Just looking around, not ready to buy yet"},
    {"role": "assistant", "content": "No problem! I can still show you what's available"},
    {"role": "user", "content": "Maybe in a year or so. Just exploring."},
]

extracted3 = extractor.extract_lead_info(conversation3)
score3 = extractor.score_lead(extracted3)

print("📝 Extracted Data:")
print(json.dumps(extracted3, indent=2))
print(f"\n🔵 Lead Score: {score3.upper()}")
print(f"✅ Expected: COLD (just browsing, far timeline, no contact)")

# Test 4: Budget range extraction
print("\n" + "=" * 70)
print("\n4️⃣ TEST: BUDGET RANGE EXTRACTION")
print("-" * 70)
conversation4 = [
    {"role": "user", "content": "I'm looking for homes between $400k and $600k with 4 bedrooms"},
]

extracted4 = extractor.extract_lead_info(conversation4)

print("📝 Extracted Data:")
print(json.dumps(extracted4, indent=2))
print(f"✅ Expected: budget_min=400000, budget_max=600000, bedrooms=4")

print("\n" + "=" * 70)
print("\n✅ All lead extraction tests complete!\n")
