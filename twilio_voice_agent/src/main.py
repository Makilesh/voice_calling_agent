"""
Application entry point and CLI for Twilio Voice Calling Agent.
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import load_config, get_config
from src.database.db_manager import DBManager
from src.twilio_integration.call_manager import CallManager
from src.context.contact_manager import ContactManager
from src.campaign.campaign_manager import CampaignManager
from src.campaign.dialer import Dialer
from src.knowledge.service_info import ServiceInfo

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
    ]
)

logger = logging.getLogger(__name__)


def setup_colored_logging():
    """Sets up colored logging output."""
    try:
        import colorlog
        
        handler = colorlog.StreamHandler()
        handler.setFormatter(colorlog.ColoredFormatter(
            '%(log_color)s%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            log_colors={
                'DEBUG': 'cyan',
                'INFO': 'green',
                'WARNING': 'yellow',
                'ERROR': 'red',
                'CRITICAL': 'red,bg_white',
            }
        ))
        
        root = logging.getLogger()
        root.handlers = [handler]
        
    except ImportError:
        pass  # colorlog not installed, use default


def print_banner():
    """Prints startup banner."""
    banner = """
    ╔══════════════════════════════════════════════════════════╗
    ║          Twilio Voice Calling Agent v1.0                 ║
    ║          Production-Ready Voice AI Solution              ║
    ╚══════════════════════════════════════════════════════════╝
    """
    print(banner)


async def start_server(host: str, port: int):
    """
    Starts the webhook server.
    
    Parameters:
        host: Host to bind to
        port: Port to listen on
    """
    from src.server import VoiceAgentServer
    
    print_banner()
    
    config = get_config()
    server = VoiceAgentServer(config)
    
    print(f"\nLoading configuration... Done")
    print(f"LLM Providers: {' -> '.join(config.llm.get_available_providers()).upper()} (with fallback)")
    print(f"STT: Deepgram (telephony optimized)")
    print(f"TTS: Cartesia AI (8kHz mulaw output)")
    print(f"\nWebhook URL: {config.twilio.webhook_base_url}/webhook/voice")
    print(f"Media Stream: {config.twilio.webhook_base_url.replace('https://', 'wss://').replace('http://', 'ws://')}/media-stream")
    print(f"\nServer running on {host}:{port}")
    print("Ready to handle calls!")
    print("="*60)
    
    server.run(host=host, port=port)


async def make_single_call(phone_number: str, contact_name: str = None) -> str:
    """
    Makes single outbound call.
    
    Parameters:
        phone_number (string): Destination phone number
        contact_name (string or None): Optional contact name
        
    Returns:
        string: Call SID
    """
    config = get_config()
    db_manager = DBManager(config.memory.database_path)
    contact_manager = ContactManager(db_manager)
    call_manager = CallManager(config.twilio)
    
    # Get or create contact
    contact = contact_manager.get_contact_by_phone(phone_number)
    if contact:
        contact_id = contact["id"]
        history = contact_manager.get_call_history(contact_id)
        print(f"Contact: {contact.get('name', 'Unknown')} ({len(history)} previous calls)")
        
        if history:
            last_call = history[0]
            print(f"Last call: {last_call.get('started_at', 'Unknown')}")
            if last_call.get('summary_json'):
                import json
                try:
                    summary = json.loads(last_call['summary_json'])
                    print(f"Last summary: {summary.get('summary', 'N/A')}")
                except:
                    pass
    else:
        contact_id = contact_manager.create_contact(
            phone_number=phone_number,
            name=contact_name
        )
        print(f"New contact created: {contact_name or phone_number}")
    
    # Make the call
    print(f"\nInitiating call to {phone_number}...")
    call_sid = await call_manager.make_call(
        to_number=phone_number,
        contact_id=contact_id
    )
    
    # Create call record
    contact_manager.create_call_record(
        contact_id=contact_id,
        call_sid=call_sid,
        direction="outbound"
    )
    
    print(f"Call SID: {call_sid}")
    return call_sid


async def run_campaign(campaign_id: str):
    """
    Runs campaign dialing mode.
    
    Parameters:
        campaign_id (string): Campaign ID to run
    """
    config = get_config()
    db_manager = DBManager(config.memory.database_path)
    call_manager = CallManager(config.twilio)
    campaign_manager = CampaignManager(db_manager, call_manager)
    dialer = Dialer(call_manager, config.dialer)
    dialer.set_campaign_manager(campaign_manager)
    
    # Get campaign info
    stats = campaign_manager.get_campaign_stats(campaign_id)
    if not stats:
        print(f"Campaign {campaign_id} not found")
        return
    
    print_banner()
    print(f"Campaign: {stats.get('name', campaign_id)}")
    print(f"Total contacts: {stats.get('total_contacts', 0)}")
    print(f"Pending: {stats.get('pending', 0)}")
    print("="*60)
    
    # Start campaign
    success = await campaign_manager.start_campaign(campaign_id)
    if not success:
        print("Failed to start campaign")
        return
    
    # Define completion callback
    def on_call_complete(contact_id: str, outcome: str, summary: str):
        print(f"Call completed - Contact: {contact_id}, Outcome: {outcome}")
    
    # Start dialing
    print("\nStarting dialer...")
    await dialer.start_dialing(campaign_id, on_call_complete)
    
    # Show final stats
    final_stats = campaign_manager.get_campaign_stats(campaign_id)
    print("\n" + "="*60)
    print("Campaign Complete!")
    print(f"Total: {final_stats.get('total_contacts', 0)}")
    print(f"Completed: {final_stats.get('completed', 0)}")
    print(f"Outcomes: {final_stats.get('outcomes', {})}")


def show_history(phone_number: str):
    """Shows call history for a phone number."""
    config = get_config()
    db_manager = DBManager(config.memory.database_path)
    contact_manager = ContactManager(db_manager)
    
    contact = contact_manager.get_contact_by_phone(phone_number)
    if not contact:
        print(f"No contact found for {phone_number}")
        return
    
    print(f"\nContact: {contact.get('name', 'Unknown')}")
    print(f"Phone: {contact.get('phone_number')}")
    print(f"Email: {contact.get('email', 'N/A')}")
    print(f"Created: {contact.get('created_at')}")
    
    if contact.get('do_not_call'):
        print("⚠️  DO NOT CALL")
    
    history = contact_manager.get_call_history(contact['id'])
    
    if not history:
        print("\nNo call history")
        return
    
    print(f"\nCall History ({len(history)} calls):")
    print("-"*60)
    
    for call in history:
        print(f"\n{call.get('started_at', 'Unknown')} ({call.get('direction', 'unknown')})")
        print(f"  Duration: {call.get('duration', 0)}s")
        print(f"  Outcome: {call.get('outcome', 'N/A')}")
        
        if call.get('summary'):
            summary = call['summary']
            print(f"  Summary: {summary.get('summary', 'N/A')}")
            if summary.get('key_points'):
                print(f"  Key points: {', '.join(summary['key_points'])}")


def main():
    """Main entry point, parses arguments and starts appropriate mode."""
    parser = argparse.ArgumentParser(
        description="Twilio Voice Calling Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  Start server:           python -m src.main --mode server --port 8000
  Make single call:       python -m src.main --mode call --phone +1234567890
  Run campaign:           python -m src.main --mode campaign --campaign-id camp_001
  View history:           python -m src.main --mode history --phone +1234567890
        """
    )
    
    parser.add_argument(
        "--mode",
        choices=["server", "call", "campaign", "history"],
        default="server",
        help="Operation mode"
    )
    parser.add_argument("--host", default="0.0.0.0", help="Server host")
    parser.add_argument("--port", type=int, default=8000, help="Server port")
    parser.add_argument("--phone", help="Phone number for call or history")
    parser.add_argument("--name", help="Contact name for new call")
    parser.add_argument("--campaign-id", help="Campaign ID for campaign mode")
    parser.add_argument("--env", help="Path to .env file")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")
    
    args = parser.parse_args()
    
    # Setup logging
    setup_colored_logging()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Load config
    load_config(args.env)
    
    # Run appropriate mode
    if args.mode == "server":
        asyncio.run(start_server(args.host, args.port))
        
    elif args.mode == "call":
        if not args.phone:
            parser.error("--phone is required for call mode")
        asyncio.run(make_single_call(args.phone, args.name))
        
    elif args.mode == "campaign":
        if not args.campaign_id:
            parser.error("--campaign-id is required for campaign mode")
        asyncio.run(run_campaign(args.campaign_id))
        
    elif args.mode == "history":
        if not args.phone:
            parser.error("--phone is required for history mode")
        show_history(args.phone)


if __name__ == "__main__":
    main()
