

# brain.py only sends the last few turns; keep a bounded tail so a long session
# doesn't grow memory forever.
MAX_STORED = 100

conversation_history = []

def remember(role, content):
    """Add a message to conversation history."""
    conversation_history.append({"role": role, "content": content})
    del conversation_history[:-MAX_STORED]

def recall():
    """Return full conversation history."""
    return conversation_history

def forget():
    """Clear conversation history."""
    conversation_history.clear()
