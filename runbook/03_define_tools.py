import os
import sys
from typing import Any, Dict, List
from pydantic import BaseModel
from google import genai
import dotenv

dotenv.load_dotenv()

class Tool(BaseModel):
    name: str
    description: str
    input_schema: Dict[str, Any]

class Agent:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.messages: List[Dict[str, Any]] = []
        self.tools: List[Tool] = []
        self._setup_tools()
        print(f"\nAgent Initialized with {len(self.tools)} tools\n")

    def _setup_tools(self):
        self.tools = [
            Tool(
                name="read_file",
                description="Reads the content of a file given its path.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to the file to read."}
                    },
                    "required": ["path"]
                },
            ),
            Tool(
                name="list_files",
                description="Lists all files in a given directory.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "directory": {"type": "string", "description": "Path to the directory to list files from."}
                    },
                    "required": ["directory"]
                }, 
            ),
            Tool(
                name="edit_file",
                description="Edits the content of a file given its path and new content.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "The path to the file to edit",
                        },
                        "old_text": {
                            "type": "string",
                            "description": "The text to search for and replace (leave empty to create new file)",
                        },
                        "new_text": {
                            "type": "string",
                            "description": "The text to replace old_text with",
                        },
                    },
                    "required": ["path", "new_text"],
                },
            )
        ]


if __name__ == "__main__":
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY not set")
        sys.exit(1)
    agent = Agent(api_key)