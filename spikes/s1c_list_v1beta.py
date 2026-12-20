import os
from dotenv import load_dotenv; load_dotenv()
from google import genai
from google.genai import types
c=genai.Client(api_key=os.environ["GEMINI_API_KEY"],http_options=types.HttpOptions(api_version="v1beta"))
rows=list(c.models.list())
print("v1beta total:",len(rows))
for m in rows:
    a=list(m.supported_actions or [])
    if any('bidi' in x.lower() for x in a) or any(k in m.name.lower() for k in ('live','audio','tts','transcribe')):
        print(m.name, a, '|', m.display_name, '|', (m.description or '')[:110])
