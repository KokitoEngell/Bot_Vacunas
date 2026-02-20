import os
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

def get_engine():
    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    driver = os.getenv("DB_DRIVER")

    connection_string = (
        f"mssql+pyodbc://{user}:{password}@{server}/{database}"
        f"?driver={driver.replace(' ', '+')}"
        "&TrustServerCertificate=yes"
    )

    engine = create_engine(connection_string, pool_pre_ping=True)
    return engine
