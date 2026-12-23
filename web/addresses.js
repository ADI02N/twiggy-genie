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
  const CENTERS={Bengaluru:[12.9716,77.5946],Mumbai:[19.076,72.8777],Delhi:[28.6139,77.209],Hyderabad:[17.385,78.4867],Chennai:[13.0827,80.2707],Pune:[18.5204,73.8567]};
  function haversineKm(a,b){
    const r=Math.PI/180,dLat=(b[0]-a[0])*r,dLng=(b[1]-a[1])*r;
    const x=Math.sin(dLat/2)**2+Math.cos(a[0]*r)*Math.cos(b[0]*r)*Math.sin(dLng/2)**2;
    return 6371*2*Math.asin(Math.min(1,Math.sqrt(x)));
  }
  function clearGps(){
    if(el("gpsStatus"))el("gpsStatus").textContent="";
    if(el("gpsConfirmBox")){el("gpsConfirmBox").replaceChildren();el("gpsConfirmBox").hidden=true}
  }
  function handleUseLocation(){
    clearGps();
    const geo=globalThis.navigator?.geolocation;
    if(!geo?.getCurrentPosition){
      el("gpsStatus").textContent="Location access is unavailable in this browser. Choose your city manually below.";
      return;
    }
    el("gpsStatus").textContent="Checking your location… (coordinates are never sent to Genie’s AI model).";
    el("useLocationBtn").disabled=true;
    geo.getCurrentPosition(pos=>{
      el("useLocationBtn").disabled=false;
      const lat=pos.coords.latitude,lng=pos.coords.longitude;
      let nearest=null,minKm=Infinity;
      for(const [city,coords] of Object.entries(CENTERS)){
        const km=haversineKm([lat,lng],coords);
        if(km<minKm){minKm=km;nearest=city}
      }
      if(!nearest||minKm>150){
        el("gpsStatus").textContent=`You appear far from our six supported cities (nearest: ${nearest}, ~${Math.round(minKm)} km). Please choose a supported city manually.`;
        return;
      }
      el("gpsStatus").textContent=`Nearest supported city: ${nearest} (~${Math.round(minKm)} km away). Switching revalidates your cart and resets confirmation.`;
      const confirmBox=el("gpsConfirmBox");
      confirmBox.hidden=false;
      const accept=h.node("button","Switch to "+nearest,"primary");accept.type="button";
      accept.onclick=async()=>{
        if(working||h.isBusy())return;
        const session=epoch;clearGps();h.setBusy(true);controls(true);
        try{
          const current=h.profile();
          await h.api("/api/profile",{...current,city:nearest,lat,lng},"PUT");
          if(session!==epoch)return;
          h.invalidate();await h.refresh();
          if(session===epoch)el("addressStatus").textContent=`Delivery city updated to ${nearest}. Review your cart and request a new order preview.`;
        }catch(err){if(session===epoch)el("addressError").textContent=err.message}
        finally{h.setBusy(false);if(session===epoch)controls(false)}
      };
      const cancel=h.node("button","Keep current city","quiet");cancel.type="button";cancel.onclick=clearGps;
      confirmBox.append(accept,cancel);
    },err=>{
      el("useLocationBtn").disabled=false;
      el("gpsStatus").textContent=err?.code===1
        ?"Location permission was denied. Please choose your delivery city manually."
        :"Unable to determine your location right now. Please choose your delivery city manually.";
    },{timeout:10000,maximumAge:60000});
  }
  function reset(){epoch++;entries=[];editing=null;working=false;clearGps();el("addressDialog").close();el("addressList").replaceChildren();for(const key of fields)el("saved"+key).value="";el("addressError").textContent=el("addressStatus").textContent="";controls(false)}
  function init(hooks){
    h=hooks;el("addressesButton").onclick=el("deliveryButton").onclick=el("refreshAddresses").onclick=open;el("closeAddresses").onclick=()=>el("addressDialog").close();el("cancelAddressEdit").onclick=()=>form();
    if(el("useLocationBtn"))el("useLocationBtn").onclick=handleUseLocation;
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
