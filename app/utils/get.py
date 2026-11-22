import json

"""
utils/get.py
Get utility functions for extracting and validating data from JSON.
Raises TypeError in case of invalid value types.

- get_str: get & strip string.
- get_list: get list & strip every string item.
- get_int: get integer.
- get_bool: get boolean.
- get_content_json: transform string to JSON dict.
"""

def get_str(data: dict, key: str) -> str:
    value = data.get(key, "")

    if not isinstance(value, str):
        raise TypeError(
            f"Invalid data type: {type(value).__name__}, Expected type for {key}: str."
            )

    return value.strip()

def get_list(data: dict, key: str) -> list:
    """
    Returns list with each element stripped.
    Does not handle strings in lists within the list.
    """
    value = data.get(key, [])
    stripped = []

    if not isinstance(value, list):
        raise TypeError(
            f"Invalid data type: {type(value).__name__}, Expected type for {key}: list."
            )

    for item in value:
        if isinstance(item, str):
            stripped.append(item.strip())
        else:
            stripped.append(item)

    return stripped

def get_int(data: dict, key: str) -> int:
    value = data.get(key)

    if not isinstance(value, int):
        raise TypeError(
            f"Invalid data type: {type(value).__name__}, Expected type for {key}: int."
            )
    
    return value

def get_bool(data: dict, key: str) -> bool:
    value = data.get(key)

    if not isinstance(value, bool):
        raise TypeError(
            f"Invalid data type: {type(value).__name__}, Expected type for {key}: bool."
            )
    
    return value

def get_content_json(response_content: str) -> dict:
    """
    Transform content to a usable JSON object.
    Returns object or error in case of invalid JSON.
    """
    content = response_content.strip()

    # Extract JSON object, removing headers and other irrelevant text
    # that the AI may have generated
    object_start = content.find("{")
    object_end = content.rfind("}")
    if object_start >= 0 and object_end > object_start:
        content = content[object_start:object_end + 1]

    try:
        response_json = json.loads(content)
    except json.JSONDecodeError:
        raise ValueError("AI returned invalid JSON.")

    if not isinstance(response_json, dict):
        raise ValueError("AI returned an invalid JSON payload.")

    return response_json