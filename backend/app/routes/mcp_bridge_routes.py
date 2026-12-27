from contextlib import asynccontextmanager
import os

import httpx2
from fastapi import APIRouter, Depends, HTTPException
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

from app.auth_dependencies import get_current_user_id


router = APIRouter(prefix="/mcp", tags=["MCP"])

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8002/mcp")

ALLOWED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}

# These tools must use the identity from the verified JWT.
USER_SCOPED_TOOLS = {
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _get_mcp_auth_headers() -> dict[str, str]:
    token = os.getenv("MCP_AUTH_TOKEN")
    if not token:
        raise HTTPException(
            status_code=500,
            detail="MCP authentication token is not configured"
        )
    return {"Authorization": f"Bearer {token}"}


@asynccontextmanager
async def _open_mcp_session():
    headers = _get_mcp_auth_headers()
    timeout = httpx2.Timeout(30.0, read=300.0)

    async with httpx2.AsyncClient(headers=headers, timeout=timeout) as http_client:
        async with streamable_http_client(
            MCP_SERVER_URL,
            http_client=http_client
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session


class MCPCallRequest(BaseModel):
    tool_name: str
    arguments: dict = Field(default_factory=dict)


@router.get("/tools")
async def list_mcp_tools():
    try:
        async with _open_mcp_session() as session:
            result = await session.list_tools()

            return {
                "tools": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": tool.input_schema,
                    }
                    for tool in result.tools
                ]
            }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"MCP connection failed: {str(error)}"
        )


@router.post("/call")
async def call_mcp_tool(
    request: MCPCallRequest,
    current_user_id: str = Depends(get_current_user_id),
):
    if request.tool_name not in ALLOWED_TOOLS:
        raise HTTPException(
            status_code=400,
            detail="This MCP tool is not allowed"
        )

    # Copy the arguments so the original request is not modified.
    arguments = dict(request.arguments)

    # Never trust a user_id supplied by the frontend.
    # Use the ID belonging to the verified JWT instead.
    if request.tool_name in USER_SCOPED_TOOLS:
        arguments["user_id"] = current_user_id

    try:
        async with _open_mcp_session() as session:
            result = await session.call_tool(
                request.tool_name,
                arguments=arguments
            )

            if result.is_error:
                error_text = "MCP tool execution failed"

                if result.content:
                    first_item = result.content[0]
                    error_text = getattr(
                        first_item,
                        "text",
                        error_text
                    )

                raise HTTPException(
                    status_code=502,
                    detail=error_text
                )

            return {
                "tool": request.tool_name,
                "result": [
                    item.model_dump(mode="json")
                    if hasattr(item, "model_dump")
                    else str(item)
                    for item in result.content
                ],
            }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"MCP connection failed: {str(error)}"
        )
