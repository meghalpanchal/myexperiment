from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging
import uvicorn

from routers import hole_id, projectcode, plot, drillhole_collar_map, drillhole_image

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: No database initialization needed
    logger.info("Application startup complete")
    yield
    # Shutdown: Cleanup if needed
    logger.info("Application shutdown")

app = FastAPI(
    title="RTX Drillhole Analytics Viewer",
    description="RTX Drillhole Analytics Viewer Scalable API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration for ReactJS frontend 
#need to configurable as per environment new task
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Update with your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers #task for dynamic router
app.include_router(projectcode.router, prefix="/api/v1/projectcode", tags=["Project"])
app.include_router(hole_id.router, prefix="/api/v1/hole_id", tags=["Hole Id"])
app.include_router(plot.router, prefix="/api/v1/plot", tags=["Plot"])
app.include_router(drillhole_collar_map.router, prefix="/api/v1/map", tags=["Map"])
app.include_router(drillhole_image.router, prefix="/api/v1/images", tags=["Image"])

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

#task for moving constant into AWS secret
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True  # Enable auto-reload for development
    )