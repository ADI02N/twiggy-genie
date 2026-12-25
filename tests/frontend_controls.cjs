// Unit tests for UI behavior using an in-memory DOM; no browser or network.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function harness(overrides={}) {
  const elements = new Map();
  class Element {
    constructor(tag) { this.tagName=tag; this.children=[]; this.dataset={}; this.attributes={}; this.style={}; this.listeners={}; this.scrollTop=0; this.scrollHeight=500; this.top=0; this._text=''; this.disabled=false; this.classList={toggle(){}}; }
    set id(value) {this._id=value;elements.set(value,this)}
    get id() {return this._id}
    set textContent(value) {this._text=String(value);this.children=[]}
    get textContent() {return this._text+this.children.map(c=>c.textContent).join('')}
    append(...items) {for(let item of items){if(typeof item==='string'){const text=new Element('#text');text.textContent=item;item=text}if(item.parent)item.parent.children=item.parent.children.filter(c=>c!==item);item.parent=this;this.children.push(item)}}
    replaceChildren(...items) {this.children=[];this._text='';this.append(...items)}
    get firstChild(){return this.children[0]}
    get lastChild(){return this.children.at(-1)}
    setAttribute(key,value){this.attributes[key]=String(value)}
    addEventListener(name,fn){(this.listeners[name]??=[]).push(fn)}
    getBoundingClientRect(){return {top:this.top,left:12,bottom:this.top+40,width:360,height:40,right:372}}
    contains(node){return this===node||this.children.some(child=>child.contains(node))}
    focus(){}
    showModal(){this.open=true}
    close(){if(this.open){this.open=false;for(const fn of this.listeners.close||[])fn()}}
    remove(){if(this.parent)this.parent.children=this.parent.children.filter(c=>c!==this);if(this.id)elements.delete(this.id)}
    querySelectorAll(selector){
      const matches = n => selector.split(',').some(s=>s==='[data-order-control]'?'orderControl' in n.dataset:s==='input:checked'?n.tagName==='input'&&n.checked:s.startsWith('.')?(n.className||'').split(' ').includes(s.slice(1)):n.tagName===s);
      return this.children.flatMap(c=>[...(matches(c)?[c]:[]),...c.querySelectorAll(selector)]);
    }
    querySelector(selector){return this.querySelectorAll(selector)[0]||null}
  }
  const root=new Element('body');
  const html=readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
  for(const match of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g)) {const el=new Element(match[1]);el.id=match[2];root.append(el)}
  elements.get('confirm').append('Confirm order ',new Element('span'));
  const requests=[];const responses=[];
  const context=vm.createContext({
    document:{getElementById:id=>elements.get(id)||null,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),querySelectorAll:s=>root.querySelectorAll(s)},
    sessionStorage:{getItem:()=>null,setItem(){},removeItem(){}},location:{reload(){}},TextDecoder,AbortController,URLSearchParams,
    fetch:async(url,options={})=>{requests.push({url,...options});const r=responses.shift();if(r instanceof Error)throw r;if(!r)throw Error('Unexpected request: '+url);return {ok:r.ok!==false,status:r.status||200,json:async()=>r.body}},...overrides,
  });
  vm.runInContext(readFileSync(path.join(__dirname,'../web/maps.js'),'utf8'),context);
  vm.runInContext(readFileSync(path.join(__dirname,'../web/addresses.js'),'utf8'),context);
  vm.runInContext(readFileSync(path.join(__dirname,'../web/features.js'),'utf8'),context);
  vm.runInContext(readFileSync(path.join(__dirname,'../web/catalog.js'),'utf8'),context);
  vm.runInContext(readFileSync(path.join(__dirname,'../web/app.js'),'utf8'),context);
  vm.runInContext("token='unit-test-token'",context);
  return {context,elements,requests,responses};
}

const dish={id:'D1',name:'Masala dosa',restaurant_name:'Test Kitchen',price:150,rating:4.7,eta_minutes:22,allergens:['dairy','tree_nut'],veg_type:'veg',jain_friendly:false,spice_level:4};
const cart=quantity=>({items:quantity?[{dish,quantity,subtotal:150*quantity}]:[],total:150*quantity,eta_minutes:quantity?22:0});
const result=(quantity,action='preview')=>({cart:cart(quantity),action,message:'Cart updated.',events:[{name:'add_to_cart',success:true,duration_ms:1}],choices:[],order_id:null});
function button(h,label){const b=h.elements.get('cartItems').querySelectorAll('button').find(b=>b.attributes['aria-label']===label);assert.ok(b,label);return b}

const restaurant={id:'R1',name:'Test Kitchen',city:'Pune',cuisine:'South Indian',rating:4.8,min_price:150,eta_minutes:22,matching_dishes:[dish]};
const discovery=(rows=[restaurant],items=[dish],menu=null)=>({city:'Pune',restaurants:rows,restaurant:menu,dishes:items,recommendation_reasons:{D1:['Fits the saved diet.']}});

test('personal sections reuse dish cards, current cart quantities and comparison controls',async()=>{
  const h=harness();const personal={...dish,id:'P1',name:'Personal pick'};
  h.responses.push({body:{...discovery(),sections:[{title:'Inspired by your tastes',subtitle:'Based on saved cuisines.',dishes:[personal]}]}});
  await h.context.TwiggyCatalog.load();h.context.TwiggyCatalog.updateCart({items:[{dish:personal,quantity:2}],total:300});
  const section=h.elements.get('personalSections');assert.equal(section.hidden,false);assert.ok(section.textContent.includes('2 in your cart'));
  assert.ok(section.textContent.includes('Based on saved cuisines.'));assert.ok(section.querySelectorAll('button').find(b=>b.attributes['aria-label']==='Compare Personal pick'));
  section.querySelectorAll('button').find(b=>b.attributes['aria-label']==='View details: Personal pick').onclick();
  assert.equal(h.elements.get('detailName').textContent,'Personal pick');assert.equal(h.requests.length,1);
});

test('comparison caps selections, revalidates data, shows cart totals and adds through shared controller',async()=>{
  const h=harness(),dishes=[dish,...[2,3,4].map(n=>({...dish,id:'D'+n,name:'Choice '+n,price:n*100}))];
  h.responses.push({body:discovery([restaurant],dishes)});await h.context.TwiggyCatalog.load();
  const toggle=name=>h.elements.get('catalogDishes').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Compare '+name).onclick();
  toggle(dish.name);assert.equal(h.elements.get('openComparison').disabled,true);toggle('Choice 2');toggle('Choice 3');toggle('Choice 4');
  assert.ok(h.elements.get('compareNotice').textContent.includes('up to three'));assert.ok(h.elements.get('compareCount').textContent.includes('3 of 3'));
  h.responses.push({body:{dishes:dishes.slice(0,2),unavailable:['D3'],cart_total:450,recommendation_reasons:{D1:['Proposed cart exceeds your limit.']}}});
  await h.elements.get('openComparison').onclick();assert.equal(h.elements.get('comparisonDialog').open,true);
  assert.ok(h.requests[1].url.includes('ids=D1%2CD2%2CD3'));assert.ok(h.elements.get('comparisonContent').textContent.includes('₹600'));
  assert.ok(h.elements.get('comparisonContent').textContent.includes('dairy, tree nut'));assert.ok(h.elements.get('comparisonError').textContent.includes('removed'));
  assert.ok(h.elements.get('compareCount').textContent.includes('2 of 3'));
  h.responses.push({body:result(1)},{body:discovery([restaurant],dishes)});
  await h.elements.get('comparisonContent').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Add Masala dosa from comparison').onclick();
  assert.deepEqual(JSON.parse(h.requests[2].body),{mode:'add',dish_id:'D1',quantity:1});assert.equal(h.elements.get('comparisonDialog').open,false);
  h.context.TwiggyCatalog.deliveryChanged(true);assert.equal(h.elements.get('compareTray').hidden,true);
});

test('late comparison response and address book cannot repaint another session',async()=>{
  const pending=[];const h=harness({fetch:()=>new Promise(resolve=>pending.push(resolve))});
  const opening=h.elements.get('addressesButton').onclick();h.context.TwiggyAddresses.reset();
  pending[0]({ok:true,json:async()=>({addresses:[{id:'old',label:'Private old address',address:'Secret',city:'Pune'}]})});await opening;
  assert.equal(h.elements.get('addressList').textContent,'');assert.equal(h.elements.get('addressDialog').open,false);
  // Read-only comparison requests must also be invalidated by profile changes.
  pending.length=0;const loading=h.context.TwiggyCatalog.load();pending[0]({ok:true,json:async()=>discovery([restaurant],[dish,{...dish,id:'D2',name:'Second'}])});await loading;
  for(const name of [dish.name,'Second'])h.elements.get('catalogDishes').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Compare '+name).onclick();
  const comparing=h.elements.get('openComparison').onclick();h.context.TwiggyCatalog.reset();
  pending[1]({ok:true,json:async()=>({dishes:[dish],unavailable:[],cart_total:0,recommendation_reasons:{}})});await comparing;
  assert.equal(h.elements.get('comparisonContent').textContent,'');assert.equal(h.elements.get('comparisonDialog').open,false);
});

