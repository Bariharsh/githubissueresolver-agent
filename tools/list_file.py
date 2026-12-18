import os 

def list_files(path: str) -> str:
    """
    Lists all files in the given directory.

    Args:
        path (str): The path to the directory to list files from.

    Returns:
        str: A string containing the list of files in the directory, separated by newlines.
    """
    if not os.path.exists(path):
        return f"Error: The directory '{path}' does not exist."

    items = []
    for item in sorted(os.listdir(path)):
        item_path = os.path.join(path, item)
        if os.path.isdir(item_path):
            items.append(f"[DIR] {item}/")
        else: 
            items.append(f"[FILE] {item}")

    if not items:
        return f"The directory '{path}' is empty."

    return f"contents of '{path}':\n" + "\n".join(items)

if __name__ == "__main__":
    print(list_files(".."))