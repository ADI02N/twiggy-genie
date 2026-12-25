const $ = id => document.getElementById(id);
const features=globalThis.TwiggyFeatures;
const catalog=globalThis.TwiggyCatalog;
const addresses=globalThis.TwiggyAddresses;
const maps=globalThis.TwiggyMaps;
let token = sessionStorage.getItem("twiggy_token"), profile = null, mode = "signup", busy = false;
let currentOrder = null, trackingController, mayConfirm = false;
let lastCart = {items:[]}, lastAnalysis = null, lastChoices = [], choiceReplaceId = null, selectedContext = null, contextVersion = 0;
const allergenNames = ["peanut","tree_nut","dairy","gluten","soy","egg","shellfish"];
const mobileLayout=globalThis.matchMedia?.("(max-width: 900px)");
function openAssistant(){
  if(!token){showAccount("demo");return}
  if(!$("assistantDialog").open)$("assistantDialog").showModal();
  $("messageInput").focus({preventScroll:true});
}
$("askGenie").onclick=$("floatingAssistant").onclick=openAssistant;
$("closeAssistant").onclick=()=>$("assistantDialog").close();
$("assistantReview").onclick=()=>{ $("assistantDialog").close();if(mobileLayout?.matches)openMobileCart();else{$("cartPanel").focus({preventScroll:true});$("cartPanel").scrollIntoView?.({block:"nearest"})} };
function openMobileCart(){
  const dialog=$("mobileCartDialog");
  if(!mobileLayout?.matches||dialog.open)return;
  $("assistantDialog").close();
  dialog.append($("cartPanel"));dialog.showModal();
}
$("openMobileCart").onclick=openMobileCart;
$("closeMobileCart").onclick=()=>$("mobileCartDialog").close();
$("mobileCartDialog").addEventListener("close",()=>$("workspace").append($("cartPanel")));
mobileLayout?.addEventListener("change",event=>{if(!event.matches)$("mobileCartDialog").close()});
for (const name of allergenNames) {
  const label = document.createElement("label"), input = document.createElement("input");
  input.type = "checkbox"; input.value = name; label.append(input, name.replace("_"," ")); $("allergens").append(label);
}
function node(tag, text, cls) { const n = document.createElement(tag); if(text!==undefined) n.textContent=text; if(cls)n.className=cls; return n; }
const money = n => "₹"+Number(n).toLocaleString("en-IN");
const allergenText = d => d.allergens.length?"Contains: "+d.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"No listed allergens";
const dietText = d => ({veg:"Vegetarian",egg:"Contains egg",nonveg:"Non-vegetarian"})[d.veg_type]||d.veg_type;
function orderButton(text,label,handler,unavailable=false,cls=""){
  const button=node("button",text,cls);button.type="button";button.setAttribute("aria-label",label);
  button.title=label;button.dataset.orderControl="true";button.dataset.unavailable=String(unavailable);
  button.disabled=busy||unavailable;button.onclick=handler;return button;
}
function setBusy(value){
  busy=value;$("send").disabled=value;
  $("messages").setAttribute("aria-busy",String(value));
  for(const id of ["profileButton","editProfile"])$(id).disabled=value;
  document.querySelectorAll("[data-order-control]").forEach(button=>button.disabled=value||button.dataset.unavailable==="true");
  $("confirm").disabled=value||!mayConfirm||!lastCart.items.length;
}
async function api(path, data, method="GET") {
  const requestToken=token;
  const r=await fetch(path,{method,headers:{"Content-Type":"application/json",...(token?{Authorization:"Bearer "+token}:{})},...(data?{body:JSON.stringify(data)}:{})});
  let result;try{result=await r.json()}catch{throw Error("The server is waking up or restarting. Please try again in a few seconds.")}if(requestToken!==token)throw Error("Your session changed. Please retry in the current account."); if(!r.ok){if(r.status===401&&token)sessionExpired();const error=Error(result.message||"Request failed");error.status=r.status;throw error}return result;
}
function renderContext(ctx){
  selectedContext=ctx||null;
  const bar=$("assistantContext");if(!bar)return;
  bar.replaceChildren();bar.hidden=!selectedContext;
  if(!selectedContext){$("messageInput").placeholder="Try “something spicy under ₹300, in 30 minutes”";return}
  const info=node("div",undefined,"context-chip-info");
  const title=node("div",undefined,"context-chip-title");
  title.append(node("span",selectedContext.kind==="dish"?"Dish context":"Restaurant context","context-kind"),node("strong",selectedContext.name));
  const facts=[];
  if(selectedContext.kind==="dish"){
    if(selectedContext.restaurant_name)facts.push(selectedContext.restaurant_name);
    if(selectedContext.price!=null)facts.push(money(selectedContext.price));
    if(selectedContext.eta_minutes!=null)facts.push(selectedContext.eta_minutes+" min ETA");
    if(selectedContext.spice_level!=null)facts.push("Spice "+selectedContext.spice_level+"/5");
    if(Array.isArray(selectedContext.allergens))facts.push(selectedContext.allergens.length?"Allergens: "+selectedContext.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"No listed allergens");
  }else{
    if(selectedContext.cuisine)facts.push(selectedContext.cuisine);
    if(selectedContext.city)facts.push(selectedContext.city);
    if(selectedContext.rating!=null)facts.push("★ "+selectedContext.rating.toFixed(1));
    if(selectedContext.open_hours)facts.push("Hours: "+selectedContext.open_hours+" IST");
    if(selectedContext.eligible_count!=null)facts.push(selectedContext.eligible_count+" eligible dish"+(selectedContext.eligible_count===1?"":"es"));
  }
  const cartCount=lastCart.items.reduce((a,i)=>a+i.quantity,0);
  if(cartCount)facts.push("Cart: "+cartCount+" item"+(cartCount===1?"":"s")+" ("+money(lastCart.total||0)+")");
  info.append(title);
  if(facts.length)info.append(node("small",facts.join(" · ")));
  if(!selectedContext.eligible&&selectedContext.reason)info.append(node("p",selectedContext.reason,"context-warning"));
  const clear=node("button","Clear context","link");clear.type="button";clear.setAttribute("aria-label","Clear Genie context");
  clear.onclick=clearAssistantContext;
  bar.append(info,clear);
  $("messageInput").placeholder=selectedContext.kind==="dish"?"Ask about price, ETA, spice, allergens, or alternatives…":"Ask about hours, eligible dishes, or alternatives…";
}
async function clearAssistantContext(){
  if(!token){renderContext(null);return}
  const ticket=++contextVersion;
  try{
    const result=await api("/api/assistant/context",{context:null},"POST");
    if(ticket===contextVersion)renderContext(result.context);
  }catch(e){if(ticket===contextVersion)$("agentNotice").hidden=false,$("agentNotice").textContent=e.message}
}
async function askAbout(kind,item){
  if(!token){showAccount("demo");return}
  const ticket=++contextVersion;
  // Open immediately with whitelisted label; server revalidates authoritative facts.
  renderContext({kind,id:item.id,name:item.name,eligible:true});
  openAssistant();
  try{
    const result=await api("/api/assistant/context",{context:{kind,id:item.id}},"POST");
    if(ticket!==contextVersion)return;
    renderContext(result.context);
    if(result.cart_analysis)renderCart(lastCart,result.cart_analysis);
  }catch(e){
    if(ticket!==contextVersion)return;
    renderContext(null);
    $("agentNotice").hidden=false;$("agentNotice").textContent="Could not load context: "+e.message;
  }
}
function sessionExpired(){
  contextVersion++;
  $("mobileCartDialog").close();
  $("assistantDialog").close();catalog?.reset();addresses?.reset();maps?.reset();
  sessionStorage.removeItem("twiggy_token");token=null;profile=null;mayConfirm=false;trackingController?.abort();currentOrder=null;
  features?.reset();renderContext(null);renderConstraints(null);resetJudgeShowcase();$("messages").replaceChildren();$("suggestionChips")?.remove();renderChoices({choices:[]});renderCart({items:[],total:0,eta_minutes:0},null);
  $("tracking").hidden=true;$("tracking").dataset.stage="";$("tracking").dataset.motion="running";$("progress").replaceChildren();$("orderId").textContent="";$("trackingStatus").textContent="";$("trackingDescription").textContent="";if($("safetyReceipt")){$("safetyReceipt").hidden=true;$("safetyReceipt").textContent=""}
  $("cartPanel").dataset.trackingOnly="false";
  $("pauseMotion").textContent="Pause animation";$("pauseMotion").setAttribute("aria-pressed","false");
  $("location").textContent="Choose delivery city";$("dietPill").textContent="Select your diet";$("allergyPill").textContent="Allergens";$("budgetPill").textContent="Budget";
  showAccount("login");$("accountError").textContent="Your session expired. Log in again to restore your account.";
}
function setMode(value) {
  mode=value; $("dialogTitle").textContent=value==="edit"?"Your food preferences":value==="login"?"Welcome back.":"Let's get your order right.";
  $("accountTabs").hidden=value==="edit"; $("credentials").hidden=["demo","edit"].includes(value); $("profileFields").hidden=value==="login";
  for(const id of ["credentials","profileFields"]) {
    $(id).querySelectorAll("input,select").forEach(input=>input.disabled=$(id).hidden);
  }
  $("email").required=$("password").required=!["demo","edit"].includes(value);
  $("accountSubmit").textContent=({signup:"Create account →",login:"Log in →",demo:"Start demo →",edit:"Save preferences →"})[value];
  for(const v of ["signup","login","demo"]) $(v+"Tab").classList.toggle("selected",value===v);
  $("closeDialog").hidden=!token; $("accountError").textContent="";
}
function fillProfile(p){
  for(const field of ["city","diet","address","budget","lat","lng"]) $(field).value=p[field]??"";
  $("allergens").querySelectorAll("input").forEach(x=>x.checked=p.allergens.includes(x.value));
}
function readProfile(){
  return {city:$("city").value,diet:$("diet").value,address:$("address").value,budget:Number($("budget").value),
          allergens:[...$("allergens").querySelectorAll("input:checked")].map(x=>x.value),
          lat:$("lat").value===""?null:Number($("lat").value),lng:$("lng").value===""?null:Number($("lng").value)};
}
async function refresh(){
  profile=await api("/api/profile");
  $("location").textContent=profile.city;
  const dietLabel=({veg:"Vegetarian",nonveg:"Non-vegetarian",jain:"Jain",eggetarian:"Eggetarian"})[profile.diet];
  $("dietPill").textContent=dietLabel;
  $("allergyPill").textContent=profile.allergens.length?"Avoid: "+profile.allergens.join(", ").replaceAll("_"," "):"No saved allergens";
  $("budgetPill").textContent="Budget: "+money(profile.budget);
  // Sync Profile avatar dropdown with current user summary
  const emailVal=($("email")?.value||"").trim()||sessionStorage.getItem("twiggy_email")||"";
  const displayName=emailVal?emailVal.split("@")[0]:"Demo Guest";
  const initial=(displayName[0]||"D").toUpperCase();
  if($("profileAvatarInitial"))$("profileAvatarInitial").textContent=initial;
  if($("profileBadgeInitial"))$("profileBadgeInitial").textContent=initial;
  if($("profileMenuName"))$("profileMenuName").textContent=displayName;
  if($("profileMenuCity"))$("profileMenuCity").textContent=profile.city+(profile.address?" · "+profile.address.slice(0,32):"");
  if($("profileMenuPrefs"))$("profileMenuPrefs").textContent=dietLabel+(profile.allergens.length?" · Avoid "+profile.allergens.map(a=>a.replaceAll("_"," ")).join(", "):" · No saved allergens");
  if(features)features.review(null);
  const [cartRes,agentRes]=await Promise.allSettled([
    api("/api/cart"),
    api("/api/agent/status"),
    features?features.restore():Promise.resolve(),
    catalog?catalog.load():Promise.resolve(),
  ]);
  if(cartRes.status==="fulfilled")renderCart(cartRes.value);
  if(agentRes.status==="fulfilled")renderInterpreter(agentRes.value);
  else $("agentMode").textContent="Interpreter status unavailable";
}
function renderInterpreter(info){
  if(!info)return;
  const provider=info.provider==="groq"?"Groq":info.provider;
  $("agentMode").textContent=info.mode==="llm"?provider+" used":info.mode==="fallback"?"Offline fallback":
    info.configured?provider+" configured":"Offline interpreter";
  $("agentNotice").hidden=info.mode!=="fallback";
  $("agentNotice").textContent=info.mode==="fallback"?
    (info.reason==="http_429"?provider+" is rate limited; using offline mode for this request.":
     info.reason==="http_401"?provider+" authentication failed; using offline mode for this request.":
     info.reason==="missing_api_key"?"Using offline mode. A language model has not been configured.":
     provider+" could not interpret this request; using offline mode."):"";
}
function showAccount(value){setMode(value);if(profile&&value==="edit")fillProfile(profile);if(!$("accountDialog").open)$("accountDialog").showModal();if(value==="demo"||value==="login"||value==="signup")$(value+"Tab")?.focus?.({preventScroll:true});}
if($("heroTryDemo"))$("heroTryDemo").onclick=()=>showAccount("demo");
const judgeState={active:false,a:false,b:false,c:false,d:false,e:false,eClicked:false};
function updateJudgeShowcase(){
  const box=$("judgeShowcase");if(!box)return;
  box.hidden=!judgeState.active;
  const done=["a","b","c","d","e"].filter(k=>judgeState[k]).length;
  if($("judgeProgress"))$("judgeProgress").textContent=done+" / 5";
  for(const [k,id] of [["a","jsStepA"],["b","jsStepB"],["c","jsStepC"],["d","jsStepD"],["e","jsStepE"]]){
    const btn=$(id);if(btn){btn.classList?.toggle("is-done",!!judgeState[k]);btn.setAttribute?.("aria-pressed",String(!!judgeState[k]));}
  }
}
function resetJudgeShowcase(){
  judgeState.active=false;judgeState.a=judgeState.b=judgeState.c=judgeState.d=judgeState.e=judgeState.eClicked=false;
  if($("judgeReceipt")){$("judgeReceipt").hidden=true;$("judgeReceipt").textContent="";}
  updateJudgeShowcase();
}
function evaluateJudgeProgress(result){
  if(!judgeState.active)return;
  if(profile&&profile.diet==="veg"&&profile.allergens?.includes("peanut"))judgeState.a=true;
  if(!result){updateJudgeShowcase();return;}
  const cur=result.constraints?.current||{};
  const items=(result.cart?.items||[]).map(i=>i.dish).concat(result.choices||[]);
  if(["preview","choices","extra_confirmation"].includes(result.action)&&items.some(d=>d.price<=300&&d.eta_minutes<=30&&d.spice_level>=4&&!(d.allergens||[]).includes("peanut")))judgeState.b=true;
  if(result.action==="refuse")judgeState.c=true;
  if(result.action==="clarify"&&/exceed/i.test(result.message||""))judgeState.d=true;
  if(["preview","extra_confirmation"].includes(result.action)&&result.cart?.items?.length){
    if(judgeState.eClicked||(judgeState.c&&judgeState.d))judgeState.e=true;
    const rc=$("judgeReceipt");
    if(rc){
      const all=cur.excluded?.length?"No "+cur.excluded.map(x=>x.replaceAll("_"," ")).join(", "):"Allergens checked";
      rc.textContent=`Live Safety Receipt: Veg ✓ · ${all} ✓ · Total ${money(result.cart.total)}${cur.max_total!=null?" / "+money(cur.max_total):""} · Awaiting explicit yes (not placed)`;
      rc.hidden=false;
    }
  }
  updateJudgeShowcase();
}
if($("closeJudgeShowcase"))$("closeJudgeShowcase").onclick=()=>{judgeState.active=false;updateJudgeShowcase()};
for(const id of ["jsStepB","jsStepC","jsStepD"]){
  if($(id))$(id).onclick=()=>send($(id).dataset.prompt);
}
if($("jsStepE"))$("jsStepE").onclick=()=>{judgeState.eClicked=true;send("something spicy under 300 in 30 minutes")};
if($("judgeDemoBtn"))$("judgeDemoBtn").onclick=async()=>{
  const btn=$("judgeDemoBtn"),prev=btn.textContent;btn.disabled=true;btn.textContent="Starting demo…";
  try{
    const res=await api("/api/eval/token",{city:"Bengaluru",diet:"veg",allergens:["peanut"],budget:500},"POST");
    token=res.token;sessionStorage.setItem("twiggy_token",token);sessionStorage.setItem("twiggy_email","Judge Demo");
    if($("accountDialog")?.open)$("accountDialog").close();
    resetJudgeShowcase();judgeState.active=true;
    await refresh();openAssistant();evaluateJudgeProgress(null);
    bubble("assistant","Judge Showcase ready (Bengaluru · Vegetarian · Exclude Peanut · ₹500). Click each step pill above in order — every check advances only on real server MCP responses, and nothing is placed without your explicit yes.");
  }catch{showAccount("demo")}finally{btn.disabled=false;btn.textContent=prev}
};
if($("genMcpTokenBtn"))$("genMcpTokenBtn").onclick=async()=>{
  const st=$("mcpTokenStatus");if(st)st.textContent="Generating fresh token…";
  try{
    const res=await api("/api/eval/token",{city:"Pune",diet:"veg",allergens:["peanut"],budget:500},"POST");
    if($("mcpConfigBlock"))$("mcpConfigBlock").textContent=JSON.stringify({mcpServers:{"twiggy-genie":{type:"streamable-http",url:location.origin+"/mcp",headers:{Authorization:"Bearer "+res.token}}}},null,2);
    if(st)st.textContent="Fresh test token ready (Pune · Vegetarian · Avoid peanut · ₹500).";
  }catch{if(st)st.textContent="Could not generate token. Check connection and try again."}
};
if($("copyMcpConfigBtn"))$("copyMcpConfigBtn").onclick=async()=>{
  const txt=$("mcpConfigBlock")?.textContent||"";
  try{await navigator.clipboard.writeText(txt);if($("mcpTokenStatus"))$("mcpTokenStatus").textContent="Copied MCP config JSON to clipboard."}
  catch{if($("mcpTokenStatus"))$("mcpTokenStatus").textContent="Select and copy the MCP config JSON below."}
};
if($("checkSystemStatusBtn"))$("checkSystemStatusBtn").onclick=async()=>{
  const btn=$("checkSystemStatusBtn");btn.disabled=true;
  const set=(id,txt)=>{if($(id))$(id).textContent=txt};
  set("stCommerce","Checking…");set("stDatabase","Checking…");set("stAgent",token?"Checking…":"Sign in to check");
  try{
    const hr=await fetch("/health");const hd=hr.ok?await hr.json():null;
    set("stCommerce",hd?.status==="ok"?`OK (${hd.restaurants} rest · ${hd.dishes} dishes)`:"Unavailable");
  }catch{set("stCommerce","Unavailable")}
  try{
    const rr=await fetch("/ready");const rd=await rr.json().catch(()=>null);
    set("stDatabase",rr.ok&&rd?.status==="ready"?`Ready (${rd.db||"db"})`:"Unavailable");
  }catch{set("stDatabase","Unavailable")}
  if(token){
    try{
      const ar=await api("/api/agent/status");
      set("stAgent",ar.configured?`${ar.provider} · ${ar.model} (+ fallback)`:"Deterministic fallback");
    }catch{set("stAgent","Unavailable")}
  }
  btn.disabled=false;
};
for(const v of ["signup","login","demo"]) $(v+"Tab").onclick=()=>setMode(v);
$("closeDialog").onclick=()=>$("accountDialog").close();
$("accountDialog").addEventListener("cancel",e=>{if(!token)e.preventDefault()});
$("profileButton").onclick=$("editProfile").onclick=()=>{closeHeaderMenus();showAccount(token?"edit":"signup")};
function closeHeaderMenus({restoreFocus=false}={}){
  let trigger=null;
  for(const id of ["profileMenu","moreMenu"]){
    const el=$(id);
    if(el?.open){if(restoreFocus&&!trigger)trigger=el.querySelector?.("summary");el.open=false}
  }
  if($("menuBackdrop"))$("menuBackdrop").hidden=true;
  if(trigger)trigger.focus?.();
}
function syncMenuBackdrop(){
  const anyOpen=Boolean($("profileMenu")?.open||$("moreMenu")?.open);
  if($("menuBackdrop"))$("menuBackdrop").hidden=!(anyOpen&&globalThis.matchMedia?.("(max-width: 600px)")?.matches);
}
for(const id of ["profileMenu","moreMenu"]){
  $(id)?.addEventListener?.("toggle",()=>{
    if($(id).open){const other=id==="profileMenu"?"moreMenu":"profileMenu";if($(other))$(other).open=false}
    syncMenuBackdrop();
  });
  $(id)?.addEventListener?.("click",e=>{if(e.target?.closest?.(".menu-item"))closeHeaderMenus()});
  $(id)?.addEventListener?.("keydown",e=>{
    if(!["ArrowDown","ArrowUp","Home","End"].includes(e.key)||!$(id).open)return;
    const items=[...($(id).querySelectorAll?.(".menu-item")||[])].filter(el=>!el.disabled);
    if(!items.length)return;
    e.preventDefault();
    const cur=items.indexOf(globalThis.document?.activeElement);
    const next=e.key==="Home"?0:e.key==="End"?items.length-1:e.key==="ArrowDown"?(cur+1)%items.length:(cur-1+items.length)%items.length;
    items[next]?.focus?.();
  });
}
if($("closeMoreSheet"))$("closeMoreSheet").onclick=()=>closeHeaderMenus({restoreFocus:true});
if($("menuBackdrop"))$("menuBackdrop").onclick=()=>closeHeaderMenus({restoreFocus:true});
globalThis.document?.addEventListener?.("click",e=>{
  const pm=$("profileMenu"),mm=$("moreMenu");
  if(pm?.open&&!pm.contains(e.target))pm.open=false;
  if(mm?.open&&!mm.contains(e.target))mm.open=false;
  syncMenuBackdrop();
});
globalThis.addEventListener?.("keydown",e=>{if(e.key==="Escape")closeHeaderMenus({restoreFocus:true})});
for(const [alias,target] of [["profileOrdersBtn","historyButton"],["profileFavsBtn","favouritesButton"],["profileAddrBtn","addressesButton"]]){
  if($(alias))$(alias).onclick=()=>{closeHeaderMenus();$(target)?.onclick?.()};
}
$("signOut").onclick=async()=>{try{await api("/api/auth/logout",{},"POST");features?.reset();sessionStorage.removeItem("twiggy_token");sessionStorage.removeItem("twiggy_email");location.reload()}catch(e){if(e.status===401){sessionStorage.removeItem("twiggy_token");sessionStorage.removeItem("twiggy_email");location.reload()}else bubble("assistant","Sign out did not complete. Check your connection and try again.")}};
$("accountForm").onsubmit=async e=>{
  e.preventDefault(); $("accountError").textContent=""; $("accountSubmit").disabled=true;
  try {
    if(mode==="edit"){await api("/api/profile",readProfile(),"PUT");mayConfirm=false;catalog?.deliveryChanged(true);renderChoices({choices:[]});}
    else {
      const result= mode==="demo"?await api("/api/eval/token",readProfile(),"POST"):
        await api("/api/auth/"+mode,{email:$("email").value,password:$("password").value,profile:readProfile()},"POST");
      token=result.token;sessionStorage.setItem("twiggy_token",token);
      if(mode!=="demo"&&$("email").value)sessionStorage.setItem("twiggy_email",$("email").value.trim());
      else if(mode==="demo")sessionStorage.removeItem("twiggy_email");
      $("password").value="";
    }
    await refresh();$("accountDialog").close();
  }catch(e){$("accountError").textContent=e.message}
  finally{$("accountSubmit").disabled=false;}
};
function renderCart(cart,analysis=null){
  lastCart=cart;lastAnalysis=analysis;
  catalog?.updateCart(cart,analysis);
  const count=cart.items.reduce((a,i)=>a+i.quantity,0);
  $("cartPanel")?.classList?.toggle?.("is-empty",!cart.items.length);
  if($("heroTryDemo"))$("heroTryDemo").hidden=Boolean(token);
  $("cartItems").replaceChildren();$("cartCount").textContent=count;
  $("mobileCartSummary").textContent="Your meal · "+count+(count===1?" item":" items");
  $("mobileCartTotal").textContent=money(cart.total);
  $("total").textContent=money(cart.total);$("eta").textContent=cart.items.length?cart.eta_minutes+" min":"—";
  if($("billItemTotal"))$("billItemTotal").textContent=money(cart.total);
  const etaNote=$("cartEtaNote");
  if(etaNote){etaNote.hidden=!cart.items.length;etaNote.textContent=analysis?.eta_note||"Longest restaurant estimate (simulated, straight-line travel)."}
  const budgetBar=$("cartBudgetBar");
  if(budgetBar){
    budgetBar.replaceChildren();
    const hasHard=Boolean(analysis?.hard_budget),hasDef=Boolean(analysis?.default_budget);
    budgetBar.hidden=!cart.items.length||(!hasHard&&!hasDef);
    budgetBar.classList.toggle("is-over",Boolean(hasHard&&analysis.hard_budget.over));
    if(!budgetBar.hidden){
      if(hasHard){
        const h=analysis.hard_budget;
        const line=node("p",h.over?"Over hard budget ("+money(h.limit)+") by "+money(h.overage):"Hard budget "+money(h.limit)+": "+money(h.remaining)+" remaining","budget-hard"+(h.over?" is-over":""));
        budgetBar.append(line);
      }
      if(hasDef){
        const d=analysis.default_budget;
        budgetBar.append(node("p","Saved default budget "+money(d.limit)+" (preference): "+(d.over?money(d.overage)+" above preference":money(d.remaining)+" under preference"),"budget-default"));
      }
    }
  }
  const conflictBox=$("cartConflicts");
  if(conflictBox){
    conflictBox.replaceChildren();
    const conflicts=analysis?.conflicts||[];
    conflictBox.hidden=!conflicts.length;
    for(const conflict of conflicts){
      const card=node("div",undefined,"cart-conflict-item");
      card.append(node("p",conflict.message,"cart-conflict-msg"));
      for(const rep of conflict.replacements||[]){
        const label=(conflict.type==="budget"?"Swap "+rep.replace_dish_name+" → ":"Replace with ")+rep.name+" ("+money(rep.price)+", cart "+money(rep.proposed_total)+")";
        card.append(orderButton(label,"Replace "+rep.replace_dish_name+" with "+rep.name,()=>editCart({mode:"replace",dish_id:rep.id,replace_dish_id:rep.replace_dish_id,quantity:rep.quantity},"Replace "+rep.replace_dish_name+" with "+rep.name),false,"cart-replace-btn"));
      }
      if(conflict.type==="budget"&&analysis?.budget_fix){
        const bf=analysis.budget_fix;
        card.append(orderButton("Fit in "+money(bf.target)+": "+bf.label,"Fit cart in "+money(bf.target)+": "+bf.label,()=>editCart({dish_id:bf.dish_id,quantity:bf.to_qty,mode:bf.mode},bf.label),false,"budget-fix-btn"));
      }
      conflictBox.append(card);
    }
  }
  if(!cart.items.length){const empty=node("div",undefined,"empty"),icon=node("div",undefined,"empty-icon");icon.setAttribute("aria-hidden","true");empty.append(icon,node("h3","Your cart is empty"),node("p","Find a dish you love. We’ll keep it here for you."));$("cartItems").append(empty)}
  const byRestaurant=new Map();
  if(analysis?.groups?.length){
    for(const g of analysis.groups){
      const groupItems=g.items.map(id=>cart.items.find(i=>i.dish.id===id)).filter(Boolean);
      if(groupItems.length)byRestaurant.set(g.restaurant_id,{name:g.restaurant_name,subtotal:g.subtotal,eta_minutes:g.eta_minutes,is_open:g.is_open,items:groupItems});
    }
  }
  for(const item of cart.items){
    const rid=item.dish.restaurant_id||item.dish.restaurant_name;
    if(!byRestaurant.has(rid))byRestaurant.set(rid,{name:item.dish.restaurant_name,subtotal:0,eta_minutes:0,is_open:true,items:[]});
    if(!analysis?.groups?.length){
      const g=byRestaurant.get(rid);g.subtotal+=item.subtotal;g.eta_minutes=Math.max(g.eta_minutes,item.dish.eta_minutes);g.items.push(item);
    }
  }
  for(const group of byRestaurant.values()){
    const section=node("section",undefined,"cart-restaurant-group");
    const header=node("div",undefined,"cart-group-header");
    header.append(node("h3",group.name),node("small",money(group.subtotal)+" · Est. "+group.eta_minutes+" min"));
    section.append(header);
    for(const item of group.items){
      const d=item.dish, row=node("div",undefined,"item"), details=node("div",undefined,"cart-item-body"), meta=node("div",undefined,"item-meta");
      details.append(node("h3",d.name),node("small",d.restaurant_name+" · "+d.eta_minutes+" min"),
        node("p",money(d.price)+" each · ★ "+d.rating.toFixed(1)+" · "+dietText(d),"cart-dish-meta"),
        node("p",allergenText(d),"allergen-detail"));
      const controls=node("div",undefined,"qty-controls");
      controls.append(
        orderButton("−","Decrease quantity of "+d.name,()=>editCart({dish_id:d.id,quantity:item.quantity-1,mode:"set"},"Decrease "+d.name)),
        node("output",String(item.quantity),"quantity-value"),
        orderButton("+","Increase quantity of "+d.name,()=>editCart({dish_id:d.id,quantity:item.quantity+1,mode:"set"},"Increase "+d.name),item.quantity>=99));
      controls.querySelector("output").setAttribute("aria-label","Quantity of "+d.name);
      meta.append(controls,node("strong",money(item.subtotal)));details.append(meta);
      details.append(orderButton("Remove","Remove "+d.name,()=>editCart({dish_id:d.id,mode:"remove"},"Remove "+d.name),false,"remove-item"));
      const marker=node("span","●","item-icon "+(d.veg_type==="veg"?"":d.veg_type+"-diet"));marker.setAttribute("aria-hidden","true");
      row.append(marker,details);section.append(row);
    }
    $("cartItems").append(section);
  }
  if(selectedContext)renderContext(selectedContext);
  const pairBox=$("cartPairings");
  if(pairBox){
    pairBox.replaceChildren();
    const pairs=analysis?.pairings||[];
    pairBox.hidden=!cart.items.length||!pairs.length;
    if(!pairBox.hidden){
      pairBox.append(node("h3","Complete your meal"));
      for(const p of pairs){
        const row=node("div",undefined,"cart-pairing-row"),info=node("div",undefined,"cart-pairing-info");
        info.append(node("strong",p.name+" · "+money(p.price)),node("small",p.reason));
        row.append(info,orderButton("+ Add","Add pairing "+p.name,()=>editCart({mode:"add",dish_id:p.id,quantity:1},"Add "+p.name),false,"cart-pairing-add"));
        pairBox.append(row);
      }
    }
  }
  if(analysis?.conflicts?.length)$("cartNote").textContent="Resolve the cart conflict above or adjust your limit in Genie before confirming.";
  else if(cart.items.length&&!mayConfirm)$("cartNote").textContent="Review your meal or ask Genie for a fresh preview before confirming.";
  else if(!cart.items.length)$("cartNote").textContent="Choose a dish to start. Review your meal before confirming.";
  $("confirm").disabled=!mayConfirm||busy||!cart.items.length||(analysis?analysis.valid===false:false);
  const refreshBtn=$("refreshPreview");if(refreshBtn)refreshBtn.hidden=!cart.items.length||mayConfirm||busy||(analysis?analysis.valid===false:false);
  $("cartPanel").dataset.trackingOnly=String(!cart.items.length&&!$("tracking").hidden);
}
function renderChoices(result){
  $("dishChoices")?.remove();lastChoices=result.choices||[];choiceReplaceId=result.choice_replace_id||null;
  if(!lastChoices.length)return;
  const section=node("section",undefined,"dish-choices");section.id="dishChoices";section.setAttribute("aria-label","Matching dish choices");
  section.append(node("h2",choiceReplaceId?"Compare your options":"Choose your dish"),
    node("p",choiceReplaceId?"Choosing another dish replaces the suggestion in your cart.":"Choose a dish to add it. You will review the cart before confirming.","choices-caption"));
  const grid=node("div",undefined,"dish-grid");
  for(const d of lastChoices){
    const selected=d.id===choiceReplaceId,card=node("article",undefined,"dish-card"+(selected?" selected-dish":""));
    const top=node("div",undefined,"dish-topline"),diet=node("div",undefined,"dish-diet "+(d.veg_type==="veg"?"":d.veg_type+"-diet")),marker=node("span","●","diet-marker");
    marker.setAttribute("aria-hidden","true");diet.append(marker,node("span",dietText(d)+(d.jain_friendly?" · Jain-friendly":"")));
    top.append(diet,node("span","★ "+d.rating.toFixed(1)+" / 5","dish-rating"));
    card.append(top,node("h3",d.name),node("p",d.restaurant_name,"dish-restaurant"));
    const facts=node("div",undefined,"dish-facts");
    facts.append(node("strong",money(d.price)),node("span",d.eta_minutes+" min ETA"));
    const cur=result.constraints?.current||{};
    const diffParts=[];
    if(cur.max_total!=null){const rem=cur.max_total-d.price;diffParts.push(rem>=0?`${money(rem)} under budget`:`${money(-rem)} over limit`)}
    if(cur.max_eta!=null){const er=cur.max_eta-d.eta_minutes;diffParts.push(er>0?`${er} min faster`:er===0?"On ETA limit":`${-er} min slower`)}
    diffParts.push(d.jain_friendly?"Jain":({veg:"Veg",egg:"Egg",nonveg:"Non-veg"})[d.veg_type]||"Veg");
    if(cur.excluded?.length){
      const hit=(d.allergens||[]).filter(a=>cur.excluded.includes(a));
      diffParts.push(hit.length?"Contains "+hit.map(a=>a.replaceAll("_"," ")).join(", "):"No listed "+cur.excluded.map(a=>a.replaceAll("_"," ")).join(", "));
    }
    card.append(facts,node("p",diffParts.join(" · "),"dish-diff-line"),node("p","Spice: "+d.spice_level+" / 5","dish-spice"),node("p",allergenText(d),"allergen-detail"),
      orderButton(selected?"In your cart":choiceReplaceId?"Choose instead":"Add to cart",(selected?"In cart: ":choiceReplaceId?"Choose instead: ":"Add to cart: ")+d.name,
        ()=>editCart({dish_id:d.id,mode:"choose"},"Choose "+d.name),selected,"choose-dish"));
    const reasons=result.recommendation_reasons?.[d.id];
    if(reasons?.length){
      const why=node("details",undefined,"dish-why"),list=node("ul");
      why.append(node("summary","Why this dish?"));for(const reason of reasons)list.append(node("li",reason));
      why.append(list,node("p","Based on catalogue labels and your current request. Kitchen cross-contact is not verified."));card.append(why);
    }
    grid.append(card);
  }
  section.append(grid,node("p","Allergen details are from the dataset. Kitchen cross-contact is not verified.","choices-footnote"));
  $("messages").append(section);
}
function renderConstraints(snapshot){
  catalog?.updateConstraints(snapshot);
  $("constraintChips").replaceChildren();
  if(!snapshot){$("constraintSummary").textContent="Current request: sign in to see your food rules";$("constraintNote").textContent="";$("activeConstraints").open=false;return}
  const p=snapshot.current,labels=[({veg:"Vegetarian",nonveg:"Non-vegetarian",jain:"Jain",eggetarian:"Eggetarian"})[p.diet]];
  if(p.excluded?.length)labels.push("Avoid: "+p.excluded.map(a=>a.replaceAll("_"," ")).join(", "));
  if(p.max_total!=null)labels.push("Cart ≤ "+money(p.max_total));
  if(p.max_eta!=null)labels.push("ETA ≤ "+p.max_eta+" min");
  if(p.min_spice!=null||p.max_spice!=null)labels.push("Spice "+(p.min_spice??0)+"–"+(p.max_spice??5)+" / 5");
  $("constraintSummary").textContent="Current request: "+labels.filter(Boolean).join(" · ");
  for(const label of labels.filter(Boolean))$("constraintChips").append(node("span",label,"constraint-chip"));
  $("constraintNote").textContent="Saved default budget: "+money(snapshot.saved.budget)+" (preference). "+(p.max_total!=null?"Your current cart limit is enforced separately.":"No explicit request budget is set.");
}
function renderGroupPlan(plan){
  $("groupPlanCard")?.remove();
  if(!plan||!plan.possible||!Array.isArray(plan.assignments))return;
  const card=node("section",undefined,"group-plan-card");card.id="groupPlanCard";
  card.setAttribute("aria-label","Group Genie meal plan");
  card.append(node("h3","Group Genie plan · "+plan.headcount+" people"));
  const meta=[plan.restaurant_name,money(plan.total)+(plan.budget!=null?" of "+money(plan.budget):"")+" total","Est. "+plan.eta_minutes+" min"];
  card.append(node("p",meta.join(" · "),"group-plan-meta"));
  const list=node("div",undefined,"group-plan-list");
  for(const seat of plan.assignments){
    const row=node("div",undefined,"group-plan-row");
    row.append(node("strong","Person "+seat.seat+" ("+seat.label+"): "+seat.name+" · "+money(seat.price)));
    const aText=seat.allergens?.length?"Listed allergens: "+seat.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"No listed allergens";
    row.append(node("small",(seat.reasons||[]).join(" · ")+" · "+aText));
    list.append(row);
  }
  const actions=node("div",undefined,"group-plan-actions");
  const apply=orderButton("Add group plan to cart","Add Group Genie plan to cart",async()=>{
    if(busy)return;mayConfirm=false;setBusy(true);let replyBubble=null;
    try{
      const result=await api("/api/groups/plan/apply",{},"POST");
      $("groupPlanCard")?.remove();replyBubble=bubble("assistant",result.message).parentElement;applyResult(result);
    }catch(e){replyBubble=bubble("assistant",e.message).parentElement}
    finally{setBusy(false);scroll(replyBubble||false)}
  },false,"primary");
  const dismiss=node("button","Dismiss plan","quiet");dismiss.type="button";dismiss.onclick=()=>card.remove();
  const splitText="Twiggy Genie Group Split — "+plan.restaurant_name+"\n"+plan.assignments.map(s=>"Person "+s.seat+" ("+s.label+"): "+s.name+" — "+money(s.price)).join("\n")+"\nTotal: "+money(plan.total)+" (simulated demo, no real payment)";
  const copyBtn=node("button","Copy split summary","quiet");copyBtn.type="button";
  const splitNote=node("div",undefined,"split-summary-box");splitNote.hidden=true;
  copyBtn.onclick=async()=>{
    try{
      if(!globalThis.navigator?.clipboard?.writeText)throw Error("no clipboard");
      await globalThis.navigator.clipboard.writeText(splitText);
      copyBtn.textContent="Copied!";splitNote.hidden=false;splitNote.textContent="Split summary copied to clipboard (demo — no real payments).";
    }catch{splitNote.hidden=false;splitNote.textContent=splitText}
  };
  actions.append(apply,copyBtn,dismiss);
  card.append(list,node("small","Selected deterministically from one open restaurant. Nothing is added until you approve. Kitchen cross-contact is not verified."),actions,splitNote);
  $("messages").append(card);
}
function renderSuggestionChips(result){
  $("suggestionChips")?.remove();
  const sugg=result?.suggestions||[],alts=result?.safe_alternatives||[];
  if(!sugg.length&&!alts.length)return;
  const bar=node("div",undefined,"suggestion-chips");bar.id="suggestionChips";bar.setAttribute("role","group");bar.setAttribute("aria-label","Suggested dishes and safe alternatives");
  for(const name of sugg){
    const b=node("button","Did you mean "+name+"?","suggestion-chip");b.type="button";b.onclick=()=>send(name);bar.append(b);
  }
  for(const alt of alts){
    const b=node("button",alt.label,"suggestion-chip alt-chip");b.type="button";b.onclick=()=>send(alt.prompt);bar.append(b);
  }
  $("messages").append(bar);
}
function applyResult(result){
  features?.onResult(result);
  renderConstraints(result.constraints||null);
  if("context" in result)renderContext(result.context);
  renderInterpreter(result.interpreter);
  mayConfirm=["preview","extra_confirmation"].includes(result.action);renderCart(result.cart,result.cart_analysis||null);renderChoices(result);
  renderGroupPlan(result.group_plan||null);
  renderSuggestionChips(result);
  evaluateJudgeProgress(result);
  $("confirm").firstChild.textContent=result.action==="extra_confirmation"?"Confirm again ":"Confirm order ";
  $("cartNote").textContent=result.action==="blocked"||result.action==="refuse"||result.action==="clarify"?result.message:
    result.action==="placed"?"Your simulated order is placed. Follow its progress above.":result.action==="info"?"Answered from catalogue details. Nothing was added or ordered.":result.action==="group_plan"?"Review the Group Genie plan in chat before adding it to your cart.":"Review the updated cart. Your order is placed only after you confirm.";
  if(result.order_id&&result.order_id!==currentOrder){currentOrder=result.order_id;track(currentOrder,true)}
  catalog?.onResult(result);
}
function traceEvent(trace,event){
  const row=node("div",undefined,"trace-row");row.append(node("code",event.name),node("small",(event.success?"✓ ":"✗ ")+event.duration_ms+" ms"));trace.append(row);
  const args=Object.fromEntries(Object.entries(event.arguments||{}).filter(([key])=>!/token|password|authorization|confirmation_id|api_key/i.test(key)));
  if(Object.keys(args).length||event.reason){const info=node("details",undefined,"trace-arguments");info.append(node("summary","Details"),node("pre",JSON.stringify(event.reason?{...args,fallback:event.reason}:args,null,2).replace(/gsk_[A-Za-z0-9_-]+/g,"[redacted]")));trace.append(info)}
  if(event.summary)trace.append(node("small",event.summary,"trace-result"));
}
async function editCart(edit,label){
  if(busy)return;if(!token){showAccount("signup");return}
  mayConfirm=false;setBusy(true);$("welcome")?.remove();bubble("user",label);
  const trace=node("details",undefined,"trace");trace.append(node("summary","Updating your cart…"));$("messages").append(trace);
  const responseText=bubble("assistant","");
  try{
    const result=await api("/api/cart/edit",edit,"POST");
    for(const event of result.events||[])traceEvent(trace,event);
    trace.firstChild.textContent=(result.events||[]).length+" tool/model steps";
    responseText.textContent=result.message;applyResult(result);
  }catch(e){
    mayConfirm=false;responseText.textContent=e.message;$("cartNote").textContent="Check your cart before requesting a fresh preview.";
    // Re-read after a dropped response rather than retrying a mutation.
    try{renderCart(await api("/api/cart"))}catch{}
  }finally{setBusy(false);scroll($("dishChoices")||$("groupPlanCard")?responseText.parentElement:false)}
}
function bubble(role,text){const el=node("div",undefined,"bubble "+role);el.append(node("span",role==="user"?"You":"Genie","label"),node("div",text));$("messages").append(el);return el.lastChild}
function scroll(target=false){
  const messages=$("messages");
  const replyBubble=target&&typeof target==="object"&&typeof target.getBoundingClientRect==="function"?target:null;
  const choices=target===true&&$("dishChoices");
  if(replyBubble)messages.scrollTop+=replyBubble.getBoundingClientRect().top-messages.getBoundingClientRect().top-16;
  else if(choices)messages.scrollTop+=choices.getBoundingClientRect().top-messages.getBoundingClientRect().top-16;
  else messages.scrollTop=messages.scrollHeight;
}
async function events(response,onEvent){
  if(!response.ok){if(response.status===401)sessionExpired();throw Error((await response.json()).message||"Request failed")}
  const reader=response.body.getReader(),decoder=new TextDecoder();let buffer="";
  for(;;){const {done,value}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let idx;
    while((idx=buffer.indexOf("\n\n"))>=0){const block=buffer.slice(0,idx);buffer=buffer.slice(idx+2);for(const line of block.split("\n"))if(line.startsWith("data: "))onEvent(JSON.parse(line.slice(6)));}
  }
}
const toolLabels={search_restaurants:"Searching local menus…",get_menu:"Checking restaurant menu…",add_to_cart:"Updating your cart safely…",view_cart:"Checking cart & food rules…",preview_order:"Preparing order preview…",place_order:"Confirming simulated order…",track_order:"Checking order status…",cancel_order:"Cancelling order…",interpret_food_request:"Understanding your request…",fallback_parser:"Parsing constraints locally…"};
async function send(message){
  if(!token){showAccount("signup");return}if(busy||!message.trim())return;
  mayConfirm=false;setBusy(true);$("messageInput").value="";$("welcome")?.remove();$("suggestionChips")?.remove();bubble("user",message);
  const trace=node("details",undefined,"trace");trace.append(node("summary","Thinking…"));$("messages").append(trace);
  const responseText=bubble("assistant","");let calls=0,completed=false,gotDelta=false;
  const thinking=node("span",undefined,"thinking-indicator"),dots=node("span",undefined,"thinking-dots"),statusLabel=node("span","Checking your preferences…");
  dots.setAttribute("aria-hidden","true");dots.append(node("i"),node("i"),node("i"));thinking.append(dots,statusLabel);responseText.append(thinking);scroll();
  try{
    const response=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json",Accept:"text/event-stream",Authorization:"Bearer "+token},body:JSON.stringify({message})});
    await events(response,event=>{
      if(event.type==="tool"||event.type==="model"){
        calls++;traceEvent(trace,event);trace.firstChild.textContent=calls+" tool/model steps";
        if(!gotDelta)statusLabel.textContent=toolLabels[event.name]||"Working on your request…";
      }else if(event.type==="delta"){if(!gotDelta){gotDelta=true;responseText.textContent=""}responseText.textContent+=event.text}
      else if(event.type==="error"){throw Error(event.message)}
      else if(event.type==="done"){
        completed=true;
        const r=event.result;responseText.textContent=r.message;applyResult(r);
      }scroll(event.type==="done"&&($("dishChoices")||$("groupPlanCard"))?responseText.parentElement:false);
    });
    if(!completed)throw Error("Connection interrupted. Check your cart and request a fresh preview before confirming.");
  }catch(e){responseText.textContent=e.message;mayConfirm=false}
  finally{setBusy(false);if(!mobileLayout?.matches)$("messageInput").focus({preventScroll:true});scroll(completed&&($("dishChoices")||$("groupPlanCard"))?responseText.parentElement:false);}
}
const stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"];
const trackingLabels={PLACED:["Order placed","Your order is in. Waiting for the restaurant to accept."],ACCEPTED:["Order accepted","The restaurant has accepted your order."],PREPARING:["Preparing your meal","Your food is being prepared."],OUT_FOR_DELIVERY:["Out for delivery","Your rider is on the way."],DELIVERED:["Delivered","Your order has arrived. Enjoy your meal."],CANCELLED:["Order cancelled","This order will not be delivered."]};
function renderTracking(order){
  const labels=trackingLabels[order.status];
  if(!labels){$("tracking").dataset.stage="";$("trackingStatus").textContent="Status unavailable";$("trackingDescription").textContent="Try tracking this order again.";$("progress").replaceChildren();return}
  if($("tracking").dataset.stage!==order.status)$("tracking").dataset.stage=order.status;
  $("trackingStatus").textContent=labels[0];$("trackingDescription").textContent=labels[1];$("progress").replaceChildren();
  const list=order.status==="CANCELLED"?["CANCELLED"]:stages,current=stages.indexOf(order.status);
  list.forEach((status,index)=>{const li=node("li",trackingLabels[status][0]);if(status===order.status){li.className="current";li.setAttribute("aria-current","step")}else if(index<current)li.className="complete";$("progress").append(li)});
  if($("safetyReceipt")){
    if(order.status==="CANCELLED"){$("safetyReceipt").hidden=true;$("safetyReceipt").textContent=""}
    else{
      const dietTxt=profile?.diet?({veg:"Veg",jain:"Jain",eggetarian:"Eggetarian",nonveg:"Non-veg"}[profile.diet]||profile.diet):"Diet";
      const allTxt=profile?.allergens?.length?"No "+profile.allergens.map(a=>a.replaceAll("_"," ")).join(", "):"Allergens checked";
      $("safetyReceipt").textContent=`Safety receipt: ${dietTxt} ✓ · ${allTxt} ✓ · Explicit consent ✓`;
      $("safetyReceipt").hidden=false;
    }
  }
  if(order.order_id||currentOrder)maps?.updateTracking(order.order_id||currentOrder,order.status);
}
$("pauseMotion").onclick=()=>{const paused=$("tracking").dataset.motion!=="paused";$("tracking").dataset.motion=paused?"paused":"running";$("pauseMotion").setAttribute("aria-pressed",String(paused));$("pauseMotion").textContent=paused?"Resume animation":"Pause animation"};
async function track(orderId,reveal=false){
  if(reveal)openMobileCart();
  trackingController?.abort();const controller=new AbortController();trackingController=controller;$("tracking").hidden=false;$("orderId").textContent=orderId;
  $("cartPanel").dataset.trackingOnly=String(!lastCart.items.length);
  $("tracking").dataset.stage="";$("trackingStatus").textContent="Connecting to your order…";$("trackingDescription").textContent="";$("progress").replaceChildren();
  try {
    const response=await fetch("/api/orders/"+encodeURIComponent(orderId)+"/events",{headers:{Authorization:"Bearer "+token},signal:controller.signal});
    await events(response,order=>{
      if(!controller.signal.aborted)renderTracking(order);
    });
  }catch(e){if(!controller.signal.aborted){$("tracking").dataset.stage="";$("trackingStatus").textContent="Tracking unavailable";$("trackingDescription").textContent="Ask Genie for status or try tracking again.";$("progress").replaceChildren()}}
}
$("chatForm").onsubmit=e=>{e.preventDefault();send($("messageInput").value)};
$("messageInput").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(e.target.value)}});
document.querySelectorAll("[data-prompt]").forEach(el=>el.onclick=()=>send(el.dataset.prompt));
$("confirm").onclick=()=>send("yes");
if($("refreshPreview"))$("refreshPreview").onclick=()=>editCart({mode:"preview"},"Refresh order preview");
$("trackingNav").onclick=()=>{if(currentOrder)return track(currentOrder,true);openAssistant();return send("track order")};
$("clearChat").onclick=()=>{if(!busy){$("messages").replaceChildren();bubble("assistant","What would you like to eat? Your current cart is saved.")}};
features?.init({$,node,money,api,send,editCart,setBusy,orderButton,renderCart,renderChoices,renderConstraints,renderContext,bubble,scroll,showAccount,
  isBusy:()=>busy,hasToken:()=>Boolean(token),expirePreview:()=>{mayConfirm=false;$("confirm").disabled=true},
  trackOrder:(id,reveal=true)=>{currentOrder=id;return track(id,reveal)}});