test('address form saves privately, edits and deletes without cart writes, and validates coordinate pairs',async()=>{
  const h=harness(),entry={id:'a1',label:'Home',address:'<b>Demo street</b>',city:'Pune',lat:null,lng:null};
  h.responses.push({body:{addresses:[entry]}});await h.elements.get('addressesButton').onclick();
  assert.ok(h.elements.get('addressList').textContent.includes('<b>Demo street</b>'));assert.equal(h.elements.get('addressList').querySelectorAll('b').length,0);
  await h.elements.get('addressList').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Edit address Home').onclick();
  assert.equal(h.elements.get('savedaddress').value,entry.address);h.elements.get('savedlabel').value='Work';h.elements.get('savedlat').value='18';
  await h.elements.get('addressForm').onsubmit({preventDefault(){}});assert.ok(h.elements.get('addressError').textContent.includes('both'));assert.equal(h.requests.length,1);
  h.elements.get('savedlat').value='';h.responses.push({body:{addresses:[{...entry,label:'Work'}]}});await h.elements.get('addressForm').onsubmit({preventDefault(){}});
  assert.equal(h.requests[1].method,'PUT');assert.equal(JSON.parse(h.requests[1].body).label,'Work');
  h.responses.push({body:{addresses:[]}});await h.elements.get('addressList').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Delete address Work').onclick();
  assert.equal(h.requests[2].method,'DELETE');assert.ok(!h.requests.some(r=>r.url.startsWith('/api/cart')||r.url==='/api/profile'));
});

test('using a saved address refreshes the profile and cart but revokes the old checkout review',async()=>{
  const h=harness(),entry={id:'a1',label:'Work',address:'Demo office',city:'Pune',lat:null,lng:null};
  vm.runInContext("profile={city:'Pune',diet:'veg',allergens:[],budget:500,address:'Old demo'};mayConfirm=true",h.context);
  h.context.renderCart(cart(1));h.elements.get('orderReview').hidden=false;assert.equal(h.elements.get('confirm').disabled,false);
  h.responses.push({body:{addresses:[entry]}});await h.elements.get('addressesButton').onclick();
  const updated={city:'Pune',diet:'veg',allergens:[],budget:500,address:entry.address,lat:null,lng:null};
  h.responses.push({body:{profile:updated}},{body:updated},{body:cart(1)},{body:{configured:false}},{body:{cart:cart(1),messages:[],choices:[]}},{body:discovery()});
  await h.elements.get('addressList').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Deliver to Work').onclick();
  assert.equal(h.requests[1].url,'/api/addresses/a1/select');assert.equal(h.requests[1].method,'POST');
  assert.equal(h.elements.get('confirm').disabled,true);assert.equal(h.elements.get('orderReview').hidden,true);
  assert.ok(h.elements.get('addressList').textContent.includes('Current delivery address'));assert.ok(h.elements.get('addressStatus').textContent.includes('new order preview'));
  assert.ok(!h.requests.some(r=>r.url==='/api/chat'||r.url==='/api/cart/edit'));
});

test('restaurant deep links show facts, local menu groups/search and dish details',async()=>{
  const h=harness({location:{search:'?restaurant=R1',reload(){}}});
  const rice={...dish,id:'RICE',name:'Jeera Rice'},dessert={...dish,id:'SWEET',name:'Gulab Jamun'};
  h.responses.push({body:discovery([], [dish,rice,dessert],{...restaurant,is_open:true,open_hours:'10:00-23:00'})});
  await h.context.TwiggyCatalog.load();assert.ok(h.requests[0].url.includes('restaurant_id=R1'));
  assert.ok(h.elements.get('restaurantHours').textContent.includes('10:00-23:00'));
  await h.elements.get('menuGroups').querySelectorAll('button').find(b=>b.textContent==='Rice & biryani (1)').onclick();
  assert.ok(h.elements.get('menuDishes').textContent.includes('Jeera Rice'));assert.ok(!h.elements.get('menuDishes').textContent.includes('Masala dosa'));
  h.elements.get('menuQuery').value='missing';h.elements.get('menuQuery').oninput();assert.equal(h.elements.get('menuEmpty').hidden,false);
  h.elements.get('menuQuery').value='';h.elements.get('menuQuery').oninput();
  h.elements.get('menuDishes').querySelectorAll('button').find(b=>b.attributes['aria-label']==='View details: Jeera Rice').onclick();
  assert.equal(h.elements.get('dishDialog').open,true);assert.ok(h.elements.get('detailBody').textContent.includes('dairy, tree nut'));
  assert.ok(h.elements.get('detailImage').querySelectorAll('img').some(node=>node.attributes.src==='/static/assets/dishes/jeera-rice.webp'&&node.attributes.loading==='lazy'));
  assert.equal(h.requests.length,1);
});

test('unknown dish names render neutral placeholder instead of a mismatched dish photo',async()=>{
  const h=harness();
  const mystery={...dish,id:'MYST',name:'Mystery Chef Creation (Large)'};
  h.responses.push({body:discovery([restaurant],[mystery])});
  await h.context.TwiggyCatalog.load();
  const img=h.elements.get('catalogDishes').querySelectorAll('img');
  assert.equal(img.length,0);
  assert.ok(h.elements.get('catalogDishes').querySelectorAll('.food-placeholder').length===1);
});

test('favourites save explicitly, show unavailable items and remove without changing the cart',async()=>{
  const h=harness();h.responses.push({body:{...discovery(),favourites:{restaurant:[],dish:[]}}});await h.context.TwiggyCatalog.load();
  h.responses.push({body:{favourites:{restaurant:['R1'],dish:[]}}});
  await h.elements.get('catalogRestaurants').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Save Test Kitchen to favourites').onclick();
  assert.deepEqual(JSON.parse(h.requests[1].body),{kind:'restaurant',item_id:'R1',saved:true});assert.equal(h.requests[1].method,'PUT');
  assert.equal(h.elements.get('catalogRestaurants').querySelectorAll('button').find(b=>b.attributes['aria-pressed']==='true').disabled,false);
  const item={id:'R1',kind:'restaurant',name:'Test Kitchen',restaurant_id:'R1',restaurant_name:'Test Kitchen',city:'Pune',cuisine:'South Indian',available:false,reason:'Restaurant is closed'};
  h.responses.push({body:{favourites:{restaurant:['R1'],dish:[]},items:[item]}});await h.elements.get('favouritesButton').onclick();
  const buttons=h.elements.get('favouritesList').querySelectorAll('button');assert.equal(buttons[0].disabled,true);assert.ok(h.elements.get('favouritesList').textContent.includes('Restaurant is closed'));
  h.responses.push({body:{favourites:{restaurant:[],dish:[]}}});await buttons[1].onclick();
  assert.ok(h.elements.get('favouritesList').textContent.includes('Nothing saved yet'));assert.ok(!h.requests.some(r=>r.url.startsWith('/api/cart')));
});

test('smart search exposes keyboard options and opens a restaurant without retaining the home query',async()=>{
  const h=harness();h.elements.get('catalogQuery').value='do';
  h.responses.push({body:{restaurants:[restaurant],dishes:[{...dish,restaurant_id:'R1'}]}});await h.elements.get('catalogQuery').oninput();
  assert.ok(h.requests[0].url.includes('/api/search/suggestions?'));assert.equal(h.elements.get('catalogQuery').attributes['aria-expanded'],'true');
  assert.ok(h.elements.get('suggestionList').textContent.includes('Dish · Test Kitchen'));
  h.elements.get('catalogQuery').onkeydown({key:'ArrowDown',preventDefault(){}});assert.equal(h.elements.get('catalogQuery').attributes['aria-activedescendant'],'suggestion-0');
  h.responses.push({body:discovery([], [dish],restaurant)},{body:{queries:['do']}});
  await h.elements.get('catalogQuery').onkeydown({key:'Enter',preventDefault(){}});
  assert.ok(h.requests[1].url.includes('restaurant_id=R1'));assert.ok(!h.requests[1].url.includes('query='));assert.equal(h.elements.get('searchPanel').hidden,true);
  assert.equal(h.requests[2].url,'/api/search/recent');assert.ok(!h.requests.some(r=>r.url.startsWith('/api/cart')));
});

