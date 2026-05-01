import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("❌ Error: GEMINI_API_KEY nahi mili!")
else:
    client = genai.Client(api_key=api_key, http_options={'api_version': 'v1beta'})
    print("Sahi model dhoond raha hoon...")
    try:
        models = client.models.list()
        for model in models:
            # Naya logic: Hum saare models dekh rahe hain jo 'live' ya 'flash' hain
            m_name = model.name.split('/')[-1]
            if "flash" in m_name or "2.0" in m_name:
                print(f"👉 Try this: {m_name}")
    except Exception as e:
        print(f"❌ Error: {e}")
