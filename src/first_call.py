from pathlib import Path

facts = Path("data/first_request.json").read_text()
schema = Path("prompts/report_schema.json").read_text()

request = f""" 
Explain the supplied invoice flag to a retail reviewer.
Cite the recorded value and the rule that triggered the flag.
If the cause of the event is unknown, use "insufficient evidence".
Suggest one check the reviewer can perform.
Confidence describes how cleary the evidence shows that rule fired.

Invoice facts:
{facts}

Return one JSON report using this schema:
{schema}
"""
#calling gemini to answer my request
import hashlib
import json

from dotenv import dotenv_values
from google import genai
from google.genai import types

import hashlib
import json

from dotenv import dotenv_values
from google import genai
from google.genai import types

payload = {
    "model": "gemini-3.1-flash-lite",
    "contents": request,
    "config": {"temperature": 0, "response_mime_type": "application/json"},
}

fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
cache_file = Path("data") / f"gemini_{fingerprint}.json"

if cache_file.exists():
    print("Using saved response")
    response = types.GenerateContentResponse.model_validate_json(cache_file.read_text())
else:
    key = dotenv_values(".env")["GEMINI_API_KEY"]
    with genai.Client(api_key=key, http_options={"retry_options": {"attempts": 1}}) as client:
        response = client.models.generate_content(**payload)
    cache_file.write_text(response.model_dump_json(), encoding="utf-8")
    print("Saved new response")

print(response.text)
print("Token usage:", response.usage_metadata)