test('recent searches are literal text and Escape closes suggestions',async()=>{
  const h=harness();h.responses.push({body:{queries:['<img src=x> dosa']}});await h.elements.get('catalogQuery').onfocus();
  assert.ok(h.elements.get('suggestionList').textContent.includes('<img src=x> dosa'));assert.equal(h.elements.get('suggestionList').querySelectorAll('img').length,0);
  h.elements.get('catalogQuery').onkeydown({key:'Escape'});assert.equal(h.elements.get('searchPanel').hidden,true);
});

test('stale suggestions and late owned favourites cannot repaint after session expiry',async()=>{
  const pending=[];const h=harness({fetch:()=>new Promise(resolve=>pending.push(resolve))});
  h.elements.get('catalogQuery').value='old';const old=h.elements.get('catalogQuery').oninput();
  h.elements.get('catalogQuery').value='new';const current=h.elements.get('catalogQuery').oninput();
  pending[1]({ok:true,json:async()=>({restaurants:[{...restaurant,name:'Current Kitchen'}],dishes:[]})});await current;
  pending[0]({ok:true,json:async()=>({restaurants:[{...restaurant,name:'Stale Kitchen'}],dishes:[]})});await old;
  assert.ok(h.elements.get('suggestionList').textContent.includes('Current Kitchen'));assert.ok(!h.elements.get('suggestionList').textContent.includes('Stale Kitchen'));
  const favourites=h.elements.get('favouritesButton').onclick();h.context.sessionExpired();
  pending[2]({ok:true,json:async()=>({favourites:{restaurant:['PRIVATE'],dish:[]},items:[{name:'Private Kitchen'}]})});await favourites;
  assert.equal(h.elements.get('favouritesDialog').open,false);assert.equal(h.elements.get('favouritesList').textContent,'');assert.equal(h.elements.get('suggestionList').textContent,'');
});

test('a search completing after an account change cannot save its query to the new account',async()=>{
  const pending=[],calls=[];const h=harness({fetch:(url,options)=>{calls.push({url,options});return new Promise(resolve=>pending.push(resolve))}});
  h.elements.get('catalogQuery').value='private previous search';const previous=h.elements.get('catalogSearch').onsubmit({preventDefault(){}});
  h.context.sessionExpired();vm.runInContext("token='new-account'",h.context);const current=h.context.TwiggyCatalog.load();
  pending[1]({ok:true,json:async()=>discovery()});await current;
  pending[0]({ok:true,json:async()=>discovery()});await previous;
  assert.equal(calls.length,2);assert.ok(calls.every(call=>!call.url.startsWith('/api/search/recent')));
});

test('focus scrolling preserves the pending recent-search lookup and clicking can reopen it',async()=>{
  const listeners={},timers=new Map();let next=0;
  const h=harness({addEventListener:(name,fn)=>listeners[name]=fn,setTimeout:fn=>{timers.set(++next,fn);return next},clearTimeout:id=>timers.delete(id)});
  h.elements.get('catalogQuery').onfocus();listeners.scroll();listeners.resize();assert.equal(timers.size,1);assert.equal(h.requests.length,0);
  h.responses.push({body:{queries:['rice']}});await [...timers.values()].at(-1)();assert.equal(h.elements.get('searchPanel').hidden,false);
  listeners.scroll();assert.equal(h.elements.get('searchPanel').hidden,true);
  h.elements.get('catalogQuery').onclick();h.responses.push({body:{queries:['rice']}});await [...timers.values()].at(-1)();
  assert.equal(h.elements.get('searchPanel').hidden,false);assert.equal(h.requests.length,2);
});

test('reopening the same saved restaurant does not duplicate browser history',async()=>{
  let search='?restaurant=R1';const pushed=[];
  const h=harness({location:{get search(){return search},reload(){}},history:{pushState(_state,_title,url){pushed.push(url);search=url.includes('?')?'?'+url.split('?')[1]:''},replaceState(){}}});
  h.responses.push({body:discovery([], [dish],restaurant)});await h.context.TwiggyCatalog.load();
  h.responses.push({body:{favourites:{restaurant:['R1'],dish:[]},items:[{...restaurant,kind:'restaurant',restaurant_id:'R1',available:true}]}});await h.elements.get('favouritesButton').onclick();
  h.responses.push({body:discovery([], [dish],restaurant)});await h.elements.get('favouritesList').querySelectorAll('button')[0].onclick();assert.deepEqual(pushed,[]);
  h.responses.push({body:discovery()});await h.elements.get('catalogBack').onclick();assert.deepEqual(pushed,['/']);assert.equal(h.elements.get('catalogHome').hidden,false);
});

test('hero search reveals fresh results after loading and never mutates the cart',async()=>{
  const h=harness(),revealed=[];h.elements.get('catalogHome').scrollIntoView=options=>revealed.push(options.block);
  h.elements.get('catalogQuery').value='dosa';h.responses.push({body:discovery()},{body:{queries:['dosa']}});
  await h.elements.get('catalogSearch').onsubmit({preventDefault(){}});
  assert.equal(h.requests[0].url,'/api/discovery?limit=20&query=dosa');assert.deepEqual(revealed,['start']);assert.equal(h.requests[1].url,'/api/search/recent');assert.ok(!h.requests.some(r=>r.url.startsWith('/api/cart')));
  h.responses.push({ok:false,status:500,body:{message:'Unavailable'}});
  await h.elements.get('catalogSearch').onsubmit({preventDefault(){}});assert.deepEqual(revealed,['start']);
});

test('custom browse filters send typed catalogue parameters without mutating the cart',async()=>{
  const h=harness();h.context.renderCart(cart(1));h.elements.get('customFilters').onclick();
  for(const [id,value] of Object.entries({customPrice:'275',customEta:'28',customRating:'4.2',customDiet:'jain',customMinSpice:'2',customMaxSpice:'4'}))h.elements.get(id).value=value;
  h.elements.get('filterAllergens').querySelectorAll('input').find(input=>input.value==='soy').checked=true;
  h.responses.push({body:discovery()});await h.elements.get('customFilterForm').onsubmit({preventDefault(){}});
  const url=new URL('http://test'+h.requests[0].url);
  assert.deepEqual(Object.fromEntries(url.searchParams),{limit:'20',max_price:'275',max_eta_minutes:'28',min_rating:'4.2',diet:'jain',min_spice:'2',max_spice:'4',allergens:'soy'});
  assert.equal(h.elements.get('catalogPrice').value,'275');assert.equal(h.elements.get('filterDialog').open,false);
  assert.ok(h.elements.get('filterTags').textContent.includes('Exclude soy'));
  assert.equal(h.elements.get('total').textContent,'₹150');assert.ok(!h.requests.some(r=>r.method==='POST'));
  h.responses.push({body:discovery()});await h.elements.get('catalogReset').onclick();
  assert.equal(h.requests.at(-1).url,'/api/discovery?limit=20');assert.equal(h.elements.get('filterTags').textContent,'');
});

test('invalid custom ranges keep the dialog open and do not request food',async()=>{
  const h=harness();h.elements.get('customFilters').onclick();
  h.elements.get('customMinSpice').value='5';h.elements.get('customMaxSpice').value='2';
  await h.elements.get('customFilterForm').onsubmit({preventDefault(){}});
  assert.ok(h.elements.get('filterError').textContent.includes('Minimum spice'));assert.equal(h.requests.length,0);assert.equal(h.elements.get('filterDialog').open,true);
  h.elements.get('customMinSpice').value='';h.elements.get('customMaxSpice').value='';h.elements.get('customEta').value='1.5';
  await h.elements.get('customFilterForm').onsubmit({preventDefault(){}});assert.equal(h.requests.length,0);
  h.context.sessionExpired();assert.equal(h.elements.get('filterDialog').open,false);assert.equal(h.elements.get('customEta').value,'');
});

test('tracking displays each real lifecycle status and stops safely for cancellation or unknown status',()=>{
  const h=harness();
  for(const [status,label] of Object.entries({PLACED:'Order placed',ACCEPTED:'Order accepted',PREPARING:'Preparing your meal',OUT_FOR_DELIVERY:'Out for delivery',DELIVERED:'Delivered',CANCELLED:'Order cancelled'})){
    h.context.renderTracking({status});assert.equal(h.elements.get('tracking').dataset.stage,status);assert.equal(h.elements.get('trackingStatus').textContent,label);
    const current=h.elements.get('progress').children.filter(li=>li.attributes['aria-current']==='step');assert.equal(current.length,1);
    assert.equal(h.elements.get('progress').children.length,status==='CANCELLED'?1:5);
  }
  h.elements.get('pauseMotion').onclick();assert.equal(h.elements.get('tracking').dataset.motion,'paused');assert.equal(h.elements.get('pauseMotion').attributes['aria-pressed'],'true');
  h.elements.get('pauseMotion').onclick();assert.equal(h.elements.get('tracking').dataset.motion,'running');
  h.context.renderTracking({status:'not-a-status'});assert.equal(h.elements.get('tracking').dataset.stage,'');assert.equal(h.elements.get('trackingStatus').textContent,'Status unavailable');
  h.context.sessionExpired();assert.equal(h.elements.get('tracking').hidden,true);assert.equal(h.elements.get('trackingStatus').textContent,'');
});

