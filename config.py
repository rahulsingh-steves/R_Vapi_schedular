import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Vapi Configuration
    VAPI_PRIVATE_KEY = os.getenv('VAPI_PRIVATE_KEY')
    VAPI_PHONE_NUMBER_ID = os.getenv('VAPI_PHONE_NUMBER_ID')
    VAPI_API_URL = 'https://api.vapi.ai/call/phone'
    
    # PostgreSQL Configuration
    DB_CONFIG = {
        'host': os.getenv('DB_HOST', 'localhost'),
        'port': os.getenv('DB_PORT', '5432'),
        'database': os.getenv('DB_NAME', 'appointment_db'),
        'user': os.getenv('DB_USER', 'postgres'),
        'password': os.getenv('DB_PASSWORD', '')
    }
    
    # Server Configuration
    SERVER_URL = os.getenv('SERVER_URL', 'http://localhost:5000')
    PORT = int(os.getenv('PORT', 5000))
    
    # Scheduler Configuration
    DAILY_CALL_HOUR = 9  # 9 AM
    DAILY_CALL_MINUTE = 0