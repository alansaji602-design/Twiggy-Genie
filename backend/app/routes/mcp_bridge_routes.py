
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from backend.app.auth_dependencies import get_current_user_id


router = APIRouter(prefix="/mcp", tags=["MCP"])

MCP_SERVER_URL = "http://127.0.0.1:8002/mcp"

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


class MCPCallRequest(BaseModel):
    tool_name: str
    arguments: dict = Field(default_factory=dict)


@router.get("/tools")
async def list_mcp_tools():
    try:
        async with streamable_http_client(MCP_SERVER_URL) as (
            read_stream,
            write_stream
        ):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.list_tools()

                return {
                    "tools": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "inputSchema": tool.inputSchema,
                        }
                        for tool in result.tools
                    ]
                }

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
        async with streamable_http_client(MCP_SERVER_URL) as (
            read_stream,
            write_stream
        ):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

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