test('marketplace loads restaurants and menus before chat and adds through the shared cart controller',async()=>{
  const h=harness();h.responses.push({body:discovery()});
  await h.context.TwiggyCatalog.load();
  assert.ok(h.elements.get('catalogRestaurants').textContent.includes('Test Kitchen'));
  assert.equal(h.elements.get('restaurantSection').hidden,false);
  h.responses.push({body:discovery([], [dish], restaurant)});
  await h.elements.get('catalogRestaurants').querySelectorAll('button')[0].onclick();
  assert.ok(h.requests[1].url.includes('restaurant_id=R1'));
  assert.equal(h.elements.get('catalogMenu').hidden,false);
  h.responses.push({body:result(1)},{body:discovery([], [dish],restaurant)});
  await h.elements.get('menuDishes').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Add Masala dosa to cart').onclick();
  const posted=h.requests.find(r=>r.method==='POST');
  assert.deepEqual(JSON.parse(posted.body),{mode:'add',dish_id:'D1',quantity:1});
  assert.equal(h.elements.get('total').textContent,'₹150');
  assert.ok(h.elements.get('catalogNotice').textContent.includes('Review'));
});

test('discovery ignores older search responses and clears private results after expiry',async()=>{
  const pending=[];
  const h=harness({fetch:()=>new Promise(resolve=>pending.push(resolve))});
  const first=h.context.TwiggyCatalog.load();
  h.elements.get('catalogQuery').value='new search';
  const second=h.context.TwiggyCatalog.load();
  pending[1]({ok:true,json:async()=>discovery([{...restaurant,name:'Current Kitchen'}])});await second;
  pending[0]({ok:true,json:async()=>discovery([{...restaurant,name:'Outdated Kitchen'}])});await first;
  assert.ok(h.elements.get('catalogRestaurants').textContent.includes('Current Kitchen'));
  assert.ok(!h.elements.get('catalogRestaurants').textContent.includes('Outdated Kitchen'));
  h.elements.get('askGenie').onclick();assert.equal(h.elements.get('assistantDialog').open,true);
  h.context.sessionExpired();
  assert.equal(h.elements.get('catalogRestaurants').textContent,'');
  assert.equal(h.elements.get('assistantDialog').open,false);
});

test('empty or failed discovery does not invent results and offers a retry',async()=>{
  const h=harness();h.responses.push({body:discovery([],[])});
  await h.context.TwiggyCatalog.load();
  assert.ok(h.elements.get('catalogStatus').textContent.includes('No matches'));
  assert.equal(h.elements.get('catalogDishes').children.length,0);
  h.responses.push(new Error('Connection unavailable'));
  await h.context.TwiggyCatalog.load();
  assert.equal(h.elements.get('catalogRetry').hidden,false);
  assert.equal(h.elements.get('catalogSearchButton').disabled,false);
});

test('constraint panel separates hard request limits from the saved budget and clears on expiry',()=>{
  const h=harness();
  h.context.renderConstraints({saved:{budget:500},current:{diet:'veg',excluded:['peanut','tree_nut'],max_total:300,max_eta:30,min_spice:4},has_request:true});
  const text=h.elements.get('constraintSummary').textContent;
  for(const value of ['Vegetarian','peanut, tree nut','₹300','30 min','4–5'])assert.ok(text.includes(value),value);
  assert.ok(h.elements.get('constraintNote').textContent.includes('₹500 (preference)'));
  h.context.sessionExpired();
  assert.equal(h.elements.get('constraintChips').children.length,0);
  assert.equal(h.elements.get('activeConstraints').open,false);
});

test('why-this-dish explanations use literal server text and do not change cart selection',()=>{
  const h=harness();
  h.context.renderChoices({choices:[dish],recommendation_reasons:{D1:['Projected cart ₹300 fits your limit.','<img src=x onerror=alert(1)>']}});
  const section=h.elements.get('dishChoices');
  assert.ok(section.textContent.includes('Why this dish?'));
  assert.ok(section.textContent.includes('Projected cart ₹300 fits'));
  assert.ok(section.textContent.includes('<img src=x onerror=alert(1)>'));
  assert.equal(section.querySelectorAll('img').length,0);
  assert.equal(section.querySelectorAll('button')[0].disabled,false);
});

test('dashboard displays case failures and owned metrics without rendering private trace arguments',async()=>{
  const h=harness();
  h.responses.push({body:{evaluation:{available:true,count:1,passed:0,violations:0,mean_latency_ms:10,mode:'Deterministic',generated_at:123,cases:[{id:20,text:'A dessert under 150',success:false,failures:['no_matching_food'],violations:[],latency_ms:10,total:0,tool_calls:1,events:[{name:'search_restaurants',success:true,duration_ms:4,arguments:{max_price:150,token:'PRIVATE-KEY'}}]}]},activity:{count:1,safety_stops:1,clarifications:0,mean_latency_ms:25,model_successes:0,model_attempts:1,fallbacks:1,input_tokens:20,output_tokens:0,usage_complete:false,fallback_reasons:{http_429:1},tools:[],turns:[]}}});
  await h.elements.get('dashboardButton').onclick();
  assert.equal(h.elements.get('dashboardDialog').open,true);
  assert.ok(h.elements.get('evaluationDetail').textContent.includes('no_matching_food'));
  assert.ok(h.elements.get('activitySummary').textContent.includes('Usage is incomplete'));
  assert.ok(!h.elements.get('evaluationDetail').textContent.includes('PRIVATE-KEY'));
  h.context.sessionExpired();
  assert.equal(h.elements.get('dashboardDialog').open,false);
  assert.equal(h.elements.get('activitySummary').textContent,'');
});

test('dashboard treats a missing report as unavailable and recovers its refresh control on error',async()=>{
  const h=harness();
  h.responses.push({body:{evaluation:{available:false},activity:{count:0,safety_stops:0,clarifications:0,mean_latency_ms:null,model_successes:0,model_attempts:0,fallbacks:0,input_tokens:0,output_tokens:0,usage_complete:true,fallback_reasons:{},tools:[],turns:[]}}});
  await h.elements.get('dashboardButton').onclick();
  assert.ok(h.elements.get('evaluationSummary').textContent.includes('No completed practice evaluation snapshot'));
  assert.equal(h.elements.get('evaluationCases').disabled,true);
  h.responses.push(new Error('Connection unavailable'));
  await h.elements.get('refreshDashboard').onclick();
  assert.equal(h.elements.get('dashboardError').textContent,'Connection unavailable');
  assert.equal(h.elements.get('refreshDashboard').disabled,false);
});

test('cart renders accessible controls, prices, ratings, ETA and allergen labels',()=>{
  const h=harness();h.context.renderCart(cart(2));
  const text=h.elements.get('cartItems').textContent;
  for(const value of ['Masala dosa','₹150 each','4.7','22 min','dairy, tree nut','₹300'])assert.ok(text.includes(value),value);
  for(const label of ['Increase quantity of Masala dosa','Decrease quantity of Masala dosa','Remove Masala dosa'])assert.equal(button(h,label).disabled,false);
  assert.equal(h.elements.get('cartCount').textContent,'2');
});

test('mobile cart summary follows quantity and total, including empty carts',()=>{
  const h=harness();
  for(const [quantity,summary,total] of [[2,'Your meal · 2 items','₹300'],[1,'Your meal · 1 item','₹150'],[0,'Your meal · 0 items','₹0']]){
    h.context.renderCart(cart(quantity));
    assert.equal(h.elements.get('mobileCartSummary').textContent,summary);
    assert.equal(h.elements.get('mobileCartTotal').textContent,total);
  }
});

test('request activity is exposed to assistive technology',()=>{
  const h=harness();
  h.context.setBusy(true);
  assert.equal(h.elements.get('messages').attributes['aria-busy'],'true');
  assert.equal(h.elements.get('send').disabled,true);
  h.context.setBusy(false);
  assert.equal(h.elements.get('messages').attributes['aria-busy'],'false');
  assert.equal(h.elements.get('send').disabled,false);
});

