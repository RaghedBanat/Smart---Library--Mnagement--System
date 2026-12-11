Smart Library Management System

A full-stack web application built with Python (Flask) and SQLite that allows users to search for books using an external API, view automated summaries, manage reservations, and receive real-time email notifications.

Key Features

• Global Library API Integration: Connects to the Open Library API to fetch live book details, authors, publication years, and cover images.
• Automated Book Summaries: Extracts key sentences and subject topics to display quick book summaries.
• User Authentication & Security: Secure registration and login system using password hashing (Werkzeug).
• Reservation Management: Tracks active user reservations, enforces borrowing limits (up to 3 books), and calculates return due dates automatically using SQLite.
• Automated Email Alerts (SMTP): Sends instant confirmation emails to users and alert notifications to the administrator upon every new reservation.

Tech Stack

• Backend: Python, Flask
• Database: SQLite
• Frontend: HTML, CSS
• External Services: Open Library REST API, Gmail SMTP

Setup & Installation

1. Clone or download this repository.
2. Install required dependencies:bash
pip install flask requests
Use code with caution.
3. Open the main Python file and replace the placeholder values (username@gmail.com and gmail password) with your own sender credentials.
4. Run the application:bash
python app.py
Use code with caution.
