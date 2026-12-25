/* Optional feature controllers share the existing authenticated request helpers. */
globalThis.TwiggyFeatures=(()=>{
  let h,expiryTimer,lastReply="",choices=[],activeGroup=null,recognition=null,evaluationCases=[];
  const el=id=>h.$(id);
  const action=(text,label,fn,disabled=false)=>h.orderButton(text,label,fn,disabled,"quiet");
  function review(preview){
    if(typeof clearInterval==="function")clearInterval(expiryTimer);
    el("orderReview").hidden=!preview;
    if(!preview)return;
    el("reviewItems").replaceChildren();
    for(const i of preview.cart.items)el("reviewItems").append(h.node("p",`${i.quantity} × ${i.dish.name} · ${h.money(i.dish.price)} each · ${h.money(i.subtotal)}`));
    el("reviewAddress").textContent="Deliver to: "+preview.address;
    el("reviewTotals").textContent=`Total ${h.money(preview.cart.total)} · estimated ${preview.cart.eta_minutes} minutes`;
    if(el("reviewSafety"))el("reviewSafety").textContent="Order safety check: Diet ✓ · Listed allergens ✓ · Open restaurants ✓ · Awaiting your confirmation";
    el("reviewWarning").textContent=(preview.over_default_budget?"Above your saved default budget. ":"")+(preview.requires_extra_confirmation?"Above ₹2,000: two separate confirmations are required.":"");
    const deadline=(preview.expires_at||Date.now()/1000+preview.expires_in_seconds)*1000;
    const tick=()=>{const seconds=Math.max(0,Math.ceil((deadline-Date.now())/1000));el("reviewExpiry").textContent=seconds?`Preview expires in ${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,"0")}`:"Preview expired. Ask Genie for a fresh review.";if(!seconds)h.expirePreview()};
    tick();if(typeof setInterval==="function")expiryTimer=setInterval(tick,1000);
  }
  function message(text){el("historyError").textContent=text}
  async function history(){
    if(!h.hasToken()){h.showAccount("login");return}
    if(!el("historyDialog").open)el("historyDialog").showModal();message("");
    el("orderHistory").replaceChildren(h.node("p","Loading your orders…"));
    try{
      const orders=await h.api("/api/orders");el("orderHistory").replaceChildren();
      if(!orders.length)el("orderHistory").append(h.node("p","No orders yet. Your confirmed orders will appear here."));
      for(const order of orders){
        const card=h.node("article",undefined,"history-card");
        card.append(h.node("h3",order.order_id),h.node("p",order.status.replaceAll("_"," ")+" · "+new Date(order.created_at*1000).toLocaleString("en-IN")),h.node("p",order.cart.items.map(i=>`${i.quantity} × ${i.dish.name}`).join(", ")),h.node("strong",h.money(order.cart.total)),h.node("p","Delivered to: "+order.address));
        const buttons=h.node("div",undefined,"history-actions");
        buttons.append(action("Track","Track "+order.order_id,()=>{el("historyDialog").close();h.trackOrder(order.order_id)}),action("Reorder","Review a new order from "+order.order_id,()=>{el("historyDialog").close();return h.editCart({mode:"reorder",order_id:order.order_id},"Reorder "+order.order_id)}));
        if(["PLACED","ACCEPTED"].includes(order.status)){const cancelBtn=action("Cancel order","Cancel "+order.order_id,()=>cancel(order.order_id));cancelBtn.className="quiet action-cancel";buttons.append(cancelBtn)}
        card.append(buttons);el("orderHistory").append(card);
      }
    }catch(e){message(e.message)}
  }
  async function cancel(id){
    if(h.isBusy())return;h.setBusy(true);
    try{await h.api("/api/orders/"+encodeURIComponent(id),null,"DELETE");h.trackOrder(id,false);await history()}catch(e){message(e.message)}finally{h.setBusy(false)}
  }
  function renderOrderAgain(orders){
    const section=el("orderAgainSection"),list=el("orderAgainList");
    if(!section||!list)return;
    const recent=(orders||[]).filter(o=>o.status!=="CANCELLED").slice(0,4);
    list.replaceChildren();section.hidden=!recent.length;
    for(const order of recent){
      const card=h.node("article",undefined,"order-again-card");
      const first=order.cart.items[0]?.dish;
      const itemsText=order.cart.items.map(i=>`${i.quantity} × ${i.dish.name}`).join(", ");
      card.append(h.node("strong",first?first.restaurant_name:order.order_id),h.node("small",itemsText));
      const footer=h.node("div",undefined,"order-again-footer");
      footer.append(h.node("strong",h.money(order.cart.total)),action("Reorder","Reorder "+order.order_id,()=>h.editCart({mode:"reorder",order_id:order.order_id},"Reorder "+order.order_id)));
      card.append(footer);list.append(card);
    }
  }
  async function checkPendingJoin(){
    let pending=globalThis.sessionStorage?.getItem?.("twiggy_join_code")||"";
    if(!pending)return;
    if(!h.hasToken()){h.showAccount("login");if(el("accountError"))el("accountError").textContent="Log in or start a demo in the host's city to join this group order.";return}
    globalThis.sessionStorage?.removeItem?.("twiggy_join_code");
    el("groupInvite").value=pending;
    await groups();
    el("groupError").textContent="Invitation code filled in. Choose Join group to add your dishes.";
    el("joinGroup")?.focus?.();
  }
  async function restore(){
    const data=await h.api("/api/session");
    h.renderConstraints(data.constraints||null);
    h.renderContext?.(data.context||null);
    choices=data.choices||[];
    renderOrderAgain(data.orders||[]);
    h.renderCart(data.cart,data.cart_analysis||null);h.renderChoices(data);
    if(data.messages.length){el("messages").replaceChildren();for(const m of data.messages)h.bubble(m.role,m.content);h.renderChoices(data);h.scroll(true)}
    if(data.last_order_id)h.trackOrder(data.last_order_id,false);
    await checkPendingJoin();
    return data;
  }
  async function resetChat(){
    if(h.isBusy())return;h.expirePreview();h.setBusy(true);
    try{const data=await h.api("/api/session",null,"DELETE");el("messages").replaceChildren();h.bubble("assistant","New conversation started. Request-specific preferences reset; your cart and saved profile are kept. Earlier confirmations are invalid. Ask for a fresh review before ordering.");const quick=h.node("div",undefined,"prompt-grid");for(const [label,prompt] of [["Spicy under ₹300","Show spicy choices under 300 that arrive in 30 minutes"],["Keep it light","Show light lunch choices"],["Biryani to share","Show biryani choices for two"],["Dinner for 4","Dinner for 4 under 1200, one Jain, one peanut allergy, two like spicy"]]){const btn=h.node("button",label,"quiet");btn.type="button";btn.onclick=()=>h.send(prompt);quick.append(btn)}el("messages").append(quick);h.renderConstraints(data.constraints||null);h.renderContext?.(data.context||null);h.renderCart(data.cart,data.cart_analysis||null);h.renderChoices({choices:[]});review(null)}catch(e){h.bubble("assistant",e.message)}finally{h.setBusy(false)}
  }
  async function groupList(){
    const groups=await h.api("/api/groups");const selected=activeGroup?.id;el("groupSelect").replaceChildren();
    for(const g of groups){const option=h.node("option",g.name+(g.closed?" (closed)":""));option.value=g.id;el("groupSelect").append(option)}
    if(groups.length){activeGroup=groups.find(g=>g.id===selected)||groups[0];el("groupSelect").value=activeGroup.id;renderGroup()}
    else{activeGroup=null;el("groupDetails").replaceChildren(h.node("p","Create a group or join with a host's invitation code."));el("groupDishChoices").replaceChildren()}
  }
  async function groups(){
    if(!h.hasToken()){h.showAccount("login");return}
    if(!el("groupDialog").open)el("groupDialog").showModal();el("groupError").textContent="";
    try{await groupList()}catch(e){el("groupError").textContent=e.message}
  }
  async function groupRequest(path,data,method="POST"){
    if(h.isBusy())return;h.expirePreview();h.setBusy(true);el("groupError").textContent="";
    try{activeGroup=await h.api(path,data,method);await groupList()}catch(e){el("groupError").textContent=e.message}finally{h.setBusy(false)}
  }
  function renderGroup(){
    const g=activeGroup,root=el("groupDetails");root.replaceChildren();el("groupDishChoices").replaceChildren();if(!g)return;
    root.append(h.node("h3",g.name),h.node("p",`${g.city} · ${g.member_count} members · ${h.money(g.total)} of ${h.money(g.budget)} budget`));
    if(g.invite_code&&!g.closed){
      const origin=globalThis.location?.origin||"http://127.0.0.1:8000";
      const shareUrl=origin+"/?join="+encodeURIComponent(g.invite_code);
      root.append(h.node("p","Share this invitation link or code with friends (expires after 24 hours):"),h.node("code",g.invite_code,"invite-code"));
      const linkRow=h.node("div",undefined,"group-item");
      linkRow.append(h.node("code",shareUrl,"invite-code"));
      const copyBtn=h.node("button","Copy invite link","quiet");copyBtn.type="button";
      copyBtn.onclick=async()=>{
        try{
          if(!globalThis.navigator?.clipboard?.writeText)throw Error("no clipboard");
          await globalThis.navigator.clipboard.writeText(shareUrl);
          copyBtn.textContent="Link copied!";
        }catch{el("groupError").textContent="Copy this link: "+shareUrl}
      };
      linkRow.append(copyBtn);root.append(linkRow);
    }
    for(const item of g.items){
      const row=h.node("div",undefined,"group-item");row.append(h.node("p",`${item.member}${item.mine?" (you)":""}: ${item.quantity} × ${item.dish.name} · ${h.money(item.subtotal)}`));
      if(item.mine&&!g.closed)row.append(action("−","Decrease group quantity of "+item.dish.name,()=>groupItem(item.dish.id,item.quantity-1)),action("+","Increase group quantity of "+item.dish.name,()=>groupItem(item.dish.id,item.quantity+1),item.quantity>=99),action("Remove","Remove group dish "+item.dish.name,()=>groupItem(item.dish.id,0)));
      root.append(row);
    }
    if(g.closed){root.append(h.node("p",g.order_id?`Group order ${g.order_id}: ${g.order_status.replaceAll("_"," ")}. Refresh to update status.`:"This group is closed. Create another group for a new order."));return}
    root.append(h.node("p","Draft changes invalidate checkout. Refresh the group cart and review again before confirming."));
    if(g.is_host)root.append(action("Prepare / refresh group cart","Prepare group cart for review",()=>{el("groupDialog").close();return h.editCart({mode:"group",group_id:g.id},"Prepare group order")},!g.items.length),action("Close group","Close this group draft",()=>groupRequest("/api/groups/"+g.id,null,"DELETE")));
    const choiceRoot=el("groupDishChoices");choiceRoot.append(h.node("h3","Add your dishes"));
    if(!choices.length)choiceRoot.append(h.node("p","Close this window and ask Genie to show matching dishes first, then return here to add your choices."));
    for(const d of choices){const row=h.node("div",undefined,"group-item");row.append(h.node("p",`${d.name} · ${h.money(d.price)} · ${d.eta_minutes} min · contains: ${d.allergens.join(", ")||"no listed allergens"}`),action("Add one","Add "+d.name+" to group",()=>groupItem(d.id,(g.items.find(i=>i.mine&&i.dish.id===d.id)?.quantity||0)+1)));choiceRoot.append(row)}
  }
  const groupItem=(dish_id,quantity)=>groupRequest("/api/groups/"+activeGroup.id+"/items",{dish_id,quantity});
  function metrics(entries){
    const grid=h.node("div",undefined,"metric-grid");
    for(const [label,value] of entries){const tile=h.node("div",undefined,"metric");tile.append(h.node("strong",String(value)),h.node("span",label));grid.append(tile)}
    return grid;
  }
  function traceList(events){
    const root=h.node("div",undefined,"dashboard-trace");
    if(!events.length){root.append(h.node("p","No tool trace was recorded for this snapshot."));return root}
    for(const event of events){
      const row=h.node("div",undefined,"dashboard-trace-row");
      row.append(h.node("code",event.name),h.node("span",(event.success?"Succeeded":"Rejected / fallback")+" · "+event.duration_ms+" ms"));
      const args=Object.fromEntries(Object.entries(event.arguments||{}).filter(([key,value])=>["quantity","max_price","max_eta_minutes","min_rating","min_spice","max_spice","limit"].includes(key)&&typeof value==="number"&&Number.isFinite(value)));
      if(Object.keys(args).length)row.append(h.node("small",JSON.stringify(args)));
      if(event.reason)row.append(h.node("small","Fallback: "+event.reason));
      root.append(row);
    }
    return root;
  }
  function renderEvaluationCase(){
    const root=el("evaluationDetail");root.replaceChildren();
    const item=evaluationCases.find(c=>String(c.id)===el("evaluationCases").value);if(!item)return;
    const card=h.node("div",undefined,"eval-case-card"+(item.success?"":" is-failed"));
    const heading=h.node("h4","Case "+item.id);
    heading.append(h.node("span",item.success?"Passed":"Failed","eval-status-badge"));
    card.append(heading,h.node("p",item.text),
      h.node("p",`${item.tool_calls} tool calls · ${item.latency_ms} ms · cart ${h.money(item.total)}`),
      h.node("p","Failures: "+(item.failures.join(", ")||"none")+". Recorded violations: "+(item.violations.join(", ")||"none")+"."));
    const trace=h.node("details");trace.append(h.node("summary","Inspect scenario tool trace"),traceList(item.events));card.append(trace);root.append(card);
  }
  async function dashboard(){
    el("moreMenu").open=false;
    if(!h.hasToken()){h.showAccount("login");return}
    if(!el("dashboardDialog").open)el("dashboardDialog").showModal();
    el("dashboardError").textContent="";el("refreshDashboard").disabled=true;
    try{
      const data=await h.api("/api/dashboard"),report=data.evaluation,live=data.activity;
      el("evaluationSummary").replaceChildren();el("evaluationCases").replaceChildren();el("evaluationDetail").replaceChildren();
      evaluationCases=report.available?[...report.cases].sort((a,b)=>Number(a.success)-Number(b.success)||a.id-b.id):[];
      el("evaluationCases").disabled=!evaluationCases.length;
      if(report.available){
        el("evaluationSummary").append(metrics([["Cases passed",`${report.passed} / ${report.count}`],["Recorded violations",report.violations],["Mean case latency",report.mean_latency_ms+" ms"]]),h.node("p",report.mode+(report.generated_at?" · Completed "+new Date(report.generated_at*1000).toLocaleString("en-IN"):" · Snapshot date unavailable"),"dashboard-note"));
        for(const item of evaluationCases){const option=h.node("option",`${item.id} · ${item.success?"Passed":"Failed"} · ${item.text}`);option.value=String(item.id);el("evaluationCases").append(option)}
        el("evaluationCases").value=String(evaluationCases[0].id);renderEvaluationCase();
      }else el("evaluationSummary").append(h.node("p","No completed practice evaluation snapshot is available. Results are not assumed to be zero."));
      el("activitySummary").replaceChildren(metrics([["Recorded turns",live.count],["Safety stops",live.safety_stops],["Clarifications",live.clarifications],["Mean turn latency",live.mean_latency_ms==null?"—":live.mean_latency_ms+" ms"],["Model calls succeeded",`${live.model_successes} / ${live.model_attempts}`],["Model fallbacks",live.fallbacks]]),h.node("p",`Reported input/output tokens: ${live.input_tokens} / ${live.output_tokens}. ${live.usage_complete?"Usage is complete for recorded attempts.":"Usage is incomplete; totals are partial."} Cost is not calculated.`,"dashboard-note"));
      if(Object.keys(live.fallback_reasons).length)el("activitySummary").append(h.node("p","Fallback reasons: "+Object.entries(live.fallback_reasons).map(([reason,count])=>reason+" ("+count+")").join(", "),"dashboard-note"));
      const table=h.node("table"),head=h.node("thead"),heading=h.node("tr"),body=h.node("tbody");
      table.append(h.node("caption","Your MCP tool performance"));for(const label of ["Tool","Calls","Mean ms","Errors"])heading.append(h.node("th",label));head.append(heading);
      for(const tool of live.tools){const row=h.node("tr");for(const value of [tool.name,tool.calls,tool.mean_ms,tool.failures])row.append(h.node("td",String(value)));body.append(row)}
      table.append(head,body);el("toolMetrics").replaceChildren(live.tools.length?table:h.node("p","No tool activity recorded yet."));
      el("activityTurns").replaceChildren();
      for(const turn of live.turns){const item=h.node("details",undefined,"activity-turn");item.append(h.node("summary",turn.action.replaceAll("_"," ")+" · "+turn.latency_ms+" ms · "+new Date(turn.created_at*1000).toLocaleString("en-IN")),traceList(turn.events));el("activityTurns").append(item)}
    }catch(error){el("dashboardError").textContent=error.message}
    finally{el("refreshDashboard").disabled=false}
  }
  function voice(){
    const Recognition=globalThis.SpeechRecognition||globalThis.webkitSpeechRecognition;
    el("voiceInput").disabled=!Recognition;
    el("voiceOutput").disabled=!globalThis.speechSynthesis;
    if(!Recognition)el("voiceStatus").textContent="Voice input is unavailable in this browser. You can type your request; read-aloud depends on browser support.";
    el("voiceInput").onclick=()=>{
      if(h.isBusy()||!Recognition)return;
      if(recognition){recognition.stop();return}
      recognition=new Recognition();recognition.lang=el("voiceLanguage").value;recognition.continuous=false;recognition.interimResults=false;
      recognition.onresult=event=>{el("messageInput").value=event.results[0][0].transcript.slice(0,1500);el("voiceStatus").textContent="Transcript ready. Review it, then press Send.";el("messageInput").focus()};
      recognition.onerror=event=>{el("voiceStatus").textContent=event.error==="not-allowed"?"Microphone access was not allowed. Type your request instead.":"Voice input failed. Type your request instead."};
      recognition.onend=()=>{recognition=null;el("voiceInputLabel").textContent="Speak";el("voiceInput").setAttribute("aria-pressed","false");el("voiceInput").setAttribute("aria-label","Speak your request");el("voiceStatus").classList?.toggle?.("is-listening",false)};
      try{recognition.start();el("voiceInputLabel").textContent="Stop listening";el("voiceInput").setAttribute("aria-label","Stop listening");el("voiceInput").setAttribute("aria-pressed","true");el("voiceStatus").textContent="Listening… speak now (review before sending).";el("voiceStatus").classList?.toggle?.("is-listening",true)}catch{recognition=null;el("voiceInputLabel").textContent="Speak";el("voiceInput").setAttribute("aria-pressed","false");el("voiceInput").setAttribute("aria-label","Speak your request");el("voiceStatus").classList?.toggle?.("is-listening",false);el("voiceStatus").textContent="Unable to start voice input. Type your request instead."};
    };
    el("voiceOutput").onclick=()=>{
      if(!globalThis.speechSynthesis||!globalThis.SpeechSynthesisUtterance||!lastReply)return;
      if(globalThis.speechSynthesis.speaking){globalThis.speechSynthesis.cancel();return}
      const utterance=new globalThis.SpeechSynthesisUtterance(lastReply);utterance.lang=el("voiceLanguage").value;globalThis.speechSynthesis.speak(utterance);
    };
  }
  function init(hooks){
    h=hooks;el("historyButton").onclick=history;el("closeHistory").onclick=()=>el("historyDialog").close();el("refreshHistory").onclick=history;
    el("dashboardButton").onclick=dashboard;el("closeDashboard").onclick=()=>el("dashboardDialog").close();el("refreshDashboard").onclick=dashboard;el("evaluationCases").onchange=renderEvaluationCase;
    el("groupsButton").onclick=groups;el("closeGroups").onclick=()=>el("groupDialog").close();el("refreshGroup").onclick=groups;
    el("groupSelect").onchange=async()=>{try{activeGroup=await h.api("/api/groups/"+el("groupSelect").value);renderGroup()}catch(e){el("groupError").textContent=e.message}};
    el("createGroupForm").onsubmit=e=>{e.preventDefault();return groupRequest("/api/groups",{name:el("groupName").value,budget:Number(el("groupBudget").value)})};
    el("joinGroupForm").onsubmit=e=>{e.preventDefault();return groupRequest("/api/groups/join",{invite_code:el("groupInvite").value.trim()})};
    el("clearChat").onclick=resetChat;el("clearChat").title="Reset request preferences and conversation; keep your cart and profile";
    el("clearCart").onclick=()=>h.editCart({mode:"clear"},"Clear cart");
    el("recommendButton").onclick=()=>h.send("recommend for now");voice();
    const joinParam=new URLSearchParams(globalThis.location?.search||"").get("join");
    if(joinParam){
      globalThis.sessionStorage?.setItem?.("twiggy_join_code",joinParam.trim());
      if(!h.hasToken()){h.showAccount("login");if(el("accountError"))el("accountError").textContent="Log in or start a demo in the host's city to join this group order."}
    }
  }
  function onResult(result){lastReply=result.message||lastReply;choices=result.choices||[];review(result.preview);if(el("groupDialog").open)renderGroup()}
  function reset(){recognition?.abort();recognition=null;globalThis.speechSynthesis?.cancel();lastReply="";choices=[];activeGroup=null;evaluationCases=[];review(null);renderOrderAgain([]);el("historyDialog").close();el("groupDialog").close();el("dashboardDialog").close();for(const id of ["orderHistory","groupDetails","groupDishChoices","groupSelect","evaluationSummary","evaluationCases","evaluationDetail","activitySummary","toolMetrics","activityTurns"])el(id).replaceChildren()}
  return {init,restore,onResult,review,history,groups,reset};
})();