test('mobile cart reuses the live panel, restores it on close and closes on desktop resize',()=>{
  let resized;
  const media={matches:true,addEventListener(name,fn){resized=fn}};
  const h=harness({matchMedia:()=>media}),dialog=h.elements.get('mobileCartDialog'),panel=h.elements.get('cartPanel');
  h.elements.get('openMobileCart').onclick();
  assert.equal(dialog.open,true);
  assert.equal(panel.parent,dialog);
  h.context.renderCart(cart(2));
  assert.equal(h.elements.get('total').textContent,'₹300');
  h.elements.get('closeMobileCart').onclick();
  assert.equal(dialog.open,false);
  assert.equal(panel.parent,h.elements.get('workspace'));
  h.elements.get('openMobileCart').onclick();
  media.matches=false;resized({matches:false});
  assert.equal(dialog.open,false);
  assert.equal(panel.parent,h.elements.get('workspace'));
  h.elements.get('openMobileCart').onclick();
  assert.equal(dialog.open,false);
});

test('completed dish results scroll to the choices heading while streaming scrolls to the reply',()=>{
  const h=harness(),messages=h.elements.get('messages');
  h.context.renderChoices({choices:[dish]});
  messages.top=100;messages.scrollTop=200;h.elements.get('dishChoices').top=180;
  h.context.scroll(true);
  assert.equal(messages.scrollTop,264);
  h.context.scroll();
  assert.equal(messages.scrollTop,500);
});

test('dish dietary labels distinguish vegetarian, egg and non-vegetarian options',()=>{
  const h=harness();
  h.context.renderChoices({choices:[dish,{...dish,id:'D2',veg_type:'egg'},{...dish,id:'D3',veg_type:'nonveg'}]});
  const diets=h.elements.get('dishChoices').querySelectorAll('div').filter(el=>el.className?.startsWith('dish-diet '));
  assert.equal(diets.length,3);
  assert.ok(diets[0].textContent.includes('Vegetarian'));
  assert.ok(diets[1].textContent.includes('Contains egg'));
  assert.ok(diets[1].className.includes('egg-diet'));
  assert.ok(diets[2].textContent.includes('Non-vegetarian'));
  assert.ok(diets[2].className.includes('nonveg-diet'));
});

test('plus posts absolute quantity, renders new total and requires a fresh preview',async()=>{
  const h=harness();h.context.renderCart(cart(1));h.responses.push({body:result(2)});
  await button(h,'Increase quantity of Masala dosa').onclick();
  assert.equal(h.requests[0].url,'/api/cart/edit');
  assert.deepEqual(JSON.parse(h.requests[0].body),{dish_id:'D1',quantity:2,mode:'set'});
  assert.equal(h.elements.get('total').textContent,'₹300');
  assert.equal(h.elements.get('confirm').disabled,false);
  assert.ok(h.elements.get('messages').textContent.includes('add_to_cart'));
});

test('minus at one removes the item and disables confirmation',async()=>{
  const h=harness();h.context.renderCart(cart(1));h.responses.push({body:result(0,'cart')});
  await button(h,'Decrease quantity of Masala dosa').onclick();
  assert.equal(JSON.parse(h.requests[0].body).quantity,0);
  assert.equal(h.elements.get('total').textContent,'₹0');
  assert.equal(h.elements.get('confirm').disabled,true);
  assert.ok(h.elements.get('cartItems').textContent.includes('Your cart is empty'));
});

test('remove sends removal mode',async()=>{
  const h=harness();h.context.renderCart(cart(2));h.responses.push({body:result(0,'cart')});
  await button(h,'Remove Masala dosa').onclick();
  assert.equal(JSON.parse(h.requests[0].body).mode,'remove');
});

test('busy controls and the 99-item cap are enforced in the UI',()=>{
  const h=harness();h.context.renderCart(cart(99));
  assert.equal(button(h,'Increase quantity of Masala dosa').disabled,true);
  h.context.setBusy(true);
  assert.ok(h.elements.get('cartItems').querySelectorAll('button').every(b=>b.disabled));
  h.context.setBusy(false);
  assert.equal(button(h,'Increase quantity of Masala dosa').disabled,true);
  assert.equal(button(h,'Remove Masala dosa').disabled,false);
});

test('dish choices render details as text and selecting a card sends choose mode',async()=>{
  const h=harness();h.context.renderChoices({choices:[dish],choice_replace_id:null});
  const section=h.elements.get('dishChoices');
  for(const value of ['₹150','4.7 / 5','22 min ETA','dairy, tree nut','Vegetarian','Spice: 4 / 5'])assert.ok(section.textContent.includes(value),value);
  const select=section.querySelectorAll('button')[0];h.responses.push({body:result(1)});
  await select.onclick();
  assert.deepEqual(JSON.parse(h.requests[0].body),{dish_id:'D1',mode:'choose'});
  h.context.renderChoices({choices:[{...dish,name:'<img src=x onerror=alert(1)>'}],choice_replace_id:'D1'});
  assert.ok(h.elements.get('dishChoices').textContent.includes('<img src=x onerror=alert(1)>'));
  assert.equal(h.elements.get('dishChoices').querySelectorAll('img').length,0);
  assert.equal(h.elements.get('dishChoices').querySelectorAll('button')[0].disabled,true);
});

test('failed mutation is not retried and confirmation stays disabled',async()=>{
  const h=harness();h.context.renderCart(cart(1));
  h.responses.push(new Error('Connection lost'),{body:cart(1)});
  await button(h,'Increase quantity of Masala dosa').onclick();
  assert.equal(h.requests.filter(r=>r.method==='POST').length,1);
  assert.equal(h.requests[1].url,'/api/cart');
  assert.equal(h.elements.get('confirm').disabled,true);
  assert.equal(h.elements.get('total').textContent,'₹150');
  assert.ok(h.elements.get('messages').textContent.includes('Connection lost'));
});

test('budget refusal retains the displayed cart and blocks confirmation',async()=>{
  const h=harness();h.context.renderCart(cart(1));h.responses.push({body:result(1,'clarify')});
  await button(h,'Increase quantity of Masala dosa').onclick();
  assert.equal(h.elements.get('total').textContent,'₹150');
  assert.equal(h.elements.get('confirm').disabled,true);
});

test('provider configuration is distinguished from real model use',()=>{
  const h=harness();
  h.context.renderInterpreter({provider:'groq',configured:true,mode:'configured'});
  assert.equal(h.elements.get('agentMode').textContent,'Groq configured');
  assert.equal(h.elements.get('agentNotice').hidden,true);
  h.context.renderInterpreter({provider:'groq',configured:true,mode:'llm'});
  assert.equal(h.elements.get('agentMode').textContent,'Groq used');
});

test('rate-limit fallback is visible and does not claim model success',()=>{
  const h=harness();
  h.context.renderInterpreter({provider:'groq',configured:true,mode:'fallback',reason:'http_429'});
  assert.equal(h.elements.get('agentMode').textContent,'Offline fallback');
  assert.equal(h.elements.get('agentNotice').hidden,false);
  assert.ok(h.elements.get('agentNotice').textContent.includes('rate limited'));
});

test('structured order review shows address, quantities, totals and warnings',()=>{
  const h=harness();
  h.context.TwiggyFeatures.review({cart:cart(2),address:'Demo street, Bengaluru',over_default_budget:true,requires_extra_confirmation:true,expires_in_seconds:300});
  assert.equal(h.elements.get('orderReview').hidden,false);
  assert.ok(h.elements.get('reviewItems').textContent.includes('2 × Masala dosa'));
  assert.ok(h.elements.get('reviewAddress').textContent.includes('Demo street'));
  assert.ok(h.elements.get('reviewTotals').textContent.includes('₹300'));
  assert.ok(h.elements.get('reviewWarning').textContent.includes('two separate confirmations'));
  h.context.TwiggyFeatures.review({cart:cart(1),address:'Demo',expires_at:1});
  assert.equal(h.elements.get('confirm').disabled,true);
  assert.ok(h.elements.get('reviewExpiry').textContent.includes('expired'));
});

test('voice starts only on click and leaves a transcript without submitting',()=>{
  let constructed=0,started=0,instance;
  class Recognition {constructor(){constructed++;instance=this}start(){started++}stop(){}abort(){}}
  const h=harness({SpeechRecognition:Recognition});h.elements.get('voiceLanguage').value='en-IN';
  assert.equal(constructed,0);assert.equal(started,0);
  h.elements.get('voiceInput').onclick();
  assert.equal(started,1);assert.equal(instance.lang,'en-IN');
  instance.onresult({results:[[{transcript:'do dosa bina moongfali'}]]});
  assert.equal(h.elements.get('messageInput').value,'do dosa bina moongfali');
  assert.equal(h.elements.get('voiceInputLabel').textContent,'Stop listening');
  instance.onend();assert.equal(h.elements.get('voiceInputLabel').textContent,'Speak');assert.equal(h.elements.get('voiceInput').attributes['aria-pressed'],'false');
  assert.equal(h.requests.length,0);
});

