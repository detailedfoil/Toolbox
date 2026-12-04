(() => {
  'use strict';
  const tile=document.getElementById('news-tile'), list=document.getElementById('news-list'), status=document.getElementById('news-status');
  if (!tile || !list || !status) return;
  let lastOk=0, loading=false;
  const clean=(v, max) => typeof v==='string' ? v.trim().slice(0,max) : '';
  const el=(tag,value,cls) => {const e=document.createElement(tag);if(value)e.textContent=value;if(cls)e.className=cls;return e;};
  function link(s) {
    try {const u=new URL(s);return u.protocol==='https:' && ['www.bbc.co.uk','www.bbc.com','bbc.co.uk','bbc.com'].includes(u.hostname) && u.pathname.startsWith('/news/') ? u.href : ''; }
    catch {return '';}
  }
  async function load() {
    if (!tile.open || loading || Date.now()-lastOk<300000) return;
    loading=true;
    if (!lastOk) status.textContent='Loading BBC headlines…';
    try {
      const response=await fetch('news/bbc-top.json', {cache:'no-cache'});
      if (!response.ok) throw Error('unavailable');
      const data=await response.json(), updated=Date.parse(data.updated_at);
      if (!Number.isFinite(updated) || !Array.isArray(data.stories)) throw Error('invalid data');
      const items=[];
      for (const story of data.stories.slice(0,5)) {
        if (!story || typeof story!=='object') continue;
        const url=link(story.url), title=clean(story.title,145), deck=clean(story.brief,220);
        if (!url || !title || !deck) continue;
        const item=el('details','','news-story'), summary=el('summary'), body=el('div');
        summary.append(el('span',title),el('span',deck,'news-story-deck'));
        for (const para of (Array.isArray(story.paragraphs) ? story.paragraphs : []).slice(0,2)) {
          const value=clean(para,510); if(value)body.append(el('p',value));
        }
        const a=el('a','Read whole story ↗');
        a.href=url;a.target='_blank';a.rel='noopener noreferrer';
        body.append(a);item.append(summary,body);items.push(item);
      }
      if (!items.length) throw Error('empty data');
      list.replaceChildren(...items);
      const date=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',dateStyle:'medium',timeStyle:'short'}).format(updated);
      status.textContent=(Date.now()-updated>26*3600000 ? 'Last available edition: ' : 'Updated: ') + date + ' UK time';
      lastOk=Date.now();
    } catch {
      if (!lastOk) status.textContent='Headlines aren’t available here yet. Open BBC News below.';
    } finally {loading=false;}
  }
  tile.addEventListener('toggle',load);
})();
