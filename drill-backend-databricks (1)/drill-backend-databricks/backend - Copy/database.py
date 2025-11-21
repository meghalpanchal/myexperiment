from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base
import os
from dotenv import load_dotenv
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "")
if "psycopg" not in DATABASE_URL:
    logger.error("DATABASE_URL must use psycopg driver (e.g., postgresql+psycopg://...)")
    raise ValueError("Invalid DATABASE_URL: psycopg driver required")

logger.info(f"Using DATABASE_URL: {DATABASE_URL}")

try:
    engine = create_async_engine(DATABASE_URL, echo=True)
except Exception as e:
    logger.error(f"Failed to create database engine: {e}")
    raise

AsyncSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)
Base = declarative_base()

async def init_db():
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session