test('read reply is explicit and uses the latest assistant text',()=>{
  const spoken=[];
  const h=harness({speechSynthesis:{speaking:false,speak:u=>spoken.push(u.text),cancel(){}},SpeechSynthesisUtterance:class {constructor(text){this.text=text}}});
  h.context.applyResult(result(1));assert.equal(spoken.length,0);
  h.elements.get('voiceOutput').onclick();assert.deepEqual(spoken,['Cart updated.']);
});

test('order history buttons track and request a fresh reorder',async()=>{
  const h=harness();h.responses.push({body:[{order_id:'TG-TEST',status:'DELIVERED',created_at:1,cart:cart(1),address:'Demo'}]});
  await h.elements.get('historyButton').onclick();
  const root=h.elements.get('orderHistory');
  assert.ok(root.textContent.includes('TG-TEST'));
  assert.ok(root.textContent.includes('₹150'));
  const reorder=root.querySelectorAll('button').find(b=>b.textContent==='Reorder');
  h.responses.push({body:result(1)});await reorder.onclick();
  assert.deepEqual(JSON.parse(h.requests.at(-1).body),{mode:'reorder',order_id:'TG-TEST'});
});

test('new chat resets server state and keeps the returned cart',async()=>{
  const h=harness();h.context.renderCart(cart(1));h.responses.push({body:{cart:cart(1)}});
  await h.elements.get('clearChat').onclick();
  assert.equal(h.requests[0].method,'DELETE');assert.equal(h.requests[0].url,'/api/session');
  assert.equal(h.elements.get('total').textContent,'₹150');assert.equal(h.elements.get('confirm').disabled,true);
  assert.ok(h.elements.get('messages').textContent.includes('Request-specific preferences reset'));
});

test('group dialog renders invitations and only exposes editing for own items',async()=>{
  const h=harness();
  const group={id:'G1',name:'Team meal',city:'Bengaluru',budget:1000,total:300,member_count:2,is_host:true,invite_code:'sample-invite',closed:false,
    items:[{dish,quantity:1,subtotal:150,mine:true,member:'Member 1'},{dish:{...dish,id:'D2',name:'Another meal'},quantity:1,subtotal:150,mine:false,member:'Member 2'}]};
  h.responses.push({body:[group]});await h.elements.get('groupsButton').onclick();
  const root=h.elements.get('groupDetails');assert.ok(root.textContent.includes('sample-invite'));
  const labels=root.querySelectorAll('button').map(b=>b.attributes['aria-label']);
  assert.ok(labels.includes('Remove group dish Masala dosa'));
  assert.ok(!labels.includes('Remove group dish Another meal'));
  assert.ok(labels.includes('Prepare group cart for review'));
});

test('session expiry clears displayed account data and requests login',async()=>{
  const h=harness();h.context.renderCart(cart(1));h.responses.push({ok:false,status:401,body:{message:'Expired'}});
  await assert.rejects(h.context.api('/api/session'),/Expired/);
  assert.equal(h.elements.get('total').textContent,'₹0');
  assert.equal(h.elements.get('confirm').disabled,true);
  assert.ok(h.elements.get('accountError').textContent.includes('expired'));
});

test('context-aware Genie opens with chip, clears context, ignores stale responses and escapes HTML',async()=>{
  const h=harness();
  const unsafeDish={...dish,name:'<b>Paneer Tikka</b>'};
  h.responses.push({body:{context:{kind:'dish',id:'D1',name:unsafeDish.name,restaurant_name:'Test Kitchen',price:150,eta_minutes:22,spice_level:4,allergens:['dairy'],eligible:true}}});
  await h.context.TwiggyCatalog.load().catch(()=>{});
  h.responses.length=0;
  h.responses.push({body:{context:{kind:'dish',id:'D1',name:unsafeDish.name,restaurant_name:'Test Kitchen',price:150,eta_minutes:22,spice_level:4,allergens:['dairy'],eligible:true}}});
  await h.context.askAbout('dish',unsafeDish);
  const bar=h.elements.get('assistantContext');
  assert.equal(bar.hidden,false);
  assert.ok(bar.textContent.includes('<b>Paneer Tikka</b>'));
  assert.equal(bar.querySelectorAll('b').length,0);
  h.responses.push({body:{context:null}});
  await bar.querySelectorAll('button').find(b=>b.textContent==='Clear context').onclick();
  assert.equal(bar.hidden,true);
  assert.ok(!h.requests.some(r=>r.url.startsWith('/api/cart/edit')));
});

test('late context response cannot repaint after session expiry',async()=>{
  const pending=[];
  const h=harness({fetch:()=>new Promise(resolve=>pending.push(resolve))});
  const call=h.context.askAbout('dish',dish);
  h.context.sessionExpired();
  pending[0]({ok:true,json:async()=>({context:{kind:'dish',id:'D1',name:'Private Old Dish',eligible:true}})});
  await call;
  assert.equal(h.elements.get('assistantContext').hidden,true);
  assert.equal(h.elements.get('assistantContext').textContent,'');
});

test('helpful empty states render causes, optional adjustments, alternatives and stay distinct from errors',async()=>{
  const h=harness();
  h.elements.get('catalogPrice').value='1';
  const alt={...dish,id:'ALT1',name:'Idli Plate',price:80};
  h.responses.push({body:{city:'Pune',restaurants:[],restaurant:null,dishes:[],sections:[],favourites:{restaurant:[],dish:[]},
    empty_state:{kind:'filter_combination',summary:'No dishes match all active filters together.',combined:true,
      reasons:[{type:'optional_filter',label:'One or more optional browse filters narrowed these results to zero.'}],
      adjustments:[{filter:'max_price',label:'Remove dish-price filter',matching_count:5,kind:'optional'}],
      request_limit_note:'Active request limits stay in effect. To change them explicitly, tell Genie or start a New chat.',
      alternatives:[alt]}}});
  await h.context.TwiggyCatalog.load();
  const box=h.elements.get('homeEmptyState');
  assert.equal(box.hidden,false);
  assert.ok(box.textContent.includes('No dishes match all active filters together.'));
  assert.ok(box.textContent.includes('Active request limits stay in effect.'));
  assert.ok(box.textContent.includes('Idli Plate'));
  assert.equal(h.elements.get('catalogRetry').hidden,true);
  h.responses.push({body:discovery()});
  await box.querySelectorAll('button').find(b=>b.textContent.includes('Remove dish-price filter')).onclick();
  assert.equal(h.elements.get('catalogPrice').value,'');
  assert.ok(!h.requests.at(-1).url.includes('max_price='));
  // Failed HTTP request must stay distinct from empty state.
  h.responses.push({ok:false,status:500,body:{message:'Server down'}});
  await h.context.TwiggyCatalog.load();
  assert.equal(box.hidden,true);
  assert.equal(h.elements.get('catalogRetry').hidden,false);
});

test('grouped cart renders restaurant subtotals, budget bar, conflicts, safe replacements and gates confirm',async()=>{
  const h=harness();
  const d2={...dish,id:'D2',name:'Veg Pulao',restaurant_id:'R2',restaurant_name:'Second Kitchen',price:220,eta_minutes:35};
  const multiCart={items:[{dish:{...dish,restaurant_id:'R1'},quantity:1,subtotal:150},{dish:d2,quantity:1,subtotal:220}],total:370,eta_minutes:35};
  const analysis={
    valid:false,total:370,eta_minutes:35,eta_note:'Longest restaurant estimate (simulated, straight-line travel).',
    groups:[
      {restaurant_id:'R1',restaurant_name:'Test Kitchen',subtotal:150,eta_minutes:22,is_open:true,items:['D1']},
      {restaurant_id:'R2',restaurant_name:'Second Kitchen',subtotal:220,eta_minutes:35,is_open:true,items:['D2']},
    ],
    hard_budget:{limit:300,remaining:0,overage:70,over:true},
    default_budget:{limit:500,remaining:130,overage:0,over:false,is_preference:true},
    conflicts:[{type:'budget',scope:'cart',dish_id:null,dish_name:null,message:'Combined cart total ₹370 exceeds your ₹300 hard limit by ₹70.',
      replacements:[{id:'D3',name:'Plain Idli',price:90,replace_dish_id:'D2',replace_dish_name:'Veg Pulao',quantity:1,proposed_total:240}]}],
  };
  vm.runInContext('mayConfirm=true',h.context);
  h.context.renderCart(multiCart,analysis);
  assert.equal(h.elements.get('confirm').disabled,true);
  assert.equal(h.elements.get('cartItems').querySelectorAll('.cart-restaurant-group').length,2);
  assert.ok(h.elements.get('cartBudgetBar').textContent.includes('Over hard budget (₹300) by ₹70'));
  assert.ok(h.elements.get('cartBudgetBar').textContent.includes('(preference)'));
  assert.ok(h.elements.get('cartNote').textContent.includes('Resolve the cart conflict'));
  assert.ok(h.elements.get('cartConflicts').textContent.includes('Combined cart total ₹370'));
  h.responses.push({body:{...result(1,'preview'),cart_analysis:{...analysis,valid:true,conflicts:[]}}});
  await h.elements.get('cartConflicts').querySelectorAll('button').find(b=>b.textContent.includes('Plain Idli')).onclick();
  assert.deepEqual(JSON.parse(h.requests[0].body),{mode:'replace',dish_id:'D3',replace_dish_id:'D2',quantity:1});
});