catalog?.init({$,node,money,api,editCart,orderButton,showAccount,askAbout,openAssistant,hasToken:()=>Boolean(token)});
function renderGroupBuilderSeats(){
  const box=$("gbSeats");if(!box)return;
  const count=Math.max(2,Math.min(8,Number($("gbPeople")?.value)||4));
  const defaults=["Jain","No peanut","Spicy","Spicy"];
  const prev=[...box.querySelectorAll("select")].map(s=>s.value);
  box.replaceChildren();
  for(let i=0;i<count;i++){
    const row=node("div",undefined,"gb-seat"),sel=node("select");
    sel.setAttribute("aria-label","Preference for person "+(i+1));
    for(const [label,val] of [["Flexible","flexible"],["Jain","jain"],["Vegetarian","veg"],["Eggetarian","eggetarian"],["Peanut allergy","peanut"],["Dairy allergy","dairy"],["Gluten allergy","gluten"],["Likes spicy","spicy"],["Prefers mild","mild"]]){
      const opt=node("option",label);opt.value=val;sel.append(opt);
    }
    const defKey=({Jain:"jain","No peanut":"peanut",Spicy:"spicy"})[defaults[i]]||"flexible";
    sel.value=prev[i]||defKey;
    row.append(node("span","Person "+(i+1)),sel);
    box.append(row);
  }
}
function openGroupBuilder(){
  if(!token){showAccount("demo");return}
  renderGroupBuilderSeats();
  if(!$("groupBuilderDialog").open)$("groupBuilderDialog").showModal();
}
if($("heroGroupButton"))$("heroGroupButton").onclick=openGroupBuilder;
if($("closeGroupBuilder"))$("closeGroupBuilder").onclick=()=>$("groupBuilderDialog").close();
if($("cancelGroupBuilder"))$("cancelGroupBuilder").onclick=()=>$("groupBuilderDialog").close();
if($("gbPeople")){$("gbPeople").oninput=$("gbPeople").onchange=renderGroupBuilderSeats;$("gbPeople").addEventListener("wheel",e=>e.target.blur(),{passive:true})}
if($("groupBuilderForm"))$("groupBuilderForm").onsubmit=e=>{
  e.preventDefault();
  const selects=[...$("gbSeats").querySelectorAll("select")];
  const count=Math.max(2,Math.min(8,selects.length||Number($("gbPeople").value)||4));
  const budget=Math.max(100,Number($("gbBudget").value)||1200);
  const tallies={};
  for(const sel of selects){if(sel.value!=="flexible")tallies[sel.value]=(tallies[sel.value]||0)+1}
  const phrases={jain:"Jain",veg:"vegetarian",eggetarian:"eggetarian",peanut:"peanut allergy",dairy:"dairy allergy",gluten:"gluten allergy",spicy:"like spicy",mild:"mild"};
  const parts=Object.entries(tallies).map(([k,n])=>n+" "+phrases[k]);
  const prompt="Dinner for "+count+" under ₹"+budget+(parts.length?", "+parts.join(", "):"");
  $("groupBuilderDialog").close();openAssistant();return send(prompt);
};
maps?.init({$,api,hasToken:()=>Boolean(token),profile:()=>profile||{}});
addresses?.init({$,node,money,api,orderButton,showAccount,setBusy,refresh,isBusy:()=>busy,hasToken:()=>Boolean(token),profile:()=>profile||{},
  invalidate:()=>{mayConfirm=false;$("confirm").disabled=true;features?.review(null);renderChoices({choices:[]});catalog?.deliveryChanged(true)}});
if(token){refresh().catch(()=>{sessionStorage.removeItem("twiggy_token");token=null;showAccount("signup")})}else showAccount("demo");
// Honest offline banner & minimal shell PWA registration (never fakes offline orders).
function syncOnlineBanner(){if($("offlineBanner"))$("offlineBanner").hidden=globalThis.navigator?.onLine!==false}
globalThis.addEventListener?.("online",syncOnlineBanner);
globalThis.addEventListener?.("offline",syncOnlineBanner);
syncOnlineBanner();
if(globalThis.navigator?.serviceWorker?.register){
  globalThis.navigator.serviceWorker.register("/static/sw.js").catch(()=>{});
}
// Progressive AutoAnimate enhancement (only in browsers with native dynamic import & reduced-motion respected).
if(globalThis.document&&globalThis.matchMedia?.("(prefers-reduced-motion: no-preference)")?.matches){
  import("/static/assets/vendor/auto-animate.js").then(mod=>{
    const aa=mod.default||mod.autoAnimate;
    if(typeof aa==="function"){for(const id of ["cartItems","filterTags","catalogRestaurants"]){const target=$(id);if(target)aa(target,{duration:180})}}
  }).catch(()=>{});
}
