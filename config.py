import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Bot Configuration
BOT_TOKEN = os.getenv('BOT_TOKEN', 'YOUR_BOT_TOKEN_HERE')

# Owner IDs (Original owners - these cannot be removed)
OWNERS = [
    123456789,  # Replace with your Telegram user ID
    # Add more owner IDs here
]

# MongoDB Configuration
MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
DATABASE_NAME = os.getenv('DATABASE_NAME', 'sandman_bot_db')
COLLECTION_NAME = os.getenv('COLLECTION_NAME', 'bot_data')

# Default Settings
DEFAULT_TIME_GAP = 60  # seconds
MAX_MESSAGE_LENGTH = 4000
MAX_QUEUE_SIZE = 100

# Data persistence (fallback)
DATA_DIR = "data"
BOT_DATA_FILE = f"{DATA_DIR}/bot_data_backup.json"
