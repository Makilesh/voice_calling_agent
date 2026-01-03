"""
Twilio-specific configuration and phone number management.
"""

from typing import Optional, List
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from .settings import get_config, TwilioConfig


class TwilioConfigManager:
    """Manages Twilio configuration and phone number allocation."""
    
    def __init__(self, config: Optional[TwilioConfig] = None):
        self.config = config or get_config().twilio
        self._client: Optional[Client] = None
        self._number_index = 0
    
    @property
    def client(self) -> Client:
        """Lazy initialization of Twilio client."""
        if self._client is None:
            self._client = Client(
                self.config.account_sid,
                self.config.auth_token
            )
        return self._client
    
    def get_available_number(self) -> str:
        """
        Returns next available Twilio number for outbound calls.
        Uses round-robin selection for load balancing.
        
        Returns:
            string phone number
        """
        if not self.config.phone_numbers:
            raise ValueError("No Twilio phone numbers configured")
        
        number = self.config.phone_numbers[self._number_index]
        self._number_index = (self._number_index + 1) % len(self.config.phone_numbers)
        return number
    
    def validate_twilio_credentials(self) -> bool:
        """
        Validates Twilio credentials by making test API call.
        
        Returns:
            bool success
        """
        try:
            account = self.client.api.accounts(self.config.account_sid).fetch()
            return account.status == "active"
        except TwilioRestException as e:
            raise ValueError(f"Invalid Twilio credentials: {e}")
    
    def get_account_info(self) -> dict:
        """Returns Twilio account information."""
        account = self.client.api.accounts(self.config.account_sid).fetch()
        return {
            "sid": account.sid,
            "friendly_name": account.friendly_name,
            "status": account.status,
            "type": account.type,
        }
    
    def list_phone_numbers(self) -> List[dict]:
        """Lists all phone numbers in the Twilio account."""
        numbers = self.client.incoming_phone_numbers.list()
        return [
            {
                "sid": num.sid,
                "phone_number": num.phone_number,
                "friendly_name": num.friendly_name,
                "capabilities": {
                    "voice": num.capabilities.get("voice", False),
                    "sms": num.capabilities.get("sms", False),
                },
            }
            for num in numbers
        ]
    
    def configure_webhook(self, phone_sid: str) -> bool:
        """
        Configures webhook URLs for a phone number.
        
        Parameters:
            phone_sid: The SID of the phone number to configure
            
        Returns:
            bool success
        """
        try:
            base_url = self.config.webhook_base_url.rstrip("/")
            self.client.incoming_phone_numbers(phone_sid).update(
                voice_url=f"{base_url}/webhook/voice",
                voice_method="POST",
                status_callback=f"{base_url}/webhook/status",
                status_callback_method="POST",
            )
            return True
        except TwilioRestException as e:
            raise ValueError(f"Failed to configure webhook: {e}")


def get_twilio_manager() -> TwilioConfigManager:
    """Returns singleton TwilioConfigManager instance."""
    return TwilioConfigManager()


def get_available_number() -> str:
    """
    Returns next available Twilio number for outbound calls.
    
    Returns:
        string phone number
    """
    return get_twilio_manager().get_available_number()


def validate_twilio_credentials() -> bool:
    """
    Validates Twilio credentials by making test API call.
    
    Returns:
        bool success
    """
    return get_twilio_manager().validate_twilio_credentials()
