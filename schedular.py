from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from database import db
from vapi_service import vapi_service
from config import Config
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AppointmentScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.is_running = False
    
    def start(self):
        """Start the scheduler"""
        if not self.is_running:
            # Schedule daily confirmation calls
            self.scheduler.add_job(
                self.run_confirmation_calls,
                CronTrigger(
                    hour=Config.DAILY_CALL_HOUR,
                    minute=Config.DAILY_CALL_MINUTE
                ),
                id='daily_confirmation_calls',
                name='Daily Confirmation Calls',
                replace_existing=True
            )
            
            # Schedule lead outreach calls (e.g., at 2 PM)
            self.scheduler.add_job(
                self.run_lead_outreach_calls,
                CronTrigger(hour=14, minute=0),
                id='daily_lead_outreach',
                name='Daily Lead Outreach',
                replace_existing=True
            )
            
            self.scheduler.start()
            self.is_running = True
            logger.info("Scheduler started successfully")
    
    def stop(self):
        """Stop the scheduler"""
        if self.is_running:
            self.scheduler.shutdown()
            self.is_running = False
            logger.info("Scheduler stopped")
    
    def run_confirmation_calls(self):
        """Run confirmation calls for tomorrow's appointments"""
        logger.info("=" * 50)
        logger.info(f"Running confirmation calls at {datetime.now()}")
        logger.info("=" * 50)
        
        try:
            # Get tomorrow's appointments
            appointments = db.get_tomorrows_appointments()
            logger.info(f"Found {len(appointments)} appointments to confirm")
            
            for appt in appointments:
                logger.info(f"Processing: {appt['name']} - {appt['appointment_time']}")
                
                # Make the call
                result = vapi_service.make_call(
                    phone=appt['phone'],
                    name=appt['name'],
                    call_type='CONFIRMATION',
                    appt_date=str(appt['appointment_date']),
                    appt_time=str(appt['appointment_time'])
                )
                
                # Log the call attempt
                if result['success']:
                    db.log_call(
                        user_id=appt['user_id'],
                        call_id=result['call_id'],
                        call_type='confirmation',
                        status='initiated'
                    )
                    logger.info(f"Call initiated for {appt['name']}: {result['call_id']}")
                else:
                    logger.error(f"Failed to call {appt['name']}: {result.get('error')}")
                    
        except Exception as e:
            logger.error(f"Error in confirmation calls: {e}")
    
    def run_lead_outreach_calls(self):
        """Run outreach calls to active leads"""
        logger.info("=" * 50)
        logger.info(f"Running lead outreach calls at {datetime.now()}")
        logger.info("=" * 50)
        
        try:
            # Get active leads
            leads = db.get_active_leads()
            logger.info(f"Found {len(leads)} leads to contact")
            
            for lead in leads:
                logger.info(f"Processing lead: {lead['name']}")
                
                # Make the call
                result = vapi_service.make_call(
                    phone=lead['phone'],
                    name=lead['name'],
                    call_type='LEAD_OUTREACH'
                )
                
                # Update lead contacted timestamp
                if result['success']:
                    db.update_lead_contacted(lead['phone'])
                    logger.info(f"Call initiated for lead {lead['name']}: {result['call_id']}")
                else:
                    logger.error(f"Failed to call lead {lead['name']}: {result.get('error')}")
                    
        except Exception as e:
            logger.error(f"Error in lead outreach calls: {e}")
    
    def trigger_manual_run(self, call_type: str = 'confirmation'):
        """Manually trigger calls (for testing)"""
        if call_type == 'confirmation':
            self.run_confirmation_calls()
        elif call_type == 'leads':
            self.run_lead_outreach_calls()
        else:
            logger.error(f"Unknown call type: {call_type}")


# Create a global scheduler instance
appointment_scheduler = AppointmentScheduler()