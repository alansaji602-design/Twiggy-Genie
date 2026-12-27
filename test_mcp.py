
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    try:
        async with streamable_http_client(
            "http://127.0.0.1:8002/mcp"
        ) as (read, write):

            async with ClientSession(read, write) as session:
                await session.initialize()

                result = await session.call_tool(
                    "view_cart",
                    {"user_id": "U001"}
                )

                print("RESULT:", repr(result))
                print("DATA:", result.model_dump())

    except Exception as error:
        print("ERROR:", repr(error))


asyncio.run(main())
