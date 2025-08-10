import os
import json
import logging
from datetime import datetime, timezone
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
import config

logger = logging.getLogger(__name__)

class MongoDB:
    def __init__(self):
        self.client = None
        self.db = None
        self.collection = None
        self.connected = False
        self.connect()
    
    def connect(self):
        """MongoDB se connect karna"""
        try:
            # MongoDB connection string
            if hasattr(config, 'MONGODB_URI') and config.MONGODB_URI:
                self.client = MongoClient(config.MONGODB_URI, serverSelectionTimeoutMS=5000)
            else:
                # Local MongoDB
                self.client = MongoClient('mongodb://localhost:27017/', serverSelectionTimeoutMS=5000)
            
            # Test connection
            self.client.admin.command('ping')
            
            # Database aur collection setup
            self.db = self.client[config.DATABASE_NAME]
            self.collection = self.db[config.COLLECTION_NAME]
            
            self.connected = True
            logger.info("✅ MongoDB connected successfully!")
            
        except (ConnectionFailure, ServerSelectionTimeoutError) as e:
            logger.error(f"❌ MongoDB connection failed: {e}")
            self.connected = False
            self.fallback_to_json()
    
    def fallback_to_json(self):
        """MongoDB fail hone pe JSON fallback"""
        logger.warning("🔄 Falling back to JSON file storage...")
        self.json_file = "data/bot_data_backup.json"
        os.makedirs("data", exist_ok=True)
    
    def save_bot_data(self, data):
        """Bot data save karna"""
        try:
            if self.connected:
                # MongoDB me save karna
                result = self.collection.replace_one(
                    {"_id": "bot_config"}, 
                    {
                        "_id": "bot_config",
                        "data": data,
                        "updated_at": datetime.now(timezone.utc)
                    }, 
                    upsert=True
                )
                logger.info("✅ Data saved to MongoDB")
                return True
            else:
                # JSON fallback
                with open(self.json_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                logger.info("✅ Data saved to JSON backup")
                return True
                
        except Exception as e:
            logger.error(f"❌ Error saving data: {e}")
            return False
    
    def load_bot_data(self):
        """Bot data load karna"""
        try:
            if self.connected:
                # MongoDB se load karna
                result = self.collection.find_one({"_id": "bot_config"})
                if result:
                    logger.info("✅ Data loaded from MongoDB")
                    return result.get('data', {})
                else:
                    logger.info("📭 No data found in MongoDB, using defaults")
                    return {}
            else:
                # JSON fallback
                if os.path.exists(self.json_file):
                    with open(self.json_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    logger.info("✅ Data loaded from JSON backup")
                    return data
                return {}
                
        except Exception as e:
            logger.error(f"❌ Error loading data: {e}")
            return {}
    
    def save_message(self, message_data):
        """Individual message save karna"""
        try:
            if self.connected:
                message_data['_id'] = f"msg_{datetime.now().timestamp()}"
                message_data['created_at'] = datetime.now(timezone.utc)
                result = self.collection.insert_one(message_data)
                return str(result.inserted_id)
            return None
        except Exception as e:
            logger.error(f"❌ Error saving message: {e}")
            return None
    
    def get_all_messages(self):
        """Saare messages retrieve karna"""
        try:
            if self.connected:
                messages = list(self.collection.find({"type": {"$exists": True}}))
                return messages
            return []
        except Exception as e:
            logger.error(f"❌ Error retrieving messages: {e}")
            return []
    
    def delete_all_messages(self):
        """Saare messages delete karna"""
        try:
            if self.connected:
                result = self.collection.delete_many({"type": {"$exists": True}})
                return result.deleted_count
            return 0
        except Exception as e:
            logger.error(f"❌ Error deleting messages: {e}")
            return 0
    
    def get_stats(self):
        """Database stats"""
        try:
            if self.connected:
                total_messages = self.collection.count_documents({"type": {"$exists": True}})
                config_exists = self.collection.count_documents({"_id": "bot_config"})
                return {
                    "connected": True,
                    "total_messages": total_messages,
                    "config_exists": config_exists > 0,
                    "database": self.db.name,
                    "collection": self.collection.name
                }
            else:
                return {
                    "connected": False,
                    "fallback": "JSON file",
                    "json_file": getattr(self, 'json_file', 'data/bot_data_backup.json')
                }
        except Exception as e:
            logger.error(f"❌ Error getting stats: {e}")
            return {"connected": False, "error": str(e)}
    
    def close_connection(self):
        """Connection close karna"""
        if self.client:
            self.client.close()
            logger.info("🔌 MongoDB connection closed")
