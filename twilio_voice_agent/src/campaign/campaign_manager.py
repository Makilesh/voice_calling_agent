"""
Manages calling campaigns and contact lists.
"""

import logging
import json
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class CampaignStatus(str, Enum):
    """Campaign status types."""
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ContactStatus(str, Enum):
    """Contact status within a campaign."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    FAILED = "failed"
    VOICEMAIL = "voicemail"
    CALLBACK = "callback"
    DNC = "dnc"


class CampaignManager:
    """Manages calling campaigns."""
    
    def __init__(self, db_manager, call_manager):
        """
        Initializes campaign management.
        
        Parameters:
            db_manager (DBManager): Database manager
            call_manager (CallManager): Call manager for making calls
        """
        self.db_manager = db_manager
        self.call_manager = call_manager
        
        # Active campaign tracking
        self._active_campaigns: Dict[str, Dict[str, Any]] = {}
    
    def create_campaign(
        self,
        name: str,
        contact_ids: List[str],
        script_type: str,
        schedule: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Creates new calling campaign.
        
        Parameters:
            name (string): Campaign name
            contact_ids (list): List of contact IDs
            script_type (string): Type of script/persona to use
            schedule (dict): Optional scheduling configuration
            
        Returns:
            string: Campaign ID
        """
        campaign_id = f"camp_{uuid.uuid4().hex[:12]}"
        
        try:
            # Create campaign record
            self.db_manager.execute(
                """INSERT INTO campaigns (id, name, status, script_type, created_at, schedule_json)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    campaign_id,
                    name,
                    CampaignStatus.DRAFT.value,
                    script_type,
                    datetime.utcnow().isoformat(),
                    json.dumps(schedule or {})
                )
            )
            
            # Add contacts to campaign
            for contact_id in contact_ids:
                self.db_manager.execute(
                    """INSERT INTO campaign_contacts (campaign_id, contact_id, status)
                       VALUES (?, ?, ?)""",
                    (campaign_id, contact_id, ContactStatus.PENDING.value)
                )
            
            logger.info(f"Created campaign {campaign_id} with {len(contact_ids)} contacts")
            return campaign_id
            
        except Exception as e:
            logger.error(f"Error creating campaign: {e}")
            raise
    
    async def start_campaign(self, campaign_id: str) -> bool:
        """
        Starts campaign execution.
        
        Parameters:
            campaign_id (string): Campaign identifier
            
        Returns:
            bool: Success status
        """
        try:
            # Verify campaign exists and is in valid state
            campaign = self._get_campaign(campaign_id)
            if not campaign:
                logger.error(f"Campaign {campaign_id} not found")
                return False
            
            if campaign["status"] not in [CampaignStatus.DRAFT.value, CampaignStatus.PAUSED.value]:
                logger.error(f"Campaign {campaign_id} is in invalid state: {campaign['status']}")
                return False
            
            # Update status
            self.db_manager.execute(
                """UPDATE campaigns 
                   SET status = ?, started_at = ?
                   WHERE id = ?""",
                (CampaignStatus.RUNNING.value, datetime.utcnow().isoformat(), campaign_id)
            )
            
            # Track active campaign
            self._active_campaigns[campaign_id] = {
                "started_at": datetime.utcnow(),
                "calls_made": 0,
                "calls_completed": 0
            }
            
            logger.info(f"Started campaign {campaign_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error starting campaign {campaign_id}: {e}")
            return False
    
    def pause_campaign(self, campaign_id: str) -> bool:
        """
        Pauses active campaign.
        
        Parameters:
            campaign_id (string): Campaign identifier
            
        Returns:
            bool: Success status
        """
        try:
            campaign = self._get_campaign(campaign_id)
            if not campaign or campaign["status"] != CampaignStatus.RUNNING.value:
                logger.error(f"Cannot pause campaign {campaign_id}")
                return False
            
            self.db_manager.execute(
                "UPDATE campaigns SET status = ? WHERE id = ?",
                (CampaignStatus.PAUSED.value, campaign_id)
            )
            
            # Remove from active tracking
            self._active_campaigns.pop(campaign_id, None)
            
            logger.info(f"Paused campaign {campaign_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error pausing campaign {campaign_id}: {e}")
            return False
    
    def stop_campaign(self, campaign_id: str) -> bool:
        """Stops and marks campaign as completed."""
        try:
            self.db_manager.execute(
                """UPDATE campaigns 
                   SET status = ?, completed_at = ?
                   WHERE id = ?""",
                (CampaignStatus.COMPLETED.value, datetime.utcnow().isoformat(), campaign_id)
            )
            
            self._active_campaigns.pop(campaign_id, None)
            
            logger.info(f"Stopped campaign {campaign_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error stopping campaign {campaign_id}: {e}")
            return False
    
    def get_campaign_stats(self, campaign_id: str) -> Dict[str, Any]:
        """
        Returns campaign statistics.
        
        Parameters:
            campaign_id (string): Campaign identifier
            
        Returns:
            dict: Contains total, called, answered, outcomes breakdown
        """
        try:
            campaign = self._get_campaign(campaign_id)
            if not campaign:
                return {}
            
            # Get contact stats
            stats = self.db_manager.fetch_all(
                """SELECT status, COUNT(*) as count 
                   FROM campaign_contacts 
                   WHERE campaign_id = ?
                   GROUP BY status""",
                (campaign_id,)
            )
            
            status_counts = {row["status"]: row["count"] for row in stats}
            
            total = sum(status_counts.values())
            completed = sum(
                status_counts.get(s.value, 0) 
                for s in [
                    ContactStatus.COMPLETED,
                    ContactStatus.NO_ANSWER,
                    ContactStatus.BUSY,
                    ContactStatus.VOICEMAIL,
                    ContactStatus.DNC
                ]
            )
            
            # Get outcome breakdown from calls
            outcomes = self.db_manager.fetch_all(
                """SELECT c.outcome, COUNT(*) as count
                   FROM calls c
                   JOIN campaign_contacts cc ON c.contact_id = cc.contact_id
                   WHERE cc.campaign_id = ?
                   GROUP BY c.outcome""",
                (campaign_id,)
            )
            
            outcome_counts = {row["outcome"]: row["count"] for row in outcomes}
            
            return {
                "campaign_id": campaign_id,
                "name": campaign["name"],
                "status": campaign["status"],
                "total_contacts": total,
                "completed": completed,
                "pending": status_counts.get(ContactStatus.PENDING.value, 0),
                "in_progress": status_counts.get(ContactStatus.IN_PROGRESS.value, 0),
                "progress_percent": round(completed / total * 100, 1) if total > 0 else 0,
                "outcomes": outcome_counts,
                "status_breakdown": status_counts
            }
            
        except Exception as e:
            logger.error(f"Error getting campaign stats: {e}")
            return {}
    
    def get_next_contact(self, campaign_id: str) -> Optional[Dict[str, Any]]:
        """
        Gets next uncalled contact in campaign.
        
        Parameters:
            campaign_id (string): Campaign identifier
            
        Returns:
            dict: Contact info or None
        """
        try:
            # Get next pending contact, excluding DNC
            result = self.db_manager.fetch_one(
                """SELECT c.*, cc.id as campaign_contact_id
                   FROM contacts c
                   JOIN campaign_contacts cc ON c.id = cc.contact_id
                   WHERE cc.campaign_id = ? 
                   AND cc.status = ?
                   AND (c.do_not_call = 0 OR c.do_not_call IS NULL)
                   ORDER BY cc.id
                   LIMIT 1""",
                (campaign_id, ContactStatus.PENDING.value)
            )
            
            if result:
                return dict(result)
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting next contact: {e}")
            return None
    
    def update_contact_status(
        self,
        campaign_id: str,
        contact_id: str,
        status: ContactStatus,
        call_sid: Optional[str] = None
    ):
        """Updates contact status within a campaign."""
        try:
            self.db_manager.execute(
                """UPDATE campaign_contacts 
                   SET status = ?, called_at = ?, call_sid = ?
                   WHERE campaign_id = ? AND contact_id = ?""",
                (
                    status.value,
                    datetime.utcnow().isoformat() if status != ContactStatus.PENDING else None,
                    call_sid,
                    campaign_id,
                    contact_id
                )
            )
        except Exception as e:
            logger.error(f"Error updating contact status: {e}")
    
    def schedule_callback(
        self,
        campaign_id: str,
        contact_id: str,
        callback_time: datetime,
        notes: Optional[str] = None
    ):
        """Schedules a callback for a contact."""
        try:
            metadata = {"callback_time": callback_time.isoformat()}
            if notes:
                metadata["callback_notes"] = notes
            
            self.db_manager.execute(
                """UPDATE campaign_contacts 
                   SET status = ?, metadata_json = ?
                   WHERE campaign_id = ? AND contact_id = ?""",
                (
                    ContactStatus.CALLBACK.value,
                    json.dumps(metadata),
                    campaign_id,
                    contact_id
                )
            )
            
            logger.info(f"Scheduled callback for {contact_id} at {callback_time}")
            
        except Exception as e:
            logger.error(f"Error scheduling callback: {e}")
    
    def get_pending_callbacks(
        self,
        campaign_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Gets contacts with pending callbacks."""
        try:
            if campaign_id:
                results = self.db_manager.fetch_all(
                    """SELECT c.*, cc.metadata_json
                       FROM contacts c
                       JOIN campaign_contacts cc ON c.id = cc.contact_id
                       WHERE cc.campaign_id = ? AND cc.status = ?""",
                    (campaign_id, ContactStatus.CALLBACK.value)
                )
            else:
                results = self.db_manager.fetch_all(
                    """SELECT c.*, cc.metadata_json, cc.campaign_id
                       FROM contacts c
                       JOIN campaign_contacts cc ON c.id = cc.contact_id
                       WHERE cc.status = ?""",
                    (ContactStatus.CALLBACK.value,)
                )
            
            callbacks = []
            for row in results:
                callback = dict(row)
                if callback.get("metadata_json"):
                    try:
                        callback["callback_info"] = json.loads(callback["metadata_json"])
                    except json.JSONDecodeError:
                        pass
                callbacks.append(callback)
            
            return callbacks
            
        except Exception as e:
            logger.error(f"Error getting pending callbacks: {e}")
            return []
    
    def _get_campaign(self, campaign_id: str) -> Optional[Dict[str, Any]]:
        """Gets campaign by ID."""
        result = self.db_manager.fetch_one(
            "SELECT * FROM campaigns WHERE id = ?",
            (campaign_id,)
        )
        return dict(result) if result else None
    
    def list_campaigns(
        self,
        status: Optional[CampaignStatus] = None
    ) -> List[Dict[str, Any]]:
        """Lists all campaigns, optionally filtered by status."""
        try:
            if status:
                results = self.db_manager.fetch_all(
                    "SELECT * FROM campaigns WHERE status = ? ORDER BY created_at DESC",
                    (status.value,)
                )
            else:
                results = self.db_manager.fetch_all(
                    "SELECT * FROM campaigns ORDER BY created_at DESC"
                )
            
            return [dict(r) for r in results]
            
        except Exception as e:
            logger.error(f"Error listing campaigns: {e}")
            return []
