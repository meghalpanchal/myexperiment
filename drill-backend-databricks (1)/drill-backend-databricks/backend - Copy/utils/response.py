from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class Pagination(BaseModel):
    total: int
    limit: int
    offset: int
    currentPage: int
    totalPages: int
    prevPage: bool
    nextPage: bool

class ResponseHandler:
    @staticmethod
    def success(
        data: Any,
        message: str = "Operation successful",
        pagination: Optional[Dict[str, int]] = None
    ) -> Dict[str, Any]:
        """
        Generate a success response with optional pagination.

        Args:
            data: Response data (e.g., list, dict).
            message: Descriptive message.
            pagination: Pagination metadata (total, limit, offset, etc.).

        Returns:
            Standardized response dictionary.
        """
        response = {
            "status": "success",
            "message": message,
            "data": data
        }
        if pagination:
            response["pagination"] = pagination
        return response

    @staticmethod
    def error(
        message: str = "An error occurred",
        status_code: int = 500
    ) -> Dict[str, Any]:
        """
        Generate an error response.

        Args:
            message: Error message.
            status_code: HTTP status code for context.

        Returns:
            Standardized error response dictionary.
        """
        return {
            "status": "error",
            "message": message,
            "data": None
        }

    @staticmethod
    def paginated_response(
        data: Any,
        total: int,
        limit: int,
        offset: int,
        message: str = "Data fetched successfully"
    ) -> Dict[str, Any]:
        """
        Generate a paginated success response.

        Args:
            data: Response data.
            total: Total number of records.
            limit: Records per page.
            offset: Records skipped.
            message: Descriptive message.

        Returns:
            Standardized response with pagination metadata.
        """
        current_page = (offset // limit) + 1
        total_pages = (total + limit - 1) // limit

        prev_page = current_page > 1
        next_page = current_page < total_pages
        
        pagination = Pagination(
            total=total,
            limit=limit,
            offset=offset,
            currentPage=current_page,
            totalPages=total_pages,
            prevPage=prev_page,
            nextPage=next_page
        ).dict()
        return ResponseHandler.success(data, message, pagination)