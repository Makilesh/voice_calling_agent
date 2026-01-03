"""
Builds context-aware prompts for the LLM.
"""

import json
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)


class PromptBuilder:
    """Builds prompts with context for voice agent conversations."""
    
    # Default persona configuration
    DEFAULT_PERSONA = {
        "name": "Alex",
        "company": "Shamla Tech",
        "tone": "warm and professional",
        "speaking_style": "conversational, uses contractions"
    }
    
    DEFAULT_OPENINGS = {
        "new_contact": "Hi! This is {persona_name} from {company}. How are you today?",
        "returning_contact": "Hi {contact_name}! Great to speak with you again. Last time we discussed {last_topic}. How can I help you today?",
        "callback": "Hi {contact_name}, this is {persona_name} calling back as you requested. Is now still a good time?",
        "campaign": "Hi {contact_name}! This is {persona_name} from {company}. I'm reaching out about {campaign_topic}. Do you have a moment?"
    }
    
    DEFAULT_CLOSINGS = {
        "interested": "Wonderful! I'll send that information right over. Thanks for your time, {contact_name}!",
        "not_interested": "No problem at all. Feel free to reach out if anything changes. Have a great day!",
        "callback_scheduled": "Perfect, I've noted that down. Talk to you then, {contact_name}!"
    }
    
    def __init__(self, service_info=None, scripts_path: Optional[str] = None):
        """
        Initializes with service knowledge base.
        
        Parameters:
            service_info: Optional ServiceInfo instance
            scripts_path: Optional path to scripts.json
        """
        self.service_info = service_info
        self.persona = self.DEFAULT_PERSONA.copy()
        self.openings = self.DEFAULT_OPENINGS.copy()
        self.closings = self.DEFAULT_CLOSINGS.copy()
        
        # Load custom scripts if available
        if scripts_path:
            self._load_scripts(scripts_path)
        else:
            self._try_load_default_scripts()
    
    def _try_load_default_scripts(self):
        """Attempts to load default scripts.json."""
        default_path = Path("data/knowledge/scripts.json")
        if default_path.exists():
            self._load_scripts(str(default_path))
    
    def _load_scripts(self, path: str):
        """Loads custom scripts from JSON file."""
        try:
            with open(path, 'r') as f:
                data = json.load(f)
            
            if "persona" in data:
                self.persona.update(data["persona"])
            if "openings" in data:
                self.openings.update(data["openings"])
            if "closings" in data:
                self.closings.update(data["closings"])
                
            logger.info(f"Loaded custom scripts from {path}")
        except Exception as e:
            logger.warning(f"Could not load scripts from {path}: {e}")
    
    def build_system_prompt(
        self,
        persona: str = "default",
        contact_context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Builds system prompt with persona and contact history.
        
        Parameters:
            persona (string): Persona type to use
            contact_context (dict or None): Contact information and history
            
        Returns:
            string: Complete system prompt
        """
        # Base persona
        persona_section = f"""You are {self.persona['name']}, a voice agent for {self.persona['company']}.
Your tone is {self.persona['tone']} and your speaking style is {self.persona['speaking_style']}.

IMPORTANT GUIDELINES:
- Keep responses concise and natural for voice conversation (2-3 sentences max)
- Use a conversational tone with contractions
- Ask one question at a time
- Acknowledge what the caller says before responding
- If you don't understand, politely ask for clarification
- Be helpful but not pushy"""

        # Add contact context if available
        context_section = ""
        if contact_context:
            context_section = self.build_conversation_context(
                contact_info=contact_context,
                call_history=contact_context.get("previous_calls", []),
                current_call=[]
            )
        
        # Add service knowledge
        services_section = ""
        if self.service_info:
            services = self.service_info.get_all_services()
            if services:
                services_section = "\n\nSERVICES YOU CAN DISCUSS:\n"
                for service in services[:5]:  # Limit to top 5 services
                    services_section += f"- {service['name']}: {service.get('description', '')}\n"
        
        return f"""{persona_section}

{context_section}

{services_section}

Remember: You are on a voice call. Be natural, friendly, and keep responses brief."""
    
    def build_conversation_context(
        self,
        contact_info: Dict[str, Any],
        call_history: List[Dict[str, Any]],
        current_call: List[Dict[str, str]]
    ) -> str:
        """
        Formats context from contact info and previous calls.
        
        Parameters:
            contact_info (dict): Contact information
            call_history (list): Previous call summaries
            current_call (list): Current call messages
            
        Returns:
            string: Formatted context section
        """
        sections = []
        
        # Contact info section
        if contact_info:
            name = contact_info.get("name", "the caller")
            sections.append(f"CALLER INFORMATION:")
            sections.append(f"- Name: {name}")
            
            if contact_info.get("company"):
                sections.append(f"- Company: {contact_info['company']}")
            
            # Previous interactions
            if contact_info.get("total_calls", 0) > 0:
                sections.append(f"- Previous calls: {contact_info.get('total_calls', 0)}")
        
        # Call history section
        if call_history:
            sections.append("\nPREVIOUS INTERACTIONS:")
            for call in call_history[-3:]:  # Last 3 calls
                date = call.get("date", "Unknown date")
                summary = call.get("summary", "No summary available")
                sections.append(f"- {date}: {summary}")
            
            # Learned preferences
            last_call = call_history[-1] if call_history else {}
            if last_call.get("preferences"):
                sections.append("\nKNOWN PREFERENCES:")
                for key, value in last_call["preferences"].items():
                    sections.append(f"- {key}: {value}")
        
        return "\n".join(sections) if sections else ""
    
    def get_opening_message(
        self,
        contact_info: Dict[str, Any],
        campaign_type: Optional[str] = None
    ) -> str:
        """
        Returns personalized opening based on contact and campaign.
        
        Parameters:
            contact_info (dict): Contact information
            campaign_type (string or None): Campaign type if applicable
            
        Returns:
            string: Personalized opening message
        """
        contact_name = contact_info.get("name", "there")
        last_topic = contact_info.get("last_topic", "our services")
        total_calls = contact_info.get("total_calls", 0)
        
        # Format variables
        format_vars = {
            "persona_name": self.persona["name"],
            "company": self.persona["company"],
            "contact_name": contact_name,
            "last_topic": last_topic,
            "campaign_topic": campaign_type or "our services"
        }
        
        # Select appropriate opening
        if campaign_type:
            template = self.openings.get("campaign", self.openings["new_contact"])
        elif contact_info.get("callback_requested"):
            template = self.openings["callback"]
        elif total_calls > 0 and contact_name != "there":
            template = self.openings["returning_contact"]
        else:
            template = self.openings["new_contact"]
        
        return template.format(**format_vars)
    
    def get_closing_message(
        self,
        outcome: str,
        contact_info: Dict[str, Any]
    ) -> str:
        """
        Returns appropriate closing message based on outcome.
        
        Parameters:
            outcome: Call outcome type
            contact_info: Contact information
            
        Returns:
            string: Closing message
        """
        contact_name = contact_info.get("name", "")
        
        format_vars = {
            "contact_name": contact_name,
            "persona_name": self.persona["name"],
            "company": self.persona["company"]
        }
        
        template = self.closings.get(outcome, "Thank you for your time. Have a great day!")
        return template.format(**format_vars)
    
    def build_objection_handling_prompt(
        self,
        objection_type: str,
        contact_context: Dict[str, Any]
    ) -> str:
        """
        Builds prompt for handling specific objections.
        
        Parameters:
            objection_type: Type of objection (price, timing, not_interested, etc.)
            contact_context: Contact information
            
        Returns:
            string: Objection handling prompt
        """
        objection_strategies = {
            "price": "Acknowledge the concern, then highlight value and ROI. Offer to discuss flexible options.",
            "timing": "Acknowledge their schedule. Offer to call back at a better time or send information via email.",
            "not_interested": "Respect their decision. Ask if there's a specific reason to better assist in the future.",
            "competitor": "Don't badmouth competitors. Focus on your unique advantages.",
            "need_to_think": "Understand their concern. Offer to send additional information and schedule a follow-up."
        }
        
        strategy = objection_strategies.get(
            objection_type,
            "Listen carefully, acknowledge their concern, and offer helpful alternatives."
        )
        
        return f"""The caller has raised an objection of type: {objection_type}

Strategy: {strategy}

Respond naturally and empathetically while following this strategy. Keep it brief and conversational."""
