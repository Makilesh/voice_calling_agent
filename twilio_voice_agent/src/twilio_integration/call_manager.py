"""
Manages outbound calls and call lifecycle through Twilio API.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime

from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from config.settings import get_config, TwilioConfig

logger = logging.getLogger(__name__)


class CallManager:
    """Manages Twilio call operations."""
    
    def __init__(self, config: Optional[TwilioConfig] = None):
        """
        Initializes Twilio client with credentials.
        
        Parameters:
            config (TwilioConfig): Twilio configuration
        """
        self.config = config or get_config().twilio
        self._client: Optional[Client] = None
        self._active_calls: Dict[str, Dict[str, Any]] = {}
    
    @property
    def client(self) -> Client:
        """Lazy initialization of Twilio client."""
        if self._client is None:
            self._client = Client(
                self.config.account_sid,
                self.config.auth_token
            )
        return self._client
    
    def _get_next_number(self) -> str:
        """Gets the next available Twilio phone number."""
        # Simple round-robin for now
        return self.config.phone_numbers[0]
    
    async def make_call(
        self,
        to_number: str,
        contact_id: str,
        campaign_id: Optional[str] = None
    ) -> str:
        """
        Initiates outbound call and returns Twilio call SID.
        
        Parameters:
            to_number (string): Destination phone number
            contact_id (string): Internal contact ID
            campaign_id (string or None): Optional campaign ID
            
        Returns:
            string call_sid: Twilio Call SID
        """
        from_number = self._get_next_number()
        base_url = self.config.webhook_base_url.rstrip("/")
        
        try:
            call = self.client.calls.create(
                to=to_number,
                from_=from_number,
                url=f"{base_url}/webhook/voice/outbound",
                status_callback=f"{base_url}/webhook/status",
                status_callback_event=["initiated", "ringing", "answered", "completed"],
                status_callback_method="POST",
                machine_detection="Enable",
                machine_detection_timeout=5,
            )
            
            # Track active call
            self._active_calls[call.sid] = {
                "call_sid": call.sid,
                "contact_id": contact_id,
                "campaign_id": campaign_id,
                "to_number": to_number,
                "from_number": from_number,
                "started_at": datetime.utcnow(),
                "status": "initiated",
            }
            
            logger.info(f"Initiated call {call.sid} to {to_number}")
            return call.sid
            
        except TwilioRestException as e:
            logger.error(f"Failed to make call to {to_number}: {e}")
            raise
    
    async def end_call(self, call_sid: str) -> bool:
        """
        Terminates active call.
        
        Parameters:
            call_sid (string): Twilio Call SID
            
        Returns:
            bool success
        """
        try:
            self.client.calls(call_sid).update(status="completed")
            
            if call_sid in self._active_calls:
                self._active_calls[call_sid]["status"] = "completed"
                self._active_calls[call_sid]["ended_at"] = datetime.utcnow()
            
            logger.info(f"Ended call {call_sid}")
            return True
            
        except TwilioRestException as e:
            logger.error(f"Failed to end call {call_sid}: {e}")
            return False
    
    def get_call_status(self, call_sid: str) -> Dict[str, Any]:
        """
        Retrieves current status of call from Twilio.
        
        Parameters:
            call_sid (string): Twilio Call SID
            
        Returns:
            dict with status, duration, timestamps
        """
        try:
            call = self.client.calls(call_sid).fetch()
            
            return {
                "call_sid": call.sid,
                "status": call.status,
                "direction": call.direction,
                "duration": call.duration,
                "start_time": call.start_time,
                "end_time": call.end_time,
                "from_number": call.from_,
                "to_number": call.to,
                "answered_by": call.answered_by,
            }
            
        except TwilioRestException as e:
            logger.error(f"Failed to get call status for {call_sid}: {e}")
            return {"call_sid": call_sid, "status": "unknown", "error": str(e)}
    
    def get_active_call(self, call_sid: str) -> Optional[Dict[str, Any]]:
        """Gets active call information from local tracking."""
        return self._active_calls.get(call_sid)
    
    def update_call_status(self, call_sid: str, status: str, **kwargs):
        """Updates local call tracking with new status."""
        if call_sid in self._active_calls:
            self._active_calls[call_sid]["status"] = status
            self._active_calls[call_sid].update(kwargs)
    
    def remove_active_call(self, call_sid: str) -> Optional[Dict[str, Any]]:
        """Removes call from active tracking and returns its data."""
        return self._active_calls.pop(call_sid, None)
    
    def get_active_calls_count(self) -> int:
        """Returns count of currently active calls."""
        return len(self._active_calls)
    
    async def transfer_call(self, call_sid: str, to_number: str) -> bool:
        """
        Transfers an active call to another number.
        
        Parameters:
            call_sid: The call to transfer
            to_number: The number to transfer to
            
        Returns:
            bool success
        """
        base_url = self.config.webhook_base_url.rstrip("/")
        
        try:
            # Update the call with TwiML that dials the new number
            twiml = f'<Response><Dial>{to_number}</Dial></Response>'
            self.client.calls(call_sid).update(twiml=twiml)
            
            logger.info(f"Transferred call {call_sid} to {to_number}")
            return True
            
        except TwilioRestException as e:
            logger.error(f"Failed to transfer call {call_sid}: {e}")
            return False
