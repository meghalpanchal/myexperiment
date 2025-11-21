from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import text
from database import get_db
from typing import Dict, Any, List
from utils.response import ResponseHandler
import logging

# Configure logging
logger = logging.getLogger(__name__)

# Constants
HOLE_TABLE = "vcs_app.v_project_holeid"

router = APIRouter()

# Request model for category list
class ProjectHoleRequest(BaseModel):
    projectcode: str
    holeid: str

@router.post("/category_list")
async def read_category_list(
    data: ProjectHoleRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        query = text("""
            SELECT DISTINCT variable, vartype, c_value 
            FROM vcs_app.statpage_plot_values(:projectcode, :holeid)
        """)
        result = await db.execute(query, {
            "projectcode": data.projectcode,
            "holeid": data.holeid
        })
        rows = result.fetchall()
        records = [dict(row._mapping) for row in rows]

        categorical = [rec['variable'] for rec in records if rec['vartype'] == 0]
        continuous = [rec['variable'] for rec in records if rec['vartype'] == 1]

        return ResponseHandler.success(
            data={
                "categorical": categorical,
                "continuous": continuous,
                "c_value": categorical
            },
            message="Plot variables fetched successfully"
        )

    except Exception as e:
        logger.error(f"Error reading category list: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

# Plot config schema
class PlotConfig(BaseModel):
    datasource: str
    plotVariable: str
    colorPoints: str
    chartType: str
    log10Data: bool
    normalizeData: bool

# Updated request model using Dict[int, PlotConfig]
class PlotDataRequest(BaseModel):
    projectcode: str
    holeid: str
    plot_configs: Dict[int, PlotConfig]  # Key = plot number (1-8)

@router.post("/plot_data")
async def read_plot_data(
    data: PlotDataRequest,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        all_plot_data = {}

        # Only fetch data for provided plot configs
        for plot_index, config in data.plot_configs.items():
            plot_variables = [var.strip() for var in config.plotVariable.split(",")] if config.plotVariable else []

            if config.chartType == "Strip":
                query = text("""
                            SELECT 
                            cat.*, 
                            col.rgb as rgb
                        FROM (
                            SELECT 
                                sampfrom, 
                                sampto, 
                                mid_depth, 
                                c_value, 
                                variable,
                                sampto - sampfrom AS value
                            FROM LATERAL vcs_app.statpage_plot_values(:projectcode, :holeid)
                            WHERE vartype = 0 AND variable = :cat_variable
                        ) cat
                        LEFT OUTER JOIN vcs_app.v_app_value_to_colour col 
                        ON col.value = cat.c_value
                        ORDER BY cat.mid_depth
                """)

                params = {
                    "projectcode": data.projectcode,
                    "holeid": data.holeid,
                    "cat_variable": config.plotVariable.strip()

                }

                result = await db.execute(query, params)
                rows = result.fetchall()
                records = [dict(row._mapping) for row in rows]

                formatted_records = [
                    {
                        "sampfrom": row["sampfrom"],
                        "sampto": row["sampto"],
                        "value": row["value"],
                        "c_value": row["c_value"],
                        "variable": row["variable"],
                        "rgb": row["rgb"],
                        "mid_depth": row["mid_depth"]
                    } for row in records
                ]

                all_plot_data[plot_index] = formatted_records
                
                

            else:
                query = text("""
                    SELECT 
                        cont.sampfrom, 
                        cont.sampto, 
                        cont.mid_depth, 
                        cont.value, 
                        cont.variable, 
                        cat.c_value, 
                        col.rgb as rgb
                    FROM (
                        SELECT 
                            sampfrom, 
                            sampto, 
                            (sampfrom + sampto) / 2.0 AS mid_depth, 
                            value,
                            variable
                        FROM vcs_app.statpage_plot_values(:projectcode, :holeid)
                        WHERE vartype = :cont_vartype AND variable = ANY(:plot_variables)
                    ) cont
                    LEFT OUTER JOIN (
                        SELECT 
                            sampfrom, 
                            sampto, 
                            (sampfrom + sampto) / 2.0 AS mid_depth, 
                            c_value
                        FROM vcs_app.statpage_plot_values(:projectcode, :holeid)
                        WHERE vartype = 0 AND variable = :cat_variable
                    ) cat
                    ON cont.mid_depth = cat.mid_depth
                    LEFT OUTER JOIN vcs_app.v_app_value_to_colour col 
                    ON col.value = cat.c_value
                    ORDER BY cont.mid_depth
                """)

                params = {
                    "projectcode": data.projectcode,
                    "holeid": data.holeid,
                    "cont_vartype": 1,
                    "plot_variables": plot_variables,
                    "cat_variable": config.colorPoints
                }

                result = await db.execute(query, params)
                rows = result.fetchall()
                records = [dict(row._mapping) for row in rows]

                formatted_records = [
                    {
                        "sampfrom": row["sampfrom"],
                        "sampto": row["sampto"],
                        "value": row["value"],
                        "c_value": row["c_value"],
                        "variable": row["variable"],
                        "rgb": row["rgb"],
                        "mid_depth": row["mid_depth"]
                    } for row in records
                ]

                all_plot_data[plot_index] = formatted_records

        return ResponseHandler.success(
            data=all_plot_data,
            message="Plot data fetched successfully"
        )

    except Exception as e:
        logger.error(f"Error reading plot data: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
