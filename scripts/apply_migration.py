import os
from dotenv import load_dotenv
load_dotenv()

import sys
import psycopg2

def apply_migration():
    database_url = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")
    try:
        conn = psycopg2.connect(database_url)
        conn.autocommit = True
        cursor = conn.cursor()
        
        migrations_dir = "migrations"
        if not os.path.exists(migrations_dir):
            print(f"Error: {migrations_dir} not found.")
            sys.exit(1)
            
        migration_files = sorted([f for f in os.listdir(migrations_dir) if f.endswith('.sql')])
        
        for migration_file in migration_files:
            file_path = os.path.join(migrations_dir, migration_file)
            print(f"Applying migration: {migration_file}...")
            with open(file_path, 'r') as f:
                sql = f.read()
            try:
                cursor.execute(sql)
                print(f"Successfully applied {migration_file}.")
            except Exception as e:
                print(f"Warning/Error on {migration_file}: {e}")
                # Continuing because we want to ignore "column already exists" errors or "table already exists" etc. 
                # Alternatively, use proper schema tracking. Since this is simple, we log and proceed.
        
        print("All migrations processed.")
        
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Failed to apply migration: {e}")
        sys.exit(1)

if __name__ == "__main__":
    apply_migration()
