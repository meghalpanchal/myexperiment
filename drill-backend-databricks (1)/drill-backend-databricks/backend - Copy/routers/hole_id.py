from fastapi import APIRouter, Depends, HTTPException, Query, params
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import text
from database import get_db
from typing import Dict, Any
from utils.response import ResponseHandler
import logging

# Configure logging
logger = logging.getLogger(__name__)

# Constants
HOLE_TABLE = "vcs_app.v_project_holeid"

router = APIRouter()

@router.get("/{projectcode}")
async def read_hole_id(
    projectcode: str,
    db: AsyncSession = Depends(get_db),
    limit: int = Query(10, ge=1, description="Number of hole_id to return"),
    offset: int = Query(1, ge=1, description="Number of hole_id to skip"),
) -> Dict[str, Any]:
    """
    Fetch a paginated list of hole_id from the database.

    Args:
        db: Async database session.
        limit: Maximum number of hole_id to return (1-100).
        offset: Number of hole_id to skip.

    Returns:
        Standardized response with project list and pagination metadata.
    """
    try:
        # Check if offset is greater than 1
        if offset > 1:
            offset = offset - 1
        else:
            offset = 0
        # Count total hole_id
        count_query = text(f'SELECT COUNT(*) FROM {HOLE_TABLE} WHERE projectcode = :projectcode')
        total_result = await db.execute(count_query, {"projectcode": projectcode})
        total = total_result.scalar_one()
        
             
        if total == 0:
            return ResponseHandler.success(
                data=[],
                message="No hole_id found",
                pagination=None
            )

        # Fetch paginated hole_id       
        query = text(
            f'SELECT projectcode as "PROJECTCODE", holeid AS "HOLEID" '
            f'FROM {HOLE_TABLE} WHERE projectcode = :projectcode '
            'ORDER BY holeid LIMIT :limit OFFSET :offset'
        )
        result = await db.execute(query, {
            "projectcode": projectcode,
            "limit": limit,
            "offset": offset
        })
        
        hole_id = [
            {
                "PROJECTCODE": row[0],
                "HOLEID": row[1]
            }
           for row in result.fetchall()
        ]

        logger.info(f"Fetched {len(hole_id)} hole_id out of {total}")
        return ResponseHandler.paginated_response(
            data=hole_id,
            total=total,
            limit=limit,
            offset=offset,
            message="hole_id fetched successfully"
        )

    except Exception as e:
        logger.error(f"Error fetching hole_id: {e}")
        raise HTTPException(
            status_code=500,
            detail=ResponseHandler.error(message=str(e), status_code=500)
        )