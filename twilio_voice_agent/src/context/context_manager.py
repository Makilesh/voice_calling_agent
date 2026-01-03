"""
Manages conversation context within and across calls.
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime
from collections import defaultdict

logger = logging.getLogger(__name__)


class ContextManager:
    """Manages conversation context and call history."""
    
    def __init__(self, db_manager):
        """
        Initializes context management with database.
        
        Parameters:
            db_manager (DBManager): Database manager instance
        """
        self.db_manager = db_manager
        
        # In-memory cache for current conversations
        self._current_conversations: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self._call_metadata: Dict[str, Dict[str, Any]] = {}
    
    async def get_call_context(self, contact_id: str) -> Dict[str, Any]:
        """
        Retrieves full context for personalized conversation.
        
        Parameters:
            contact_id (string): Contact identifier
            
        Returns:
            dict: Contains contact_info, previous_calls, preferences, last_topics
        """
        context = {
            "contact_info": {},
            "previous_calls": [],
            "preferences": {},
            "last_topics": [],
            "total_calls": 0
        }
        
        try:
            # Get contact info
            contact = self.db_manager.fetch_one(
                "SELECT * FROM contacts WHERE id = ?",
                (contact_id,)
            )
            
            if contact:
                context["contact_info"] = dict(contact)
                
                # Parse metadata JSON if present
                if contact.get("metadata_json"):
                    import json
                    try:
                        metadata = json.loads(contact["metadata_json"])
                        context["preferences"] = metadata.get("preferences", {})
                        context["contact_info"]["preferences"] = context["preferences"]
                    except json.JSONDecodeError:
                        pass
            
            # Get previous calls with summaries
            calls = self.db_manager.fetch_all(
                """SELECT * FROM calls 
                   WHERE contact_id = ? 
                   ORDER BY started_at DESC 
                   LIMIT 10""",
                (contact_id,)
            )
            
            for call in calls:
                call_summary = {
                    "call_id": call["id"],
                    "date": call.get("started_at", ""),
                    "duration": call.get("duration", 0),
                    "outcome": call.get("outcome", ""),
                    "summary": "",
                    "key_points": [],
                    "preferences": {}
                }
                
                # Parse summary JSON
                if call.get("summary_json"):
                    import json
                    try:
                        summary_data = json.loads(call["summary_json"])
                        call_summary["summary"] = summary_data.get("summary", "")
                        call_summary["key_points"] = summary_data.get("key_points", [])
                        call_summary["preferences"] = summary_data.get("preferences", {})
                        
                        # Collect topics
                        if summary_data.get("key_points"):
                            context["last_topics"].extend(summary_data["key_points"][:2])
                    except json.JSONDecodeError:
                        pass
                
                context["previous_calls"].append(call_summary)
            
            context["total_calls"] = len(calls)
            
            # Get last discussed topic for opening message
            if context["previous_calls"]:
                last_call = context["previous_calls"][0]
                if last_call.get("key_points"):
                    context["contact_info"]["last_topic"] = last_call["key_points"][0]
                elif last_call.get("summary"):
                    context["contact_info"]["last_topic"] = last_call["summary"][:50]
            
            context["contact_info"]["total_calls"] = context["total_calls"]
            
        except Exception as e:
            logger.error(f"Error getting call context for {contact_id}: {e}")
        
        return context
    
    def add_message(
        self,
        call_sid: str,
        role: str,
        content: str,
        timestamp: datetime
    ):
        """
        Adds message to current call conversation.
        
        Parameters:
            call_sid (string): Call identifier
            role (string): 'user' or 'assistant'
            content (string): Message content
            timestamp (datetime): Message timestamp
        """
        message = {
            "role": role,
            "content": content,
            "timestamp": timestamp.isoformat() if isinstance(timestamp, datetime) else timestamp
        }
        
        self._current_conversations[call_sid].append(message)
        
        logger.debug(f"Added {role} message to call {call_sid}")
    
    def get_current_conversation(self, call_sid: str) -> List[Dict[str, str]]:
        """
        Returns messages from current call.
        
        Parameters:
            call_sid (string): Call identifier
            
        Returns:
            list: List of message dicts with role and content
        """
        return self._current_conversations.get(call_sid, [])
    
    def set_call_metadata(self, call_sid: str, **metadata):
        """Sets metadata for a call."""
        if call_sid not in self._call_metadata:
            self._call_metadata[call_sid] = {}
        self._call_metadata[call_sid].update(metadata)
    
    def get_call_metadata(self, call_sid: str) -> Dict[str, Any]:
        """Gets metadata for a call."""
        return self._call_metadata.get(call_sid, {})
    
    async def finalize_call(
        self,
        call_sid: str,
        outcome: str,
        summary: Dict[str, Any]
    ):
        """
        Saves call summary and updates contact record with learnings.
        
        Parameters:
            call_sid (string): Call identifier
            outcome (string): Call outcome
            summary (dict): Summary containing key points, preferences, etc.
        """
        import json
        
        try:
            # Get call record
            call = self.db_manager.fetch_one(
                "SELECT * FROM calls WHERE call_sid = ?",
                (call_sid,)
            )
            
            if call:
                # Save summary to call record
                self.db_manager.execute(
                    """UPDATE calls 
                       SET outcome = ?, 
                           summary_json = ?, 
                           ended_at = ?
                       WHERE call_sid = ?""",
                    (
                        outcome,
                        json.dumps(summary),
                        datetime.utcnow().isoformat(),
                        call_sid
                    )
                )
                
                # Update contact with learned preferences
                contact_id = call.get("contact_id")
                if contact_id and summary.get("preferences"):
                    await self._update_contact_preferences(
                        contact_id,
                        summary["preferences"]
                    )
                
                # Save conversation messages to database
                conversation = self._current_conversations.get(call_sid, [])
                call_id = call.get("id")
                
                if call_id and conversation:
                    for msg in conversation:
                        self.db_manager.execute(
                            """INSERT INTO messages (call_id, role, content, timestamp)
                               VALUES (?, ?, ?, ?)""",
                            (call_id, msg["role"], msg["content"], msg.get("timestamp", ""))
                        )
                
                logger.info(f"Finalized call {call_sid} with outcome: {outcome}")
            
            # Clear in-memory data
            self._current_conversations.pop(call_sid, None)
            self._call_metadata.pop(call_sid, None)
            
        except Exception as e:
            logger.error(f"Error finalizing call {call_sid}: {e}")
    
    async def _update_contact_preferences(
        self,
        contact_id: str,
        new_preferences: Dict[str, Any]
    ):
        """Updates contact preferences with newly learned information."""
        import json
        
        try:
            # Get current contact
            contact = self.db_manager.fetch_one(
                "SELECT metadata_json FROM contacts WHERE id = ?",
                (contact_id,)
            )
            
            if contact:
                # Merge preferences
                current_metadata = {}
                if contact.get("metadata_json"):
                    try:
                        current_metadata = json.loads(contact["metadata_json"])
                    except json.JSONDecodeError:
                        pass
                
                if "preferences" not in current_metadata:
                    current_metadata["preferences"] = {}
                
                current_metadata["preferences"].update(new_preferences)
                
                # Update contact
                self.db_manager.execute(
                    "UPDATE contacts SET metadata_json = ? WHERE id = ?",
                    (json.dumps(current_metadata), contact_id)
                )
                
                logger.debug(f"Updated preferences for contact {contact_id}")
                
        except Exception as e:
            logger.error(f"Error updating contact preferences: {e}")
    
    def get_conversation_summary_for_handoff(self, call_sid: str) -> str:
        """
        Generates a quick summary for call transfer/handoff.
        
        Parameters:
            call_sid: Call identifier
            
        Returns:
            string: Brief summary for agent handoff
        """
        conversation = self._current_conversations.get(call_sid, [])
        
        if not conversation:
            return "No conversation history available."
        
        # Get last few exchanges
        recent = conversation[-6:]  # Last 3 exchanges
        
        summary_parts = ["Recent conversation:"]
        for msg in recent:
            role = "Customer" if msg["role"] == "user" else "Agent"
            content = msg["content"][:100] + "..." if len(msg["content"]) > 100 else msg["content"]
            summary_parts.append(f"- {role}: {content}")
        
        return "\n".join(summary_parts)
