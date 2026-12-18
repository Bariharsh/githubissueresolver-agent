import os
import sys
import argparse
import logging
from typing import Any, Dict, List
from pydantic import BaseModel
from google import genai
import dotenv

dotenv.load_dotenv()

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(message)s",
    handlers=[logging.FileHandler("agent.log")],
)

# Suppress verbose HTTP logs
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

class Tool(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any]

class Agent:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.previous_interaction_id: str | None = None
        self.tools: List[Tool] = []
        self._setup_tools()
        print(f"\nAgent Initialized with {len(self.tools)} tools\n")

    def _setup_tools(self):
        self.tools = [
            Tool(
                name="read_file",
                description="Reads the content of a file given its path.",
                parameters={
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
                parameters={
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
                parameters={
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

    def _execute_tool(self, tool_name: str, tool_input: Dict[str, Any]) -> str:
        try:
            if tool_name == "read_file":
                return self._read_file(tool_input["path"])
            elif tool_name == "list_files":
                return self._list_files(tool_input.get("directory", "."))
            elif tool_name == "edit_file":
                return self._edit_file(
                    tool_input["path"],
                    tool_input.get("old_text", ""),
                    tool_input["new_text"],
                )
            else:
                return f"Unknown tool: {tool_name}"
        except Exception as e:
            return f"Error executing {tool_name}: {str(e)}"

    def _read_file(self, path: str) -> str:
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            return f"File contents of {path}:\n{content}"
        except FileNotFoundError:
            return f"File not found: {path}"
        except Exception as e:
            return f"Error reading file: {str(e)}"

    def _list_files(self, path: str) -> str:
        try:
            if not os.path.exists(path):
                return f"Path not found: {path}"

            items = []
            for item in sorted(os.listdir(path)):
                item_path = os.path.join(path, item)
                if os.path.isdir(item_path):
                    items.append(f"[DIR]  {item}/")
                else:
                    items.append(f"[FILE] {item}")

            if not items:
                return f"Empty directory: {path}"

            return f"Contents of {path}:\n" + "\n".join(items)
        except Exception as e:
            return f"Error listing files: {str(e)}"

    def _edit_file(self, path: str, old_text: str, new_text: str) -> str:
        try:
            if os.path.exists(path) and old_text:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()

                if old_text not in content:
                    return f"Text not found in file: {old_text}"

                content = content.replace(old_text, new_text)

                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)

                return f"Successfully edited {path}"
            else:
                # Only create directory if path contains subdirectories
                dir_name = os.path.dirname(path)
                if dir_name:
                    os.makedirs(dir_name, exist_ok=True)

                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_text)

                return f"Successfully created {path}"
        except Exception as e:
            return f"Error editing file: {str(e)}"

    def chat(self, user_input: str) -> str:
        tool_schemas = [
            {
                "type": "function",
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
            for tool in self.tools
        ]

        request: Dict[str, Any] = {
            "model": "gemini-2.5-flash",
            "input": user_input,
            "tools": tool_schemas,
            "system_instruction": "You are a helpful coding assistant operating in a terminal environment. Output only plain text without markdown formatting, as your responses appear directly in the terminal. Be concise but thorough, providing clear and practical advice with a friendly tone. Don't use any asterisk characters in your responses."
        }
        if self.previous_interaction_id is not None:
            request["previous_interaction_id"] = self.previous_interaction_id

        try:
            interaction = self.client.interactions.create(**request)

            while True:
                self.previous_interaction_id = interaction.id
                function_calls = [
                    step
                    for step in interaction.steps
                    if step.type == "function_call"
                ]
                if not function_calls:
                    return interaction.output_text or ""

                function_results = [
                    {
                        "type": "function_result",
                        "name": step.name,
                        "call_id": step.id,
                        "result": [
                            {
                                "type": "text",
                                "text": self._execute_tool(
                                    step.name,
                                    step.arguments,
                                ),
                            }
                        ],
                    }
                    for step in function_calls
                ]

                interaction = self.client.interactions.create(
                    model="gemini-2.5-flash",
                    previous_interaction_id=self.previous_interaction_id,
                    input=function_results,
                    tools=tool_schemas,
                )
        except Exception as e:
            return f"Error: {str(e)}"

def main():
    parser = argparse.ArgumentParser(
        description="AI Code Assistant - A conversational AI agent with file editing capabilities"
    )

    parser.add_argument(
        "--api-key", help="Your Gemini API key. If not provided, it will be read from the GEMINI_API_KEY environment variable."
    )

    args = parser.parse_args()

    api_key = args.api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY not set")
        sys.exit(1)

    agent = Agent(api_key)

    print("AI Code Assistant")
    print("=================")
    print("A conversational AI agent that can read, list, and edit files.")
    print("Type 'exit' or 'quit' to end the conversation.")
    print()

    while True:
        try:
            user_input = input("You: ").strip()

            if user_input.lower() in ["exit", "quit"]:
                print("Goodbye!")
                break

            if not user_input:
                continue

            print("\nAssistant: ", end="", flush=True)
            response = agent.chat(user_input)
            print(response)
            print()

        except KeyboardInterrupt:
            print("\n\nGoodbye!")
            break
        except Exception as e:
            print(f"\nError: {str(e)}")
            print()


if __name__ == "__main__":
    main()