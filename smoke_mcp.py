"""Exercise the remote server from the official MCP Python client, over a real TCP connection."""
import argparse
import asyncio
import json
import run
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def smoke(base):
    async with httpx.AsyncClient(timeout=20) as http:
        assert (await http.get(base+"/health")).json()["dishes"]==3000
        ui=await http.get(base+"/")
        assert ui.status_code==200 and "Genie chat" in ui.text
        assert (await http.get(base+"/static/app.js")).status_code==200
        assert (await http.get(base+"/static/style.css")).status_code==200
        token=(await http.post(base+"/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500})).json()["token"]
    async with httpx.AsyncClient(headers={"Authorization":"Bearer "+token}, timeout=20) as http:
        async with streamable_http_client(base+"/mcp",http_client=http) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                tools=await session.list_tools()
                print("Tools:", ", ".join(t.name for t in tools.tools))
                assert len(tools.tools)==8
                menu=await session.call_tool("get_menu",{"restaurant_id":"R001"})
                assert not menu.isError
                result=await session.call_tool("search_restaurants",{"max_price":300,"max_eta_minutes":30,"limit":3})
                assert not result.isError
                restaurant=result.structuredContent["result"][0]
                dish=restaurant["matching_dishes"][0]
                assert not (await session.call_tool("add_to_cart",{"dish_id":dish["id"]})).isError
                assert (await session.call_tool("place_order",{"confirmation_id":"fake"})).isError
                preview=await session.call_tool("preview_order",{})
                assert not preview.isError
                order=await session.call_tool("place_order",{"confirmation_id":preview.structuredContent["confirmation_id"]})
                assert order.structuredContent["status"]=="placed"
                oid=order.structuredContent["order"]["order_id"]
                tracked=await session.call_tool("track_order",{"order_id":oid})
                assert tracked.structuredContent["order_id"]==oid
                print("Remote MCP confirmed, tracked:", oid, tracked.structuredContent["status"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--base",default="http://127.0.0.1:8000")
    asyncio.run(smoke(p.parse_args().base.rstrip("/")))
