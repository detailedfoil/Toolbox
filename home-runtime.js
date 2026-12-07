(() => {
  'use strict';
  const get=id=>document.getElementById(id);
  const tile=get('news-tile'), dialog=get('news-runtime-dialog'), list=get('news-runtime-options'), player=get('news-runtime-player'), error=get('news-runtime-status');
  if (!tile || !dialog || !list || !player || !error) return;
  const directory = new URL('news/audio/', location.href);
  function media(value) {
    return typeof value === 'string' && /^[a-z0-9][a-z0-9_-]{0,85}\.(mp3|m4a|ogg|opus)$/i.test(value)
      ? new URL(value, directory).href : '';
  }

  function notebook(value) {
    try {
      const u = new URL(value);
      return ['notebook.google.com','notebooklm.google.com'].includes(u.hostname) && u.protocol === 'https:' &&
        !u.username && !u.password && !u.port && /^\/notebook\/[a-f0-9-]+(?:\/artifact\/[a-f0-9-]+)?\/?$/i.test(u.pathname) ? u.href : '';
    } catch { return ''; }
  }
  function label(e) {
    const date = new Date(e.edition);
    const n = Number.isFinite(e.duration_seconds) ? Math.round(e.duration_seconds) : 0;
    return [Number.isFinite(date.valueOf()) ? new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',day:'numeric',month:'short'}).format(date) : '',
      n > 0 && n < 7200 ? Math.floor(n/60) + ':' + String(n%60).padStart(2,'0') : ''].filter(Boolean).join(' · ') || 'Ready to listen';
  }
  const types=['short','medium','long'];
  const fmt=n=>Math.floor(n/60)+':'+String(n%60).padStart(2,'0');
  const valid=e=>e&&Number.isFinite(e.duration_seconds)&&e.duration_seconds>0&&e.duration_seconds<=7200&&(media(e.file)||notebook(e.notebook_url));
  function choices(edition) {
    if (!edition) return types.map(()=>null);
    if (!edition.versions) return [null,valid(edition)?edition:null,null];
    const versions=types.map(k=>edition.versions[k]).filter(valid).sort((a,b)=>a.duration_seconds-b.duration_seconds);
    if(versions.length===3) return versions;
    return types.map(k=>valid(edition.versions[k])?edition.versions[k]:null);
  }
  function open(title, items) {
    get('news-runtime-label').textContent=title;
    list.replaceChildren(...items.map((e,i)=>{
      const file=e&&media(e.file), link=e&&notebook(e.notebook_url);
      const node=document.createElement(file?'button':link?'a':'span');
      node.className='action'+(e?'':' runtime-missing');
      node.textContent=e?fmt(Math.round(e.duration_seconds)):'—';
      node.setAttribute('aria-label',types[i]+(e?' · '+fmt(Math.round(e.duration_seconds)):' unavailable'));
      if(file){
        node.type='button';
        node.addEventListener('click',()=>{
          error.hidden=true;
          player.dataset.fallback=link;
          if(player.src!==file)player.src=file;
          player.hidden=false;
          dialog.close();
          player.play().catch(()=>{});
          if('mediaSession' in navigator&&typeof MediaMetadata==='function')try{navigator.mediaSession.metadata=new MediaMetadata({title:title+' · '+node.textContent,artist:'Toolbox',album:'BBC News'});}catch{}
        });
      } else if(link){node.href=link;node.target='_blank';node.rel='noopener noreferrer';}
      return node;
    }));
    if(!dialog.open)dialog.showModal();
  }
  get('news-runtime-close').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('click',e=>{if(e.target===dialog){const b=dialog.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dialog.close();}});
  player.addEventListener('error',()=>{
    player.hidden=true;
    error.replaceChildren(document.createTextNode('Audio unavailable. '));
    if(player.dataset.fallback){const a=document.createElement('a');a.textContent='Open in NotebookLM';a.href=player.dataset.fallback;a.target='_blank';a.rel='noopener noreferrer';error.append(a);}
    error.hidden=false;
  });
  const periods=['am','pm'];
  const latest={};
  let busy=false, activePeriod=null;
  function render(period, choice){
    const card=get('news-'+period), options=choice.options, ready=options.filter(Boolean).length;
    card.querySelector('.news-status').textContent=ready?label({...choice.edition,duration_seconds:0})+' · '+ready+(ready===1?' length':' lengths'):'Not published yet';
    card.disabled=!ready;
    if(ready&&dialog.open&&activePeriod===period)open(period.toUpperCase()+' briefing',options);
  }
  for(const period of periods)get('news-'+period).addEventListener('click',()=>{
    const choice=latest[period];
    if(!choice||!choice.options.some(Boolean))return;
    activePeriod=period;
    open(period.toUpperCase()+' briefing',choice.options);
  });
  async function load(){
    if(!tile.open||busy||document.visibilityState==='hidden')return;
    busy=true;
    try{
      const r=await fetch('news/bbc-audio.json',{cache:'no-cache'});if(!r.ok)throw Error();
      const data=await r.json(), entries=data.briefings??{[data.period==='pm'?'pm':'am']:data};
      for(const period of periods){
        const edition=entries[period], options=choices(edition), previous=latest[period];
        if(previous?.options.some(Boolean)&&(!options.some(Boolean)||new Date(edition.edition)<new Date(previous.edition.edition)))continue;
        const signature=JSON.stringify([edition?.edition,options.map(e=>e&&[e.file,e.notebook_url,e.duration_seconds])]);
        if(previous?.signature===signature)continue;
        render(period,latest[period]={edition,options,signature});
      }
    }catch{
      for(const period of periods)if(!latest[period]?.options.some(Boolean))get('news-'+period).querySelector('.news-status').textContent='Couldn’t load';
    }finally{busy=false;}
  }
  tile.addEventListener('toggle',load);
  document.addEventListener('visibilitychange',load);
  load();
})();
