(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const tile = get('news-tile');
  const slots = ['am','pm'].map(key => {
    const root = get('news-' + key);
    const item = name => root?.querySelector('[data-episode="' + name + '"]');
    return {key, root, meta:item('meta'), audio:item('player'), link:item('link'), download:item('download'), status:item('status')};
  });
  if (!tile || slots.some(s => !s.root)) return;
  let checked = false, busy = false;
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
  function note(s, text) { s.status.textContent = text; s.status.hidden = !text; }
  function install(s,e) {
    const file=media(e?.file), link=notebook(e?.notebook_url);
    if (!file && !link) { s.meta.textContent='Not published yet'; return; }
    s.meta.textContent=label(e);
    if (link) { s.link.href=link; s.link.hidden=false; }
    if (!file) return;
    s.audio.src=file; s.audio.hidden=false; s.download.href=file; s.download.hidden=false;
    s.audio.addEventListener('error',() => {
      s.audio.hidden=true; s.download.hidden=true;
      note(s,link ? 'Audio unavailable here. Open in NotebookLM.' : 'Audio unavailable right now.');
    });
    s.audio.addEventListener('play',() => {
      for (const other of slots) if (other !== s && !other.audio.paused) other.audio.pause();
      if (!('mediaSession' in navigator) || typeof MediaMetadata !== 'function') return;
      try { navigator.mediaSession.metadata=new MediaMetadata({title:s.key.toUpperCase()+' briefing',artist:'Toolbox',album:'BBC News'}); navigator.mediaSession.playbackState='playing'; } catch {}
    });
  }
  async function load() {
    if (!tile.open || checked || busy) return;
    busy=true;
    try {
      const r=await fetch('news/bbc-audio.json',{cache:'no-cache'});
      if (!r.ok) throw new Error('Episode index unavailable');
      const data=await r.json();
      const entries=data.briefings ?? {[data.period === 'pm' ? 'pm' : 'am']:data};
      for (const s of slots) install(s,entries[s.key]);
      checked=true;
    } catch { for (const s of slots) s.meta.textContent='Couldn’t load the episode'; }
    finally { busy=false; }
  }
  tile.addEventListener('toggle',load);
  load();
})();
