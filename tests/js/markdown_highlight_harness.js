// Exécute la coloration des blocs de code de l'aperçu Markdown (frontend/js/markdown/04-coloration-syntaxique.js) avec la vraie
// bibliothèque highlight.js du dossier vendor/. Affiche un objet JSON.
const vm = require('vm'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..', '..');
const read = (...p) => fs.readFileSync(path.join(root, ...p), 'utf8');

const ctx = {};
vm.createContext(ctx);
vm.runInContext(read('vendor', 'highlight.min.js') + ';this.hljs = hljs;', ctx);
vm.runInContext("const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');", ctx);
ctx.window = {hljs: ctx.hljs};
const S = vm.runInContext(read('frontend', 'js', 'markdown', '04-coloration-syntaxique.js') + ';SyntaxHighlighter;', ctx);

const out = {};
const py = S.codeBlock('def f(x):\n    return x  # c', 'python');
out.pythonColored = py.includes('hljs-keyword') && py.includes('hljs-comment') && py.includes('class="language-python"');
out.shellAlias = S.codeBlock('echo "a"', 'console').includes('hljs-string');
out.xmlEscaped = !S.codeBlock('<script>alert(1)</script>', 'html').includes('<script>');
out.unknownPlain = S.codeBlock('a <b> & c', 'inconnu').includes('a &lt;b&gt; &amp; c') && !S.codeBlock('x', 'inconnu').includes('hljs-');
out.noLang = S.codeBlock('x', '').includes('>texte<');
out.attrsInfo = S.codeBlock('const a = 1', '{.js title="x"}').includes('hljs-keyword');
const diagram = S.codeBlock('flowchart TD\n  A["<b>x</b>"] --> B', 'mermaid');
out.diagramFigure = diagram.startsWith('<figure class="diagram" data-state="pending">') && diagram.includes('class="dsrc"');
out.diagramEscaped = !diagram.includes('<b>') && diagram.includes('&lt;b&gt;x&lt;/b&gt;');
out.diagramAlias = S.codeBlock('pie', 'mmd').includes('class="diagram"');
ctx.window.hljs = undefined;
out.withoutLibrary = S.codeBlock('def f(): pass', 'python').includes('def f(): pass') && !S.codeBlock('x', 'python').includes('hljs-');
console.log(JSON.stringify(out));
