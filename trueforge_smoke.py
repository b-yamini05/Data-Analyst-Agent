"""Opt-in local smoke test; requires the combined server to be running."""
import asyncio
import json
import os
from pathlib import Path
import httpx
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def unwrap(result):
    if result.isError:
        raise RuntimeError(str(result.content))
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(result.content[0].text)


async def main():
    load_dotenv(Path(__file__).resolve().parent / ".env")
    token = os.environ["TRUEFORGE_MCP_TOKEN"].strip()
    url = f"http://127.0.0.1:{int(os.getenv('FLASK_PORT', '5000'))}/tools/mcp"
    async with httpx.AsyncClient() as http:
        response = await http.get(url)
        assert response.status_code == 401, response.status_code
    async with streamablehttp_client(url, headers={"Authorization": "Bearer " + token}) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert {"inspect_database", "analyze_query", "review_analysis", "create_report"} <= {t.name for t in tools.tools}
            schema = unwrap(await session.call_tool("inspect_database", {}))
            assert any(r["name"] == "completed_sales" for r in schema["relations"])
            result = unwrap(await session.call_tool("analyze_query", {"question": "Total completed revenue", "sql": "SELECT ROUND(SUM(revenue), 2) AS total_revenue FROM completed_sales"}))
            assert result["rows_analyzed"] == 1
            review = unwrap(await session.call_tool("review_analysis", {"analysis_id": result["analysis_id"]}))
            assert review["analysis_id"] == result["analysis_id"]
            print("MCP authentication, tool discovery, schema, query and review passed.")

if __name__ == "__main__":
    asyncio.run(main())
