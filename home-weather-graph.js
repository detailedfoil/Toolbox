(() => {
  'use strict';
  const get=id=>document.getElementById(id), wrap=get('weather-graph-wrap'), svg=get('weather-graph'), status=get('weather-status'), range=get('weather-range'), picker=get('weather-picker');
  if(!wrap||!svg||!status||!range||!picker)return;
  const params=new URLSearchParams({latitude:'51.92',longitude:'-0.66',hourly:'temperature_2m,precipitation_probability',timezone:'Europe/London',forecast_days:'1'});
  const NS='http://www.w3.org/2000/svg', start=7,end=23,axis=61;
  const x=hour=>15+(hour-start)*303/(end-start);
  const node=(name,attrs={},label)=>{const e=document.createElementNS(NS,name);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);if(label)e.textContent=label;return e;};
  const clock=hour=>String(hour).padStart(2,'0')+':00';
  function render(pts,low,high,now){
    range.textContent='· Low '+Math.round(low)+'° / High '+Math.round(high)+'°';
    const yTemp=t=>axis-(high===low?0:46*(t-low)/(high-low));
    const yRain=p=>axis+56*Math.max(0,Math.min(100,p))/100;
    const points=val=>pts.map(([hr,t,p])=>x(hr)+','+val(t,p)).join(' ');
    const stroke=(x1,y1,x2,y2,color,more={})=>node('line',{x1,y1,x2,y2,stroke:color,...more});
    const font=(left,top,label)=>node('text',{x:left,y:top,fill:'#c1d4ed','text-anchor':'middle','font-size':9,'font-family':'system-ui'},label);
    svg.replaceChildren(stroke(15,axis,318,axis,'#7292b8',{'stroke-width':1}),stroke(15,yRain(50),318,yRain(50),'#2d4a6f',{'stroke-dasharray':'3 4'}),stroke(15,yRain(100),318,yRain(100),'#2d4a6f'));
    svg.append(node('polygon',{points:'15,'+axis+' '+points((t,p)=>yRain(p))+' 318,'+axis,fill:'#3e97e5',opacity:.24}));
    svg.append(node('polygon',{points:'15,'+axis+' '+points(t=>yTemp(t))+' 318,'+axis,fill:'#ff9138',opacity:.35}));
    svg.append(stroke(15,axis,318,axis,'#b6cce8',{'stroke-width':1.5,'vector-effect':'non-scaling-stroke'}));
    for(let hr=7;hr<=23;hr+=2)svg.append(stroke(x(hr),axis-2,x(hr),axis+3,'#93abc8'));
    for(const hr of [7,11,15,19,23]){
      svg.append(stroke(x(hr),axis-4,x(hr),axis+3,'#93abc8'),font(x(hr),axis+12,String(hr).padStart(2,'0')));
    }
    svg.append(node('polyline',{points:points(t=>yTemp(t)),fill:'none',stroke:'#ffac62','stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round','vector-effect':'non-scaling-stroke'}),
      node('polyline',{points:points((t,p)=>yRain(p)),fill:'none',stroke:'#8ccbff','stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round','vector-effect':'non-scaling-stroke'}),
      font(329,yRain(100)+3,'100%'));
    const selection=stroke(0,10,0,119,'#e6f0ff',{'stroke-dasharray':'3 3',opacity:.55});
    const tempDot=node('circle',{r:3,fill:'#ffac62'}),rainDot=node('circle',{r:3,fill:'#8ccbff'});
    svg.append(selection,tempDot,rainDot);
    function select(){
      const index=Number(picker.value)-start,[hour,temp,rain]=pts[index],pos=x(hour);
      for(const k of ['x1','x2'])selection.setAttribute(k,pos);
      for(const [dot,y] of [[tempDot,yTemp(temp)],[rainDot,yRain(rain)]]){dot.setAttribute('cx',pos);dot.setAttribute('cy',y);}
      status.textContent=clock(hour)+' · '+Math.round(temp)+'°C · '+Math.round(rain)+'% precipitation';
      picker.setAttribute('aria-valuetext',status.textContent);
    }
    picker.value=Math.max(start,Math.min(end,now));picker.addEventListener('input',select);select();wrap.hidden=false;
  }
  async function load(){
    try{
      const r=await fetch('https://api.open-meteo.com/v1/forecast?'+params,{signal:AbortSignal.timeout(8500)});if(!r.ok)throw Error();
      const h=(await r.json()).hourly;
      const hours=h.time.flatMap((t,i)=>{const time=/^\d{4}-\d{2}-\d{2}T(\d{2}):00$/.exec(t);const temp=h.temperature_2m[i], rain=h.precipitation_probability[i];return time&&Number.isFinite(temp)&&Number.isFinite(rain)?[[Number(time[1]),temp,rain]]:[];});
      const points=hours.filter(([hour])=>hour>=start&&hour<=end);
      if(hours.length!==24||points.length!==17||points.some(([hour],i)=>hour!==i+start))throw Error();
      const temps=hours.map(hour=>hour[1]);
      const now=Number(new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',hour:'2-digit',hourCycle:'h23'}).format(new Date()));
      render(points,Math.min(...temps),Math.max(...temps),Number.isFinite(now)?now:start);
    }catch {wrap.hidden=true;status.textContent='Forecast unavailable right now';}
  }
  load();
})();
