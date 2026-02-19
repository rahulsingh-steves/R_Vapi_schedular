# Vapi Appointment Scheduler

An intelligent AI-powered appointment management system that integrates **Vapi** with a **Flask** backend to automate patient calls, confirmations, and scheduling.

## 🚀 Overview

The **Vapi Appointment Scheduler** leverages AI voice assistants to handle outbound calls for medical clinics or professional services. It automatically calls patients to confirm tomorrow's appointments and reaches out to leads to schedule new ones. The system is fully autonomous, handling rescheduling, cancellations, and availability checks in real-time during the conversation.

## ✨ Key Features

- **Automated AI Calls**: Uses Vapi's high-fidelity AI voice (Sarah) to conduct natural conversations.
- **Smart Scheduling**:
  - **Daily Confirmation**: Automatically calls patients scheduled for the next day.
  - **Lead Outreach**: Calls inactive leads to encourage re-booking.
- **Dynamic Tool Integration**: The AI can perform actions directly on your database:
  - `confirmAppointment`: Marks appointments as confirmed.
  - `cancelAppointment`: Handles cancellations with reason logging.
  - `rescheduleAppointment`: Finds and books new slots.
  - `checkAvailability`: Checks real-time slot availability.
- **Real-time Webhooks**: Handles status updates, transcripts, and end-of-call reports from Vapi.
- **Background Task Management**: Uses `APScheduler` for robust task automation.
- **Manual Control**: REST API endpoints to trigger call batches or individual test calls.

## 🛠️ Tech Stack

- **Backend**: Python, Flask
- **AI/Voice**: Vapi (OpenAI GPT-4, ElevenLabs Rachel Voice, Deepgram Nova-2)
- **Database**: PostgreSQL
- **Task Scheduling**: APScheduler
- **Environment**: Python Dotenv

## 📋 Prerequisites

- Python 3.8+
- PostgreSQL database
- Vapi Account (API Key and Phone Number ID)
- Publicly accessible URL (for webhooks, e.g., ngrok for local development)

## ⚙️ Installation & Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/rahulsingh-steves/R_Vapi_schedular.git
   cd R_Vapi_schedular
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv venv
   source venv/Scripts/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Environmental Variables**:
   Create a `.env` file in the root directory:
   ```env
   VAPI_PRIVATE_KEY=your_vapi_private_key
   VAPI_PHONE_NUMBER_ID=your_vapi_phone_id
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=appointment_db
   DB_USER=postgres
   DB_PASSWORD=your_password
   SERVER_URL=https://your-public-url.ngrok-free.app
   PORT=5000
   ```

5. **Initialize Database**:
   Run the `init_db.sql` script in your PostgreSQL instance.

## 🚀 Running the Application

Start the Flask server and the background scheduler:
```bash
python app.py
```

## 🔗 API Endpoints

- **GET `/`**: Health check.
- **POST `/vapi/webhook`**: Vapi webhook handler.
- **POST `/trigger/confirmation-calls`**: Manually trigger tomorrow's confirmation batch.
- **POST `/trigger/lead-calls`**: Manually trigger lead outreach batch.
- **POST `/trigger/single-call`**: Trigger a test call (requires `phone`, `name` in JSON body).

## 🤖 AI Prompt Logic

The AI assistant follows strict guidelines:
- **Sarah** is professional and warm.
- She can't book over double-booked slots (checks availability first).
- She records reasons for cancellation.
- She reminds patients to arrive 10 minutes early upon confirmation.

## 📄 License

MIT License
