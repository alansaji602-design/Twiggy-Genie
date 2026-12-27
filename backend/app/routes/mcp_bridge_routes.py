from contextlib import asynccontextmanager
import os

import httpx2
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

from app.auth_dependencies import bearer_scheme, get_current_user_id


router = APIRouter(prefix="/mcp", tags=["MCP"])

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


def _resolve_mcp_server_url() -> str:
    """Resolve MCP endpoint URL from MCP_SERVER_URL (appends /remote-mcp once for bare URLs)."""
    raw = (os.getenv("MCP_SERVER_URL") or "http://127.0.0.1:8002").strip().rstrip("/")
    if raw.endswith("/remote-mcp") or raw.endswith("/mcp"):
        return raw
    return f"{raw}/remote-mcp"


@asynccontextmanager
async def _open_mcp_session(bearer_token: str | None = None):
    if not bearer_token:
        raise HTTPException(
            status_code=401,
            detail="Authentication token is required to call MCP",
        )

    headers = {"Authorization": f"Bearer {bearer_token}"}
    timeout = httpx2.Timeout(30.0, read=300.0)
    mcp_url = _resolve_mcp_server_url()

    async with httpx2.AsyncClient(headers=headers, timeout=timeout) as http_client:
        async with streamable_http_client(
            mcp_url,
            http_client=http_client
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session


class MCPCallRequest(BaseModel):
    tool_name: str
    arguments: dict = Field(default_factory=dict)


@router.get("/tools")
async def list_mcp_tools(
    current_user_id: str = Depends(get_current_user_id),
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    try:
        async with _open_mcp_session(credentials.credentials) as session:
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
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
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
        async with _open_mcp_session(credentials.credentials) as session:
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