test('Group Genie plan card renders seats/reasons literally and applies only on explicit click',async()=>{
  const h=harness();
  const plan={
    possible:true,headcount:2,budget:600,total:420,eta_minutes:24,restaurant_name:'<b>Spice House</b>',
    assignments:[
      {seat:1,label:'Jain',name:'Jeera Rice',price:180,allergens:[],reasons:['Jain-friendly vegetarian','Spice 1/5']},
      {seat:2,label:'No peanut',name:'Masala Dosa',price:240,allergens:['dairy'],reasons:['No listed peanut','Spice 3/5']},
    ],
  };
  h.context.applyResult({action:'group_plan',message:'Review plan.',cart:cart(0),choices:[],group_plan:plan});
  const card=h.elements.get('groupPlanCard');
  assert.ok(card);
  assert.ok(card.textContent.includes('<b>Spice House</b>'));
  assert.equal(card.querySelectorAll('b').length,0);
  assert.ok(card.textContent.includes('Person 1 (Jain)'));
  assert.ok(card.textContent.includes('₹420 of ₹600'));
  assert.equal(h.requests.length,0);
  h.responses.push({body:{...result(2,'preview'),group_id:'G99'}});
  await card.querySelectorAll('button').find(b=>b.textContent==='Add group plan to cart').onclick();
  assert.equal(h.requests[0].url,'/api/groups/plan/apply');
  assert.equal(h.requests[0].method,'POST');
});

test('inline card stepper edits quantity directly through shared cart controller',async()=>{
  const h=harness();
  h.responses.push({body:discovery([restaurant],[dish])});
  await h.context.TwiggyCatalog.load();
  h.context.TwiggyCatalog.updateCart(cart(2));
  const plus=h.elements.get('catalogDishes').querySelectorAll('button').find(b=>b.attributes['aria-label']==='Increase quantity of Masala dosa');
  assert.ok(plus);
  h.responses.push({body:result(3)},{body:discovery([restaurant],[dish])});
  await plus.onclick();
  assert.deepEqual(JSON.parse(h.requests[1].body),{dish_id:'D1',quantity:3,mode:'set'});
});

test('quick filter pills toggle active state and filter discovery safely',async()=>{
  const h=harness();
  const veg=h.elements.get('quickPills').querySelectorAll('button').find(b=>b.textContent==='Pure Veg');
  assert.ok(veg);assert.equal(veg.attributes['aria-pressed'],'false');
  h.responses.push({body:discovery()});
  await veg.onclick();
  assert.ok(h.requests[0].url.includes('diet=veg'));
  assert.equal(h.elements.get('quickPills').querySelectorAll('button').find(b=>b.textContent==='Pure Veg').attributes['aria-pressed'],'true');
});

test('cart pairings render and add through shared MCP-backed cart controller',async()=>{
  const h=harness();
  const analysis={valid:true,total:150,eta_minutes:22,groups:[{restaurant_id:'R1',restaurant_name:'Test Kitchen',subtotal:150,eta_minutes:22,is_open:true,items:['D1']}],
    pairings:[{id:'P9',name:'Gulab Jamun',price:90,reason:'Same restaurant · Dessert pairing under your rules.'}]};
  h.context.renderCart(cart(1),analysis);
  const box=h.elements.get('cartPairings');
  assert.equal(box.hidden,false);assert.ok(box.textContent.includes('Gulab Jamun'));
  h.responses.push({body:result(2)},{body:discovery()});
  await box.querySelectorAll('button')[0].onclick();
  assert.deepEqual(JSON.parse(h.requests[0].body),{mode:'add',dish_id:'P9',quantity:1});
});

test('Order again row renders non-cancelled orders and reorders via shared controller',async()=>{
  const h=harness();
  const orders=[
    {order_id:'TG-DONE',status:'DELIVERED',created_at:2,cart:cart(1),address:'Demo'},
    {order_id:'TG-CANC',status:'CANCELLED',created_at:1,cart:cart(1),address:'Demo'},
  ];
  h.responses.push({body:{cart:cart(0),messages:[],choices:[],orders}});
  await h.context.TwiggyFeatures.restore();
  const section=h.elements.get('orderAgainSection'),list=h.elements.get('orderAgainList');
  assert.equal(section.hidden,false);
  assert.ok(list.textContent.includes('Test Kitchen'));
  assert.ok(!list.textContent.includes('TG-CANC'));
  h.responses.push({body:result(1)});
  await list.querySelectorAll('button')[0].onclick();
  assert.deepEqual(JSON.parse(h.requests.at(-1).body),{mode:'reorder',order_id:'TG-DONE'});
});

test('dish detail shows ETA breakdown and variant switcher pills',async()=>{
  const h=harness();
  const reg={...dish,id:'V1',name:'Dabeli (Regular)',restaurant_id:'R1',price:90,prep_minutes:10,eta_minutes:22};
  const lg={...dish,id:'V2',name:'Dabeli (Large)',restaurant_id:'R1',price:130,prep_minutes:12,eta_minutes:24};
  h.responses.push({body:discovery([restaurant],[reg,lg])});
  await h.context.TwiggyCatalog.load();
  h.elements.get('catalogDishes').querySelectorAll('button').find(b=>b.attributes['aria-label']==='View details: Dabeli (Regular)').onclick();
  assert.ok(h.elements.get('detailBody').textContent.includes('Prep 10 min + Travel 12 min'));
  const lgPill=h.elements.get('detailBody').querySelectorAll('button').find(b=>b.textContent.includes('Large'));
  assert.ok(lgPill);
  lgPill.onclick();
  assert.equal(h.elements.get('detailName').textContent,'Dabeli (Large)');
  assert.ok(h.elements.get('detailBody').textContent.includes('Prep 12 min + Travel 12 min'));
});

test('Group Genie split-bill copy button reveals plain-text summary when clipboard is unavailable',async()=>{
  const h=harness();
  const plan={possible:true,headcount:2,budget:600,total:420,eta_minutes:24,restaurant_name:'Spice House',
    assignments:[{seat:1,label:'Jain',name:'Jeera Rice',price:180,allergens:[],reasons:['Jain']},{seat:2,label:'Spicy',name:'Masala Dosa',price:240,allergens:[],reasons:['Spicy']}]};
  h.context.applyResult({action:'group_plan',message:'Plan ready.',cart:cart(0),choices:[],group_plan:plan});
  const card=h.elements.get('groupPlanCard');
  const copyBtn=card.querySelectorAll('button').find(b=>b.textContent==='Copy split summary');
  assert.ok(copyBtn);
  await copyBtn.onclick();
  assert.ok(card.textContent.includes('Person 1 (Jain): Jeera Rice — ₹180'));
});

test('curated collections apply optional filters and keep breadcrumbs updated on menu view',async()=>{
  const h=harness();
  const sweet=h.elements.get('catalogCollections').querySelectorAll('button').find(b=>b.textContent.includes('Sweet treats'));
  assert.ok(sweet);
  h.responses.push({body:discovery()});
  await sweet.onclick();
  assert.ok(h.requests[0].url.includes('cuisine=Desserts'));
  h.responses.push({body:discovery([],[dish],{...restaurant,is_open:true,open_hours:'10:00-23:00'})});
  await h.elements.get('catalogRestaurants').querySelectorAll('button')[0].onclick().catch(()=>{});
  assert.equal(h.elements.get('breadcrumbCity').textContent,'Pune');
  assert.equal(h.elements.get('breadcrumbRestaurant').textContent,'Test Kitchen');
  h.context.renderCart(cart(1));
  assert.equal(h.elements.get('billItemTotal').textContent,'₹150');
});

