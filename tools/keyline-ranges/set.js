/* Keyline Ranges (tools/keyline-ranges.html): the Travis Perkins Products game (tp-products/game.js and app.js) with
   Keyline's products. These are the words and places that differ; app.js has the rest. */
window.GAME_SET = {
  title: 'Keyline Ranges', base: 'keyline-ranges/', keys: 'klr-', terms: 'keyline-ranges/data/terms.json',
  lede: 'Learn what Keyline sells: what each product looks like, what it is for and what the trade call it.',
  count: function (n, c) { return '<b>' + n + '</b> products from all <b>' + c + '</b> ranges on keyline.co.uk.'; },
  few: function () { return 'Pick All ranges for now.'; },
  group: 'Ranges', groups: 'Ranges', all: 'All ranges', site: 'See the range', codes: false,
  browse: 'products. The coloured tags are what the trade call them; tap a heading to open it.',
  tryWords: 'Try another word, or a trade word like “biscuit” or “Terram”.'
};
