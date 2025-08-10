import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Bot Configuration
BOT_TOKEN = os.getenv('BOT_TOKEN', '7240317536:AAHttmotBWfOAFk18Q8L1q1bXJTsQ_vaPEM')

# Owner IDs (Original owners - these cannot be removed)
OWNERS = [
    5555597971,  # Replace with your Telegram user ID
    # Add more owner IDs here
]

# MongoDB Configuration
MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb+srv://chintubru57:BGry1i2E4yERQmZe@chintubru.i3kvekw.mongodb.net/?retryWrites=true&w=majority&appName=chintubru')
DATABASE_NAME = os.getenv('DATABASE_NAME', 'sandman_bot_db')
COLLECTION_NAME = os.getenv('COLLECTION_NAME', 'bot_data')

# Default Settings
DEFAULT_TIME_GAP = 60  # seconds
MAX_MESSAGE_LENGTH = 4000
MAX_QUEUE_SIZE = 100

# Data persistence (fallback)
DATA_DIR = "data"
BOT_DATA_FILE = f"{DATA_DIR}/bot_data_backup.json"
