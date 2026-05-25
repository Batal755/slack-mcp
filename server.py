import os
import asyncio
from typing import Optional
from mcp.server.fastmcp import FastMCP
from slack_sdk.web.async_client import AsyncWebClient
from slack_sdk.errors import SlackApiError

mcp = FastMCP("slack-mcp")

def get_client(token: Optional[str] = None) -> AsyncWebClient:
    t = token or os.environ.get("SLACK_BOT_TOKEN", "")
    return AsyncWebClient(token=t)


@mcp.tool()
async def slack_list_channels(limit: int = 100) -> dict:
    """List public channels in the workspace."""
    client = get_client()
    try:
        result = await client.conversations_list(limit=limit, types="public_channel,private_channel")
        channels = [
            {"id": c["id"], "name": c["name"], "is_private": c.get("is_private", False)}
            for c in result["channels"]
        ]
        return {"channels": channels, "count": len(channels)}
    except SlackApiError as e:
        return {"error": str(e)}


@mcp.tool()
async def slack_get_channel_history(channel_id: str, limit: int = 20) -> dict:
    """Get recent messages from a channel."""
    client = get_client()
    try:
        result = await client.conversations_history(channel=channel_id, limit=limit)
        messages = [
            {
                "ts": m["ts"],
                "user": m.get("user", "bot"),
                "text": m.get("text", ""),
                "reply_count": m.get("reply_count", 0),
            }
            for m in result["messages"]
        ]
        return {"messages": messages, "channel_id": channel_id}
    except SlackApiError as e:
        return {"error": str(e)}


@mcp.tool()
async def slack_send_message(channel_id: str, text: str) -> dict:
    """Send a message to a channel or DM."""
    client = get_client()
    try:
        result = await client.chat_postMessage(channel=channel_id, text=text)
        return {"ok": True, "ts": result["ts"], "channel": result["channel"]}
    except SlackApiError as e:
        return {"error": str(e)}


@mcp.tool()
async def slack_search_messages(query: str, count: int = 20) -> dict:
    """Search messages across the workspace (requires User Token)."""
    user_token = os.environ.get("SLACK_USER_TOKEN", "")
    client = get_client(token=user_token)
    try:
        result = await client.search_messages(query=query, count=count)
        matches = result.get("messages", {}).get("matches", [])
        msgs = [
            {
                "ts": m["ts"],
                "channel": m.get("channel", {}).get("name", ""),
                "user": m.get("username", ""),
                "text": m.get("text", ""),
                "permalink": m.get("permalink", ""),
            }
            for m in matches
        ]
        return {"matches": msgs, "total": result.get("messages", {}).get("total", 0)}
    except SlackApiError as e:
        return {"error": str(e)}


@mcp.tool()
async def slack_list_users(limit: int = 100) -> dict:
    """List users in the workspace."""
    client = get_client()
    try:
        result = await client.users_list(limit=limit)
        users = [
            {
                "id": u["id"],
                "name": u.get("real_name", u["name"]),
                "display_name": u.get("profile", {}).get("display_name", ""),
                "email": u.get("profile", {}).get("email", ""),
                "is_bot": u.get("is_bot", False),
            }
            for u in result["members"]
            if not u.get("deleted", False)
        ]
        return {"users": users, "count": len(users)}
    except SlackApiError as e:
        return {"error": str(e)}


@mcp.tool()
async def slack_get_thread_replies(channel_id: str, thread_ts: str) -> dict:
    """Get all replies in a thread."""
    client = get_client()
    try:
        result = await client.conversations_replies(channel=channel_id, ts=thread_ts)
        messages = [
            {"ts": m["ts"], "user": m.get("user", "bot"), "text": m.get("text", "")}
            for m in result["messages"]
        ]
        return {"replies": messages, "count": len(messages)}
    except SlackApiError as e:
        return {"error": str(e)}


@mcp.tool()
async def slack_get_user_info(user_id: str) -> dict:
    """Get detailed info about a specific user."""
    client = get_client()
    try:
        result = await client.users_info(user=user_id)
        u = result["user"]
        return {
            "id": u["id"],
            "name": u.get("real_name", u["name"]),
            "email": u.get("profile", {}).get("email", ""),
            "title": u.get("profile", {}).get("title", ""),
            "status": u.get("profile", {}).get("status_text", ""),
            "is_admin": u.get("is_admin", False),
        }
    except SlackApiError as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import uvicorn
    from mcp.server.sse import SseServerTransport
    from starlette.applications import Starlette
    from starlette.routing import Route, Mount

    sse = SseServerTransport("/messages/")

    async def handle_sse(request):
        async with sse.connect_sse(request.scope, request.receive, request._send) as streams:
            await mcp._mcp_server.run(streams[0], streams[1], mcp._mcp_server.create_initialization_options())

    app = Starlette(routes=[
        Route("/sse", endpoint=handle_sse),
        Mount("/messages/", app=sse.handle_post_message),
    ])

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
