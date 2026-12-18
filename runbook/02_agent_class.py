import os
import sys
from typing import Any, Dict, List
from pydantic import BaseModel
from google import genai
import dotenv

load_dotenv()

class Tool(BaseModel):
    name: str
    description: str
    input_schema: Dict[str, Any]

class Agent:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.messages: List[Dict[str, Any]] = []
        self.tools: List[Tool] = []
        print("\nAgent Initialized...\n")


if __name__ == "__main__":
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY not set")
        sys.exit(1)
    agent = Agent(api_key)