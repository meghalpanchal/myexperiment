from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import text
from database import get_db
from typing import Dict, Any, List
from utils.response import ResponseHandler
import logging

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DRILLHOLE_TABLE = "global_goms_rtx_data.drillhole_collar"

router = APIRouter()

@router.get("/")
async def read_drillhole_collars_by_project(
    projectcode: str = Query(..., description="Project code to filter drillholes"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """
    Fetch drillhole collar data by project code.

    Args:
        projectcode: The project code to filter by.
        db: Async database session.

    Returns:
        A standardized list of drillhole collar records.
    """
    try:
        query = text(f"""
            SELECT 
                coalesce(wgs84_world_ll_calc_x, 0) AS "WGS84_WORLD_LL_Calc_X",
                coalesce(wgs84_world_ll_calc_y, 0) AS "WGS84_WORLD_LL_Calc_Y",
                holeid AS "HOLEID",
                projectcode AS "PROJECTCODE",
                startdate,
                enddate,
                ST_SetSRID(ST_MakePoint(wgs84_world_ll_calc_x, wgs84_world_ll_calc_y), 4326) AS geometry
            FROM {DRILLHOLE_TABLE}
            WHERE 
                wgs84_world_ll_calc_x IS NOT NULL
                AND wgs84_world_ll_calc_y IS NOT NULL
                AND LOWER(projectcode) = LOWER(:projectcode)
        """)

        result = await db.execute(query, {"projectcode": projectcode})
        rows = [dict(row) for row in result.mappings().all()]
        
       
        if not rows:
            return ResponseHandler.success(
                data=[],
                message=f"No drillhole collar data found for project '{projectcode}'"
            )

        logger.info(f"Fetched {len(rows)} drillhole collars for project {projectcode}")
        return ResponseHandler.success(
            data=rows,
            message="Drillhole collar data fetched successfully"
        )

    except Exception as e:
        logger.error(f"Error fetching drillhole collars: {e}")
        raise HTTPException(
            status_code=500,
            detail=ResponseHandler.error(message=str(e), status_code=500)
        )
