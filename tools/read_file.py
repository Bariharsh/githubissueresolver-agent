def read_file(path:str) -> str:
    """
    Reads the content of a file given its path.

    Args:
        path (str): The path to the file to read.

    Returns:
        str: The content of the file.
    """
    try:
        with open(path, 'r', encoding='utf-8') as file:
            return f"file content of {path}:\n{file.read()}"
    except Exception as e:
        return f"Error reading file: {e}"

if __name__ == "__main__":
    print(read_file("../main.py"))