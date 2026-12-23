/* Address-book writes are private; activation uses the existing profile transaction. */
globalThis.TwiggyAddresses=(()=>{
  let h,entries=[],editing=null,epoch=0,working=false;
  const el=id=>h.$(id),fields=["label","address","city","lat","lng"];
  function form(entry=null){
    editing=entry?.id||null;const source=entry||{...h.profile(),label:""};
    for(const key of fields)el("saved"+key).value=source[key]??"";
    el("addressFormTitle").textContent=editing?"Edit saved address":"Save a delivery address";
    el("cancelAddressEdit").hidden=!editing;
  }
  function controls(value){
    working=value;el("addressForm").querySelectorAll("input,select,button").forEach(button=>button.disabled=value);
    el("addressList").querySelectorAll("button").forEach(button=>button.disabled=value||h.isBusy());
    el("refreshAddresses").disabled=value;
  }
  function render(){
    const root=el("addressList"),current=h.profile();root.replaceChildren();
    if(!entries.length)root.append(h.node("p","No saved addresses yet. Add your home, work or another delivery spot.","catalog-status"));
    for(const entry of entries){
      const row=h.node("article",undefined,"address-card"),active=["address","city","lat","lng"].every(key=>(entry[key]??null)===(current[key]??null));
      row.append(h.node("h3",entry.label),h.node("p",entry.address),h.node("p",entry.city+(active?" · Current delivery address":"")));
      row.append(h.node("small",entry.lat==null?"ETA uses the city centre until coordinates are set.":"Delivery coordinates: "+entry.lat+", "+entry.lng));
      const actions=h.node("div",undefined,"address-actions"),use=h.orderButton("Use address","Deliver to "+entry.label,()=>mutate("/api/addresses/"+entry.id+"/select",{},"POST",true),false,"quiet");
      const edit=h.node("button","Edit","quiet"),remove=h.node("button","Delete","link");edit.type=remove.type="button";
      edit.setAttribute("aria-label","Edit address "+entry.label);remove.setAttribute("aria-label","Delete address "+entry.label);
      edit.onclick=()=>{form(entry);el("savedlabel").focus()};remove.onclick=()=>mutate("/api/addresses/"+entry.id,null,"DELETE");actions.append(use,edit,remove);row.append(actions);root.append(row);
    }
  }
  async function mutate(path,payload,method,activate=false){
    if(working||h.isBusy())return;const session=epoch;controls(true);el("addressError").textContent="";el("addressStatus").textContent="";
    if(activate)h.setBusy(true);
    try{
      const result=await h.api(path,payload,method);if(session!==epoch)return;
      if(activate){h.invalidate();await h.refresh();if(session!==epoch)return;el("addressStatus").textContent="Delivery address updated. Review your cart and request a new order preview before confirming.";render()}
      else{entries=result.addresses;form();render();el("addressStatus").textContent=method==="DELETE"?"Saved address deleted. Your current delivery profile is unchanged.":"Address saved. Choose Use address when you want to deliver here."}
    }catch(error){if(session===epoch)el("addressError").textContent=error.message}
    finally{if(activate)h.setBusy(false);if(session===epoch)controls(false)}
  }
  async function open(){
    if(!h.hasToken()){h.showAccount("demo");return}
    const session=epoch;el("moreMenu").open=false;form();el("addressError").textContent=el("addressStatus").textContent="";
    if(!el("addressDialog").open)el("addressDialog").showModal();el("addressList").replaceChildren(h.node("p","Loading saved addresses…"));controls(true);
    globalThis.TwiggyMaps?.openAddressMap();
    try{const result=await h.api("/api/addresses");if(session===epoch){entries=result.addresses;render()}}
    catch(error){if(session===epoch){el("addressList").replaceChildren();el("addressError").textContent=error.message}}
    finally{if(session===epoch)controls(false)}
  }
  function reset(){epoch++;entries=[];editing=null;working=false;el("addressDialog").close();el("addressList").replaceChildren();for(const key of fields)el("saved"+key).value="";el("addressError").textContent=el("addressStatus").textContent="";controls(false)}
  function init(hooks){
    h=hooks;el("addressesButton").onclick=el("deliveryButton").onclick=el("refreshAddresses").onclick=open;el("closeAddresses").onclick=()=>el("addressDialog").close();el("cancelAddressEdit").onclick=()=>form();
    if(el("addressCoordsDetails"))el("addressCoordsDetails").addEventListener("toggle",()=>{if(el("addressCoordsDetails").open)globalThis.TwiggyMaps?.openAddressMap()});
    el("addressForm").onsubmit=event=>{
      event.preventDefault();const value={};for(const key of fields){const input=el("saved"+key).value.trim();value[key]=["lat","lng"].includes(key)?input===""?null:Number(input):input}
      if(!value.label||!value.address){el("addressError").textContent="Enter a label and delivery address.";return}
      if((value.lat===null)!==(value.lng===null)){el("addressError").textContent="Provide both coordinates or leave both empty.";return}
      return mutate(editing?"/api/addresses/"+editing:"/api/addresses",value,editing?"PUT":"POST");
    };
  }
  return {init,reset};
})();
