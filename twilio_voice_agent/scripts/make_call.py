#!/usr/bin/env python
"""
Script to make a single outbound call.

Usage:
    python scripts/make_call.py --to +1234567890
    python scripts/make_call.py --to +1234567890 --name "John Smith"
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import load_config, get_config
from src.database.db_manager import DBManager
from src.twilio_integration.call_manager import CallManager
from src.context.contact_manager import ContactManager


async def make_call(to_number: str, name: str = None):
    """Makes an outbound call."""
    config = get_config()
    
    print(f"Initiating call to {to_number}...")
    
    # Initialize components
    db_manager = DBManager(config.memory.database_path)
    contact_manager = ContactManager(db_manager)
    call_manager = CallManager(config.twilio)
    
    # Get or create contact
    contact = contact_manager.get_contact_by_phone(to_number)
    if contact:
        contact_id = contact["id"]
        print(f"Found existing contact: {contact.get('name', 'Unknown')}")
        
        # Show previous call info
        history = contact_manager.get_call_history(contact_id)
        if history:
            print(f"Previous calls: {len(history)}")
            last = history[0]
            print(f"Last call: {last.get('started_at')} - {last.get('outcome', 'N/A')}")
    else:
        contact_id = contact_manager.create_contact(
            phone_number=to_number,
            name=name
        )
        print(f"Created new contact: {name or to_number}")
    
    # Make the call
    try:
        call_sid = await call_manager.make_call(
            to_number=to_number,
            contact_id=contact_id
        )
        
        # Create call record
        contact_manager.create_call_record(
            contact_id=contact_id,
            call_sid=call_sid,
            direction="outbound"
        )
        
        print(f"\n✓ Call initiated successfully!")
        print(f"  Call SID: {call_sid}")
        print(f"  From: {config.twilio.phone_numbers[0]}")
        print(f"  To: {to_number}")
        print(f"\nThe call is now in progress. Check the server logs for conversation details.")
        
        return call_sid
        
    except Exception as e:
        print(f"\n✗ Failed to make call: {e}")
        return None


def main():
    parser = argparse.ArgumentParser(description="Make an outbound call")
    parser.add_argument("--to", required=True, help="Phone number to call (E.164 format)")
    parser.add_argument("--name", help="Contact name")
    parser.add_argument("--env", help="Path to .env file")
    
    args = parser.parse_args()
    
    # Load config
    load_config(args.env)
    
    # Make the call
    asyncio.run(make_call(args.to, args.name))


if __name__ == "__main__":
    main()
