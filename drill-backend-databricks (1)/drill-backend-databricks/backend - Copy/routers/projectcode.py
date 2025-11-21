from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import text
from database import get_db
from typing import Dict, Any
from utils.response import ResponseHandler
import logging

# Configure logging
logger = logging.getLogger(__name__)

# Constants
PROJECT_TABLE = "vcs_app.v_project_v2"

router = APIRouter()

@router.get("/")
async def read_projects(
    db: AsyncSession = Depends(get_db),
    limit: int = Query(10, ge=1, description="Number of projects to return"),
    offset: int = Query(1, ge=1, description="Number of projects to skip")
) -> Dict[str, Any]:
    """
    Fetch a paginated list of projects from the database.

    Args:
        db: Async database session.
        limit: Maximum number of projects to return (1-100).
        offset: Number of projects to skip.

    Returns:
        Standardized response with project list and pagination metadata.
    """
    try:
        # Check if offset is greater than 1
        if offset > 1:
            offset = offset - 1
        else:
            offset = 0

        # Count total projects
        count_query = text(f'SELECT COUNT(*) FROM {PROJECT_TABLE}')
        total_result = await db.execute(count_query)
        total = total_result.scalar_one()
                       
        if total == 0:
            return ResponseHandler.success(
                data=[],
                message="No projects found",
                pagination=None
            )

        # Fetch paginated projects
        query = text(
            f'SELECT projectcode as "PROJECTCODE" FROM {PROJECT_TABLE} ORDER BY projectcode '
            'LIMIT :limit OFFSET :offset'
        )
        result = await db.execute(query, {"limit": limit, "offset": offset})
        
        projects = [
            row[0] for row in result.fetchall()
        ]

        logger.info(f"Fetched {len(projects)} projects out of {total}")
        return ResponseHandler.paginated_response(
            data=projects,
            total=total,
            limit=limit,
            offset=offset,
            message="Projects fetched successfully"
        )

    except Exception as e:
        logger.error(f"Error fetching projects: {e}")
        raise HTTPException(
            status_code=500,
            detail=ResponseHandler.error(message=str(e), status_code=500)
        )