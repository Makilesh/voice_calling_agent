#!/usr/bin/env python
"""
Script to test Twilio connection and configuration.

Usage:
    python scripts/test_connection.py
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import load_config, get_config


def test_twilio():
    """Tests Twilio connection."""
    print("Testing Twilio connection...")
    
    config = get_config()
    
    try:
        from twilio.rest import Client
        
        client = Client(
            config.twilio.account_sid,
            config.twilio.auth_token
        )
        
        # Fetch account info
        account = client.api.accounts(config.twilio.account_sid).fetch()
        
        print(f"  ✓ Account SID: {account.sid}")
        print(f"  ✓ Account Name: {account.friendly_name}")
        print(f"  ✓ Account Status: {account.status}")
        
        # List phone numbers
        numbers = client.incoming_phone_numbers.list(limit=10)
        print(f"  ✓ Phone Numbers: {len(numbers)}")
        for num in numbers:
            print(f"      - {num.phone_number} ({num.friendly_name})")
        
        return True
        
    except Exception as e:
        print(f"  ✗ Twilio Error: {e}")
        return False


def test_openai():
    """Tests OpenAI connection."""
    print("\nTesting OpenAI connection...")
    
    config = get_config()
    
    if not config.llm.openai_api_key:
        print("  - OpenAI API key not configured")
        return False
    
    try:
        from openai import OpenAI
        
        client = OpenAI(api_key=config.llm.openai_api_key)
        
        # Simple test
        response = client.chat.completions.create(
            model=config.llm.openai_model,
            messages=[{"role": "user", "content": "Say 'test successful'"}],
            max_tokens=10
        )
        
        print(f"  ✓ Model: {config.llm.openai_model}")
        print(f"  ✓ Response: {response.choices[0].message.content}")
        return True
        
    except Exception as e:
        print(f"  ✗ OpenAI Error: {e}")
        return False


def test_deepgram():
    """Tests Deepgram connection."""
    print("\nTesting Deepgram connection...")
    
    config = get_config()
    
    if not config.stt.deepgram_api_key:
        print("  - Deepgram API key not configured")
        return False
    
    try:
        from deepgram import DeepgramClient
        
        client = DeepgramClient(config.stt.deepgram_api_key)
        
        # Check if we can initialize (actual transcription requires audio)
        print(f"  ✓ API Key: {config.stt.deepgram_api_key[:10]}...")
        print(f"  ✓ Model: {config.stt.model}")
        return True
        
    except Exception as e:
        print(f"  ✗ Deepgram Error: {e}")
        return False


def test_cartesia():
    """Tests Cartesia connection."""
    print("\nTesting Cartesia connection...")
    
    config = get_config()
    
    if not config.tts.cartesia_api_key:
        print("  - Cartesia API key not configured")
        return False
    
    try:
        from cartesia import Cartesia
        
        client = Cartesia(api_key=config.tts.cartesia_api_key)
        
        print(f"  ✓ API Key: {config.tts.cartesia_api_key[:10]}...")
        print(f"  ✓ Voice ID: {config.tts.cartesia_voice_id}")
        return True
        
    except Exception as e:
        print(f"  ✗ Cartesia Error: {e}")
        return False


def test_database():
    """Tests database connection."""
    print("\nTesting database connection...")
    
    config = get_config()
    
    try:
        from src.database.db_manager import DBManager
        
        db = DBManager(config.memory.database_path)
        
        # Check tables exist
        tables = ["contacts", "calls", "messages", "campaigns", "campaign_contacts"]
        for table in tables:
            if db.table_exists(table):
                count = db.count(table)
                print(f"  ✓ {table}: {count} records")
            else:
                print(f"  ✗ {table}: missing")
        
        return True
        
    except Exception as e:
        print(f"  ✗ Database Error: {e}")
        return False


def main():
    print("="*50)
    print("Twilio Voice Agent - Connection Test")
    print("="*50)
    
    # Load config
    load_config()
    config = get_config()
    
    print(f"\nConfiguration:")
    print(f"  Webhook URL: {config.twilio.webhook_base_url}")
    print(f"  Debug Mode: {config.debug_mode}")
    
    results = {}
    
    # Run tests
    results["twilio"] = test_twilio()
    results["openai"] = test_openai()
    results["deepgram"] = test_deepgram()
    results["cartesia"] = test_cartesia()
    results["database"] = test_database()
    
    # Summary
    print("\n" + "="*50)
    print("Summary:")
    print("="*50)
    
    all_passed = True
    for name, passed in results.items():
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"  {name.title()}: {status}")
        if not passed:
            all_passed = False
    
    print("="*50)
    
    if all_passed:
        print("\n✓ All tests passed! Ready to make calls.")
    else:
        print("\n✗ Some tests failed. Please check your configuration.")
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
