from flask import Flask, request, jsonify
from database import db
from vapi_service import vapi_service
from scheduler import appointment_scheduler
from config import Config
import logging
import json

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)


# ============================================
# HEALTH CHECK
# ============================================

@app.route('/', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "Vapi Appointment Scheduler",
        "version": "1.0.0"
    })


# ============================================
# VAPI WEBHOOK HANDLER
# ============================================

@app.route('/vapi/webhook', methods=['POST'])
def vapi_webhook():
    """
    Handle incoming webhooks from Vapi
    This is called when the AI assistant triggers a tool/function
    """
    try:
        data = request.json
        message = data.get('message', {})
        message_type = message.get('type')
        
        logger.info(f"Received webhook: {message_type}")
        logger.debug(f"Full payload: {json.dumps(data, indent=2)}")
        
        # Handle tool calls
        if message_type == 'tool-calls':
            return handle_tool_calls(message)
        
        # Handle end of call
        elif message_type == 'end-of-call-report':
            return handle_end_of_call(message)
        
        # Handle status updates
        elif message_type == 'status-update':
            status = message.get('status')
            logger.info(f"Call status update: {status}")
            return jsonify({"status": "received"}), 200
        
        # Handle transcript
        elif message_type == 'transcript':
            logger.info(f"Transcript update received")
            return jsonify({"status": "received"}), 200
        
        return jsonify({"status": "ok"}), 200
        
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return jsonify({"error": str(e)}), 500


def handle_tool_calls(message: dict) -> tuple:
    """Handle tool calls from Vapi"""
    
    tool_calls = message.get('toolCalls', [])
    call_data = message.get('call', {})
    customer_phone = call_data.get('customer', {}).get('number')
    
    results = []
    
    for tool_call in tool_calls:
        tool_call_id = tool_call.get('id')
        function_name = tool_call.get('function', {}).get('name')
        arguments = tool_call.get('function', {}).get('arguments', '{}')
        
        # Parse arguments
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else arguments
        except json.JSONDecodeError:
            args = {}
        
        logger.info(f"Tool call: {function_name} with args: {args}")
        
        result_message = ""
        
        # ========================
        # CONFIRM APPOINTMENT
        # ========================
        if function_name == 'confirmAppointment':
            success = db.confirm_appointment(customer_phone)
            if success:
                result_message = "Appointment confirmed successfully. Please remind the patient to arrive 10 minutes early."
            else:
                result_message = "Could not confirm appointment. Please try again."
        
        # ========================
        # CANCEL APPOINTMENT
        # ========================
        elif function_name == 'cancelAppointment':
            reason = args.get('reason', 'No reason provided')
            success = db.cancel_appointment(customer_phone)
            if success:
                result_message = f"Appointment cancelled. Reason: {reason}"
            else:
                result_message = "Could not cancel appointment. Please try again."
        
        # ========================
        # RESCHEDULE APPOINTMENT
        # ========================
        elif function_name == 'rescheduleAppointment':
            new_date = args.get('new_date')
            new_time = args.get('new_time')
            
            if not new_date or not new_time:
                result_message = "Please provide both a new date and time for rescheduling."
            else:
                # Check availability first
                is_available = db.check_slot_availability(new_date, new_time)
                if is_available:
                    success = db.reschedule_appointment(customer_phone, new_date, new_time)
                    if success:
                        result_message = f"Appointment rescheduled to {new_date} at {new_time}."
                    else:
                        result_message = "Could not reschedule appointment. Please try again."
                else:
                    result_message = f"The slot on {new_date} at {new_time} is not available. Please suggest another time."
        
        # ========================
        # SCHEDULE NEW APPOINTMENT
        # ========================
        elif function_name == 'scheduleNewAppointment':
            appt_date = args.get('date')
            appt_time = args.get('time')
            
            if not appt_date or not appt_time:
                result_message = "Please provide both a date and time for the appointment."
            else:
                # Check availability first
                is_available = db.check_slot_availability(appt_date, appt_time)
                if is_available:
                    success = db.create_appointment(customer_phone, appt_date, appt_time)
                    if success:
                        result_message = f"New appointment scheduled for {appt_date} at {appt_time}."
                    else:
                        result_message = "Could not create appointment. Please try again."
                else:
                    result_message = f"The slot on {appt_date} at {appt_time} is not available. Please suggest another time."
        
        # ========================
        # CHECK AVAILABILITY
        # ========================
        elif function_name == 'checkAvailability':
            check_date = args.get('date')
            check_time = args.get('time')
            
            if not check_date or not check_time:
                result_message = "Please provide both date and time to check availability."
            else:
                is_available = db.check_slot_availability(check_date, check_time)
                if is_available:
                    result_message = f"The slot on {check_date} at {check_time} is available."
                else:
                    result_message = f"The slot on {check_date} at {check_time} is NOT available. Please suggest another time."
        
        # ========================
        # UNKNOWN FUNCTION
        # ========================
        else:
            result_message = f"Unknown function: {function_name}"
            logger.warning(f"Unknown tool call: {function_name}")
        
        results.append({
            "toolCallId": tool_call_id,
            "result": result_message
        })
    
    return jsonify({"results": results}), 200


