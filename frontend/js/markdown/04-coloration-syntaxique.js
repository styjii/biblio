/** Noms de langages courants de Markdown qui ne sont pas des alias de highlight.js. */
const LANG_ALIAS = {
  console: 'bash',
  'shell-session': 'bash',
  jsonc: 'json',
  json5: 'json',
  vue: 'xml',
  astro: 'xml',
  svelte: 'xml',
  htm: 'xml',
  dotenv: 'ini',
  env: 'ini',
  conf: 'ini',
  properties: 'ini',
  mjs: 'javascript',
  cjs: 'javascript',
  text: 'plaintext',
  txt: 'plaintext',
  plain: 'plaintext',
  ps1: 'powershell',
  docker: 'dockerfile',
  patch: 'diff',
  tex: 'latex',
};
const DIAGRAM_LANGS = new Set(['mermaid', 'mmd']);

/**
 * Blocs de code : légende (langage, bouton Copier) et coloration par highlight.js (vendor/highlight.min.js, une soixantaine de langages).
 * Un bloc « mermaid » devient un diagramme (figure `diagram`, dessiné ensuite par DiagramViewer). Sans bibliothèque ou pour un langage inconnu,
 * le code reste lisible en texte simple.
 */
class SyntaxHighlighter {
  static #lang(info) {
    return (info.split(/\s+/)[0] || '')
      .replace(/^\{\.?|\}$/g, '')
      .replace(/^\./, '')
      .toLowerCase();
  }

  /** Code HTML coloré (jamais d'exécution : tout le texte est échappé, seules les balises <span> de la bibliothèque sont ajoutées). */
  static highlight(code, lang) {
    const hl = window.hljs;
    const name = LANG_ALIAS[lang] || lang;
    if (!hl || !name || code.length > 120000 || !hl.getLanguage(name)) return esc(code);
    try {
      return hl.highlight(code, {language: name, ignoreIllegals: true}).value;
    } catch {
      return esc(code); // coloration impossible : texte brut
    }
  }

  static codeBlock(code, info) {
    const lang = SyntaxHighlighter.#lang(info);
    if (DIAGRAM_LANGS.has(lang)) return SyntaxHighlighter.diagramBlock(code);
    return `<figure class="code"><figcaption><span class="lang">${esc(lang || 'texte')}</span><button type="button" class="copy">Copier</button></figcaption><pre><code${lang ? ` class="language-${esc(lang)}"` : ''}>${SyntaxHighlighter.highlight(code, lang)}</code></pre></figure>`;
  }

  /** Diagramme Mermaid : la source reste dans la page (lisible tant que le dessin n'est pas prêt, ou s'il échoue). */
  static diagramBlock(code) {
    return `<figure class="diagram" data-state="pending"><figcaption><span class="lang">Mermaid</span><span class="dtools"></span><button type="button" class="copy">Copier</button></figcaption><div class="dview" role="img" aria-label="Diagramme Mermaid"><pre class="dsrc"><code>${esc(code)}</code></pre></div></figure>`;
  }
}
