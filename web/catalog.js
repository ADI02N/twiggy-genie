/* Read-only discovery and explicit cart actions share the existing authenticated controller. */
globalThis.TwiggyCatalog=(()=>{
  let h,data=null,cart={items:[]},selected=null,category="",listing="restaurants",version=0,policyKey="";
  let saved={restaurant:[],dish:[]},favouriteBusy=false,favouriteRevision=0,epoch=0,favouriteItems=[],menuGroup="All dishes",suggestionVersion=0,suggestionTimer,activeSuggestion=-1,suggestionButtons=[];
  let compared=[],compareVersion=0;
  const el=id=>h.$(id);
  function showResults(){if(data)el(selected?"catalogMenu":"catalogHome").scrollIntoView?.({block:"start"})}
  function route(restaurantId){if((new URLSearchParams(globalThis.location?.search||"").get("restaurant")||null)!==restaurantId)globalThis.history?.pushState(null,"",restaurantId?"/?restaurant="+encodeURIComponent(restaurantId):"/")}
  function menuFamily(name){
    for(const [label,pattern] of [["Desserts",/jamun|rasmalai|custard|brownie|ice cream|halwa/i],["Breads",/roti|naan|paratha|bhature/i],["Rice & biryani",/rice|biryani/i],["Noodles",/noodle|hakka/i],["Curries",/paneer|dal|curry/i],["Snacks & breakfast",/dosa|idli|uttapam|poha|upma|pav|puri|chaat|samosa/i]])if(pattern.test(name))return label;
    return "Other dishes";
  }
  function heart(kind,item){
    const button=h.node("button",undefined,"favourite-button"),isSaved=saved[kind].includes(item.id);button.type="button";
    button.setAttribute("aria-label",(isSaved?"Remove ":"Save ")+item.name+(isSaved?" from favourites":" to favourites"));button.setAttribute("aria-pressed",String(isSaved));button.disabled=favouriteBusy;
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),use=document.createElementNS("http://www.w3.org/2000/svg","use");svg.setAttribute("class","icon");svg.setAttribute("aria-hidden","true");use.setAttribute("href","/static/assets/icons.svg?v=favourites-1#heart");svg.append(use);button.append(svg);
    button.onclick=()=>saveFavourite(kind,item);return button;
  }
  function comparisonToggle(d){
    const button=h.node("button",compared.includes(d.id)?"Selected for comparison":"Compare","compare-toggle");button.type="button";
    button.dataset.compareDish=d.id;
    button.setAttribute("aria-label","Compare "+d.name);button.setAttribute("aria-pressed",String(compared.includes(d.id)));
    button.onclick=()=>{
      if(compared.includes(d.id))compared=compared.filter(id=>id!==d.id);
      else if(compared.length<3)compared.push(d.id);
      else{el("compareNotice").textContent="Compare up to three dishes. Remove a selection first.";return}
      compareVersion++;el("comparisonDialog").close();el("compareNotice").textContent="";comparisonTray();
    };return button;
  }
  function comparisonTray(){
    el("compareTray").hidden=!compared.length;el("compareCount").textContent=compared.length+" of 3 dishes selected";el("openComparison").disabled=compared.length<2;
    document.querySelectorAll(".compare-toggle").forEach(button=>{const active=compared.includes(button.dataset.compareDish);button.setAttribute("aria-pressed",String(active));button.textContent=active?"Selected for comparison":"Compare"});
  }
  function clearComparison(){compared=[];compareVersion++;el("comparisonDialog").close();el("comparisonContent").replaceChildren();el("compareNotice").textContent="";comparisonTray()}
  function deliveryChanged(resetPage=false){clearComparison();el("dishDialog").close();el("favouritesDialog").close();hideSearch();if(resetPage){selected=null;route(null);menuGroup="All dishes";el("menuQuery").value=""}}
  async function openComparison(){
    if(compared.length<2)return;
    const session=epoch,ticket=++compareVersion;hideSearch();el("dishDialog").close();el("comparisonError").textContent="";el("retryComparison").hidden=true;el("comparisonContent").replaceChildren(h.node("p","Checking current menus and arrival estimates…"));
    if(!el("comparisonDialog").open)el("comparisonDialog").showModal();
    const params=new URLSearchParams(query());for(const key of ["restaurant_id","query","cuisine"])params.delete(key);params.set("ids",compared.join(","));
    try{
      const result=await h.api("/api/compare?"+params);if(session!==epoch||ticket!==compareVersion)return;
      compared=result.dishes.map(d=>d.id);comparisonTray();el("comparisonContent").replaceChildren();
      if(result.unavailable.length)el("comparisonError").textContent="Some selections no longer match your delivery city, current filters or food rules and were removed.";
      if(!result.dishes.length){el("comparisonContent").append(h.node("p","Choose eligible dishes to compare."));return}
      const wrap=h.node("div",undefined,"comparison-scroll");wrap.tabIndex=0;wrap.setAttribute("role","region");wrap.setAttribute("aria-label","Dish comparison table; scroll horizontally for all dishes");
      const table=h.node("table",undefined,"comparison-table"),caption=h.node("caption","Current menu facts, per portion"),head=h.node("thead"),header=h.node("tr"),body=h.node("tbody");header.append(h.node("th","Compare"));
      for(const d of result.dishes){const cell=h.node("th",d.name);cell.setAttribute("scope","col");header.append(cell)}head.append(header);
      const rows=[["Restaurant",d=>d.restaurant_name],["Price",d=>h.money(d.price)],["Catalogue rating",d=>"★ "+d.rating.toFixed(1)],["Arrival estimate",d=>d.eta_minutes+" min"],["Diet",d=>({veg:"Vegetarian",egg:"Contains egg",nonveg:"Non-vegetarian"})[d.veg_type]+(d.jain_friendly?" · Jain-friendly":"")],["Spice",d=>d.spice_level+" / 5"],["Listed allergens",d=>d.allergens.length?d.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"No listed allergens"],["Cart after one more",d=>h.money(result.cart_total+d.price)],["Your food rules",d=>(result.recommendation_reasons[d.id]||[]).join(" ")]];
      for(const [label,value] of rows){const row=h.node("tr"),title=h.node("th",label);title.setAttribute("scope","row");row.append(title);for(const d of result.dishes)row.append(h.node("td",value(d)));body.append(row)}
      const actions=h.node("tr"),title=h.node("th","Choose");title.setAttribute("scope","row");actions.append(title);
      for(const d of result.dishes){const cell=h.node("td"),quantity=cart.items.find(i=>i.dish.id===d.id)?.quantity||0;cell.append(h.orderButton("Add to cart","Add "+d.name+" from comparison",()=>{el("comparisonDialog").close();return h.editCart({mode:"add",dish_id:d.id,quantity:1},"Add "+d.name)},quantity>=99,"market-add"));actions.append(cell)}
      body.append(actions);table.append(caption,head,body);wrap.append(table);el("comparisonContent").append(wrap);if(data)render();
    }catch(error){if(session===epoch&&ticket===compareVersion){el("comparisonContent").replaceChildren();el("comparisonError").textContent=error.message;el("retryComparison").hidden=false}}
  }
  async function saveFavourite(kind,item){
    if(favouriteBusy)return;if(!h.hasToken()){h.showAccount("demo");return}
    const session=epoch,next=!saved[kind].includes(item.id);favouriteBusy=true;favouriteRevision++;
    document.querySelectorAll(".favourite-button").forEach(button=>button.disabled=true);
    try{
      const result=await h.api("/api/favourites",{kind,item_id:item.id,saved:next},"PUT");if(session!==epoch)return;
      saved=result.favourites;favouriteRevision++;
      if(!next)favouriteItems=favouriteItems.filter(entry=>!(entry.kind===kind&&entry.id===item.id));
      el("catalogNotice").hidden=false;el("catalogNotice").textContent=next?item.name+" saved to your favourites.":item.name+" removed from your favourites.";
      if(data)render();if(el("favouritesDialog").open)renderFavourites();
      const detail=[...(data?.dishes||[]),...(data?.sections||[]).flatMap(s=>s.dishes)].find(d=>d.id===el("dishDialog").dataset.dish);if(el("dishDialog").open&&detail)showDish(detail);
    }catch(error){if(session===epoch){el("favouritesError").textContent=el("dishError").textContent=error.message;el("catalogNotice").hidden=false;el("catalogNotice").textContent=error.message}}
    finally{if(session===epoch){favouriteBusy=false;document.querySelectorAll(".favourite-button").forEach(button=>button.disabled=false)}}
  }
  async function openRestaurant(id,dishId=null){
    const session=epoch;hideSearch();selected={id};menuGroup="All dishes";el("menuQuery").value="";route(id);await withTransition(()=>load());if(session!==epoch)return;showResults();
    const dish=data?.dishes.find(d=>d.id===dishId);if(dish)showDish(dish);
  }
  function askDishButton(d,compact=false){
    const button=h.node("button",compact?"Ask Genie":"Ask Genie about this dish","ask-context-btn");button.type="button";
    button.setAttribute("aria-label","Ask Genie about this dish: "+d.name);
    button.onclick=()=>{el("dishDialog").close();return h.askAbout?.("dish",d)};
    return button;
  }
  function clearOptionalFilter(key){
    if(key==="all_optional"){clearFilters();return load()}
    if(key==="query")el("catalogQuery").value="";
    else if(key==="cuisine"){category="";renderCategories()}
    else if(key==="max_price"){el("catalogPrice").value="";el("customPrice").value=""}
    else if(key==="max_eta_minutes"){el("catalogEta").value="";el("customEta").value=""}
    else if(key==="min_rating"){el("catalogRating").value="";el("customRating").value=""}
    else if(key==="diet"){advanced.diet="";el("customDiet").value=""}
    else if(key==="min_spice"){advanced.min_spice="";el("customMinSpice").value=""}
    else if(key==="max_spice"){advanced.max_spice="";el("customMaxSpice").value=""}
    else if(key==="allergens"){advanced.allergens=[];el("filterAllergens").querySelectorAll("input").forEach(input=>input.checked=false)}
    filterLabels();return load();
  }
  function renderEmptyState(root,empty,isMenu){
    root.replaceChildren();root.hidden=!empty;
    if(!empty)return;
    root.append(h.node("h3",empty.summary,"empty-state-title"));
    if(empty.reasons?.length){
      const list=h.node("ul",undefined,"empty-state-reasons");
      for(const r of empty.reasons)list.append(h.node("li",r.label));
      root.append(list);
    }
    if(empty.combined&&!(empty.adjustments?.length===1&&empty.adjustments[0].filter==="all_optional"))root.append(h.node("p","Multiple active filters and food rules combine to leave zero matches. Adjust optional filters explicitly or ask Genie.","empty-state-note"));
    if(empty.request_limit_note)root.append(h.node("p",empty.request_limit_note,"empty-state-limit-note"));
    const actions=h.node("div",undefined,"empty-state-actions");
    for(const adj of empty.adjustments||[]){
      const btn=h.node("button",adj.label+" ("+adj.matching_count+")","quiet");btn.type="button";
      btn.setAttribute("aria-label",adj.label+" ("+adj.matching_count+" matching dishes)");
      btn.onclick=()=>clearOptionalFilter(adj.filter);
      actions.append(btn);
    }
    if(empty.adjustments?.length>1){
      const reset=h.node("button","Reset optional browse filters","quiet");reset.type="button";
      reset.onclick=()=>{clearFilters();return load()};
      actions.append(reset);
    }
    const help=h.node("button","Ask Genie for help","ask-context-btn");help.type="button";
    help.onclick=()=>{
      if(isMenu&&data?.restaurant)return h.askAbout?.("restaurant",data.restaurant);
      return h.openAssistant?.();
    };
    actions.append(help);
    root.append(actions);
    if(empty.alternatives?.length){
      const altWrap=h.node("div",undefined,"empty-alternatives");
      altWrap.append(h.node("h4","Eligible alternatives in "+data.city));
      const grid=h.node("div",undefined,"catalog-dishes empty-alt-grid");
      renderDishes(grid,empty.alternatives);
      altWrap.append(grid);
      root.append(altWrap);
    }
  }
  function showDish(d){
    el("dishDialog").dataset.dish=d.id;el("detailName").textContent=d.name;el("dishError").textContent="";
    el("detailImage").replaceChildren(art(d.cuisine,"food-photo",d.name));const body=el("detailBody");body.replaceChildren();
    const details=h.node("div",undefined,"detail-facts");details.append(h.node("strong",h.money(d.price)),h.node("span","★ "+d.rating.toFixed(1)+" · "+d.eta_minutes+" min ETA"));
    body.append(h.node("p",d.restaurant_name,"detail-restaurant"),details);
    if(d.prep_minutes!=null){
      const travel=Math.max(0,d.eta_minutes-d.prep_minutes);
      body.append(h.node("p","ETA breakdown: Prep "+d.prep_minutes+" min + Travel "+travel+" min (simulated 25 km/h straight-line).","eta-breakdown"));
    }
    const baseName=String(d.name||"").split(" (")[0].trim().toLowerCase();
    const pool=[...(data?.dishes||[]),...(data?.sections||[]).flatMap(s=>s.dishes)];
    const variants=[];const seenIds=new Set();
    for(const item of pool){
      if(seenIds.has(item.id))continue;
      if(item.restaurant_id===d.restaurant_id&&String(item.name||"").split(" (")[0].trim().toLowerCase()===baseName){
        seenIds.add(item.id);variants.push(item);
      }
    }
    if(variants.length>1){
      variants.sort((a,b)=>a.price-b.price);
      const wrap=h.node("div",undefined,"variant-pills");wrap.setAttribute("role","group");wrap.setAttribute("aria-label","Choose portion variant");
      for(const v of variants){
        const match=String(v.name).match(/\(([^)]+)\)/);
        const label=(match?match[1]:"Regular")+" · "+h.money(v.price);
        const pill=h.node("button",label,"variant-pill");pill.type="button";
        pill.setAttribute("aria-pressed",String(v.id===d.id));
        pill.onclick=()=>showDish(v);wrap.append(pill);
      }
      body.append(wrap);
    }
    body.append(h.node("p",({veg:"Vegetarian",egg:"Contains egg",nonveg:"Non-vegetarian"})[d.veg_type]+(d.jain_friendly?" · Jain-friendly":"")),h.node("p","Spice "+d.spice_level+" / 5"),h.node("p",d.allergens.length?"Contains: "+d.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"No listed allergens"));
    const reasons=data?.recommendation_reasons?.[d.id];if(reasons?.length){const list=h.node("ul");for(const reason of reasons)list.append(h.node("li",reason));body.append(list)}
    const actions=h.node("div",undefined,"detail-actions");actions.append(h.orderButton("Add to cart","Add "+d.name+" from details",()=>{el("dishDialog").close();return h.editCart({mode:"add",dish_id:d.id,quantity:1},"Add "+d.name)},false,"market-add"),heart("dish",d));
    const secondary=h.node("div",undefined,"detail-secondary-actions");secondary.append(comparisonToggle(d),askDishButton(d,false));
    body.append(actions,secondary);
    if(!el("dishDialog").open)el("dishDialog").showModal();
  }
  function renderFavourites(){
    const root=el("favouritesList");root.replaceChildren();
    if(!favouriteItems.length){root.append(h.node("p","Nothing saved yet. Use the heart on a dish or restaurant to keep it here.","catalog-status"));return}
    for(const item of favouriteItems){
      const row=h.node("article",undefined,"saved-item"),text=h.node("div"),open=h.node("button",item.name,"saved-open");open.type="button";open.disabled=!item.available;
      open.onclick=()=>{el("favouritesDialog").close();clearFilters();return openRestaurant(item.restaurant_id,item.kind==="dish"?item.id:null)};
      text.append(h.node("small",item.kind==="dish"?"Dish":"Restaurant"),open,h.node("p",(item.kind==="dish"?item.restaurant_name+" · ":"")+item.city+" · "+item.cuisine));
      if(!item.available)text.append(h.node("p",item.reason,"saved-unavailable"));row.append(text,heart(item.kind,item));root.append(row);
    }
  }
  async function openFavourites(){
    if(!h.hasToken()){h.showAccount("demo");return}
    hideSearch();el("moreMenu").open=false;if(!el("favouritesDialog").open)el("favouritesDialog").showModal();el("favouritesError").textContent="";el("favouritesList").replaceChildren(h.node("p","Loading your favourites…"));el("refreshFavourites").disabled=true;
    const session=epoch;
    try{const result=await h.api("/api/favourites");if(session!==epoch)return;saved=result.favourites;favouriteItems=result.items;renderFavourites();if(data)render()}
    catch(error){if(session===epoch){el("favouritesList").replaceChildren();el("favouritesError").textContent=error.message}}
    finally{if(session===epoch)el("refreshFavourites").disabled=false}
  }
  function hideSearch(){
    if(typeof clearTimeout==="function")clearTimeout(suggestionTimer);suggestionVersion++;activeSuggestion=-1;suggestionButtons=[];
    el("searchPanel").hidden=true;el("catalogQuery").setAttribute("aria-expanded","false");el("catalogQuery").setAttribute("aria-activedescendant","");
  }
  function scheduleSearch(){hideSearch();if(typeof setTimeout==="function")suggestionTimer=setTimeout(searchSuggestions,250);else return searchSuggestions()}
  function positionSearch(){
    const rect=el("catalogSearch").getBoundingClientRect(),width=globalThis.innerWidth||1024,height=globalThis.innerHeight||768;
    const below=height-rect.bottom-12,above=below<180&&rect.top>below,maxHeight=Math.max(100,Math.min(420,above?rect.top-12:below));
    Object.assign(el("searchPanel").style,{left:Math.max(12,Math.min(rect.left,width-Math.min(rect.width,width-24)-12))+"px",top:(above?Math.max(8,rect.top-maxHeight-8):rect.bottom+8)+"px",width:Math.min(rect.width,width-24)+"px",maxHeight:maxHeight+"px"});
  }
  function searchOption(title,subtitle,action){
    const button=h.node("button",undefined,"search-option");button.type="button";button.id="suggestion-"+suggestionButtons.length;button.tabIndex=-1;button.setAttribute("role","option");button.setAttribute("aria-selected","false");button.append(h.node("strong",title),h.node("small",subtitle));button.onclick=action;suggestionButtons.push(button);el("suggestionList").append(button);
  }
  async function rememberSearch(query,session=epoch){
    if(!query?.trim()||session!==epoch||!h.hasToken())return;
    try{await h.api("/api/search/recent",{query:query.trim().slice(0,100)},"POST")}catch(error){if(session===epoch){el("catalogNotice").hidden=false;el("catalogNotice").textContent="Search completed, but recent searches could not be saved. "+error.message}}
  }
  async function searchSuggestions(){
    if(!h.hasToken())return;
    const ticket=++suggestionVersion,session=epoch,queryText=(el("catalogQuery").value||"").trim();activeSuggestion=-1;suggestionButtons=[];el("suggestionList").replaceChildren();
    el("catalogQuery").setAttribute("aria-expanded","true");el("catalogQuery").setAttribute("aria-activedescendant","");el("searchPanel").hidden=false;positionSearch();el("clearRecents").hidden=!!queryText;el("searchPanelTitle").textContent=queryText?"Restaurants and dishes":"Recent searches";el("searchStatus").textContent=queryText?"Searching your eligible menus…":"Loading recent searches…";
    try{
      if(!queryText){
        const result=await h.api("/api/search/recent");if(ticket!==suggestionVersion||session!==epoch)return;
        for(const recent of result.queries)searchOption(recent,"Recent search",async()=>{el("catalogQuery").value=recent;await submitSearch()});
        el("searchStatus").textContent=result.queries.length?"":"Your completed searches will appear here.";
      }else if(queryText.length<2)el("searchStatus").textContent="Type at least two characters, or press Enter to search.";
      else{
        const params=new URLSearchParams(query());params.delete("restaurant_id");params.set("query",queryText);
        const result=await h.api("/api/search/suggestions?"+params);if(ticket!==suggestionVersion||session!==epoch)return;
        for(const r of result.restaurants)searchOption(r.name,"Restaurant · "+r.cuisine,async()=>{await openRestaurant(r.id);await rememberSearch(queryText,session)});
        for(const d of result.dishes)searchOption(d.name,"Dish · "+d.restaurant_name+" · "+h.money(d.price)+" · "+d.eta_minutes+" min",async()=>{await openRestaurant(d.restaurant_id,d.id);await rememberSearch(queryText,session)});
        el("searchStatus").textContent=suggestionButtons.length?"":"No suggestions match your food rules. You can still search all results.";
      }
    }catch(error){if(ticket===suggestionVersion&&session===epoch)el("searchStatus").textContent="Suggestions unavailable. You can still search. "+error.message}
  }
  async function submitSearch(){const term=(el("catalogQuery").value||"").trim(),session=epoch;hideSearch();selected=null;route(null);await load();if(session!==epoch)return;showResults();if(data)await rememberSearch(term,session)}
  const dishImages={
    "aloo paratha":"aloo-paratha","bhel puri":"bhel-puri","butter chicken":"butter-chicken",
    "chettinad chicken":"chettinad-chicken","chicken kathi roll":"chicken-kathi-roll","chilli paneer":"chilli-paneer",
    "chocolate brownie":"chocolate-brownie","chole bhature":"chole-bhature","crab masala":"crab-masala",
    "dabeli":"dabeli","dal makhani":"dal-makhani","egg biryani":"egg-biryani",
    "egg fried rice":"egg-fried-rice","fish fry":"fish-fry","fruit custard":"fruit-custard",
    "grilled chicken bowl":"grilled-chicken-bowl","gulab jamun":"gulab-jamun","hyderabadi chicken biryani":"hyderabadi-chicken-biryani",
    "idli sambar":"idli-sambar","jeera rice":"jeera-rice","kadai paneer":"kadai-paneer",
    "kung pao chicken":"kung-pao-chicken","lemon rice":"lemon-rice","masala dosa":"masala-dosa",
    "medu vada":"medu-vada","millet khichdi":"millet-khichdi","mutton biryani":"mutton-biryani",
    "mysore masala dosa":"mysore-masala-dosa","paneer biryani":"paneer-biryani","paneer butter masala":"paneer-butter-masala",
    "paneer tikka salad":"paneer-tikka-salad","pani puri":"pani-puri","pav bhaji":"pav-bhaji",
    "peanut chikki":"peanut-chikki","prawn curry":"prawn-curry","quinoa salad":"quinoa-salad",
    "rasmalai":"rasmalai","rava upma":"rava-upma","rogan josh":"rogan-josh",
    "schezwan fried rice":"schezwan-fried-rice","sprouts chaat":"sprouts-chaat","vada pav":"vada-pav",
    "veg dum biryani":"veg-dum-biryani","veg hakka noodles":"veg-hakka-noodles","veg manchurian":"veg-manchurian",
    "veg thali":"veg-thali"
  };
  const cuisineImages={
    "Biryani":"veg-dum-biryani","South Indian":"masala-dosa","North Indian":"paneer-butter-masala",
    "Chinese":"veg-hakka-noodles","Healthy":"quinoa-salad","Desserts":"gulab-jamun",
    "Street Food":"cat-street-food","Seafood":"prawn-curry"
  };
  const categories=[["All food","","cat-all-food"],["Biryani","Biryani","veg-dum-biryani"],["South Indian","South Indian","masala-dosa"],["North Indian","North Indian","paneer-butter-masala"],["Chinese","Chinese","veg-hakka-noodles"],["Healthy","Healthy","quinoa-salad"],["Desserts","Desserts","gulab-jamun"],["Street Food","Street Food","cat-street-food"]];
  let advanced={diet:"",veg_type:"",min_spice:"",max_spice:"",allergens:[]};
  const filterFields=[["customPrice","catalogPrice","max_price",0,100000],["customEta","catalogEta","max_eta_minutes",1,1440],["customRating","catalogRating","min_rating",0,5]];
  function withTransition(fn){
    if(typeof document?.startViewTransition==="function"&&globalThis.matchMedia?.("(prefers-reduced-motion: no-preference)")?.matches){
      return document.startViewTransition(fn);
    }
    return fn();
  }
  const quickPillDefs=[
    {id:"veg",label:"Pure Veg",isOn:()=>advanced.diet==="veg",toggle:()=>{advanced.diet=advanced.diet==="veg"?"":"veg";if(advanced.diet==="veg")advanced.veg_type=""}},
    {id:"nonveg",label:"Non-veg",isOn:()=>advanced.veg_type==="nonveg",toggle:()=>{advanced.veg_type=advanced.veg_type==="nonveg"?"":"nonveg";if(advanced.veg_type==="nonveg")advanced.diet=""}},
    {id:"jain",label:"Jain",isOn:()=>advanced.diet==="jain",toggle:()=>{advanced.diet=advanced.diet==="jain"?"":"jain"}},
    {id:"fast",label:"Fast ≤ 25 min",isOn:()=>el("catalogEta").value==="25",toggle:()=>{const sel=el("catalogEta");if(sel.value==="25"){sel.value="";return}if(![...sel.querySelectorAll("option")].some(o=>o.value==="25")){const opt=h.node("option","Within 25 min");opt.value="25";opt.dataset.custom="true";sel.append(opt)}sel.value="25"}},
    {id:"cheap",label:"Under ₹150",isOn:()=>el("catalogPrice").value==="150",toggle:()=>{el("catalogPrice").value=el("catalogPrice").value==="150"?"":"150"}},
    {id:"top",label:"4.5+ Rated",isOn:()=>el("catalogRating").value==="4.5",toggle:()=>{el("catalogRating").value=el("catalogRating").value==="4.5"?"":"4.5"}},
    {id:"spicy",label:"Spicy 4+",isOn:()=>advanced.min_spice==="4",toggle:()=>{advanced.min_spice=advanced.min_spice==="4"?"":"4"}},
    {id:"peanut",label:"No Peanuts",isOn:()=>advanced.allergens.includes("peanut"),toggle:()=>{advanced.allergens=advanced.allergens.includes("peanut")?advanced.allergens.filter(a=>a!=="peanut"):[...advanced.allergens,"peanut"]}},
  ];
  function renderQuickPills(){
    const root=el("quickPills");if(!root)return;
    root.replaceChildren();
    for(const def of quickPillDefs){
      const btn=h.node("button",def.label,"quick-pill");btn.type="button";
      btn.setAttribute("aria-pressed",String(def.isOn()));
      btn.onclick=()=>{def.toggle();filterLabels();renderQuickPills();return load()};
      root.append(btn);
    }
  }
  function filterLabels(){
    const labels=[];
    if(el("catalogPrice").value)labels.push("Dish ≤ "+h.money(el("catalogPrice").value));
    if(el("catalogEta").value)labels.push("ETA ≤ "+el("catalogEta").value+" min");
    if(el("catalogRating").value)labels.push("Rating ≥ "+el("catalogRating").value);
    if(advanced.diet)labels.push(({veg:"Vegetarian",nonveg:"Any diet (saved rules apply)",jain:"Jain",eggetarian:"Eggetarian"})[advanced.diet]);
    if(advanced.veg_type)labels.push(({veg:"Veg dishes",egg:"Contains egg",nonveg:"Non-veg (saved rules apply)"})[advanced.veg_type]);
    if(advanced.min_spice||advanced.max_spice)labels.push("Spice "+(advanced.min_spice||1)+"–"+(advanced.max_spice||5));
    for(const a of advanced.allergens)labels.push("Exclude "+a.replaceAll("_"," "));
    el("filterTags").replaceChildren(...labels.map(label=>h.node("span",label,"filter-tag")));
    el("filterCount").textContent=labels.length?"Customize filters · "+labels.length:"Customize filters";
    renderQuickPills();
  }
  function openFilters(){
    for(const [custom,quick] of filterFields)el(custom).value=el(quick).value||"";
    el("customDiet").value=advanced.diet;el("customMinSpice").value=advanced.min_spice;el("customMaxSpice").value=advanced.max_spice;
    el("filterAllergens").querySelectorAll("input").forEach(input=>input.checked=advanced.allergens.includes(input.value));
    el("filterError").textContent="";if(!el("filterDialog").open)el("filterDialog").showModal();
  }
  function clearFilters(){
    category="";advanced={diet:"",veg_type:"",min_spice:"",max_spice:"",allergens:[]};
    for(const id of ["catalogQuery","catalogPrice","catalogEta","catalogRating"])el(id).value="";
    for(const id of ["customPrice","customEta","customRating","customDiet","customMinSpice","customMaxSpice"])el(id).value="";
    el("filterAllergens").querySelectorAll("input").forEach(input=>input.checked=false);
    el("catalogSort").value="recommended";renderCategories();filterLabels();
  }
  async function applyFilters(event){
    event.preventDefault();el("filterError").textContent="";
    const values=filterFields.map(([id,,key,min,max])=>({id,key,value:el(id).value||"",min,max}));
    values.push({id:"customMinSpice",key:"min_spice",value:el("customMinSpice").value||"",min:1,max:5},{id:"customMaxSpice",key:"max_spice",value:el("customMaxSpice").value||"",min:1,max:5});
    for(const field of values){if(field.value!==""&&(!Number.isFinite(Number(field.value))||Number(field.value)<field.min||Number(field.value)>field.max||(field.key!=="min_rating"&&!Number.isInteger(Number(field.value))))){el("filterError").textContent="Enter valid prices, minutes, ratings and spice levels.";el(field.id).focus();return}}
    const low=el("customMinSpice").value||"",high=el("customMaxSpice").value||"";
    if(low&&high&&Number(low)>Number(high)){el("filterError").textContent="Minimum spice cannot exceed maximum spice.";el("customMinSpice").focus();return}
    for(const [custom,quick,key] of filterFields){
      const value=el(custom).value||"",select=el(quick);
      for(const option of select.querySelectorAll("option"))if(option.dataset.custom)option.remove();
      if(value&&![...select.querySelectorAll("option")].some(option=>option.value===value)){
        const label=key==="max_price"?"Up to "+h.money(value):key==="max_eta_minutes"?"Within "+value+" min":value+" and above";
        const option=h.node("option",label);option.value=value;option.dataset.custom="true";select.append(option);
      }
      select.value=value;
    }
    advanced={diet:el("customDiet").value||"",min_spice:low,max_spice:high,allergens:[...el("filterAllergens").querySelectorAll("input:checked")].map(input=>input.value)};
    filterLabels();el("filterDialog").close();await load();
  }
  function dishSlug(name){
    if(!name)return null;
    const base=String(name).split(" (")[0].trim().toLowerCase().replace(/\s+/g," ");
    return dishImages[base]||null;
  }
  function makeImage(slug,altText){
    const img=h.node("img");img.setAttribute("src","/static/assets/dishes/"+slug+".webp");
    img.setAttribute("alt",altText||"Illustrative dish");img.setAttribute("loading","lazy");
    img.setAttribute("decoding","async");img.setAttribute("width","480");img.setAttribute("height","480");
    img.className="dish-img";return img;
  }
  function placeholderArt(){
    const box=h.node("div",undefined,"food-placeholder");box.setAttribute("aria-hidden","true");
    box.append(h.node("span","Illustrative preview unavailable"));return box;
  }
  function art(cuisine,cls="food-photo",name="",fallbackSlug=null){
    const photo=h.node("div",undefined,cls);
    const slug=name?dishSlug(name):(fallbackSlug||cuisineImages[cuisine]||null);
    if(slug)photo.append(makeImage(slug,name||cuisine||"Illustrative dish"));
    else photo.append(placeholderArt());
    if(cls==="food-photo"&&slug)photo.append(h.node("span","Illustrative","illustrative-badge"));
    return photo;
  }
  const collectionDefs=[
    {title:"Jain-friendly",sub:"Pure veg Jain picks",slug:"veg-thali",apply:()=>{clearFilters();advanced.diet="jain";filterLabels()}},
    {title:"Under ₹150",sub:"Everyday pocket meals",slug:"dabeli",apply:()=>{clearFilters();el("catalogPrice").value="150";filterLabels()}},
    {title:"Spicy lovers",sub:"Heat level 4–5",slug:"chettinad-chicken",apply:()=>{clearFilters();advanced.min_spice="4";filterLabels()}},
    {title:"Sweet treats",sub:"Desserts to finish",slug:"rasmalai",apply:()=>{clearFilters();category="Desserts";renderCategories();filterLabels()}},
  ];
  function renderCollections(){
    const root=el("catalogCollections");if(!root)return;
    root.replaceChildren();
    for(const col of collectionDefs){
      const card=h.node("button",undefined,"collection-card");card.type="button";
      const img=makeImage(col.slug,col.title);
      const txt=h.node("span");txt.append(h.node("strong",col.title),h.node("small",col.sub));
      card.append(img,txt);
      card.onclick=async()=>{selected=null;route(null);col.apply();await load();showResults()};
      root.append(card);
    }
  }
  function mountCarousel(root,label){
    if(typeof globalThis.EmblaCarousel!=="function"||!root||!root.children?.length)return;
    const parent=root.parentElement||root.parentNode||root.parent;
    if(root.dataset?.carouselMounted==="true"||parent?.className?.includes("embla"))return;
    root.dataset.carouselMounted="true";
    const wrap=h.node("div",undefined,"carousel-wrap"),viewport=h.node("div",undefined,"embla");
    root.className=(root.className||"")+" embla__container";
    const prev=h.node("button","‹","carousel-nav prev"),next=h.node("button","›","carousel-nav next");
    prev.type=next.type="button";prev.setAttribute("aria-label","Scroll "+label+" left");next.setAttribute("aria-label","Scroll "+label+" right");
    // Swap DOM cleanly only in real browsers where insertBefore exists.
    if(typeof root.parentNode?.insertBefore==="function"){
      root.parentNode.insertBefore(wrap,root);viewport.append(root);wrap.append(prev,viewport,next);
      const embla=globalThis.EmblaCarousel(viewport,{align:"start",containScroll:"trimSnaps",dragFree:true});
      const sync=()=>{prev.disabled=!embla.canScrollPrev();next.disabled=!embla.canScrollNext()};
      prev.onclick=()=>embla.scrollPrev();next.onclick=()=>embla.scrollNext();
      embla.on("select",sync);embla.on("reInit",sync);sync();
    }
  }
  function renderSkeletons(target,count=6){
    if(!target)return;
    const grid=h.node("div",undefined,"skeleton-grid");grid.setAttribute("aria-hidden","true");
    for(let i=0;i<count;i++){
      const card=h.node("div",undefined,"skeleton-card");
      card.append(h.node("div",undefined,"skeleton-block sk-img"),h.node("div",undefined,"skeleton-block sk-line"),h.node("div",undefined,"skeleton-block sk-line short"),h.node("div",undefined,"skeleton-block sk-line tiny"));
      grid.append(card);
    }
    target.replaceChildren(grid);
  }
  function renderCategories(){
    el("catalogCategories").replaceChildren();
    for(const [label,value,slug] of categories){
      const button=h.node("button",undefined,"category-button"),image=h.node("span",undefined,"category-art");
      image.append(makeImage(slug,label));image.setAttribute("aria-hidden","true");
      button.type="button";button.setAttribute("aria-pressed",String(category===value));button.append(image,h.node("span",label));
      button.onclick=async()=>{category=value;selected=null;el("catalogQuery").value="";renderCategories();await load();showResults()};
      el("catalogCategories").append(button);
    }
    mountCarousel(el("catalogCategories"),"cuisines");
  }
  function query(){
    const params=new URLSearchParams({limit:"20"});
    const value=el("catalogQuery").value?.trim();if(value&&!selected)params.set("query",value);
    if(category&&!selected)params.set("cuisine",category);
    for(const [id,key] of [["catalogPrice","max_price"],["catalogEta","max_eta_minutes"],["catalogRating","min_rating"]])if(el(id).value)params.set(key,el(id).value);
    for(const key of ["diet","veg_type","min_spice","max_spice"])if(advanced[key])params.set(key,advanced[key]);
    if(advanced.allergens.length)params.set("allergens",advanced.allergens.join(","));
    if(selected)params.set("restaurant_id",selected.id);
    return params.toString();
  }
  function sorted(items){
    const mode=el("catalogSort").value;
    return [...items].sort((a,b)=>mode==="fastest"?a.eta_minutes-b.eta_minutes:mode==="price"?(a.min_price??a.price)-(b.min_price??b.price):mode==="rating"?b.rating-a.rating:0);
  }
  function renderDishes(root,dishes){
    root.replaceChildren();
    for(const d of sorted(dishes)){
      const card=h.node("article",undefined,"market-dish"),body=h.node("div",undefined,"market-dish-body"),meta=h.node("div",undefined,"market-dish-meta");
      const dietBadge=h.node("span",undefined,"fssai-badge "+(d.veg_type==="veg"?"":d.veg_type+"-diet"));
      const fbox=h.node("span",undefined,"fssai-box");fbox.setAttribute("aria-hidden","true");fbox.append(h.node("span",undefined,"fssai-dot"));
      dietBadge.append(fbox,h.node("span",d.veg_type==="veg"?"Vegetarian":d.veg_type==="egg"?"Contains egg":"Non-vegetarian"));
      meta.append(dietBadge,h.node("span","★ "+d.rating.toFixed(1),"dish-rating"));
      const heading=h.node("h3"),detail=h.node("button",d.name,"dish-detail-link");detail.type="button";detail.setAttribute("aria-label","View details: "+d.name);detail.onclick=()=>showDish(d);heading.append(detail);
      body.append(meta,heading,h.node("p",d.restaurant_name,"market-restaurant-name"));
      const facts=h.node("div",undefined,"market-dish-facts");facts.append(h.node("strong",h.money(d.price)),h.node("span",d.eta_minutes+" min ETA"));
      const spiceP=h.node("p","Spice "+d.spice_level+" / 5"+(d.jain_friendly?" · Jain-friendly":""),"dish-spice");
      const meter=h.node("span",undefined,"spice-meter");meter.setAttribute("aria-hidden","true");
      for(let s=1;s<=5;s++)meter.append(h.node("span",undefined,"spice-dot"+(s<=d.spice_level?" on":"")));
      spiceP.append(meter);
      body.append(facts,spiceP,h.node("p",d.allergens.length?"Contains: "+d.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"No listed allergens","allergen-detail"));
      const quantity=cart.items.find(i=>i.dish.id===d.id)?.quantity||0;
      const footer=h.node("div",undefined,"market-dish-footer");
      footer.append(h.node("span",quantity?quantity+" in your cart":"Per portion"));
      if(quantity>0){
        const stepper=h.node("div",undefined,"card-stepper");
        const minus=h.orderButton("−","Decrease quantity of "+d.name,()=>h.editCart({dish_id:d.id,quantity:quantity-1,mode:"set"},"Decrease "+d.name));
        const out=h.node("output",String(quantity));out.setAttribute("aria-label","Quantity of "+d.name);
        const plus=h.orderButton("+","Increase quantity of "+d.name,()=>h.editCart({dish_id:d.id,quantity:quantity+1,mode:"set"},"Increase "+d.name),quantity>=99);
        stepper.append(minus,out,plus);footer.append(stepper);
      }else{
        footer.append(h.orderButton("Add to cart","Add "+d.name+" to cart",()=>h.editCart({mode:"add",dish_id:d.id,quantity:1},"Add "+d.name),false,"market-add"));
      }
      body.append(footer);
      const reasons=data.recommendation_reasons?.[d.id];
      if(reasons?.length){const why=h.node("details",undefined,"market-why"),list=h.node("ul");why.append(h.node("summary","Why this dish?"));for(const reason of reasons)list.append(h.node("li",reason));why.append(list);body.append(why)}
      const cardTools=h.node("div",undefined,"card-tools");cardTools.append(comparisonToggle(d),askDishButton(d,true));body.append(cardTools);card.append(art(d.cuisine,"food-photo",d.name),body,heart("dish",d));root.append(card);
    }
  }
  function renderMenu(){
    const groups=["All dishes",...new Set(data.dishes.map(d=>menuFamily(d.name)))];if(!groups.includes(menuGroup))menuGroup="All dishes";
    el("menuGroups").replaceChildren();
    for(const group of groups){const count=group==="All dishes"?data.dishes.length:data.dishes.filter(d=>menuFamily(d.name)===group).length,button=h.node("button",group+" ("+count+")");button.type="button";button.setAttribute("aria-pressed",String(menuGroup===group));button.onclick=()=>{menuGroup=group;renderMenu()};el("menuGroups").append(button)}
    const rawQuery=(el("menuQuery").value||"").trim();
    const words=rawQuery.toLowerCase().split(/\s+/).filter(Boolean);
    const dishes=data.dishes.filter(d=>(menuGroup==="All dishes"||menuFamily(d.name)===menuGroup)&&words.every(word=>d.name.toLowerCase().includes(word)));
    el("menuResultCount").textContent=dishes.length+" of "+data.dishes.length+" eligible dishes";renderDishes(el("menuDishes"),dishes);
    const menuEmptyState=el("menuEmptyState");
    if(data.empty_state){
      el("menuEmpty").hidden=true;
      renderEmptyState(menuEmptyState,data.empty_state,true);
    }else if(!dishes.length&&data.dishes.length){
      menuEmptyState.hidden=false;menuEmptyState.replaceChildren();
      el("menuEmpty").hidden=false;
      const causes=[];if(rawQuery)causes.push("menu search “"+rawQuery+"”");if(menuGroup!=="All dishes")causes.push("section “"+menuGroup+"”");
      menuEmptyState.append(h.node("h3","No dishes match "+(causes.length?causes.join(" and "):"this view")+" inside "+data.dishes.length+" eligible dishes.","empty-state-title"));
      const actions=h.node("div",undefined,"empty-state-actions");
      if(rawQuery){const btn=h.node("button","Clear menu search","quiet");btn.type="button";btn.onclick=()=>{el("menuQuery").value="";renderMenu()};actions.append(btn)}
      if(menuGroup!=="All dishes"){const btn=h.node("button","Show all sections","quiet");btn.type="button";btn.onclick=()=>{menuGroup="All dishes";renderMenu()};actions.append(btn)}
      const ask=h.node("button","Ask Genie about this restaurant","ask-context-btn");ask.type="button";ask.onclick=()=>h.askAbout?.("restaurant",data.restaurant||selected);
      actions.append(ask);menuEmptyState.append(actions);
    }else{
      el("menuEmpty").hidden=!!dishes.length;
      menuEmptyState.hidden=true;menuEmptyState.replaceChildren();
    }
  }
  function render(){
    if(!data)return;
    el("marketplace").dataset.view=selected?"menu":"home";
    el("catalogHome").hidden=!!selected;el("catalogMenu").hidden=!selected;
    el("restaurantSection").hidden=listing!=="restaurants";el("dishSection").hidden=listing!=="dishes";
    el("restaurantTab").setAttribute("aria-pressed",String(listing==="restaurants"));el("dishTab").setAttribute("aria-pressed",String(listing==="dishes"));
    el("catalogRatingLabel").textContent=selected?"Dish rating":"Restaurant rating";
    el("catalogCity").textContent=data.city;
    if(selected){
      const r=data.restaurant||selected;
      el("menuHeading").textContent=r.name;el("menuSubtitle").textContent=r.cuisine+" · "+r.city+" · ★ "+r.rating.toFixed(1);
      if(el("breadcrumbCity"))el("breadcrumbCity").textContent=r.city;
      if(el("breadcrumbRestaurant"))el("breadcrumbRestaurant").textContent=r.name;
      el("restaurantBanner").replaceChildren(data.dishes[0]?.name?art(r.cuisine,"food-photo",data.dishes[0].name):art("","food-photo","",null));el("restaurantSave").replaceChildren(heart("restaurant",r));
      el("restaurantOpen").textContent=r.is_open===true?"Open for orders":r.is_open===false?"Closed for orders":"Availability checked at checkout";el("restaurantOpen").dataset.open=String(r.is_open);
      el("restaurantHours").textContent=r.open_hours?"Listed opening hours: "+r.open_hours+" (IST)":"Opening hours not listed";
      if(r.hours_status){el("restaurantHours").append(h.node("span",r.hours_status,"hours-live-pill"))}
      el("menuPermalink").href="/?restaurant="+encodeURIComponent(r.id);el("restaurantFacts").replaceChildren();
      const rAsk=el("restaurantAskGenie");if(rAsk){rAsk.disabled=false;rAsk.onclick=()=>h.askAbout?.("restaurant",r)}
      if(data.dishes.length){const prices=data.dishes.map(d=>d.price),etas=data.dishes.map(d=>d.eta_minutes);el("restaurantFacts").append(h.node("span","Eligible dishes from "+h.money(Math.min(...prices))),h.node("span","Menu ETAs "+Math.min(...etas)+"–"+Math.max(...etas)+" min"))}
      renderMenu();
      el("catalogStatus").textContent=r.is_open===false?"This restaurant is closed. You can save it for later; ordering is unavailable.":data.dishes.length?"Menu prices and arrival estimates are shown per dish.":"No dishes from this restaurant match the current filters and food rules.";
    }else{
      renderEmptyState(el("homeEmptyState"),data.empty_state||null,false);
      const sections=el("personalSections");sections.replaceChildren();sections.hidden=!data.sections?.length;
      for(const section of data.sections||[]){const block=h.node("section",undefined,"personal-section"),heading=h.node("div",undefined,"market-section-heading"),text=h.node("div"),grid=h.node("div",undefined,"catalog-dishes personal-dishes");text.append(h.node("h2",section.title),h.node("p",section.subtitle));heading.append(text);block.append(heading,grid);renderDishes(grid,section.dishes);sections.append(block);mountCarousel(grid,section.title)}
      el("dishResultCount").textContent=data.dishes.length+" suggestions";renderDishes(el("catalogDishes"),data.dishes);
      el("restaurantResultCount").textContent=data.restaurants.length+" restaurants";el("catalogRestaurants").replaceChildren();
      for(const r of sorted(data.restaurants)){
        const card=h.node("article",undefined,"restaurant-card"),button=h.node("button",undefined,"restaurant-open");button.type="button";button.setAttribute("aria-label","View menu: "+r.name);
        const body=h.node("div",undefined,"restaurant-card-body"),facts=h.node("div",undefined,"restaurant-card-facts");
        facts.append(h.node("span","★ "+r.rating.toFixed(1)),h.node("span","From "+r.eta_minutes+" min"));
        body.append(h.node("h3",r.name),facts,h.node("p",r.cuisine),h.node("p","Eligible dishes from "+h.money(r.min_price)),h.node("span","View menu","view-menu-label"));
        const leadDish=r.matching_dishes?.[0]?.name||"";
        button.append(leadDish?art(r.cuisine,"food-photo",leadDish):art("","food-photo","",null),body);button.onclick=()=>openRestaurant(r.id);card.append(button,heart("restaurant",r));el("catalogRestaurants").append(card);
      }
      el("catalogStatus").textContent=data.restaurants.length?"":"No matches for these filters and food rules. Try another search, reset browse filters, or ask Genie for alternatives.";
    }
  }
  async function load(){
    if(!h.hasToken()){h.showAccount("demo");return}
    compareVersion++;el("comparisonDialog").close();el("personalSections").hidden=true;el("personalSections").replaceChildren();
    el("homeEmptyState").hidden=true;el("homeEmptyState").replaceChildren();el("menuEmptyState").hidden=true;el("menuEmptyState").replaceChildren();
    const ticket=++version,revision=favouriteRevision;data=null;el("marketplace").setAttribute("aria-busy","true");el("catalogSearchButton").disabled=true;el("catalogRetry").hidden=true;
    el("marketplace").dataset.view=selected?"menu":"home";el("catalogHome").hidden=!!selected;el("catalogMenu").hidden=!selected;
    if(selected){for(const id of ["restaurantSave","restaurantBanner","restaurantFacts","menuGroups"])el(id).replaceChildren();el("menuHeading").textContent="Restaurant menu";el("menuSubtitle").textContent="";el("restaurantHours").textContent="";el("restaurantOpen").textContent="Loading menu…";el("menuResultCount").textContent="";el("menuEmpty").hidden=true}
    el("catalogStatus").textContent="Finding food that fits your preferences…";
    for(const id of ["catalogDishes","catalogRestaurants","menuDishes"])el(id).replaceChildren();
    if(!selected)renderSkeletons(el("catalogRestaurants"),6);
    else renderSkeletons(el("menuDishes"),3);
    try{
      const result=await h.api("/api/discovery?"+query());if(ticket!==version)return;
      data=result;if(result.favourites&&revision===favouriteRevision)saved=result.favourites;render();
    }catch(error){if(ticket===version){data=null;el("catalogStatus").textContent=error.message;el("catalogRetry").hidden=false}}
    finally{if(ticket===version){el("marketplace").setAttribute("aria-busy","false");el("catalogSearchButton").disabled=false}}
  }
  function updateCart(value){cart=value;compareVersion++;el("comparisonDialog").close();if(data)render()}
  function updateConstraints(snapshot){
    const key=JSON.stringify(snapshot?.current||{}),changed=key!==policyKey;policyKey=key;
    const p=snapshot?.current;
    const labels=[];
    if(p){labels.push(({veg:"Vegetarian",nonveg:"Non-vegetarian",jain:"Jain",eggetarian:"Eggetarian"})[p.diet]);if(p.excluded?.length)labels.push("Avoid: "+p.excluded.map(a=>a.replaceAll("_"," ")).join(", "));if(p.max_total!=null)labels.push("Cart ≤ "+h.money(p.max_total));if(p.max_eta!=null)labels.push("ETA ≤ "+p.max_eta+" min");if(p.min_spice!=null||p.max_spice!=null)labels.push("Spice "+(p.min_spice??0)+"–"+(p.max_spice??5)+" / 5")}
    el("catalogPolicy").textContent=labels.length?"Current food rules: "+labels.join(" · ")+". Dish-price filters do not set a cart budget.":"Saved dietary restrictions and current request limits apply to every result.";
    if(changed){deliveryChanged();if(data)load()}
  }
  function onResult(result){
    el("catalogNotice").hidden=false;
    el("catalogNotice").textContent=result.action==="preview"?"Your cart is updated. Review it before confirming.":result.action==="placed"?"Your simulated order is placed. Track it from your cart or order history.":result.message;
    if(data)load();
  }
  function reset(){
    clearComparison();el("personalSections").hidden=true;el("personalSections").replaceChildren();
    el("homeEmptyState").hidden=true;el("homeEmptyState").replaceChildren();el("menuEmptyState").hidden=true;el("menuEmptyState").replaceChildren();
    epoch++;favouriteRevision++;saved={restaurant:[],dish:[]};favouriteItems=[];favouriteBusy=false;hideSearch();el("favouritesDialog").close();el("dishDialog").close();
    for(const id of ["favouritesList","suggestionList","detailBody","detailImage","restaurantSave","restaurantBanner","restaurantFacts","menuGroups"])el(id).replaceChildren();
    for(const id of ["menuQuery","restaurantHours","restaurantOpen","favouritesError","dishError"]) {if(id==="menuQuery")el(id).value="";else el(id).textContent=""}
    el("dishDialog").dataset.dish="";el("detailName").textContent="Dish details";el("menuResultCount").textContent="";el("menuPermalink").href="/";el("searchStatus").textContent="";globalThis.history?.replaceState(null,"","/");
    version++;data=null;selected=null;cart={items:[]};policyKey="";listing="restaurants";clearFilters();el("filterDialog").close();el("marketplace").dataset.view="home";
    for(const id of ["catalogDishes","catalogRestaurants","menuDishes"])el(id).replaceChildren();
    el("catalogCity").textContent="your city";el("catalogStatus").textContent="Sign in or start a demo to explore your local menus.";el("catalogNotice").hidden=true;el("catalogRetry").hidden=true;el("marketplace").setAttribute("aria-busy","false");el("catalogSearchButton").disabled=false;
    el("catalogHome").hidden=false;el("catalogMenu").hidden=true;el("dishResultCount").textContent="";el("restaurantResultCount").textContent="";el("menuHeading").textContent="Restaurant menu";el("menuSubtitle").textContent="";
    for(const id of ["catalogQuery","catalogPrice","catalogEta","catalogRating"])el(id).value="";
  }
  function init(hooks){
    h=hooks;renderCategories();renderCollections();renderQuickPills();
    globalThis.addEventListener?.("keydown",event=>{
      const tag=(event.target?.tagName||"").toLowerCase();
      if((event.key==="/"&&!["input","textarea","select"].includes(tag))||((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k")){
        const input=el("catalogQuery");if(input){event.preventDefault();input.focus()}
      }
    });
    el("openComparison").onclick=el("retryComparison").onclick=openComparison;el("clearComparison").onclick=clearComparison;el("closeComparison").onclick=()=>{compareVersion++;el("comparisonDialog").close()};el("comparisonDialog").addEventListener("cancel",()=>compareVersion++);
    const initial=new URLSearchParams(globalThis.location?.search||"").get("restaurant");if(initial)selected={id:initial};
    globalThis.addEventListener?.("popstate",()=>{const id=new URLSearchParams(globalThis.location?.search||"").get("restaurant");selected=id?{id}:null;el("menuQuery").value="";menuGroup="All dishes";hideSearch();if(h.hasToken())load().then(showResults)});
    for(const event of ["scroll","resize"])globalThis.addEventListener?.(event,()=>{if(!el("searchPanel").hidden)hideSearch()});
    el("favouritesButton").onclick=el("favouritesTab").onclick=el("refreshFavourites").onclick=openFavourites;el("closeFavourites").onclick=()=>el("favouritesDialog").close();el("closeDish").onclick=()=>el("dishDialog").close();
    el("menuQuery").oninput=()=>{if(data&&selected)renderMenu()};
    el("catalogQuery").onfocus=scheduleSearch;el("catalogQuery").onclick=()=>{if(el("searchPanel").hidden)return scheduleSearch()};
    el("catalogQuery").onblur=event=>{if(!el("searchPanel").contains(event.relatedTarget))hideSearch()};
    el("searchPanel").onkeydown=event=>{if(event.key==="Escape"){event.preventDefault();el("catalogQuery").focus({preventScroll:true});hideSearch()}};
    el("catalogQuery").oninput=scheduleSearch;
    el("catalogQuery").onkeydown=event=>{
      if(event.key==="Escape"){hideSearch();return}
      if(!el("searchPanel").hidden&&["ArrowDown","ArrowUp"].includes(event.key)&&suggestionButtons.length){event.preventDefault();activeSuggestion=(activeSuggestion+(event.key==="ArrowDown"?1:-1)+suggestionButtons.length)%suggestionButtons.length;suggestionButtons.forEach((button,index)=>button.setAttribute("aria-selected",String(index===activeSuggestion)));el("catalogQuery").setAttribute("aria-activedescendant",suggestionButtons[activeSuggestion].id);suggestionButtons[activeSuggestion].scrollIntoView?.({block:"nearest"})}
      if(event.key==="Enter"&&!el("searchPanel").hidden&&activeSuggestion>=0){event.preventDefault();return suggestionButtons[activeSuggestion].onclick()}
    };
    el("clearRecents").onclick=async()=>{const session=epoch;try{await h.api("/api/search/recent",null,"DELETE");if(session===epoch)await searchSuggestions()}catch(error){if(session===epoch)el("searchStatus").textContent=error.message}};
    for(const name of ["peanut","tree_nut","dairy","gluten","soy","egg","shellfish"]){const label=h.node("label"),input=h.node("input");input.type="checkbox";input.value=name;label.append(input,h.node("span",name.replaceAll("_"," ")));el("filterAllergens").append(label)}
    el("customFilters").onclick=openFilters;el("closeFilters").onclick=()=>el("filterDialog").close();el("customFilterForm").onsubmit=applyFilters;
    el("clearCustomFilters").onclick=()=>{clearFilters();openFilters();return load()};
    el("catalogSearch").onsubmit=async e=>{e.preventDefault();return submitSearch()};
    el("catalogFilters").onsubmit=e=>e.preventDefault();
    for(const id of ["catalogPrice","catalogEta","catalogRating"])el(id).onchange=()=>{filterLabels();return load()};
    el("catalogSort").onchange=render;el("catalogRetry").onclick=()=>load();
    el("restaurantTab").onclick=()=>{listing="restaurants";render()};el("dishTab").onclick=()=>{listing="dishes";render()};
    el("catalogBack").onclick=async()=>{selected=null;route(null);await load();el("catalogHome").scrollIntoView?.({block:"start"})};
    el("catalogReset").onclick=()=>{clearFilters();return load()};
  }
  return {init,load,updateCart,updateConstraints,onResult,reset,deliveryChanged};
})();
