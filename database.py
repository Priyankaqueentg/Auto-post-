import json
import os
from datetime import datetime
from typing import List, Dict, Any

class BotDatabase:
    def __init__(self, db_file: str = "data/bot_data.json"):
        self.db_file = db_file
        self.data = self._load_data()
    
    def _load_data(self) -> Dict[str, Any]:
        """Load data from JSON file"""
        if os.path.exists(self.db_file):
            try:
                with open(self.db_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                return self._get_default_data()
        return self._get_default_data()
    
    def _get_default_data(self) -> Dict[str, Any]:
        """Get default data structure"""
        return {
            'settings': {
                'channel_id': None,
                'time_gap': 60,
                'is_running': False,
                'current_message_id': None
            },
            'owners': [],
            'messages_queue': [],
            'stats': {
                'total_messages_sent': 0,
                'last_activity': None,
                'uptime_start': datetime.now().isoformat()
            }
        }
    
    def save_data(self) -> bool:
        """Save data to JSON file"""
        try:
            os.makedirs(os.path.dirname(self.db_file), exist_ok=True)
            with open(self.db_file, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"Error saving data: {e}")
            return False
    
    def get_setting(self, key: str, default=None):
        """Get a setting value"""
        return self.data.get('settings', {}).get(key, default)
    
    def set_setting(self, key: str, value: Any) -> bool:
        """Set a setting value"""
        if 'settings' not in self.data:
            self.data['settings'] = {}
        self.data['settings'][key] = value
        return self.save_data()
    
    def add_message_to_queue(self, message_data: Dict[str, Any]) -> bool:
        """Add message to queue"""
        if 'messages_queue' not in self.data:
            self.data['messages_queue'] = []
        self.data['messages_queue'].append(message_data)
        return self.save_data()
    
    def get_messages_queue(self) -> List[Dict[str, Any]]:
        """Get messages queue"""
        return self.data.get('messages_queue', [])
    
    def clear_messages_queue(self) -> bool:
        """Clear messages queue"""
        self.data['messages_queue'] = []
        return self.save_data()
