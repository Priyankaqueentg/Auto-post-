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

# Default Settings
DEFAULT_TIME_GAP = 60  # seconds
MAX_MESSAGE_LENGTH = 4000
MAX_QUEUE_SIZE = 100

# Data persistence
DATA_DIR = "data"
BOT_DATA_FILE = f"{DATA_DIR}/bot_data.json"
