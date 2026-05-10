import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import engine
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

print("Connecting to database...")
with engine.connect() as conn:
    try:
        conn.execute(text("ALTER TABLE questions ADD COLUMN explanation TEXT NULL;"))
        conn.commit()
        print("Success: Added 'explanation' column to 'questions' table.")
    except ProgrammingError as e:
        if 'already exists' in str(e):
            print("Column already exists. All good!")
        else:
            raise e
