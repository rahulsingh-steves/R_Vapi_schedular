import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
from datetime import date, timedelta
from config import Config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Database:
    def __init__(self):
        self.config = Config.DB_CONFIG
    
    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        conn = None
        try:
            conn = psycopg2.connect(**self.config)
            yield conn
            conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    @contextmanager
    def get_cursor(self):
        """Context manager for database cursors"""
        with self.get_connection() as conn:
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            try:
                yield cursor
            finally:
                cursor.close()

    # ============================================
    # USER OPERATIONS
    # ============================================
    
    def get_user_by_phone(self, phone: str) -> dict:
        """Get user by phone number"""
        with self.get_cursor() as cursor:
            cursor.execute(
                "SELECT * FROM users WHERE phone = %s",
                (phone,)
            )
            return cursor.fetchone()
    
    def get_user_by_id(self, user_id: int) -> dict:
        """Get user by ID"""
        with self.get_cursor() as cursor:
            cursor.execute(
                "SELECT * FROM users WHERE id = %s",
                (user_id,)
            )
            return cursor.fetchone()

    # ============================================
    # APPOINTMENT OPERATIONS
    # ============================================
    
    def get_appointments_for_date(self, target_date: date) -> list:
        """Get all appointments for a specific date"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT 
                    a.id as appointment_id,
                    a.appointment_date,
                    a.appointment_time,
                    a.status,
                    a.notes,
                    u.id as user_id,
                    u.name,
                    u.phone,
                    u.email
                FROM appointments a
                JOIN users u ON a.user_id = u.id
                WHERE a.appointment_date = %s
                AND a.status NOT IN ('confirmed', 'cancelled')
            """, (target_date,))
            return cursor.fetchall()
    
    def get_tomorrows_appointments(self) -> list:
        """Get all appointments for tomorrow that need confirmation"""
        tomorrow = date.today() + timedelta(days=1)
        return self.get_appointments_for_date(tomorrow)
    
    def get_appointment_by_user_phone(self, phone: str) -> dict:
        """Get the latest appointment for a user by phone"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT 
                    a.id as appointment_id,
                    a.appointment_date,
                    a.appointment_time,
                    a.status,
                    u.id as user_id,
                    u.name,
                    u.phone
                FROM appointments a
                JOIN users u ON a.user_id = u.id
                WHERE u.phone = %s
                AND a.appointment_date >= CURRENT_DATE
                ORDER BY a.appointment_date ASC
                LIMIT 1
            """, (phone,))
            return cursor.fetchone()
    
    def confirm_appointment(self, phone: str) -> bool:
        """Confirm an appointment"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE appointments 
                SET status = 'confirmed', updated_at = CURRENT_TIMESTAMP
                WHERE user_id = (SELECT id FROM users WHERE phone = %s)
                AND appointment_date >= CURRENT_DATE
                AND status = 'scheduled'
            """, (phone,))
            updated = cursor.rowcount > 0
            logger.info(f"Confirmed appointment for {phone}: {updated}")
            return updated
    
    def cancel_appointment(self, phone: str) -> bool:
        """Cancel an appointment"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE appointments 
                SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
                WHERE user_id = (SELECT id FROM users WHERE phone = %s)
                AND appointment_date >= CURRENT_DATE
                AND status IN ('scheduled', 'confirmed')
            """, (phone,))
            updated = cursor.rowcount > 0
            logger.info(f"Cancelled appointment for {phone}: {updated}")
            return updated
    
    def reschedule_appointment(self, phone: str, new_date: str, new_time: str) -> bool:
        """Reschedule an appointment"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE appointments 
                SET 
                    appointment_date = %s,
                    appointment_time = %s,
                    status = 'rescheduled',
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = (SELECT id FROM users WHERE phone = %s)
                AND appointment_date >= CURRENT_DATE
            """, (new_date, new_time, phone))
            updated = cursor.rowcount > 0
            logger.info(f"Rescheduled appointment for {phone} to {new_date} {new_time}: {updated}")
            return updated
    
    def create_appointment(self, phone: str, appt_date: str, appt_time: str) -> bool:
        """Create a new appointment for an existing user or lead"""
        with self.get_cursor() as cursor:
            # First check if user exists
            cursor.execute("SELECT id FROM users WHERE phone = %s", (phone,))
            user = cursor.fetchone()
            
            if not user:
                # Check leads table
                cursor.execute("SELECT name, email FROM leads WHERE phone = %s", (phone,))
                lead = cursor.fetchone()
                
                if lead:
                    # Create user from lead
                    cursor.execute("""
                        INSERT INTO users (name, phone, email)
                        VALUES (%s, %s, %s)
                        RETURNING id
                    """, (lead['name'], phone, lead['email']))
                    user = cursor.fetchone()
                    
                    # Update lead status
                    cursor.execute("""
                        UPDATE leads SET status = 'converted' WHERE phone = %s
                    """, (phone,))
                else:
                    logger.error(f"No user or lead found for phone {phone}")
                    return False
            
            # Create appointment
            cursor.execute("""
                INSERT INTO appointments (user_id, appointment_date, appointment_time, status)
                VALUES (%s, %s, %s, 'scheduled')
            """, (user['id'], appt_date, appt_time))
            
            logger.info(f"Created appointment for {phone} on {appt_date} at {appt_time}")
            return True

    # ============================================
    # LEAD OPERATIONS
    # ============================================
    
    def get_active_leads(self) -> list:
        """Get all active leads that haven't been contacted recently"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT * FROM leads 
                WHERE status = 'active'
                AND (last_contacted IS NULL OR last_contacted < CURRENT_DATE - INTERVAL '7 days')
            """)
            return cursor.fetchall()
    
    def update_lead_contacted(self, phone: str) -> bool:
        """Update the last contacted timestamp for a lead"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE leads 
                SET last_contacted = CURRENT_TIMESTAMP
                WHERE phone = %s
            """, (phone,))
            return cursor.rowcount > 0

    # ============================================
    # CALL LOG OPERATIONS
    # ============================================
    
    def log_call(self, user_id: int, call_id: str, call_type: str, status: str = 'initiated') -> int:
        """Log a call"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO call_logs (user_id, call_id, call_type, status)
                VALUES (%s, %s, %s, %s)
                RETURNING id
            """, (user_id, call_id, call_type, status))
            result = cursor.fetchone()
            return result['id'] if result else None
    
    def update_call_log(self, call_id: str, status: str, duration: int = None, transcript: str = None):
        """Update call log with results"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE call_logs 
                SET status = %s, duration = %s, transcript = %s
                WHERE call_id = %s
            """, (status, duration, transcript, call_id))

    # ============================================
    # AVAILABILITY CHECK
    # ============================================
    
    def check_slot_availability(self, appt_date: str, appt_time: str) -> bool:
        """Check if a time slot is available"""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*) as count FROM appointments
                WHERE appointment_date = %s
                AND appointment_time = %s
                AND status NOT IN ('cancelled')
            """, (appt_date, appt_time))
            result = cursor.fetchone()
            return result['count'] < 5  # Allow max 5 appointments per slot


# Create a global database instance
db = Database()