test('budget_fix button renders in cart conflicts and routes minimal reduction through shared controller',async()=>{
  const h=harness();
  const analysis={
    valid:false,total:300,eta_minutes:22,
    groups:[{restaurant_id:'R1',restaurant_name:'Test Kitchen',subtotal:300,eta_minutes:22,is_open:true,items:['D1']}],
    hard_budget:{limit:200,remaining:0,overage:100,over:true},
    conflicts:[{type:'budget',scope:'cart',dish_id:null,dish_name:null,message:'Over limit.',replacements:[]}],
    budget_fix:{dish_id:'D1',name:'Masala dosa',from_qty:2,to_qty:1,mode:'set',proposed_total:150,target:200,label:'Reduce Masala dosa to 1 → Cart ₹150'},
  };
  h.context.renderCart(cart(2),analysis);
  const fixBtn=h.elements.get('cartConflicts').querySelectorAll('button').find(b=>b.textContent.includes('Fit in ₹200'));
  assert.ok(fixBtn);
  h.responses.push({body:result(1,'preview')});
  await fixBtn.onclick();
  assert.deepEqual(JSON.parse(h.requests[0].body),{dish_id:'D1',quantity:1,mode:'set'});
});

test('Fast <= 25 min quick pill appends missing option before selecting value and toggles off cleanly',async()=>{
  const h=harness();
  const sel=h.elements.get('catalogEta');
  // Emulate real browser <select>: assigning a value with no matching <option> resets to ''.
  let current='';
  Object.defineProperty(sel,'value',{
    get(){return current},
    set(v){current=v===''||sel.querySelectorAll('option').some(o=>o.value===v)?v:''},
  });
  const opt=v=>{const o=h.context.document.createElement('option');o.value=v;o.textContent=v||'Any time';sel.append(o)};
  opt('');opt('20');opt('30');opt('45');
  const fast=()=>h.elements.get('quickPills').querySelectorAll('button').find(b=>b.textContent==='Fast ≤ 25 min');
  h.responses.push({body:discovery()});
  await fast().onclick();
  assert.equal(sel.value,'25');
  assert.equal(fast().attributes['aria-pressed'],'true');
  assert.ok(h.requests[0].url.includes('max_eta_minutes=25'));
  h.responses.push({body:discovery()});
  await fast().onclick();
  assert.equal(sel.value,'');
  assert.equal(fast().attributes['aria-pressed'],'false');
  assert.ok(!h.requests[1].url.includes('max_eta_minutes='));
});

test('shareable ?join=CODE link fills invite input after login without auto-joining',async()=>{
  const store=new Map();
  const h=harness({
    location:{search:'?join=INVITE123456',origin:'http://127.0.0.1:8001',reload(){}},
    sessionStorage:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},
  });
  assert.equal(store.get('twiggy_join_code'),'INVITE123456');
  h.responses.push({body:{cart:cart(0),messages:[],choices:[],orders:[]}},{body:[]});
  await h.context.TwiggyFeatures.restore();
  assert.equal(h.elements.get('groupInvite').value,'INVITE123456');
  assert.equal(h.elements.get('groupDialog').open,true);
  assert.equal(store.has('twiggy_join_code'),false);
});

test('GPS Use my location runs only on click, asks before switching, and handles denied permission',async()=>{
  let called=0,mode='allow';
  const h=harness({navigator:{geolocation:{getCurrentPosition(ok,fail){called++;if(mode==='allow')ok({coords:{latitude:18.52,longitude:73.86}});else fail({code:1})}}}});
  vm.runInContext("profile={city:'Bengaluru',diet:'veg',allergens:[],budget:500,address:''};mayConfirm=true",h.context);
  assert.equal(called,0);
  h.elements.get('useLocationBtn').onclick();
  assert.equal(called,1);
  assert.ok(h.elements.get('gpsStatus').textContent.includes('Pune'));
  assert.equal(h.requests.length,0);
  // Explicit confirmation updates profile and invalidates old consent.
  h.responses.push({body:{}},{body:{city:'Pune',diet:'veg',allergens:[],budget:500,address:''}},{body:cart(0)},{body:{configured:false}},{body:{cart:cart(0),messages:[],choices:[]}},{body:discovery()});
  await h.elements.get('gpsConfirmBox').querySelectorAll('button').find(b=>b.textContent==='Switch to Pune').onclick();
  assert.equal(h.requests[0].url,'/api/profile');
  assert.equal(JSON.parse(h.requests[0].body).city,'Pune');
  assert.equal(h.elements.get('confirm').disabled,true);
  // Denied permission falls back honestly to manual choice.
  mode='deny';h.elements.get('useLocationBtn').onclick();
  assert.ok(h.elements.get('gpsStatus').textContent.includes('denied'));
});

test('scroll(replyBubble) anchors Genie reply above dish choices instead of hiding it',()=>{
  const h=harness(),messages=h.elements.get('messages');
  h.context.bubble('assistant','Updated to 2× Masala Dosa — ₹300.');
  const replyBubble=messages.children[0];
  h.context.renderChoices({choices:[dish]});
  messages.top=100;messages.scrollTop=200;replyBubble.top=140;h.elements.get('dishChoices').top=260;
  h.context.scroll(replyBubble);
  assert.equal(messages.scrollTop,224);
});

test('renderChoices includes concise diff line and renderSuggestionChips renders clickable safe hints',async()=>{
  const h=harness();
  h.context.renderChoices({
    choices:[{...dish,price:272,eta_minutes:18,allergens:['dairy']}],
    constraints:{current:{max_total:300,max_eta:30,excluded:['peanut']}},
  });
  const diff=h.elements.get('dishChoices').querySelector('.dish-diff-line');
  assert.ok(diff,'expected .dish-diff-line');
  assert.ok(diff.textContent.includes('₹28 under budget'));
  assert.ok(diff.textContent.includes('12 min faster'));
  assert.ok(diff.textContent.includes('No listed peanut'));

  h.context.renderSuggestionChips({
    suggestions:['Chilli Paneer'],
    safe_alternatives:[{label:'Raise budget to ₹136 (dessert)',prompt:'dessert under 136'}],
  });
  const bar=h.elements.get('suggestionChips');
  assert.ok(bar);
  const buttons=bar.querySelectorAll('button');
  assert.equal(buttons.length,2);
  assert.equal(buttons[0].textContent,'Did you mean Chilli Paneer?');
  assert.equal(buttons[1].textContent,'Raise budget to ₹136 (dessert)');
  h.context.renderSuggestionChips({suggestions:[],safe_alternatives:[]});
  assert.equal(h.elements.get('suggestionChips'),undefined);
});

test('Judge Showcase checklist advances step-by-step only on real server response shapes',()=>{
  const h=harness();
  vm.runInContext("profile={city:'Bengaluru',diet:'veg',allergens:['peanut'],budget:500,address:''};judgeState.active=true",h.context);
  h.context.evaluateJudgeProgress(null);
  assert.equal(h.elements.get('judgeProgress').textContent,'1 / 5');
  assert.equal(h.elements.get('jsStepA').attributes['aria-pressed'],'true');
  // Step b preview does NOT prematurely mark step e complete before c & d.
  const spicy={...dish,price:272,eta_minutes:18,spice_level:4,allergens:['dairy']};
  h.context.evaluateJudgeProgress({action:'preview',cart:{items:[{dish:spicy,quantity:1,subtotal:272}],total:272,eta_minutes:18},constraints:{current:{max_total:300,excluded:['peanut']}},choices:[]});
  assert.equal(h.elements.get('judgeProgress').textContent,'2 / 5');
  assert.equal(h.elements.get('jsStepE').attributes['aria-pressed'],'false');
  assert.equal(h.elements.get('judgeReceipt').hidden,false);
  // Step c refusal.
  h.context.evaluateJudgeProgress({action:'refuse',message:'Blocked.',cart:{items:[],total:0},constraints:{current:{excluded:['peanut']}},choices:[]});
  assert.equal(h.elements.get('judgeProgress').textContent,'3 / 5');
  // Step d budget block.
  h.context.evaluateJudgeProgress({action:'clarify',message:'That cart would exceed your ₹300 limit.',cart:{items:[],total:0},constraints:{current:{max_total:300,excluded:['peanut']}},choices:[]});
  assert.equal(h.elements.get('judgeProgress').textContent,'4 / 5');
  // Step e safety preview after c & d.
  h.context.evaluateJudgeProgress({action:'preview',cart:{items:[{dish:spicy,quantity:1,subtotal:272}],total:272,eta_minutes:18},constraints:{current:{max_total:300,excluded:['peanut']}},choices:[]});
  assert.equal(h.elements.get('judgeProgress').textContent,'5 / 5');
  assert.ok(h.elements.get('judgeReceipt').textContent.includes('not placed'));
  h.context.resetJudgeShowcase();
  assert.equal(h.elements.get('judgeShowcase').hidden,true);
  assert.equal(h.elements.get('judgeProgress').textContent,'0 / 5');
});
