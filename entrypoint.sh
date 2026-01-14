#!/bin/bash
set -e

# Wait for database to be ready
echo "Waiting for database..."
python -c "
import time
import psycopg2
import os

host = os.environ['POSTGRES_HOST']
port = os.environ['POSTGRES_PORT']
user = os.environ['POSTGRES_USER']
password = os.environ['POSTGRES_PASSWORD']
dbname = os.environ['POSTGRES_DB']

for i in range(30):
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            dbname=dbname
        )
        conn.close()
        print('Database is ready!')
        break
    except psycopg2.OperationalError:
        print(f'Waiting for database... ({i+1}/30)')
        time.sleep(1)
else:
    print('Could not connect to database')
    exit(1)
"

# Run database migrations with Liquibase
echo "Running database migrations..."
cd /app/liquibase
liquibase \
    --url="jdbc:postgresql://${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}" \
    --username="$POSTGRES_USER" \
    --password="$POSTGRES_PASSWORD" \
    --changelog-file=changelog/db.changelog-master.yaml \
    update
cd /app

# Start the scheduler
echo "Starting investment automation scheduler..."
exec python -m src.main
