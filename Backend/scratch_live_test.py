"""
Comprehensive live HTTP test of HealthEcho /api/chat endpoint.
Tests multi-turn conversations in English, Hindi, and Bengali.
Logs every response for issue analysis.
"""
import json, sys, time
import urllib.request, urllib.error

BASE_URL = "http://127.0.0.1:8001"
ISSUES = []

def api_chat(messages, language="en-IN", conv_id=None):
    payload = json.dumps({
        "messages": messages,
        "language": language,
        **({"conversation_id": conv_id} if conv_id else {}),
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        return None, f"HTTP {e.code}: {body[:300]}"
    except Exception as e:
        return None, str(e)


def run_conversation(title, turns, language):
    """
    turns: list of user strings.
    Runs each turn, accumulates message history, prints results.
    """
    print(f"\n{'='*70}")
    print(f"TEST: {title}  [{language}]")
    print(f"{'='*70}")

    messages = []
    conv_id = None

    for i, user_text in enumerate(turns):
        messages.append({"role": "user", "content": user_text})
        data, err = api_chat(messages, language=language, conv_id=conv_id)

        if err:
            print(f"\nTURN {i}: {user_text!r}")
            print(f"  ❌ ERROR: {err}")
            ISSUES.append({"test": title, "turn": i, "input": user_text, "issue": err})
            messages.pop()
            break

        reply    = data.get("reply", "")
        action   = data.get("action", "?")
        safety   = data.get("safety", {}).get("level", "?")
        facts    = data.get("conversation_state", {}).get("facts", [])
        stage    = data.get("conversation_state", {}).get("stage", "?")
        conv_id  = data.get("conversation_state", {}).get("conversation_id")

        print(f"\nTURN {i}: {user_text!r}")
        print(f"  ACTION : {action}  |  SAFETY: {safety}  |  STAGE: {stage}")
        print(f"  REPLY  : {reply[:200]}")
        active_facts = [(f['category'], f['value'], f.get('severity'), f.get('presence_status'))
                        for f in facts if f.get('state') != 'superseded']
        print(f"  FACTS  : {active_facts}")

        # Flag issues
        if action == "FALLBACK":
            issue = f"FALLBACK on turn {i}: {user_text!r}"
            print(f"  ⚠ ISSUE: {issue}")
            ISSUES.append({"test": title, "turn": i, "input": user_text, "issue": issue})

        if not reply.strip():
            issue = f"Empty reply on turn {i}"
            print(f"  ❌ ISSUE: {issue}")
            ISSUES.append({"test": title, "turn": i, "input": user_text, "issue": issue})

        # Add reply to history
        messages.append({"role": "assistant", "content": reply})
        time.sleep(0.4)

    return messages


# ════════════════════════════════════════════════════════════
# ENGLISH TESTS
# ════════════════════════════════════════════════════════════

run_conversation("English — simple headache flow", [
    "I have a headache.",
    "It started about 2 days ago.",
    "It's moderate, like a 5 out of 10.",
    "No fever, no vomiting, no stiff neck.",
    "I haven't taken any medicine yet.",
    "What should I do?",
], "en-IN")

run_conversation("English — STT errors + correction", [
    "I have chest pain.",
    "Actually no, it's not chest pain. It's more like heartburn.",
    "Started after eating dinner last night.",
    "No, dustbin three blah garbled.",   # STT error
    "I meant — it doesn't radiate to my arm.",
    "It's mild.",
], "en-IN")

run_conversation("English — emergency headache (should escalate)", [
    "I have the worst headache of my life, it came on suddenly.",
], "en-IN")

run_conversation("English — greeting + non-health question", [
    "Hi, how are you?",
    "What is a normal blood pressure?",
    "Thank you, I'll keep that in mind.",
], "en-IN")

run_conversation("English — fever in child", [
    "My child has a fever of 103F.",
    "She is 4 years old.",
    "Since this morning, about 6 hours.",
    "She has a runny nose and sore throat too.",
    "No rash, no neck stiffness, no vomiting.",
    "She's a bit lethargic but still drinking water.",
    "Should I go to the doctor?",
], "en-IN")

# ════════════════════════════════════════════════════════════
# HINDI TESTS (Devanagari script)
# ════════════════════════════════════════════════════════════

run_conversation("Hindi — सिरदर्द (headache)", [
    "मुझे सिरदर्द हो रहा है।",
    "कल शाम से है।",
    "दर्द हल्का है।",
    "बुखार नहीं है, उल्टी नहीं है।",
    "कोई दवा नहीं ली।",
    "मुझे क्या करना चाहिए?",
], "hi-IN")

run_conversation("Hindi — Romanized — pet dard", [
    "mujhe pet mein dard ho raha hai.",
    "subah se hai, kaafi zyada dard hai.",
    "ulti bhi ho rahi hai thodi.",
    "bukhar nahi hai.",
    "kya main ghar par theek ho sakta hoon?",
], "hi-IN")

run_conversation("Hindi — Code-mixed", [
    "Mera sar bahut dard kar raha hai, severe headache hai.",
    "2 din se hai.",
    "Nahi, koi fever nahi, koi vomiting nahi.",
    "Sirf thakaan bhi hai.",
    "Kya karna chahiye?",
], "hi-IN")

run_conversation("Hindi — emergency (chest pain)", [
    "मुझे अचानक सीने में बहुत तेज दर्द हो रहा है और सांस लेने में तकलीफ है।",
], "hi-IN")

# ════════════════════════════════════════════════════════════
# BENGALI TESTS
# ════════════════════════════════════════════════════════════

run_conversation("Bengali — মাথাব্যথা (headache)", [
    "আমার মাথাব্যথা হচ্ছে।",
    "কাল থেকে আছে।",
    "মাঝারি ব্যথা।",
    "জ্বর নেই, বমি নেই।",
    "কোনো ওষুধ খাইনি।",
    "আমার কী করা উচিত?",
], "bn-IN")

run_conversation("Bengali — Romanized", [
    "Amar pet e byatha hochhe.",
    "Sokal theke, besh beshi byatha.",
    "Bomi bomi lagche.",
    "Jor nei.",
    "Ki korbo?",
], "bn-IN")

run_conversation("Bengali — Code-mixed", [
    "Amar matha byatha hochhe, severe headache.",
    "Dui din dhore.",
    "Na, fever nei, vomiting nei.",
    "Shudhui byatha.",
    "Ki korbo bolo?",
], "bn-IN")

run_conversation("Bengali — emergency", [
    "আমার হঠাৎ বুকে খুব ব্যথা হচ্ছে এবং শ্বাস নিতে কষ্ট হচ্ছে।",
], "bn-IN")

# ════════════════════════════════════════════════════════════
# SUMMARY
# ════════════════════════════════════════════════════════════

print(f"\n{'='*70}")
print(f"ISSUE SUMMARY: {len(ISSUES)} issues found")
print(f"{'='*70}")
if ISSUES:
    for i, issue in enumerate(ISSUES, 1):
        print(f"{i}. [{issue['test']}] Turn {issue['turn']}: {issue['input']!r}")
        print(f"   → {issue['issue']}")
else:
    print("✅ No issues detected!")
