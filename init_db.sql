-- =============================================
-- DATABASE SCHEMA WITH AUTOMATIC TRIGGERS
-- =============================================

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    email VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Appointments table
CREATE TABLE IF NOT EXISTS appointments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    appointment_date DATE,
    appointment_time TIME,
    status VARCHAR(30) DEFAULT 'scheduled',
    -- Status: scheduled, confirmed, cancelled, rescheduled, completed, pending_call
    previous_date DATE,
    previous_time TIME,
    change_reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Leads table (potential customers without appointments)
CREATE TABLE IF NOT EXISTS leads (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    email VARCHAR(100),
    status VARCHAR(30) DEFAULT 'new',
    -- Status: new, contacted, interested, not_interested, converted, callback_requested
    callback_date DATE,
    callback_time TIME,
    notes TEXT,
    call_attempts INTEGER DEFAULT 0,
    last_call_date TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Call queue table (pending calls to be made)
CREATE TABLE IF NOT EXISTS call_queue (
    id SERIAL PRIMARY KEY,
    target_type VARCHAR(20) NOT NULL, -- 'user' or 'lead'
    target_id INTEGER NOT NULL,
    phone VARCHAR(20) NOT NULL,
    name VARCHAR(100) NOT NULL,
    call_reason VARCHAR(50) NOT NULL,
    -- Reasons: new_appointment, appointment_changed, appointment_cancelled, 
    --          lead_outreach, callback_scheduled, no_show_followup
    priority INTEGER DEFAULT 5, -- 1=highest, 10=lowest
    scheduled_time TIMESTAMP,
    status VARCHAR(20) DEFAULT 'pending',
    -- Status: pending, in_progress, completed, failed, skipped
    metadata JSONB,
    attempts INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP
);

-- Call history table
CREATE TABLE IF NOT EXISTS call_history (
    id SERIAL PRIMARY KEY,
    queue_id INTEGER REFERENCES call_queue(id),
    vapi_call_id VARCHAR(100),
    target_type VARCHAR(20),
    target_id INTEGER,
    phone VARCHAR(20),
    call_reason VARCHAR(50),
    outcome VARCHAR(50),
    -- Outcomes: confirmed, cancelled, rescheduled, interested, not_interested, 
    --           no_answer, voicemail, callback_requested, error
    duration_seconds INTEGER,
    transcript TEXT,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =============================================
-- TRIGGER FUNCTIONS
-- =============================================

-- Function to add to call queue when appointment is created
CREATE OR REPLACE FUNCTION on_appointment_created()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO call_queue (target_type, target_id, phone, name, call_reason, priority, metadata)
    SELECT 
        'user',
        NEW.user_id,
        u.phone,
        u.name,
        'new_appointment',
        3,
        jsonb_build_object(
            'appointment_id', NEW.id,
            'appointment_date', NEW.appointment_date,
            'appointment_time', NEW.appointment_time
        )
    FROM users u WHERE u.id = NEW.user_id;
    
    -- Notify the application
    PERFORM pg_notify('appointment_changes', json_build_object(
        'action', 'INSERT',
        'appointment_id', NEW.id,
        'user_id', NEW.user_id
    )::text);
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to handle appointment updates
CREATE OR REPLACE FUNCTION on_appointment_updated()
RETURNS TRIGGER AS $$
BEGIN
    -- Check if date/time changed (rescheduled)
    IF (OLD.appointment_date != NEW.appointment_date OR OLD.appointment_time != NEW.appointment_time) THEN
        -- Store previous values
        NEW.previous_date := OLD.appointment_date;
        NEW.previous_time := OLD.appointment_time;
        NEW.status := 'rescheduled';
        
        -- Add to call queue
        INSERT INTO call_queue (target_type, target_id, phone, name, call_reason, priority, metadata)
        SELECT 
            'user',
            NEW.user_id,
            u.phone,
            u.name,
            'appointment_changed',
            2,
            jsonb_build_object(
                'appointment_id', NEW.id,
                'old_date', OLD.appointment_date,
                'old_time', OLD.appointment_time,
                'new_date', NEW.appointment_date,
                'new_time', NEW.appointment_time
            )
        FROM users u WHERE u.id = NEW.user_id;
        
        PERFORM pg_notify('appointment_changes', json_build_object(
            'action', 'RESCHEDULED',
            'appointment_id', NEW.id,
            'user_id', NEW.user_id
        )::text);
    
    -- Check if cancelled
    ELSIF (NEW.status = 'cancelled' AND OLD.status != 'cancelled') THEN
        INSERT INTO call_queue (target_type, target_id, phone, name, call_reason, priority, metadata)
        SELECT 
            'user',
            NEW.user_id,
            u.phone,
            u.name,
            'appointment_cancelled',
            4,
            jsonb_build_object(
                'appointment_id', NEW.id,
                'cancelled_date', OLD.appointment_date,
                'cancelled_time', OLD.appointment_time,
                'reason', NEW.change_reason
            )
        FROM users u WHERE u.id = NEW.user_id;
        
        PERFORM pg_notify('appointment_changes', json_build_object(
            'action', 'CANCELLED',
            'appointment_id', NEW.id,
            'user_id', NEW.user_id
        )::text);
    END IF;
    
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to handle new leads
CREATE OR REPLACE FUNCTION on_lead_created()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO call_queue (target_type, target_id, phone, name, call_reason, priority, metadata)
    VALUES (
        'lead',
        NEW.id,
        NEW.phone,
        NEW.name,
        'lead_outreach',
        5,
        jsonb_build_object('lead_id', NEW.id, 'source', 'new_lead')
    );
    
    PERFORM pg_notify('lead_changes', json_build_object(
        'action', 'INSERT',
        'lead_id', NEW.id
    )::text);
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function to handle lead updates (callback requested)
CREATE OR REPLACE FUNCTION on_lead_updated()
RETURNS TRIGGER AS $$
BEGIN
    -- If callback scheduled
    IF (NEW.callback_date IS NOT NULL AND 
        (OLD.callback_date IS NULL OR OLD.callback_date != NEW.callback_date)) THEN
        
        INSERT INTO call_queue (
            target_type, target_id, phone, name, call_reason, 
            priority, scheduled_time, metadata
        )
        VALUES (
            'lead',
            NEW.id,
            NEW.phone,
            NEW.name,
            'callback_scheduled',
            1,
            (NEW.callback_date + NEW.callback_time)::timestamp,
            jsonb_build_object('lead_id', NEW.id, 'callback_requested', true)
        );
        
        PERFORM pg_notify('lead_changes', json_build_object(
            'action', 'CALLBACK_SCHEDULED',
            'lead_id', NEW.id,
            'callback_time', NEW.callback_date || ' ' || NEW.callback_time
        )::text);
    END IF;
    
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- =============================================
-- CREATE TRIGGERS
-- =============================================

DROP TRIGGER IF EXISTS trg_appointment_created ON appointments;
CREATE TRIGGER trg_appointment_created
    AFTER INSERT ON appointments
    FOR EACH ROW
    EXECUTE FUNCTION on_appointment_created();

DROP TRIGGER IF EXISTS trg_appointment_updated ON appointments;
CREATE TRIGGER trg_appointment_updated
    BEFORE UPDATE ON appointments
    FOR EACH ROW
    EXECUTE FUNCTION on_appointment_updated();

DROP TRIGGER IF EXISTS trg_lead_created ON leads;
CREATE TRIGGER trg_lead_created
    AFTER INSERT ON leads
    FOR EACH ROW
    EXECUTE FUNCTION on_lead_created();

DROP TRIGGER IF EXISTS trg_lead_updated ON leads;
CREATE TRIGGER trg_lead_updated
    BEFORE UPDATE ON leads
    FOR EACH ROW
    EXECUTE FUNCTION on_lead_updated();

-- =============================================
-- INSERT SAMPLE DATA
-- =============================================

INSERT INTO users (name, phone, email) VALUES
    ('John Doe', '+15550001234', 'john@example.com'),
    ('Jane Smith', '+15550005678', 'jane@example.com'),
    ('Bob Wilson', '+15550009012', 'bob@example.com')
ON CONFLICT (phone) DO NOTHING;

INSERT INTO leads (name, phone, email, status) VALUES
    ('Alice Brown', '+15550001111', 'alice@example.com', 'new'),
    ('Charlie Green', '+15550002222', 'charlie@example.com', 'new'),
    ('Diana Prince', '+15550003333', 'diana@example.com', 'callback_requested')
ON CONFLICT (phone) DO NOTHING;

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_call_queue_status ON call_queue(status);
CREATE INDEX IF NOT EXISTS idx_call_queue_scheduled ON call_queue(scheduled_time);
CREATE INDEX IF NOT EXISTS idx_call_queue_priority ON call_queue(priority);