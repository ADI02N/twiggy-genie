"""Authenticated session, history and group-draft routes."""
import asyncio

from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
from starlette.responses import JSONResponse
from starlette.routing import Route

from . import groups, group_genie, insights, browse
from .commerce import Problem


class GroupCreate(BaseModel):
    name: str = Field(default="Our meal",min_length=1,max_length=80)
    budget: int = Field(default=1500,gt=0,le=100000,strict=True)


class GroupJoin(BaseModel):
    invite_code: str = Field(min_length=10,max_length=100)


class GroupItem(BaseModel):
    dish_id: str = Field(min_length=1,max_length=100)
    quantity: int = Field(ge=0,le=99,strict=True)


class FavouriteInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind: Literal["restaurant","dish"]
    item_id: str = Field(min_length=1,max_length=100)
    saved: bool = Field(strict=True)


class RecentSearch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    query: str = Field(min_length=1,max_length=100)


class AssistantContextInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    context: browse.ContextRef | None = None


def routes(commerce,get_genie,get_locks):
    def auth(request):
        value=request.headers.get("Authorization","")
        if not value.startswith("Bearer "):
            raise Problem("Bearer token required","unauthorized",401)
        return commerce.auth(value[7:])

    async def body(request,model):
        value=await request.json()
        if not isinstance(value,dict):
            raise Problem("Expected a JSON object")
        return model.model_validate(value)

    async def session(request):
        user=auth(request)
        if request.method=="DELETE":
            async with get_locks().setdefault(user,asyncio.Lock()):
                commerce.reset_chat(user)
        state=commerce.chat_state(user)
        orders=commerce.history(user)
        cart=commerce.cart(user).model_dump()
        selected=state.get("choice_replace_id")
        return JSONResponse({"cart":cart,"cart_analysis":insights.cart_analysis(commerce,user,cart),"messages":commerce.messages(user),
            "context":browse.context_view(commerce,user,state.get("selected_context")),
            "constraints":insights.constraints(commerce.profile(user),state),
            "recommendation_reasons":insights.recommendation_reasons(commerce.profile(user),state,cart,state.get("choices",[])),
            "choices":state.get("choices",[]),"choice_replace_id":selected if any(i["dish"]["id"]==selected for i in cart["items"]) else None,
            "orders":[o.model_dump() for o in orders],"last_order_id":orders[0].order_id if orders else None,
            "preview":None})

    async def logout(request):
        auth(request)
        commerce.logout(request.headers["Authorization"][7:])
        return JSONResponse({"logged_out":True})

    async def history(request):
        return JSONResponse([o.model_dump() for o in commerce.history(auth(request))])

    async def dashboard(request):
        user=auth(request)
        return JSONResponse({"evaluation":insights.evaluation_report(),"activity":insights.activity(commerce,user)},headers={"Cache-Control":"no-store"})

    async def discovery(request):
        user=auth(request);profile=commerce.profile(user);state=commerce.chat_state(user)
        params=dict(request.query_params);restaurant_id=params.pop("restaurant_id",None)
        filters=browse.filters(commerce,user,params)
        restaurant=None;restaurants=[]
        if restaurant_id:
            dishes=[d.model_dump() for d in commerce.menu(user,restaurant_id,**filters)]
            dishes.sort(key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))
            raw=commerce.restaurants[restaurant_id]
            restaurant={k:raw[k] for k in ("id","name","city","cuisine","rating","is_open","open_hours","price_band")}
            restaurant["hours_status"]=browse.hours_status(raw.get("open_hours")) if raw["is_open"] else "Closed for orders"
            if not raw["is_open"]:dishes=[]
        else:
            restaurants=[r.model_dump() for r in commerce.search(user,**filters)]
            dishes=sorted([d for r in restaurants for d in r["matching_dishes"]],key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))[:12]
        cart=commerce.cart(user).model_dump()
        # Catalog selection adds one portion; it does not replace a chat suggestion.
        selection_state={k:v for k,v in state.items() if k not in ("choice_replace_id","choice_quantity")}
        sections=browse.home_sections(commerce,user,restaurants) if not restaurant_id and not filters.get("query") and not filters.get("cuisine") else []
        recommendations={d["id"]:d for d in dishes+[d for s in sections for d in s["dishes"]]}
        empty_state=browse.empty_diagnosis(commerce,user,params,filters,restaurant_id) if (not dishes if restaurant_id else not restaurants) else None
        return JSONResponse({"city":profile.city,"restaurants":restaurants,"restaurant":restaurant,"dishes":dishes,"sections":sections,"favourites":browse.favourite_ids(commerce,user),
                             "constraints":insights.constraints(profile,state),
                             "empty_state":empty_state,
                             "recommendation_reasons":insights.recommendation_reasons(profile,selection_state,cart,list(recommendations.values()))},headers={"Cache-Control":"no-store"})

    async def assistant_context(request):
        user=auth(request)
        data=await body(request,AssistantContextInput)
        async with get_locks().setdefault(user,asyncio.Lock()):
            raw=data.context.model_dump() if data.context is not None else None
            view=browse.set_context(commerce,user,raw)
        return JSONResponse({"context":view,"cart_analysis":insights.cart_analysis(commerce,user)},headers={"Cache-Control":"no-store"})

    async def order_map(request):
        from .commerce import CENTERS
        user=auth(request)
        oid=request.path_params["order_id"]
        order=commerce.track(user,oid)
        profile=commerce.profile(user)
        seen={}
        for item in order.cart.items:
            rid=item.dish.restaurant_id
            raw_r=commerce.restaurants.get(rid)
            if raw_r and rid not in seen:
                seen[rid]={"id":rid,"name":raw_r["name"],"lat":raw_r["lat"],"lng":raw_r["lng"]}
        approximate=profile.lat is None or profile.lng is None
        dlat,dlng=(profile.lat,profile.lng) if not approximate else CENTERS[profile.city]
        return JSONResponse({
            "order_id":order.order_id,
            "status":order.status,
            "simulated":True,
            "restaurants":list(seen.values()),
            "delivery":{"lat":dlat,"lng":dlng,"approximate":approximate,"city":profile.city},
        },headers={"Cache-Control":"no-store"})

    async def cart_summary(request):
        user=auth(request)
        cart=commerce.cart(user).model_dump()
        return JSONResponse({"cart":cart,"cart_analysis":insights.cart_analysis(commerce,user,cart)},headers={"Cache-Control":"no-store"})

    async def suggestions(request):
        user=auth(request);params=dict(request.query_params);params.pop("restaurant_id",None)
        filters=browse.filters(commerce,user,params)
        if len(filters.get("query","").strip())<2:return JSONResponse({"restaurants":[],"dishes":[]},headers={"Cache-Control":"no-store"})
        rows=[r.model_dump() for r in commerce.search(user,**{**filters,"limit":20})]
        dishes=sorted([d for r in rows for d in r["matching_dishes"]],key=lambda d:(-d["rating"],d["eta_minutes"],d["id"]))[:5]
        return JSONResponse({"restaurants":[{k:r[k] for k in ("id","name","city","cuisine","rating")} for r in rows[:5]],"dishes":dishes},headers={"Cache-Control":"no-store"})

    async def favourites(request):
        user=auth(request)
        if request.method=="PUT":
            data=await body(request,FavouriteInput)
            result={"favourites":browse.save_favourite(commerce,user,data.kind,data.item_id,data.saved)}
        else:result=browse.favourites(commerce,user)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})

    async def recents(request):
        user=auth(request);query=(await body(request,RecentSearch)).query if request.method=="POST" else None
        return JSONResponse({"queries":browse.recent_searches(commerce,user,query,request.method=="DELETE")},headers={"Cache-Control":"no-store"})

    async def addresses(request):
        user=auth(request);address_id=request.path_params.get("address_id")
        async with get_locks().setdefault(user,asyncio.Lock()):
            if request.url.path.endswith("/select"):
                result={"profile":browse.select_address(commerce,user,address_id).model_dump()}
            elif request.method=="GET":result={"addresses":browse.addresses(commerce,user)}
            else:
                value=await body(request,browse.DeliveryAddress) if request.method!="DELETE" else None
                result={"addresses":browse.write_address(commerce,user,value,address_id,request.method=="DELETE")}
        return JSONResponse(result,headers={"Cache-Control":"no-store"},status_code=201 if request.method=="POST" and not address_id else 200)

    async def comparison(request):
        user=auth(request);params=dict(request.query_params);ids=params.pop("ids","").split(",")
        return JSONResponse(browse.compare(commerce,user,ids,params),headers={"Cache-Control":"no-store"})

    async def group_list(request):
        user=auth(request)
        if request.method=="POST":
            data=await body(request,GroupCreate)
            return JSONResponse(groups.create(commerce,user,data.name.strip() or "Our meal",data.budget),status_code=201)
        return JSONResponse(groups.listing(commerce,user))

    async def group_join(request):
        user=auth(request)
        data=await body(request,GroupJoin)
        return JSONResponse(groups.join(commerce,user,data.invite_code.strip()))

    async def group_detail(request):
        user=auth(request)
        gid=request.path_params["group_id"]
        return JSONResponse(groups.close(commerce,user,gid) if request.method=="DELETE" else groups.view(commerce,user,gid))

    async def group_item(request):
        user=auth(request)
        data=await body(request,GroupItem)
        return JSONResponse(groups.change_item(commerce,user,request.path_params["group_id"],data.dish_id,data.quantity))

    async def group_plan_apply(request):
        token=request.headers.get("Authorization","")
        if not token.startswith("Bearer "):
            raise Problem("Bearer token required","unauthorized",401)
        raw_token=token[7:]
        user=commerce.auth(raw_token)
        lock=get_locks().setdefault(user,asyncio.Lock())
        async with lock:
            state=commerce.chat_state(user)
            plan=state.get("group_plan")
            if not plan or not plan.get("possible"):
                raise Problem("No active Group Genie plan found. Ask Genie to plan your group meal first.","not_found",404)
            draft=group_genie.create_draft_from_plan(commerce,user,plan)
            state.pop("group_plan",None)
            commerce.chat_state(user,state)
            from .agent import CartEdit
            result=await get_genie().turn(raw_token,"",edit=CartEdit(mode="group",group_id=draft["id"]))
            result["group_id"]=draft["id"]
            return JSONResponse(result,headers={"Cache-Control":"no-store"})

    return [Route("/api/discovery",discovery),Route("/api/orders/{order_id}/map",order_map),Route("/api/assistant/context",assistant_context,methods=["POST"]),Route("/api/cart/summary",cart_summary),Route("/api/compare",comparison),Route("/api/addresses",addresses,methods=["GET","POST"]),Route("/api/addresses/{address_id}/select",addresses,methods=["POST"]),Route("/api/addresses/{address_id}",addresses,methods=["PUT","DELETE"]),Route("/api/search/suggestions",suggestions),Route("/api/search/recent",recents,methods=["GET","POST","DELETE"]),Route("/api/favourites",favourites,methods=["GET","PUT"]),Route("/api/dashboard",dashboard),Route("/api/session",session,methods=["GET","DELETE"]),Route("/api/auth/logout",logout,methods=["POST"]),
        Route("/api/orders",history),Route("/api/groups",group_list,methods=["GET","POST"]),
        Route("/api/groups/plan/apply",group_plan_apply,methods=["POST"]),
        Route("/api/groups/join",group_join,methods=["POST"]),
        Route("/api/groups/{group_id}/items",group_item,methods=["POST"]),
        Route("/api/groups/{group_id}",group_detail,methods=["GET","DELETE"])]
