import requests
import json
from config import Config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VapiService:
    def __init__(self):
        self.api_url = Config.VAPI_API_URL
        self.headers = {
            'Authorization': f'Bearer {Config.VAPI_PRIVATE_KEY}',
            'Content-Type': 'application/json'
        }
        self.phone_number_id = Config.VAPI_PHONE_NUMBER_ID
        self.server_url = Config.SERVER_URL

    def get_tools(self) -> list:
        """Define the tools available to the AI assistant"""
        return [
            {
                "type": "function",
                "function": {
                    "name": "confirmAppointment",
                    "description": "Call this function when the user confirms they will attend their scheduled appointment.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": []
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "cancelAppointment",
                    "description": "Call this function when the user wants to cancel their appointment completely.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "reason": {
                                "type": "string",
                                "description": "The reason for cancellation"
                            }
                        },
                        "required": []
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "rescheduleAppointment",
                    "description": "Call this function when the user wants to reschedule to a different date or time.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "new_date": {
                                "type": "string",
                                "description": "The new appointment date in YYYY-MM-DD format"
                            },
                            "new_time": {
                                "type": "string",
                                "description": "The new appointment time in HH:MM format (24-hour)"
                            }
                        },
                        "required": ["new_date", "new_time"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "scheduleNewAppointment",
                    "description": "Call this function when scheduling a brand new appointment for someone who doesn't have one.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "date": {
                                "type": "string",
                                "description": "The appointment date in YYYY-MM-DD format"
                            },
                            "time": {
                                "type": "string",
                                "description": "The appointment time in HH:MM format (24-hour)"
                            }
                        },
                        "required": ["date", "time"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "checkAvailability",
                    "description": "Call this function to check if a specific date and time slot is available.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "date": {
                                "type": "string",
                                "description": "The date to check in YYYY-MM-DD format"
                            },
                            "time": {
                                "type": "string",
                                "description": "The time to check in HH:MM format (24-hour)"
                            }
                        },
                        "required": ["date", "time"]
                    }
                }
            }
        ]

    def build_confirmation_prompt(self, user_name: str, appt_date: str, appt_time: str) -> dict:
        """Build the prompt for appointment confirmation calls"""
        
        first_message = f"Hello {user_name}, this is Sarah calling from City Medical Center. " \
                       f"I'm calling to confirm your appointment scheduled for tomorrow at {appt_time}. " \
                       f"Will you be able to make it?"
        
        system_prompt = f"""You are Sarah, a friendly and professional receptionist at City Medical Center.
        
CONTEXT:
- You are calling {user_name}
- They have an appointment scheduled for {appt_date} at {appt_time}
- Your goal is to confirm, reschedule, or cancel the appointment based on their preference

INSTRUCTIONS:
1. If the user CONFIRMS they will attend:
   - Call the 'confirmAppointment' function
   - Thank them and remind them to arrive 10 minutes early

2. If the user wants to CANCEL:
   - Express understanding
   - Ask if they'd like to reschedule instead
   - If they insist on cancelling, call 'cancelAppointment' function
   - Ask for a brief reason if they're comfortable sharing

3. If the user wants to RESCHEDULE:
   - Ask for their preferred date and time
   - Call 'checkAvailability' to verify the slot
   - Once confirmed, call 'rescheduleAppointment' with the new date and time

4. CONVERSATION GUIDELINES:
   - Be warm, professional, and concise
   - Don't be pushy if they want to cancel
   - Always confirm the details before ending the call
   - Keep the conversation natural and friendly

5. END THE CALL:
   - Thank them for their time
   - Wish them a great day"""

        return {
            "first_message": first_message,
            "system_prompt": system_prompt
        }

    def build_lead_prompt(self, lead_name: str) -> dict:
        """Build the prompt for lead outreach calls"""
        
        first_message = f"Hello {lead_name}, this is Sarah calling from City Medical Center. " \
                       f"I noticed it's been a while since your last visit, and I wanted to reach out " \
                       f"to see if you'd like to schedule a checkup. Do you have a moment to chat?"
        
        system_prompt = f"""You are Sarah, a friendly and professional receptionist at City Medical Center.

CONTEXT:
- You are calling {lead_name}
- They are a past patient or lead who doesn't have an upcoming appointment
- Your goal is to help them schedule a new appointment

INSTRUCTIONS:
1. If they're INTERESTED in scheduling:
   - Ask for their preferred date and time
   - Call 'checkAvailability' to verify the slot
   - Once a slot is confirmed available, call 'scheduleNewAppointment'
   - Confirm all details before ending

2. If they're NOT INTERESTED:
   - Be respectful and don't be pushy
   - Ask if there's a better time to call back
   - Thank them for their time

3. If they have QUESTIONS:
   - Answer general questions about the clinic
   - For specific medical questions, suggest they speak with a doctor during their visit

4. CONVERSATION GUIDELINES:
   - Be warm and not salesy
   - Respect their time
   - Keep it conversational
   - Don't pressure them"""

        return {
            "first_message": first_message,
            "system_prompt": system_prompt
        }

    def make_call(self, phone: str, name: str, call_type: str, 
                  appt_date: str = None, appt_time: str = None) -> dict:
        """
        Make an outbound call using Vapi
        
        Args:
            phone: Customer phone number
            name: Customer name
            call_type: 'CONFIRMATION' or 'LEAD_OUTREACH'
            appt_date: Appointment date (for confirmation calls)
            appt_time: Appointment time (for confirmation calls)
        """
        
        # Build the appropriate prompt
        if call_type == 'CONFIRMATION':
            prompt_data = self.build_confirmation_prompt(name, appt_date, appt_time)
        else:
            prompt_data = self.build_lead_prompt(name)
        
        # Build the payload
        payload = {
            "phoneNumberId": self.phone_number_id,
            "customer": {
                "number": phone,
                "name": name
            },
            "assistant": {
                "firstMessage": prompt_data["first_message"],
                "model": {
                    "provider": "openai",
                    "model": "gpt-4",
                    "messages": [
                        {
                            "role": "system",
                            "content": prompt_data["system_prompt"]
                        }
                    ],
                    "tools": self.get_tools()
                },
                "serverUrl": f"{self.server_url}/vapi/webhook",
                "voice": {
                    "provider": "11labs",
                    "voiceId": "21m00Tcm4TlvDq8ikWAM"  # Rachel voice
                },
                "endCallFunctionEnabled": True,
                "recordingEnabled": True,
                "transcriber": {
                    "provider": "deepgram",
                    "model": "nova-2",
                    "language": "en"
                }
            }
        }
        
        try:
            response = requests.post(
                self.api_url,
                headers=self.headers,
                json=payload
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Call initiated successfully: {result.get('id')}")
            return {
                "success": True,
                "call_id": result.get('id'),
                "data": result
            }
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to initiate call: {e}")
            if hasattr(e, 'response') and e.response:
                logger.error(f"Response: {e.response.text}")
            return {
                "success": False,
                "error": str(e)
            }


# Create a global service instance
vapi_service = VapiService()