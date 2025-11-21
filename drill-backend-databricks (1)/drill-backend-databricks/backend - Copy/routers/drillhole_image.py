from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from pydantic import BaseModel
import logging

from rtx_vcs.databricks_data import appImagoSchema
from rtx_vcs.app_db_connectors import appDatabricksConnector

logger = logging.getLogger(__name__)
router = APIRouter()

# Define a response model
class ImageRecord(BaseModel):
    key: str
    start_depth: float
    end_depth: float

@router.get("/images", response_model=List[ImageRecord])
async def get_images(
    project_code: str,
    hole_id: str,
    min_depth: float = Query(0),
    max_depth: float = Query(1000),
    limit: int = Query(5000),
    imagery_type: str = Query("Core Boxes"),
    image_type: str = Query("Wet")
):
    """
    Get downhole image metadata from Imago (Databricks)
    """
    try:
        databricks_conn = appDatabricksConnector.get_instance()
        imago_schema = appImagoSchema.get_instance(databricks_conn)

        df = imago_schema.getImagoCatalogData(
            project_code=project_code,
            hole_id=hole_id,
            depth_range=[min_depth, max_depth],
            limit=limit,
            imagery_type=imagery_type,
            image_type=image_type,
        )

        df = df.sort_values(by=["start_depth", "end_depth"])
        
        # Limit response fields
        result = df[["key", "start_depth", "end_depth"]].to_dict(orient="records")
        return result

    except Exception as e:
        logger.error(f"[Image API] Error fetching image data: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch image data")
