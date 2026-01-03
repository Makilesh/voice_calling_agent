"""
Manages contact information and preferences.
"""

import logging
import json
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime

logger = logging.getLogger(__name__)


class ContactManager:
    """Manages contact records and call history."""
    
    def __init__(self, db_manager):
        """
        Initializes contact management.
        
        Parameters:
            db_manager (DBManager): Database manager instance
        """
        self.db_manager = db_manager
    
    def get_contact(self, contact_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves contact by ID.
        
        Parameters:
            contact_id (string): Contact identifier
            
        Returns:
            dict: Contact info or None
        """
        try:
            contact = self.db_manager.fetch_one(
                "SELECT * FROM contacts WHERE id = ?",
                (contact_id,)
            )
            
            if contact:
                result = dict(contact)
                # Parse metadata JSON
                if result.get("metadata_json"):
                    try:
                        result["metadata"] = json.loads(result["metadata_json"])
                    except json.JSONDecodeError:
                        result["metadata"] = {}
                return result
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting contact {contact_id}: {e}")
            return None
    
    def get_contact_by_phone(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves or creates contact by phone number.
        
        Parameters:
            phone_number (string): Phone number (E.164 format)
            
        Returns:
            dict: Contact info or None
        """
        # Normalize phone number
        phone_number = self._normalize_phone(phone_number)
        
        try:
            contact = self.db_manager.fetch_one(
                "SELECT * FROM contacts WHERE phone_number = ?",
                (phone_number,)
            )
            
            if contact:
                result = dict(contact)
                if result.get("metadata_json"):
                    try:
                        result["metadata"] = json.loads(result["metadata_json"])
                    except json.JSONDecodeError:
                        result["metadata"] = {}
                return result
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting contact by phone {phone_number}: {e}")
            return None
    
    def create_contact(
        self,
        phone_number: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Creates new contact record.
        
        Parameters:
            phone_number (string): Phone number
            name (string): Contact name
            email (string): Email address
            metadata (dict): Additional metadata
            
        Returns:
            string: Contact ID
        """
        contact_id = str(uuid.uuid4())
        phone_number = self._normalize_phone(phone_number)
        
        try:
            self.db_manager.execute(
                """INSERT INTO contacts (id, phone_number, name, email, created_at, metadata_json)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    contact_id,
                    phone_number,
                    name,
                    email,
                    datetime.utcnow().isoformat(),
                    json.dumps(metadata or {})
                )
            )
            
            logger.info(f"Created contact {contact_id} for {phone_number}")
            return contact_id
            
        except Exception as e:
            logger.error(f"Error creating contact: {e}")
            raise
    
    def update_contact(
        self,
        contact_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """
        Updates contact information and preferences.
        
        Parameters:
            contact_id (string): Contact identifier
            updates (dict): Fields to update
            
        Returns:
            bool: Success status
        """
        try:
            # Get current contact
            current = self.get_contact(contact_id)
            if not current:
                logger.warning(f"Contact {contact_id} not found for update")
                return False
            
            # Build update query
            set_clauses = []
            params = []
            
            # Handle standard fields
            for field in ["name", "email", "phone_number"]:
                if field in updates:
                    set_clauses.append(f"{field} = ?")
                    params.append(updates[field])
            
            # Handle metadata updates
            if "metadata" in updates:
                current_metadata = current.get("metadata", {})
                current_metadata.update(updates["metadata"])
                set_clauses.append("metadata_json = ?")
                params.append(json.dumps(current_metadata))
            
            if not set_clauses:
                return True  # Nothing to update
            
            params.append(contact_id)
            
            self.db_manager.execute(
                f"UPDATE contacts SET {', '.join(set_clauses)} WHERE id = ?",
                tuple(params)
            )
            
            logger.info(f"Updated contact {contact_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error updating contact {contact_id}: {e}")
            return False
    
    def add_to_do_not_call(self, contact_id: str, reason: str):
        """
        Adds contact to do-not-call list.
        
        Parameters:
            contact_id (string): Contact identifier
            reason (string): Reason for DNC
        """
        try:
            # Get current metadata
            contact = self.get_contact(contact_id)
            if not contact:
                logger.warning(f"Contact {contact_id} not found")
                return
            
            metadata = contact.get("metadata", {})
            metadata["dnc_reason"] = reason
            metadata["dnc_date"] = datetime.utcnow().isoformat()
            
            self.db_manager.execute(
                """UPDATE contacts 
                   SET do_not_call = 1, metadata_json = ? 
                   WHERE id = ?""",
                (json.dumps(metadata), contact_id)
            )
            
            logger.info(f"Added contact {contact_id} to DNC list: {reason}")
            
        except Exception as e:
            logger.error(f"Error adding contact to DNC: {e}")
    
    def remove_from_do_not_call(self, contact_id: str):
        """Removes contact from do-not-call list."""
        try:
            self.db_manager.execute(
                "UPDATE contacts SET do_not_call = 0 WHERE id = ?",
                (contact_id,)
            )
            logger.info(f"Removed contact {contact_id} from DNC list")
        except Exception as e:
            logger.error(f"Error removing contact from DNC: {e}")
    
    def get_call_history(self, contact_id: str) -> List[Dict[str, Any]]:
        """
        Gets all previous call summaries with contact.
        
        Parameters:
            contact_id (string): Contact identifier
            
        Returns:
            list: List of call summary dicts
        """
        try:
            calls = self.db_manager.fetch_all(
                """SELECT * FROM calls 
                   WHERE contact_id = ? 
                   ORDER BY started_at DESC""",
                (contact_id,)
            )
            
            result = []
            for call in calls:
                call_dict = dict(call)
                
                # Parse summary JSON
                if call_dict.get("summary_json"):
                    try:
                        call_dict["summary"] = json.loads(call_dict["summary_json"])
                    except json.JSONDecodeError:
                        call_dict["summary"] = {}
                
                result.append(call_dict)
            
            return result
            
        except Exception as e:
            logger.error(f"Error getting call history for {contact_id}: {e}")
            return []
    
    def search_contacts(
        self,
        query: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Searches contacts by name or phone number.
        
        Parameters:
            query: Search query
            limit: Maximum results
            
        Returns:
            list: Matching contacts
        """
        try:
            contacts = self.db_manager.fetch_all(
                """SELECT * FROM contacts 
                   WHERE name LIKE ? OR phone_number LIKE ? OR email LIKE ?
                   LIMIT ?""",
                (f"%{query}%", f"%{query}%", f"%{query}%", limit)
            )
            
            return [dict(c) for c in contacts]
            
        except Exception as e:
            logger.error(f"Error searching contacts: {e}")
            return []
    
    def get_contacts_for_campaign(
        self,
        exclude_dnc: bool = True,
        limit: int = 1000
    ) -> List[Dict[str, Any]]:
        """
        Gets contacts eligible for campaigns.
        
        Parameters:
            exclude_dnc: Whether to exclude DNC contacts
            limit: Maximum contacts
            
        Returns:
            list: Eligible contacts
        """
        try:
            if exclude_dnc:
                contacts = self.db_manager.fetch_all(
                    """SELECT * FROM contacts 
                       WHERE do_not_call = 0 OR do_not_call IS NULL
                       LIMIT ?""",
                    (limit,)
                )
            else:
                contacts = self.db_manager.fetch_all(
                    "SELECT * FROM contacts LIMIT ?",
                    (limit,)
                )
            
            return [dict(c) for c in contacts]
            
        except Exception as e:
            logger.error(f"Error getting contacts for campaign: {e}")
            return []
    
    def create_call_record(
        self,
        contact_id: str,
        call_sid: str,
        direction: str = "outbound"
    ) -> int:
        """
        Creates a new call record.
        
        Parameters:
            contact_id: Contact identifier
            call_sid: Twilio call SID
            direction: 'inbound' or 'outbound'
            
        Returns:
            int: Call record ID
        """
        try:
            self.db_manager.execute(
                """INSERT INTO calls (contact_id, call_sid, direction, started_at)
                   VALUES (?, ?, ?, ?)""",
                (contact_id, call_sid, direction, datetime.utcnow().isoformat())
            )
            
            # Get the inserted ID
            result = self.db_manager.fetch_one(
                "SELECT id FROM calls WHERE call_sid = ?",
                (call_sid,)
            )
            
            return result["id"] if result else 0
            
        except Exception as e:
            logger.error(f"Error creating call record: {e}")
            raise
    
    def _normalize_phone(self, phone_number: str) -> str:
        """Normalizes phone number to E.164 format."""
        # Remove spaces, dashes, parentheses
        import re
        normalized = re.sub(r'[\s\-\(\)]', '', phone_number)
        
        # Ensure + prefix
        if not normalized.startswith('+'):
            # Assume US if no country code
            if len(normalized) == 10:
                normalized = '+1' + normalized
            elif not normalized.startswith('1') and len(normalized) == 11:
                normalized = '+' + normalized
            else:
                normalized = '+' + normalized
        
        return normalized
    
    def import_contacts_from_csv(
        self,
        csv_path: str,
        skip_duplicates: bool = True
    ) -> Dict[str, int]:
        """
        Imports contacts from CSV file.
        
        Parameters:
            csv_path: Path to CSV file
            skip_duplicates: Whether to skip existing phone numbers
            
        Returns:
            dict: Import statistics
        """
        import csv
        
        stats = {"imported": 0, "skipped": 0, "errors": 0}
        
        try:
            with open(csv_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                for row in reader:
                    try:
                        phone = row.get("phone_number") or row.get("phone")
                        if not phone:
                            stats["errors"] += 1
                            continue
                        
                        # Check for duplicate
                        if skip_duplicates and self.get_contact_by_phone(phone):
                            stats["skipped"] += 1
                            continue
                        
                        # Create contact
                        metadata = {}
                        for key in ["company", "notes", "source"]:
                            if key in row and row[key]:
                                metadata[key] = row[key]
                        
                        self.create_contact(
                            phone_number=phone,
                            name=row.get("name"),
                            email=row.get("email"),
                            metadata=metadata if metadata else None
                        )
                        
                        stats["imported"] += 1
                        
                    except Exception as e:
                        logger.error(f"Error importing row: {e}")
                        stats["errors"] += 1
            
            logger.info(f"Import complete: {stats}")
            return stats
            
        except Exception as e:
            logger.error(f"Error reading CSV file: {e}")
            raise
