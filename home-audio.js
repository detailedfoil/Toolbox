(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const details = get('news-tile'), player = get('news-audio-player');
  if (!details || !player) return;
  const title = get('news-audio-title'), meta = get('news-audio-meta');
  const external = get('news-audio-link'), download = get('news-audio-download'), status = get('news-audio-status');
  let checked = false, loading = false;
  const clean = (text, max) => typeof text === 'string' ? text.trim().slice(0, max) : '';
  const directory = new URL('news/audio/', location.href);
  function localFile(value) {
    if (typeof value !== 'string' || !/^[a-z0-9][a-z0-9_-]{0,85}\.(mp3|m4a|ogg|opus)$/i.test(value)) return '';
    return new URL(value, directory).href;
  }
  function notebookLink(value) {
    try {
      const u = new URL(value);
      return ['notebook.google.com','notebooklm.google.com'].includes(u.hostname) &&
        u.protocol === 'https:' && !u.username && !u.password && !u.port &&
        /^\/notebook\/[a-f0-9-]+(?:\/artifact\/[a-f0-9-]+)?\/?$/i.test(u.pathname) ? u.href : '';
    } catch { return ''; }
  }
  function note(text) { status.textContent = text; status.hidden = !text; }
  function duration(seconds) {
    if (!Number.isFinite(seconds) || seconds <= 0 || seconds > 7200) return '';
    const s = Math.round(seconds);
    return String(Math.floor(s/60))+':'+String(s%60).padStart(2,'0');
  }
  function install(episode) {
    const file = localFile(episode.file), link = notebookLink(episode.notebook_url);
    const name = clean(episode.title, 90), age = duration(episode.duration_seconds);
    if (name) title.textContent = name;
    if (age) meta.textContent = 'AI-generated from five BBC articles · ' + age;
    if (link) external.href = link;
    if (!file) return;
    player.src = file;
    player.hidden = false;
    download.href = file;
    download.hidden = false;
    external.textContent = 'Open NotebookLM';
    player.addEventListener('error', () => {
      player.hidden = true;
      download.hidden = true;
      note('Audio isn’t available here right now. You can still open it in NotebookLM.');
    });
  }
  player.addEventListener('play', () => {
    if (!('mediaSession' in navigator) || typeof MediaMetadata !== 'function') return;
    try {
      navigator.mediaSession.metadata = new MediaMetadata({title:title.textContent, artist:'Toolbox', album:'BBC news briefing'});
      navigator.mediaSession.playbackState = 'playing';
    } catch {}
  });
  for (const event of ['pause','ended']) player.addEventListener(event, () => {
    if ('mediaSession' in navigator) try { navigator.mediaSession.playbackState = event === 'ended' ? 'none' : 'paused'; } catch {}
  });
  async function load() {
    if (!details.open || checked || loading) return;
    loading = true;
    try {
      const r = await fetch('news/bbc-audio.json', {cache:'no-cache'});
      if (!r.ok) return;
      install(await r.json());
      checked = true;
    } catch {} finally { loading = false; }
  }
  details.addEventListener('toggle', load);
  load();
})();
