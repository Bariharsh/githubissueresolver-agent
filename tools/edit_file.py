import os

def edit_file(path: str, old_text: str, new_text: str) -> str:
    """
    Edits the content of a file given its path and new content.

    Args:
        path (str): The path to the file to edit.
        old_text (str): The text to search for and replace (leave empty to create new file).
        new_text (str): The text to replace old_text with.

    Returns:
        str: A message indicating the result of the operation.
    """
    if os.path.exists(path) and old_text:
        with open(path, "r", encoding="utf-8") as file:
            content = file.read()

        if old_text not in content:
            return f"Text not found in file: {old_text}"

        content = content.replace(old_text, new_text)

        with open(path, "w", encoding="utf-8") as file:
            file.write(content)

        return f"Successfully edited {path}"
    else:
        dir_name = os.path.dirname(path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)

        with open(path, "w", encoding="utf-8") as file:
            file.write(new_text)

        return f"Successfully created {path}"

if __name__ == "__main__":
    edit_file(
        path="test.txt",
        old_text="Hello, World!",
        new_text="Hello, World! , This is a test."
    )