import json

def get_str(original):
    if not original or not isinstance(original, str):
        return ""

    return original.strip()

"""
Returns list with each element stripped.
Does not handle strings in lists within the list.
"""
def get_list(original):
    stripped = []

    if not original or not isinstance(original, list):
        return []

    for item in original:
        if isinstance(item, str):
            stripped.append(item.strip())
        else:
            stripped.append(item)

    return stripped

def get_int(original, default):
    if not original or not isinstance(original, int):
        return default
    
    return original

def get_bool(original, default):
    if not original or not isinstance(original, bool):
        return default
    
    return original

"""
Transform content to a usable JSON object.
Returns object or error in case of invalid JSON.
"""
def get_content_json(response_content):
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