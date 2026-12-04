(() => {
  'use strict';
  const key = 'toolbox.signedIn.area20', owner = 'STEPHEN';
  window.TOOLBOX_HOME_LOGIN_ALIAS = { digest: '4006c9b514d8fa3a12969043fd36b72c427477a81c169730c6758065927955f5', canonical: owner };
  const isOwner = user => typeof user === 'string' && user.trim().toUpperCase() === owner;
  function route(user) {
    if (user && !isOwner(user)) {
      document.documentElement.classList.add('route-away');
      location.replace('screwfix.html');
    }
  }
  try { route(localStorage.getItem(key)); } catch {}
  window.addEventListener('toolbox:login', event => route(event.detail?.user));
  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('home-sign-out');
    if (!button) return;
    button.addEventListener('click', () => {
      try { localStorage.removeItem(key); } catch {}
      location.replace('./');
    });
  });
})();
