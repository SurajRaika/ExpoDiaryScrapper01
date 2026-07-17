import sqlite3
import psycopg2

def connect():
    try:
        from config import DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT
        # Try to connect to PostgreSQL using config parameters
        conn = psycopg2.connect(
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            host=DB_HOST,
            port=DB_PORT,
            connect_timeout=3
        )
        return conn
    except Exception as e:
        # Fallback to local SQLite database for local testing/development
        conn = sqlite3.connect("events.db")
        return conn

def create_tables():
    conn = connect()
    cur = conn.cursor()
    # Check if we are using SQLite or PostgreSQL to handle syntax differences
    if isinstance(conn, sqlite3.Connection):
        cur.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_name TEXT NOT NULL,
            website TEXT,
            city TEXT,
            country TEXT,
            event_date TEXT
        )
        """)
    else:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id SERIAL PRIMARY KEY,
            event_name VARCHAR(255) NOT NULL,
            website VARCHAR(255),
            city VARCHAR(100),
            country VARCHAR(100),
            event_date VARCHAR(100)
        )
        """)
    conn.commit()
    conn.close()
    print("Tables Created")

def insert_event(event):
    conn = connect()
    cur = conn.cursor()

    # We determine if we're using SQLite or Postgres to use correct placeholders
    placeholder = "?" if isinstance(conn, sqlite3.Connection) else "%s"

    cur.execute(f"""
    INSERT INTO events
    (event_name, website, city, country, event_date)
    VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})
    """, (
        event["event_name"],
        event["website"],
        event["city"],
        event["country"],
        event["date"]
    ))

    conn.commit()
    conn.close()
    print("Event Saved")

def get_events():
    conn = connect()
    cur = conn.cursor()
    cur.execute("SELECT * FROM events")
    rows = cur.fetchall()
    conn.close()
    return rows