def handle_end_of_call(message: dict) -> tuple:
    """Handle end of call report"""
    
    call_data = message.get('call', {})
    call_id = call_data.get('id')
    duration = message.get('durationSeconds')
    transcript = message.get('transcript')
    
    # Update call log
    db.update_call_log(
        call_id=call_id,
        status='completed',
        duration=duration,
        transcript=transcript
    )
    
    logger.info(f"Call {call_id} completed. Duration: {duration}s")
    
    return jsonify({"status": "logged"}), 200


# ============================================
# MANUAL TRIGGER ENDPOINTS (For Testing)
# ============================================

@app.route('/trigger/confirmation-calls', methods=['POST'])
def trigger_confirmation_calls():
    """Manually trigger confirmation calls"""
    try:
        appointment_scheduler.trigger_manual_run('confirmation')
        return jsonify({
            "status": "success",
            "message": "Confirmation calls triggered"
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/trigger/lead-calls', methods=['POST'])
def trigger_lead_calls():
    """Manually trigger lead outreach calls"""
    try:
        appointment_scheduler.trigger_manual_run('leads')
        return jsonify({
            "status": "success",
            "message": "Lead outreach calls triggered"
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/trigger/single-call', methods=['POST'])
def trigger_single_call():
    """Trigger a single call for testing"""
    try:
        data = request.json
        phone = data.get('phone')
        name = data.get('name', 'Customer')
        call_type = data.get('call_type', 'CONFIRMATION')
        appt_date = data.get('appointment_date')
        appt_time = data.get('appointment_time')
        
        if not phone:
            return jsonify({"error": "Phone number required"}), 400
        
        result = vapi_service.make_call(
            phone=phone,
            name=name,
            call_type=call_type,
            appt_date=appt_date,
            appt_time=appt_time
        )
        
        return jsonify(result), 200 if result['success'] else 500
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============================================
# DATA ENDPOINTS
# ============================================

@app.route('/appointments/tomorrow', methods=['GET'])
def get_tomorrows_appointments():
    """Get tomorrow's appointments"""
    try:
        appointments = db.get_tomorrows_appointments()
        return jsonify({
            "count": len(appointments),
            "appointments": [dict(a) for a in appointments]
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/leads/active', methods=['GET'])
def get_active_leads():
    """Get active leads"""
    try:
        leads = db.get_active_leads()
        return jsonify({
            "count": len(leads),
            "leads": [dict(l) for l in leads]
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============================================
# START APPLICATION
# ============================================

if __name__ == '__main__':
    logger.info("Starting Vapi Appointment Scheduler...")
    
    # Start the scheduler
    appointment_scheduler.start()
    
    # Run the Flask app
    app.run(
        host='0.0.0.0',
        port=Config.PORT,
        debug=True
    )