(() => {
  'use strict';
  const list=document.getElementById('weather-hours'), status=document.getElementById('weather-status');
  if(!list||!status)return;
  const params=new URLSearchParams({latitude:'51.92',longitude:'-0.66',hourly:'temperature_2m,precipitation_probability,weather_code,is_day',timezone:'Europe/London',forecast_days:'1'});
  const glyphs={
    sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19"/>',
    moon:'<path d="M20 15.4A8.6 8.6 0 0 1 8.6 4a8.7 8.7 0 1 0 11.4 11.4Z"/>',
    cloud:'<path d="M6 16h11a3.5 3.5 0 0 0 .4-7 5.5 5.5 0 0 0-10.2-.7A3.9 3.9 0 0 0 6 16Z"/>',
    rain:'<path d="M6 14h11a3 3 0 0 0 .4-6 5.2 5.2 0 0 0-9.6.1A3 3 0 0 0 6 14Zm2 3-1 3m6-3-1 3m6-3-1 3"/>',
    snow:'<path d="M12 3v18M4.2 7.5l15.6 9m0-9-15.6 9M9.5 5l2.5 2.5L14.5 5m-5 14 2.5-2.5 2.5 2.5"/>',
    fog:'<path d="M4 7h16M2 11h20M5 15h14M8 19h8"/>',
    storm:'<path d="M8 14H6a3 3 0 0 1 1.8-5.9 5.2 5.2 0 0 1 9.6-.1A3 3 0 0 1 18 14h-2m-3-3-3 6h4l-3 5"/>'
  };
  function condition(code,day) {
    if(code===0)return ['clear','Clear',day?'sun':'moon'];
    if(code<=3)return ['cloud',code===3?'Overcast':'Partly cloudy','cloud'];
    if(code===45||code===48)return ['fog','Fog','fog'];
    if((code>=71&&code<=77)||code===85||code===86)return ['snow','Snow','snow'];
    if(code>=95)return ['storm','Thunderstorms','storm'];
    return ['rain','Rain or showers','rain'];
  }
  function row(t,temp,prob,code,day){
    const time=t.slice(11,16), c=condition(code,day), li=document.createElement('li');
    li.className='weather-hour';li.dataset.kind=c[0];li.setAttribute('aria-label',time+', '+c[1]+', '+Math.round(temp)+' degrees Celsius, '+Math.round(prob)+' percent chance of precipitation');
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.innerHTML=glyphs[c[2]];
    const degrees=document.createElement('strong');degrees.textContent=Math.round(temp)+'°';
    const chance=document.createElement('span');chance.textContent=Math.round(prob)+'%';
    const hour=document.createElement('time');hour.dateTime=t;hour.textContent=time;
    li.append(svg,degrees,chance,hour);return li;
  }
  async function load(){
    try{
      const res=await fetch('https://api.open-meteo.com/v1/forecast?'+params,{signal:AbortSignal.timeout(8500)});
      if(!res.ok)throw Error();
      const h=(await res.json()).hourly;
      const cards=h.time.flatMap((t,i)=>{
        if(!/^\d{4}-\d{2}-\d{2}T(?:07|09|11|13|15|17|19|21|23):00$/.test(t)||![h.temperature_2m[i],h.precipitation_probability[i],h.weather_code[i]].every(Number.isFinite))return [];
        return [row(t,h.temperature_2m[i],h.precipitation_probability[i],h.weather_code[i],h.is_day[i])];
      });
      if(cards.length!==9)throw Error();
      list.replaceChildren(...cards);status.textContent='°C · % chance of rain or snow';
    }catch {list.hidden=true;status.textContent='Forecast unavailable right now';}
  }
  load();
})();
