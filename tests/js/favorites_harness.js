// Exécute frontend/js/shell.js avec une fausse page : clé d'un favori (même élément = même clé, quel que soit l'encodage ou la vue),
// ajout / retrait sans doublon, état « favori » reporté sur les cartes, message de confirmation. Affiche un objet JSON.
const vm = require('vm'), fs = require('fs'), path = require('path');
const code = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'js', 'shell.js'), 'utf8');

const store = {};
const localStorage = {getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }};
const makeCard = (open, name, kind) => {
  const attrs = new Set();
  return {dataset: {favOpen: open, favName: name, favKind: kind}, attrs, toggleAttribute(n, on) { if (on) attrs.add(n); else attrs.delete(n); }, querySelector: () => null};
};
const cards = [];
const toasts = [];
const document = {
  querySelectorAll: (sel) => (sel === '[data-fav-open]' ? cards : []),
  querySelector: (sel) => (sel === '.fav-toast' ? null : null),
  getElementById: () => null,
  documentElement: {classList: {toggle() {}}},
  body: {append(el) { toasts.push(el); }},
  createElement: () => ({className: '', textContent: '', attrs: {}, setAttribute(n, v) { this.attrs[n] = v; }, insertAdjacentHTML() {}, append() {}, addEventListener() {}, remove() {}}),
  addEventListener() {},
};
const window = {location: {origin: 'http://x', pathname: '/', hash: ''}, addEventListener() {}};
const sandbox = {window, document, localStorage, location: window.location, URL, matchMedia: () => ({addEventListener() {}})};
vm.runInNewContext(code, sandbox);
const F = window.BiblioFavs;

const server = '/open?root=ab12&to=%2Fbrowse%3Ffolder%3DCours%20%282024%29%27s';          // encodage du serveur (Python)
const browser = '/open?root=ab12&to=' + encodeURIComponent('/browse?folder=Cours (2024)\'s');   // encodage du navigateur
const category = '/open?root=ab12&to=' + encodeURIComponent('/watch?f=a.mp4&r=ab12');
const plain = '/open?root=ab12&to=' + encodeURIComponent('/watch?f=a.mp4');

const out = {};
out.sameKeyEncodings = F.key(server) === F.key(browser);
out.sameKeyWithoutR = F.key(category) === F.key(plain);
out.otherRootDiffers = F.key(plain) !== F.key(plain.replace('ab12', 'cd34'));

cards.push(makeCard(server, 'Cours', 'folder'), makeCard(plain, 'a.mp4', 'file'));
out.addFolder = F.toggle({open: browser, name: 'Cours', kind: 'folder'});
out.hasWithOtherEncoding = F.has(server);
out.cardMarked = cards[0].attrs.has('data-fav-on') && !cards[1].attrs.has('data-fav-on');
out.noDuplicate = F.toggle({open: server, name: 'Cours', kind: 'folder'}) === false && F.all().length === 0;
out.cardUnmarked = !cards[0].attrs.has('data-fav-on');
F.toggle({open: category, name: 'a.mp4', kind: 'file'});
out.categoryMarksPlainCard = cards[1].attrs.has('data-fav-on') && F.all().length === 1;
out.toasts = toasts.length;
out.invalidIgnored = F.toggle({open: '', name: 'x', kind: 'file'}) === false && F.all().length === 1;
console.log(JSON.stringify(out));
