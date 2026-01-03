"""
Handles automated dialing with rate limiting.
"""

import logging
import asyncio
from typing import Optional, Callable, Dict, Any
from datetime import datetime, time
from enum import Enum

from config.settings import get_config, DialerConfig
from .campaign_manager import CampaignManager, ContactStatus

logger = logging.getLogger(__name__)


class DialerState(str, Enum):
    """Dialer operational states."""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"


class Dialer:
    """Automated dialer with rate limiting and scheduling."""
    
    def __init__(self, call_manager, config: Optional[DialerConfig] = None):
        """
        Initializes dialer with rate limiting.
        
        Parameters:
            call_manager (CallManager): Call manager for making calls
            config (DialerConfig): Dialer configuration
        """
        self.call_manager = call_manager
        self.config = config or get_config().dialer
        
        self._state = DialerState.IDLE
        self._current_campaign_id: Optional[str] = None
        self._campaign_manager: Optional[CampaignManager] = None
        self._active_calls: Dict[str, str] = {}  # call_sid -> contact_id
        self._completion_callback: Optional[Callable] = None
        
        # Rate limiting
        self._calls_this_second = 0
        self._last_call_time: Optional[datetime] = None
    
    def set_campaign_manager(self, campaign_manager: CampaignManager):
        """Sets the campaign manager reference."""
        self._campaign_manager = campaign_manager
    
    async def start_dialing(
        self,
        campaign_id: str,
        callback: Optional[Callable[[str, str, str], None]] = None
    ):
        """
        Starts automated dialing for campaign.
        
        Parameters:
            campaign_id (string): Campaign to dial
            callback (async callable): Called on call completion with (contact_id, outcome, summary)
        """
        if self._state == DialerState.RUNNING:
            logger.warning("Dialer already running")
            return
        
        if not self._campaign_manager:
            raise ValueError("Campaign manager not set")
        
        self._state = DialerState.RUNNING
        self._current_campaign_id = campaign_id
        self._completion_callback = callback
        
        logger.info(f"Starting dialer for campaign {campaign_id}")
        
        try:
            while self._state == DialerState.RUNNING:
                # Check if within callable hours
                if not self._is_callable_time():
                    logger.info("Outside callable hours, waiting...")
                    await asyncio.sleep(300)  # Check every 5 minutes
                    continue
                
                # Check concurrent call limit
                if len(self._active_calls) >= self.config.max_concurrent_calls:
                    await asyncio.sleep(1)
                    continue
                
                # Get next contact
                contact = self._campaign_manager.get_next_contact(campaign_id)
                if not contact:
                    logger.info("No more contacts to call")
                    break
                
                # Rate limiting
                await self._rate_limit()
                
                # Make the call
                try:
                    call_sid = await self._make_call(contact, campaign_id)
                    if call_sid:
                        self._active_calls[call_sid] = contact["id"]
                        logger.info(f"Started call {call_sid} to {contact.get('phone_number')}")
                except Exception as e:
                    logger.error(f"Error making call to {contact['id']}: {e}")
                    self._campaign_manager.update_contact_status(
                        campaign_id,
                        contact["id"],
                        ContactStatus.FAILED
                    )
                
                # Small delay between calls
                await asyncio.sleep(0.5)
            
            # Wait for remaining calls to complete
            while self._active_calls and self._state != DialerState.STOPPING:
                await asyncio.sleep(1)
            
        finally:
            self._state = DialerState.IDLE
            self._current_campaign_id = None
            logger.info(f"Dialer stopped for campaign {campaign_id}")
    
    async def stop_dialing(self):
        """Stops automated dialing."""
        if self._state == DialerState.IDLE:
            return
        
        logger.info("Stopping dialer...")
        self._state = DialerState.STOPPING
        
        # Wait for state to become idle
        for _ in range(30):  # Wait up to 30 seconds
            if self._state == DialerState.IDLE:
                break
            await asyncio.sleep(1)
    
    def pause_dialing(self):
        """Pauses dialing (existing calls continue)."""
        if self._state == DialerState.RUNNING:
            self._state = DialerState.PAUSED
            logger.info("Dialer paused")
    
    def resume_dialing(self):
        """Resumes paused dialing."""
        if self._state == DialerState.PAUSED:
            self._state = DialerState.RUNNING
            logger.info("Dialer resumed")
    
    def set_concurrent_calls(self, max_concurrent: int):
        """
        Sets maximum simultaneous outbound calls.
        
        Parameters:
            max_concurrent (int): Max calls (1-10)
        """
        if not 1 <= max_concurrent <= 10:
            raise ValueError("max_concurrent must be between 1 and 10")
        
        self.config.max_concurrent_calls = max_concurrent
        logger.info(f"Set max concurrent calls to {max_concurrent}")
    
    def handle_call_completed(
        self,
        call_sid: str,
        outcome: str,
        summary: Optional[Dict[str, Any]] = None
    ):
        """
        Handles call completion callback.
        
        Parameters:
            call_sid: Completed call SID
            outcome: Call outcome
            summary: Optional call summary
        """
        contact_id = self._active_calls.pop(call_sid, None)
        
        if contact_id and self._current_campaign_id:
            # Map outcome to contact status
            status_map = {
                "completed": ContactStatus.COMPLETED,
                "interested": ContactStatus.COMPLETED,
                "not_interested": ContactStatus.COMPLETED,
                "no_answer": ContactStatus.NO_ANSWER,
                "busy": ContactStatus.BUSY,
                "voicemail": ContactStatus.VOICEMAIL,
                "failed": ContactStatus.FAILED,
                "callback_requested": ContactStatus.CALLBACK,
            }
            
            status = status_map.get(outcome, ContactStatus.COMPLETED)
            
            if self._campaign_manager:
                self._campaign_manager.update_contact_status(
                    self._current_campaign_id,
                    contact_id,
                    status,
                    call_sid
                )
            
            # Call completion callback
            if self._completion_callback:
                try:
                    if asyncio.iscoroutinefunction(self._completion_callback):
                        asyncio.create_task(
                            self._completion_callback(contact_id, outcome, str(summary or {}))
                        )
                    else:
                        self._completion_callback(contact_id, outcome, str(summary or {}))
                except Exception as e:
                    logger.error(f"Error in completion callback: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """Returns current dialer status."""
        return {
            "state": self._state.value,
            "campaign_id": self._current_campaign_id,
            "active_calls": len(self._active_calls),
            "max_concurrent": self.config.max_concurrent_calls,
            "callable_hours": f"{self.config.callable_hours_start}:00 - {self.config.callable_hours_end}:00",
            "is_callable_time": self._is_callable_time()
        }
    
    async def _make_call(
        self,
        contact: Dict[str, Any],
        campaign_id: str
    ) -> Optional[str]:
        """Makes a single call to a contact."""
        phone_number = contact.get("phone_number")
        contact_id = contact.get("id")
        
        if not phone_number or not contact_id:
            return None
        
        # Update contact status to in_progress
        if self._campaign_manager:
            self._campaign_manager.update_contact_status(
                campaign_id,
                contact_id,
                ContactStatus.IN_PROGRESS
            )
        
        # Make the call
        call_sid = await self.call_manager.make_call(
            to_number=phone_number,
            contact_id=contact_id,
            campaign_id=campaign_id
        )
        
        return call_sid
    
    def _is_callable_time(self) -> bool:
        """Checks if current time is within callable hours."""
        now = datetime.now().time()
        start = time(self.config.callable_hours_start, 0)
        end = time(self.config.callable_hours_end, 0)
        
        # Handle overnight ranges (e.g., 22:00 - 06:00)
        if start <= end:
            return start <= now <= end
        else:
            return now >= start or now <= end
    
    async def _rate_limit(self):
        """Applies rate limiting to prevent Twilio throttling."""
        now = datetime.now()
        
        if self._last_call_time:
            # Ensure minimum 500ms between calls
            elapsed = (now - self._last_call_time).total_seconds()
            if elapsed < 0.5:
                await asyncio.sleep(0.5 - elapsed)
        
        self._last_call_time = datetime.now()


class SmartDialer(Dialer):
    """
    Enhanced dialer with intelligent features:
    - Time zone awareness
    - Best time to call predictions
    - Automatic retry scheduling
    """
    
    def __init__(self, call_manager, config: Optional[DialerConfig] = None):
        super().__init__(call_manager, config)
        
        # Retry tracking
        self._retry_counts: Dict[str, int] = {}
    
    async def start_dialing(
        self,
        campaign_id: str,
        callback: Optional[Callable] = None
    ):
        """Enhanced dialing with retry logic."""
        # Reset retry counts for new campaign
        self._retry_counts.clear()
        await super().start_dialing(campaign_id, callback)
    
    def handle_call_completed(
        self,
        call_sid: str,
        outcome: str,
        summary: Optional[Dict[str, Any]] = None
    ):
        """Enhanced completion handling with retry scheduling."""
        contact_id = self._active_calls.get(call_sid)
        
        # Check if should retry
        if contact_id and outcome in ["no_answer", "busy"]:
            retries = self._retry_counts.get(contact_id, 0)
            
            if retries < len(self.config.retry_delays):
                delay = self.config.retry_delays[retries]
                self._retry_counts[contact_id] = retries + 1
                
                # Schedule retry
                if self._campaign_manager and self._current_campaign_id:
                    callback_time = datetime.now()
                    callback_time = callback_time.replace(
                        second=callback_time.second + delay
                    )
                    
                    self._campaign_manager.schedule_callback(
                        self._current_campaign_id,
                        contact_id,
                        callback_time,
                        f"Auto retry #{retries + 1}"
                    )
                    
                    logger.info(f"Scheduled retry for {contact_id} in {delay}s")
        
        # Call parent handler
        super().handle_call_completed(call_sid, outcome, summary)
