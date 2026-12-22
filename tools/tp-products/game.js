/* Travis Perkins Products: the game's rules, with no page code, so the tests can run them too
 * (.github/tests/tp-products.test.mjs). app.js draws the page.
 *
 * The products and categories are collected from travisperkins.co.uk by the robot (.github/tp-products/check.mjs):
 * data/products.json and data/categories.json. What the trade call things is written by hand in data/terms.json.
 *
 *  build(products, categories, terms)  -> the world: every product with a photo, its category and its trade words
 *  termsFor(item, rules)               -> the trade words that fit one product (see terms.json's note)
 *  makeDeck(world, depts, progress)    -> the order products come up in: new ones and ones got wrong come first
 *  question(world, item, kind, level)  -> one round: Name it (name), Spot it (photo), Type it (type), Close up (zoom)
 *  judgeTyped(world, item, text)       -> is a typed word part of its name (or a trade word)? Small slips allowed
 *  timeLimit(kind, level), points(...), rank(correct), addScore(...)
 */
(function (root) {
  'use strict';

  /* ---------- words ---------- */

  // words that don't say what a thing is: sizes, packs, colours, filler
  var NOT_ANSWERS = toSet('mm cm m metre metres meter meters mtr kg g ltr litre litres liter ml ft inch inches in x pk pack packs pcs pc ' +
    'piece pieces box bag bags each set kit length lengths sheet sheets per and with for the of on to a an by from plus or ' +
    'new improved pro trade only value standard premium heavy duty light single double twin large small medium mini extra ' +
    'super ultra max xl type range series style size sizes assorted various mixed multi white black grey gray brown red blue ' +
    'green yellow orange clear natural silver chrome gold cream ivory beige buff anthracite graphite charcoal pink purple ' +
    'colour color finish effect ready use it its is are be as at your you our we no not all one two three four five');

  function toSet(s) { var o = {}; s.split(/\s+/).forEach(function (w) { if (w) o[w] = 1; }); return o; }
  function tokens(s) {
    return String(s == null ? '' : s).toLowerCase().replace(/[‘’']/g, '').replace(/&/g, ' and ')
      .split(/[^a-z0-9½]+/).filter(Boolean);
  }
  // plurals to singular, so "plugs" is "plug" and "batteries" is "battery"
  function stem(w) {
    if (w.length > 4 && /ies$/.test(w)) return w.slice(0, -3) + 'y';
    if (w.length > 4 && /(ss|x|z|ch|sh)es$/.test(w)) return w.slice(0, -2);
    if (w.length > 3 && /s$/.test(w) && !/(ss|us|is)$/.test(w)) return w.slice(0, -1);
    return w;
  }
  // a word or phrase squashed together, for comparing whole trade words: "4 by 2" = "4x2", "T & E" = "tande"
  function flat(s) { return tokens(String(s).replace(/(\d)\s*by\s*(\d)/gi, '$1x$2')).map(stem).join(''); }

  // how many letters apart two words are (a swapped pair counts as one)
  function slips(a, b, most) {
    if (Math.abs(a.length - b.length) > most) return most + 1;
    var prev2 = null, prev = [], cur, i, j;
    for (j = 0; j <= b.length; j++) prev.push(j);
    for (i = 1; i <= a.length; i++) {
      cur = [i];
      var best = i;
      for (j = 1; j <= b.length; j++) {
        var cost = a[i - 1] === b[j - 1] ? 0 : 1;
        var v = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
        if (prev2 && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, prev2[j - 2] + 1);
        cur.push(v);
        if (v < best) best = v;
      }
      if (best > most) return most + 1;
      prev2 = prev; prev = cur;
    }
    return prev[b.length];
  }
  // the same word, allowing for plurals and a slip or two in longer words
  function sameWord(typed, word) {
    var a = stem(typed), b = stem(word);
    if (a === b) return true;
    var most = b.length >= 8 ? 2 : b.length >= 5 ? 1 : 0;
    return most > 0 && a.length >= 4 && slips(a, b, most) <= most;
  }

  /* ---------- trade words ---------- */

  function compile(termsFile) {
    return ((termsFile && termsFile.rules) || []).map(function (r) {
      return {
        t: r.t, say: r.say, why: r.why, also: r.also || [], keep: !!r.keep, sizes: r.sizes || null, cats: r.cats || null,
        re: r.name ? new RegExp(r.name, 'i') : null, not: r.not ? new RegExp(r.not, 'i') : null
      };
    });
  }

  // the sizes in a name, in mm: "47mm x 100mm x 4.8m" -> [47, 100, 4800]; "2440 x 1220 x 18mm" -> [2440, 1220, 18]
  function dims(name) {
    var out = [], chain = /\d+(?:\.\d+)?\s*(?:mm|cm|m)?(?:\s*[x×]\s*\d+(?:\.\d+)?\s*(?:mm|cm|m)?)+/gi, m;
    while ((m = chain.exec(name))) {
      var parts = m[0].split(/\s*[x×]\s*/i).map(function (p) {
        var u = /(\d+(?:\.\d+)?)\s*(mm|cm|m)?/i.exec(p);
        return { n: parseFloat(u[1]), unit: (u[2] || '').toLowerCase() };
      });
      parts.forEach(function (p) { out.push(Math.round(p.unit === 'm' ? p.n * 1000 : p.unit === 'cm' ? p.n * 10 : p.n)); });
    }
    return out;
  }
  function sizeOf(name, sizes) {
    var d = dims(name);
    for (var i = 0; i < d.length; i++) for (var j = i + 1; j < d.length; j++) {
      var lo = Math.min(d[i], d[j]), hi = Math.max(d[i], d[j]), t = sizes[lo + 'x' + hi];
      if (t) return { t: t, mm: d[i] + ' x ' + d[j] + 'mm', spoken: t.replace('x', ' by ') };
    }
    return null;
  }
  function fill(s, hit) {
    return String(s || '').replace(/\{(t|mm|spoken)\}/g, function (all, k) { return hit[k]; });
  }
  // is this phrase already in the name, word for word? (then it isn't news)
  function inName(phrase, nameStems) {
    var p = tokens(phrase).map(stem);
    if (!p.length) return false;
    outer: for (var i = 0; i + p.length <= nameStems.length; i++) {
      for (var j = 0; j < p.length; j++) if (nameStems[i + j] !== p[j]) continue outer;
      return true;
    }
    return false;
  }

  /* the trade words for one product: [{t, say, why, keep, also}], the trade's own words first, at most 3 */
  function termsFor(item, rules) {
    var name = item.name, nameStems = tokens(name).map(stem), seen = {}, slang = [], explain = [];
    rules.forEach(function (r) {
      if (r.cats && !r.cats.some(function (c) { return c === item.cat || c === item.dept || (item.up || []).indexOf(c) >= 0; })) return;
      if (r.re && !r.re.test(name)) return;
      if (r.not && r.not.test(name)) return;
      var term;
      if (r.sizes) {
        var hit = sizeOf(name, r.sizes);
        if (!hit) return;
        term = { t: hit.t, say: fill(r.say, hit), why: fill(r.why, hit), keep: false, also: [hit.spoken] };
      } else {
        if (!r.keep && inName(r.t, nameStems)) return;
        term = { t: r.t, say: r.say, why: r.why, keep: r.keep, also: r.also };
      }
      var k = flat(term.t);
      if (seen[k]) return;
      seen[k] = 1;
      (term.keep ? explain : slang).push(term);
    });
    return slang.concat(explain).slice(0, 3);
  }

  /* ---------- the world ---------- */

  var DEPT_ORDER = ['building-materials', 'timber-and-sheet-materials', 'fixings-and-adhesives', 'tools-and-workwear', 'plumbing',
    'heating', 'bathrooms', 'electrical-and-lighting', 'decorating-and-interiors', 'doors-windows-and-joinery',
    'gardens-and-landscaping', 'benchmarx-kitchens', 'tool-hire'];

  function build(productsFile, categoriesFile, termsFile) {
    var products = (productsFile && productsFile.products) || {};
    var cats = (categoriesFile && categoriesFile.categories) || {};
    var deptNames = (categoriesFile && categoriesFile.departments) || {};
    var links = (categoriesFile && categoriesFile.links) || {}, deptOrder = Object.keys(deptNames), byCode = {};
    var rules = compile(termsFile);
    var items = [], byDept = {}, catsUsed = {}, terms = {};
    Object.keys(products).forEach(function (code) {
      var p = products[code], c = cats[p.c];
      if (!p.p || !c || !p.n) return;
      var item = {
        code: code, name: p.n, cat: p.c, catName: c.name || p.c, dept: c.dept, deptName: deptNames[c.dept] || c.dept,
        path: c.path || [], up: c.up || [], blurb: c.blurb || '',
        // Keyline Products only: what it's for, its own link and photo, and its range's page
        what: p.d || '', url: p.u || '', img: p.img || '', deptUrl: links[c.dept] || ''
      };
      item.terms = termsFor(item, rules);
      items.push(item);
      byCode[code] = item;
      byDept[item.dept] = (byDept[item.dept] || 0) + 1;
      catsUsed[item.cat] = 1;
      item.terms.forEach(function (t) {
        if (t.keep) return;
        var k = flat(t.t);
        (terms[k] = terms[k] || { t: t.t, depts: {} }).depts[item.dept] = 1;
      });
    });
    items.sort(function (a, b) { return a.code < b.code ? -1 : 1; });
    var depts = Object.keys(byDept).sort(function (a, b) {
      var ia = DEPT_ORDER.indexOf(a), ib = DEPT_ORDER.indexOf(b);
      return (ia < 0 ? 99 + deptOrder.indexOf(a) : ia) - (ib < 0 ? 99 + deptOrder.indexOf(b) : ib) || (a < b ? -1 : 1);
    }).map(function (d) { return { slug: d, name: deptNames[d] || d, count: byDept[d] }; });
    var brands = {};
    ((productsFile && productsFile.brands) || []).forEach(function (b) { brands[String(b).toLowerCase()] = 1; });
    return {
      items: items, byCode: byCode, depts: depts, categories: Object.keys(catsUsed).length, rules: rules, brands: brands,
      termList: Object.keys(terms).map(function (k) { return { key: k, t: terms[k].t, depts: Object.keys(terms[k].depts) }; })
    };
  }

  /* ---------- chance (a seed gives the same game every time, for the tests) ---------- */

  function rng(seed) {
    if (seed == null) return Math.random;
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function shuffle(list, rand) {
    var a = list.slice();
    for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(rand() * (i + 1)), t = a[i]; a[i] = a[j]; a[j] = t; }
    return a;
  }
  function pick(list, rand) { return list[Math.floor(rand() * list.length)]; }

  /* ---------- speed, points and ranks ---------- */

  // seconds for a round; it gets quicker as you go up a rank (every 3 right answers)
  var SPEED = {
    name: { start: 12, step: 0.9, min: 4 },
    photo: { start: 12, step: 0.9, min: 4.5 },
    type: { start: 24, step: 1.6, min: 9 },
    zoom: { start: 14, step: 1, min: 6 }
  };
  var PER_RANK = 3;
  var RANKS = ['Apprentice', 'Labourer', 'Improver', 'Tradesperson', 'Foreman', 'Site manager', 'Branch manager',
    'Area manager', 'Regional director', 'Legend'];
  var LIVES = 3;

  function level(correct) { return Math.min(RANKS.length, 1 + Math.floor(correct / PER_RANK)); }
  function rank(correct) { return RANKS[level(correct) - 1]; }
  function timeLimit(kind, lvl) {
    var s = SPEED[kind] || SPEED.name;
    return Math.max(s.min, Math.round((s.start - (lvl - 1) * s.step) * 10) / 10);
  }
  // x1, then x2 from 3 right in a row, x3 from 6 ... up to x5
  function multiplier(streak) { return Math.min(5, 1 + Math.floor(streak / 3)); }
  /* o: {kind, left, limit, streak (counting this one), hints, brand, trade, zoomLeft (0 to 1, Close up)} */
  function points(o) {
    var base = o.kind === 'type' ? 150 : 100;
    if (o.trade) base += 50;
    var bonus = o.kind === 'zoom' ? Math.round(150 * Math.max(0, Math.min(1, o.zoomLeft || 0)))
      : Math.round(100 * Math.max(0, Math.min(1, (o.left || 0) / (o.limit || 1))));
    var p = base + bonus;
    if (o.hints) p = Math.round(p / Math.pow(2, o.hints));
    if (o.brand) p = Math.round(p / 2);
    return p * multiplier(o.streak || 1);
  }

  /* ---------- which products come up ---------- */

  // progress: {code: [times right, times wrong]}. New products and ones got wrong come up more; products from the same
  // category never come one after the other.
  function makeDeck(world, depts, progress, seed) {
    var rand = typeof seed === 'function' ? seed : rng(seed);
    progress = progress || {};
    var pool = world.items.filter(function (x) { return !depts || !depts.length || depts.indexOf(x.dept) >= 0; });
    var keyed = pool.map(function (x) {
      var r = progress[x.code], w = r ? Math.max(0.25, 1 + 2 * (r[1] || 0) - 0.6 * (r[0] || 0)) : 2;
      return { x: x, k: Math.pow(rand(), 1 / w) };
    }).sort(function (a, b) { return b.k - a.k; }).map(function (e) { return e.x; });
    for (var i = 1; i < keyed.length; i++) {
      if (keyed[i].cat !== keyed[i - 1].cat) continue;
      for (var j = i + 1; j < keyed.length; j++) {
        if (keyed[j].cat !== keyed[i - 1].cat) { var t = keyed[i]; keyed[i] = keyed[j]; keyed[j] = t; break; }
      }
    }
    return keyed;
  }

  // other products to go with the right one. Easy at first (other departments), harder as you go up: the same
  // department, then the same category. ok(x) can rule some out.
  function others(world, item, n, lvl, rand, pool, ok) {
    pool = pool && pool.length >= n + 1 ? pool : world.items;
    var nameKey = function (x) { return tokens(x.name).join(' '); };
    var buckets = { same: [], near: [], far: [] };
    pool.forEach(function (x) {
      if (x === item || x.code === item.code || (ok && !ok(x))) return;
      buckets[x.cat === item.cat ? 'same' : x.dept === item.dept ? 'near' : 'far'].push(x);
    });
    ['same', 'near', 'far'].forEach(function (k) { buckets[k] = shuffle(buckets[k], rand); });
    var plan = lvl <= 2 ? ['far', 'far', 'far'] : lvl <= 5 ? ['near', 'far', 'far'] : lvl <= 8 ? ['same', 'near', 'far'] : ['same', 'same', 'near'];
    var fallback = { far: ['near', 'same'], near: ['far', 'same'], same: ['near', 'far'] };
    var out = [], used = {};
    used[nameKey(item)] = 1;
    function take(k) {
      var b = buckets[k];
      while (b.length) {
        var x = b.pop(), key = nameKey(x);
        if (used[key]) continue;
        used[key] = 1; out.push(x);
        return true;
      }
      return false;
    }
    for (var i = 0; out.length < n && i < n * 3; i++) {
      var want = plan[i % plan.length];
      if (!take(want) && !take(fallback[want][0]) && !take(fallback[want][1])) break;
    }
    return out;
  }

  function hasTerm(x, key) { return x.terms.some(function (t) { return flat(t.t) === key; }); }

  // three trade words that aren't this product's, from its own department when there are enough
  function otherTerms(world, item, rand) {
    var mine = {};
    item.terms.forEach(function (t) { mine[flat(t.t)] = 1; t.also.forEach(function (a) { mine[flat(a)] = 1; }); });
    var free = world.termList.filter(function (t) { return !mine[t.key]; });
    var near = shuffle(free.filter(function (t) { return t.depts.indexOf(item.dept) >= 0; }), rand);
    var far = shuffle(free.filter(function (t) { return t.depts.indexOf(item.dept) < 0; }), rand);
    return near.slice(0, 2).concat(far).concat(near.slice(2)).slice(0, 3).map(function (t) { return t.t; });
  }

  /* one round. kind: name (photo, pick the name), photo (name or customer's words, pick the photo), type (photo, type a
     word), zoom (a close-up that zooms out, pick the name). Returns {kind, item, ask: 'name' | 'trade', term, prompt,
     say, options, answer, limit} */
  function question(world, item, kind, lvl, seed, pool) {
    var rand = typeof seed === 'function' ? seed : rng(seed);
    lvl = lvl || 1;
    var q = { kind: kind, item: item, level: lvl, limit: timeLimit(kind, lvl), ask: 'name', term: null };
    var slang = item.terms.filter(function (t) { return !t.keep; });
    if (kind === 'type') {
      q.prompt = 'Type a word from its name';
      return q;
    }
    if (kind === 'photo') {
      var key = null;
      if (slang.length && rand() < 0.45) {
        q.term = pick(slang, rand); q.ask = 'trade'; key = flat(q.term.t);
        q.say = q.term.say || q.term.t;
        q.prompt = 'A customer says:';
      } else {
        q.say = item.name;
        q.prompt = 'A customer asks for:';
      }
      var more = others(world, item, 3, lvl, rand, pool, key ? function (x) { return !hasTerm(x, key); } : null);
      var opts = shuffle([item].concat(more), rand);
      q.options = opts.map(function (x) { return { code: x.code, item: x }; });
      q.answer = opts.indexOf(item);
      return q;
    }
    // name and zoom: pick the name (or now and then, what the trade call it)
    if (slang.length && rand() < 0.35) {
      var wrong = otherTerms(world, item, rand);
      if (wrong.length === 3) {
        q.term = pick(slang, rand); q.ask = 'trade';
        q.prompt = 'What would the trade call this?';
        var words = shuffle([q.term.t].concat(wrong), rand);
        q.options = words.map(function (w) { return { text: w }; });
        q.answer = words.indexOf(q.term.t);
        return q;
      }
    }
    q.prompt = kind === 'zoom' ? 'What is it? Quick, before it zooms out!' : 'What is this called?';
    var rest = others(world, item, 3, lvl, rand, pool);
    var list = shuffle([item].concat(rest), rand);
    q.options = list.map(function (x) { return { code: x.code, text: x.name, item: x }; });
    q.answer = list.indexOf(item);
    return q;
  }

  // Mixed: a bit of everything (fewer typing rounds, they take longer)
  function mixedKind(rand) {
    var r = rand();
    return r < 0.35 ? 'name' : r < 0.65 ? 'photo' : r < 0.85 ? 'zoom' : 'type';
  }

  /* ---------- typed answers ---------- */

  /* -> {ok, kind: 'name' | 'trade' | 'brand', word (the word it matched), close (a slip was let off)} */
  function judgeTyped(world, item, text) {
    var said = tokens(text);
    if (!said.length) return { ok: false, empty: true };
    if (said.length > 4) return { ok: false, tooMany: true };
    var whole = flat(text);
    var i, j;
    for (i = 0; i < item.terms.length; i++) {
      var t = item.terms[i], all = [t.t].concat(t.also || []);
      for (j = 0; j < all.length; j++) if (whole && flat(all[j]) === whole) return { ok: true, kind: 'trade', word: t.t };
    }
    var nameWords = tokens(item.name).filter(function (w) { return w.length >= 3 && !/\d/.test(w) && !NOT_ANSWERS[w]; });
    var brands = (world && world.brands) || {};
    var guess = said.filter(function (w) { return !NOT_ANSWERS[w] && !/\d/.test(w); });
    for (i = 0; i < guess.length; i++) {
      var w = guess[i];
      for (j = 0; j < nameWords.length; j++) {
        var nw = nameWords[j];
        if (sameWord(w, nw)) return { ok: true, kind: brands[nw] ? 'brand' : 'name', word: nw, close: stem(w) !== stem(nw) };
        // part of a joined-up word: "plaster" or "board" in plasterboard
        if (w.length >= 4 && nw.length >= 8 && nw.length - w.length >= 4 && (nw.indexOf(w) === 0 || nw.slice(-w.length) === w)) {
          return { ok: true, kind: 'name', word: nw, close: true };
        }
      }
      for (j = 0; j < item.terms.length; j++) {
        var tw = tokens([item.terms[j].t].concat(item.terms[j].also || []).join(' '));
        for (var k = 0; k < tw.length; k++) {
          if (tw[k].length >= 3 && !NOT_ANSWERS[tw[k]] && sameWord(w, tw[k])) return { ok: true, kind: 'trade', word: item.terms[j].t, close: stem(w) !== stem(tw[k]) };
        }
      }
    }
    return { ok: false };
  }

  // the name with most letters hidden, for the second hint: "Expanding Foam 750ml" -> "E•••••••• F••• 750ml"
  function masked(name) {
    return String(name).replace(/[A-Za-z][A-Za-z']*/g, function (w) {
      return w.length < 3 || NOT_ANSWERS[w.toLowerCase()] ? w : w[0] + new Array(w.length).join('•');
    });
  }

  /* ---------- high scores and learning ---------- */

  var TABLE = 10;
  function madeTable(list, score) {
    list = list || [];
    return score > 0 && (list.length < TABLE || score > list[list.length - 1].score);
  }
  /* -> {list, at (where the new score went, -1 = didn't make it)} */
  function addScore(list, entry) {
    var all = (list || []).concat([entry]);
    all.sort(function (a, b) { return b.score - a.score || (a.when || 0) - (b.when || 0); });
    all = all.slice(0, TABLE);
    return { list: all, at: all.indexOf(entry) };
  }
  function record(progress, code, right) {
    var r = progress[code] || [0, 0];
    r[right ? 0 : 1]++;
    progress[code] = r;
    return progress;
  }

  /* the product's own page on travisperkins.co.uk, written the way the site writes it (category / name / p / code).
     The site finds the page by its code alone (its product route is /:category?/:product?/p/:code), so a name or
     category that has changed since doesn't matter. */
  function slug(s) {
    return String(s || '').toLowerCase().replace(/&/g, ' and ').replace(/\+/g, ' plus ').normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
  }
  function siteUrl(item) {
    if (item.url) return item.url;       // Keyline Products keeps each product's own address
    var name = slug(item.name), cat = slug(item.cat);
    return 'https://www.travisperkins.co.uk/' + (cat ? cat + '/' : '') + (name ? name + '/' : '') + 'p/' + encodeURIComponent(item.code);
  }

  var api = {
    tokens: tokens, stem: stem, flat: flat, slips: slips, sameWord: sameWord, dims: dims, sizeOf: sizeOf,
    compile: compile, termsFor: termsFor, build: build, rng: rng, shuffle: shuffle,
    SPEED: SPEED, RANKS: RANKS, PER_RANK: PER_RANK, LIVES: LIVES, TABLE: TABLE,
    level: level, rank: rank, timeLimit: timeLimit, multiplier: multiplier, points: points,
    makeDeck: makeDeck, others: others, question: question, mixedKind: mixedKind,
    judgeTyped: judgeTyped, masked: masked, madeTable: madeTable, addScore: addScore, record: record,
    slug: slug, siteUrl: siteUrl
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.TPGame = api;
})(this);
