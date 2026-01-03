#!/usr/bin/env python
"""
Script to import contacts from CSV file.

Usage:
    python scripts/import_contacts.py --file contacts.csv
    python scripts/import_contacts.py --file contacts.csv --skip-duplicates
    
CSV Format:
    phone_number,name,email,company,notes
    +1234567890,John Smith,john@example.com,Acme Inc,Interested in AI
"""

import argparse
import csv
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import load_config, get_config
from src.database.db_manager import DBManager
from src.context.contact_manager import ContactManager


def import_contacts(
    csv_path: str,
    skip_duplicates: bool = True,
    dry_run: bool = False
):
    """Imports contacts from CSV file."""
    config = get_config()
    db_manager = DBManager(config.memory.database_path)
    contact_manager = ContactManager(db_manager)
    
    # Validate file exists
    if not Path(csv_path).exists():
        print(f"Error: File not found: {csv_path}")
        return
    
    # Read and validate CSV
    with open(csv_path, 'r', newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    print(f"Found {len(rows)} contacts in {csv_path}")
    
    # Check for required columns
    if rows:
        first_row = rows[0]
        if 'phone_number' not in first_row and 'phone' not in first_row:
            print("Error: CSV must have 'phone_number' or 'phone' column")
            return
    
    if dry_run:
        print("\n[DRY RUN - No changes will be made]")
    
    # Import contacts
    stats = {"imported": 0, "skipped": 0, "errors": 0}
    
    for i, row in enumerate(rows, 1):
        phone = row.get("phone_number") or row.get("phone")
        if not phone:
            print(f"  Row {i}: Skipped - no phone number")
            stats["errors"] += 1
            continue
        
        # Normalize phone number
        phone = phone.strip()
        if not phone.startswith('+'):
            phone = '+' + phone
        
        name = row.get("name", "").strip()
        email = row.get("email", "").strip()
        
        # Check for duplicate
        if skip_duplicates:
            existing = contact_manager.get_contact_by_phone(phone)
            if existing:
                print(f"  Row {i}: Skipped - {phone} already exists")
                stats["skipped"] += 1
                continue
        
        # Build metadata
        metadata = {}
        for key in ["company", "notes", "source", "tags"]:
            if key in row and row[key]:
                metadata[key] = row[key].strip()
        
        if dry_run:
            print(f"  Row {i}: Would import {name or phone}")
            stats["imported"] += 1
            continue
        
        # Create contact
        try:
            contact_id = contact_manager.create_contact(
                phone_number=phone,
                name=name or None,
                email=email or None,
                metadata=metadata if metadata else None
            )
            print(f"  Row {i}: Imported {name or phone}")
            stats["imported"] += 1
        except Exception as e:
            print(f"  Row {i}: Error - {e}")
            stats["errors"] += 1
    
    # Print summary
    print(f"\n{'='*40}")
    print("Import Summary:")
    print(f"  Imported: {stats['imported']}")
    print(f"  Skipped:  {stats['skipped']}")
    print(f"  Errors:   {stats['errors']}")
    print(f"{'='*40}")


def main():
    parser = argparse.ArgumentParser(description="Import contacts from CSV")
    parser.add_argument("--file", required=True, help="Path to CSV file")
    parser.add_argument(
        "--skip-duplicates",
        action="store_true",
        default=True,
        help="Skip existing phone numbers (default: true)"
    )
    parser.add_argument(
        "--allow-duplicates",
        action="store_true",
        help="Allow importing duplicate phone numbers"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview import without making changes"
    )
    parser.add_argument("--env", help="Path to .env file")
    
    args = parser.parse_args()
    
    # Load config
    load_config(args.env)
    
    # Import contacts
    import_contacts(
        csv_path=args.file,
        skip_duplicates=not args.allow_duplicates,
        dry_run=args.dry_run
    )


if __name__ == "__main__":
    main()
