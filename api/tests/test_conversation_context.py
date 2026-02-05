#!/usr/bin/env python3
"""Test script to verify conversation context is being used."""

import requests
import json

API_URL = "http://localhost:8000"


def test_conversation_context():
    """Test that conversation history is properly sent and used."""

    # First message
    print("Test 1: First message (no history)")
    response1 = requests.post(
        f"{API_URL}/chat/stream",
        json={"message": "My name is Alice.", "conversation_history": None},
        stream=True,
    )

    print(f"Status: {response1.status_code}")
    response_text = ""
    for line in response1.iter_lines():
        if line:
            decoded = line.decode("utf-8")
            if not decoded.startswith("{"):
                response_text += decoded
    print(f"Response preview: {response_text[:100]}...")

    # Second message with history
    print("\nTest 2: Second message (with history)")
    conversation_history = [
        {"role": "user", "content": "My name is Alice."},
        {"role": "assistant", "content": "Hello Alice! How can I help you today?"},
    ]

    response2 = requests.post(
        f"{API_URL}/chat/stream",
        json={
            "message": "What is my name?",
            "conversation_history": conversation_history,
        },
        stream=True,
    )

    print(f"Status: {response2.status_code}")
    response_text2 = ""
    for line in response2.iter_lines():
        if line:
            decoded = line.decode("utf-8")
            if not decoded.startswith("{"):
                response_text2 += decoded
    print(f"Response: {response_text2}")

    # Check if the response acknowledges the name
    if "Alice" in response_text2:
        print("\n✅ SUCCESS: Context is working! The AI remembered the name Alice.")
    else:
        print("\n❌ FAILURE: Context not working. The AI did not recall the name.")


if __name__ == "__main__":
    test_conversation_context()
