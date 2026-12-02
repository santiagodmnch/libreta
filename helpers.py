import json
import os
from datetime import date
from functools import wraps

from flask import redirect, session, url_for
from openai import OpenAI

# Constant data structure for LLM to follow
SCHEMA = {
    "type": "object",
    "properties": {
        "valid_notebook": {"type": "boolean"},
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "client_id": {"type": ["integer", "null"]},
                    "client_name": {"type": ["string", "null"]},
                    "date": {"type": ["string", "null"]},
                    "amount": {"type": "number"},
                    "note": {"type": ["string", "null"]},
                    "certain": {"type": "boolean"}
                },
                "required": ["client_id", "client_name", "date", "amount", "note", "certain"],
                "additionalProperties": False
            }
        }
    },
    "required": ["valid_notebook", "entries"],
    "additionalProperties": False
}


# Function to limit pages to only logged in users
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


# Function to format numbers as USD values: 1200 -> $1,200
def usd(value):
    return f"${value:,.2f}"


# Function to limit pages to only logged out users
def logout_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is not None:
            return redirect(url_for("home"))
        return f(*args, **kwargs)

    return decorated_function


# Function to process libreta images and turn them into structured data
def process_image(photo, clients):
    # Read the prompt (it's next to this file)
    with open(os.path.join(os.path.dirname(__file__), "IMAGE_PROMPT.md")) as file:
        prompt = file.read()

    # Add today's date so the model knows the year
    prompt += f"\n\n## Today's date\n\n{date.today()}\n"

    # Add the shop's clients, one per line like "3: Marta Gómez"
    prompt += "\n## Existing clients\n\n"
    for client in clients:
        prompt += f"{client['id']}: {client['name']}\n"
    if not clients:
        prompt += "None yet. No client IDs\n"

    print(prompt)

    # Made here and not at the top so .env is already loaded by app.py
    client = OpenAI(
        base_url=os.environ.get("AI_BASE_URL"),
        api_key=os.environ.get("AI_API_KEY")
    )

    response = client.responses.create(
        model="openai/gpt-6-luna",
        text={"format": {"type": "json_schema", "name": "libreta", "strict": True, "schema": SCHEMA}},
        input=[
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_image", "image_url": photo, "detail": "high"}
                ]
            }
        ]
    )
    return json.loads(response.output_text)
