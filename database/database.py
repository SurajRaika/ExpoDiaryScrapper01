def insert_event(event):

    conn = connect()
    cur = conn.cursor()

    cur.execute("""

    INSERT INTO events
    (event_name,website,city,country,event_date)

    VALUES(%s,%s,%s,%s,%s)

    """,

    (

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