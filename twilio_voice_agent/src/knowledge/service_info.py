"""
Manages service information and FAQs for the agent.
"""

import json
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)


class ServiceInfo:
    """Manages service knowledge base and FAQs."""
    
    def __init__(self, knowledge_path: Optional[str] = None):
        """
        Loads service knowledge from JSON.
        
        Parameters:
            knowledge_path (string): Path to services.json file
        """
        self._services: List[Dict[str, Any]] = []
        self._faqs: List[Dict[str, str]] = []
        self._knowledge_path = knowledge_path or "data/knowledge/services.json"
        
        self._load_knowledge()
    
    def _load_knowledge(self):
        """Loads knowledge from JSON file."""
        path = Path(self._knowledge_path)
        
        if not path.exists():
            logger.warning(f"Knowledge file not found: {self._knowledge_path}")
            self._load_defaults()
            return
        
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self._services = data.get("services", [])
            self._faqs = data.get("faqs", [])
            
            logger.info(
                f"Loaded knowledge: {len(self._services)} services, "
                f"{len(self._faqs)} FAQs"
            )
            
        except Exception as e:
            logger.error(f"Error loading knowledge: {e}")
            self._load_defaults()
    
    def _load_defaults(self):
        """Loads default service information."""
        self._services = [
            {
                "name": "AI Solutions",
                "description": "Cutting-edge artificial intelligence services for business automation",
                "features": [
                    "Machine Learning Models",
                    "Natural Language Processing",
                    "Computer Vision",
                    "Predictive Analytics"
                ],
                "pricing": {
                    "starter": "$99/month",
                    "professional": "$299/month",
                    "enterprise": "Custom pricing"
                }
            },
            {
                "name": "Blockchain Development",
                "description": "Enterprise blockchain solutions and smart contract development",
                "features": [
                    "Smart Contracts",
                    "DeFi Applications",
                    "NFT Platforms",
                    "Supply Chain Tracking"
                ],
                "pricing": {
                    "consultation": "Free",
                    "development": "Starting at $5,000"
                }
            },
            {
                "name": "Mobile App Development",
                "description": "Cross-platform mobile application development",
                "features": [
                    "iOS & Android",
                    "React Native",
                    "Flutter",
                    "Backend Integration"
                ],
                "pricing": {
                    "basic": "Starting at $10,000",
                    "advanced": "Starting at $25,000"
                }
            }
        ]
        
        self._faqs = [
            {
                "question": "What services do you offer?",
                "answer": "We offer AI solutions, blockchain development, mobile app development, and custom software solutions."
            },
            {
                "question": "How much does it cost?",
                "answer": "Our pricing varies by service. AI solutions start at $99/month, and custom development projects are quoted based on requirements."
            },
            {
                "question": "How long does a project take?",
                "answer": "Project timelines depend on scope. Simple projects can take 2-4 weeks, while complex solutions may take 3-6 months."
            },
            {
                "question": "Do you offer support?",
                "answer": "Yes, we offer 24/7 technical support for all our solutions with dedicated account managers for enterprise clients."
            }
        ]
    
    def get_service_info(self, service_name: str) -> Optional[Dict[str, Any]]:
        """
        Returns info about specific service.
        
        Parameters:
            service_name (string): Name of service to look up
            
        Returns:
            dict: Service info with description, features, pricing or None
        """
        service_name_lower = service_name.lower()
        
        for service in self._services:
            if service_name_lower in service["name"].lower():
                return service
        
        return None
    
    def get_all_services(self) -> List[Dict[str, Any]]:
        """
        Returns all available services.
        
        Returns:
            list: List of service dicts
        """
        return self._services.copy()
    
    def search_services(self, query: str) -> List[Dict[str, Any]]:
        """
        Searches services by keyword.
        
        Parameters:
            query (string): Search query
            
        Returns:
            list: Matching service dicts
        """
        query_lower = query.lower()
        matches = []
        
        for service in self._services:
            # Search in name, description, and features
            if query_lower in service["name"].lower():
                matches.append(service)
            elif query_lower in service.get("description", "").lower():
                matches.append(service)
            elif any(query_lower in f.lower() for f in service.get("features", [])):
                matches.append(service)
        
        return matches
    
    def get_faq_answer(self, question: str) -> Optional[str]:
        """
        Returns FAQ answer if question matches.
        
        Parameters:
            question (string): User's question
            
        Returns:
            string: Answer or None
        """
        question_lower = question.lower()
        
        # Keywords to match
        question_keywords = set(question_lower.split())
        
        best_match = None
        best_score = 0
        
        for faq in self._faqs:
            faq_keywords = set(faq["question"].lower().split())
            
            # Calculate overlap
            overlap = len(question_keywords & faq_keywords)
            
            if overlap > best_score:
                best_score = overlap
                best_match = faq["answer"]
        
        # Return if reasonable match (at least 2 keywords)
        if best_score >= 2:
            return best_match
        
        return None
    
    def get_pricing_info(self, service_name: Optional[str] = None) -> str:
        """
        Gets formatted pricing information.
        
        Parameters:
            service_name: Optional specific service
            
        Returns:
            string: Formatted pricing info
        """
        if service_name:
            service = self.get_service_info(service_name)
            if service and service.get("pricing"):
                pricing = service["pricing"]
                lines = [f"{service['name']} Pricing:"]
                for tier, price in pricing.items():
                    lines.append(f"  - {tier.title()}: {price}")
                return "\n".join(lines)
            return f"Pricing information for {service_name} is not available."
        
        # All services
        lines = ["Our Pricing:"]
        for service in self._services:
            if service.get("pricing"):
                lines.append(f"\n{service['name']}:")
                for tier, price in service["pricing"].items():
                    lines.append(f"  - {tier.title()}: {price}")
        
        return "\n".join(lines)
    
    def add_service(self, service: Dict[str, Any]):
        """Adds a new service to the knowledge base."""
        required = ["name", "description"]
        if not all(k in service for k in required):
            raise ValueError(f"Service must have: {required}")
        
        self._services.append(service)
        self._save_knowledge()
    
    def add_faq(self, question: str, answer: str):
        """Adds a new FAQ."""
        self._faqs.append({"question": question, "answer": answer})
        self._save_knowledge()
    
    def _save_knowledge(self):
        """Saves knowledge back to JSON file."""
        try:
            path = Path(self._knowledge_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                "services": self._services,
                "faqs": self._faqs
            }
            
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            
            logger.info(f"Saved knowledge to {self._knowledge_path}")
            
        except Exception as e:
            logger.error(f"Error saving knowledge: {e}")
    
    def get_service_summary(self) -> str:
        """Returns a brief summary of all services for context."""
        lines = ["Available Services:"]
        for service in self._services:
            lines.append(f"- {service['name']}: {service.get('description', '')[:100]}")
        return "\n".join(lines)
    
    def reload(self):
        """Reloads knowledge from file."""
        self._load_knowledge()
