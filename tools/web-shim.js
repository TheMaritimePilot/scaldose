/* SCALDOSE web version: stands in for the Claude artifact services when the page runs on its own website.
   - db: live/feed is read from feed.json (refreshed every 3 h by a GitHub Action); the shared library is empty (local changes stay in the browser).
   - sample: Claude answers through /api/claude (Cloudflare Pages Function with the owner's API key), behind an access code.
   The page itself is unchanged; this script only runs where window.claude does not exist. */
(function () {
  if (window.claude) return;
  const CODE_KEY = 'scaldose-code';
  const getCode = () => { try { return localStorage.getItem(CODE_KEY) || ''; } catch (e) { return ''; } };
  const setCode = c => { try { c ? localStorage.setItem(CODE_KEY, c) : localStorage.removeItem(CODE_KEY); } catch (e) {} };

  // small in-page dialog for the access code
  function askCode(msg) {
    return new Promise(resolve => {
      const o = document.createElement('div');
      o.setAttribute('role', 'dialog'); o.setAttribute('aria-modal', 'true');
      o.style.cssText = 'position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center;padding:16px';
      o.innerHTML = '<form style="background:var(--panel,#fff);color:var(--ink,#111);max-width:420px;width:100%;border-radius:10px;padding:20px 22px;box-shadow:0 8px 30px rgba(0,0,0,.35)">' +
        '<h3 style="margin:0 0 8px">Toegangscode voor Claude</h3><p class="note" style="margin:0 0 12px"></p>' +
        '<input type="password" autocomplete="off" aria-label="Toegangscode" style="width:100%;font-size:16px;min-height:44px;padding:6px 10px">' +
        '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px"><button type="button" data-x>Annuleren</button><button type="submit" class="pri">Doorgaan</button></div></form>';
      o.querySelector('p').textContent = msg || 'De AI-functies van deze testversie zijn beschermd met een code. Je krijgt die van de beheerder van SCALDOSE.';
      document.body.append(o);
      const inp = o.querySelector('input'); inp.focus();
      const done = v => { o.remove(); resolve(v); };
      o.querySelector('[data-x]').addEventListener('click', () => done(null));
      o.querySelector('form').addEventListener('submit', e => { e.preventDefault(); done(inp.value.trim() || null); });
      o.addEventListener('keydown', e => { if (e.key === 'Escape') done(null); });
    });
  }
  const err = (code, text) => Object.assign(new Error(text || code), { code, text });

  async function call(body, signal) {
    for (let attempt = 0; attempt < 3; attempt++) {
      let code = getCode();
      if (!code) { code = await askCode(); if (!code) throw err('not_granted', 'Geen toegangscode ingegeven: de AI-functies zijn niet gebruikt.'); setCode(code); }
      let r;
      try {
        r = await fetch('/api/claude', { method: 'POST', signal, headers: { 'content-type': 'application/json', 'x-access-code': code }, body: JSON.stringify(body) });
      } catch (e) {
        if (e && e.name === 'AbortError') throw err('cancelled');
        throw err('network', 'Geen verbinding met de server.');
      }
      if (r.status === 401) { setCode(''); const c = await askCode('Die code klopt niet. Probeer opnieuw.'); if (!c) throw err('not_granted', 'Geen geldige toegangscode.'); setCode(c); continue; }
      if (r.status === 429) throw err('rate_limited');
      const j = await r.json().catch(() => null);
      if (!r.ok || !j) throw err('server', (j && j.error && (j.error.message || j.error)) ? 'Fout van de server: ' + (j.error.message || j.error) : 'De server gaf een fout (' + r.status + ').');
      return j;
    }
    throw err('not_granted', 'Geen geldige toegangscode.');
  }

  // sample(turns|string, {onText, tools:[{name,description,inputSchema,execute}], signal}) -> {text}
  async function sample(turns, opts = {}) {
    const messages = (typeof turns === 'string' ? [{ role: 'user', content: turns }] : turns).map(t => ({ role: t.role, content: t.content }));
    const tools = (opts.tools || []).map(t => ({ name: t.name, description: t.description, input_schema: t.inputSchema || { type: 'object', properties: {} } }));
    const byName = Object.fromEntries((opts.tools || []).map(t => [t.name, t]));
    let text = '';
    for (let step = 0; step < 14; step++) {
      const res = await call({ messages, tools: tools.length ? tools : undefined }, opts.signal);
      const blocks = res.content || [];
      const t = blocks.filter(b => b.type === 'text').map(b => b.text).join('');
      if (t) { text = text ? text + '\n\n' + t : t; opts.onText && opts.onText({ text }); }
      if (res.stop_reason === 'refusal') { text = text || 'Claude kon deze vraag niet beantwoorden.'; break; }
      if (res.stop_reason !== 'tool_use') break;
      messages.push({ role: 'assistant', content: blocks }); // passed back unchanged, thinking blocks included
      const results = [];
      for (const b of blocks.filter(b => b.type === 'tool_use')) {
        let out, isErr = false;
        try {
          const tool = byName[b.name]; if (!tool) throw new Error('onbekende tool ' + b.name);
          out = await tool.execute(b.input || {});
        } catch (e) { out = 'Fout: ' + (e && e.message || e); isErr = true; }
        results.push({ type: 'tool_result', tool_use_id: b.id, content: typeof out === 'string' ? out : JSON.stringify(out), is_error: isErr || undefined });
      }
      messages.push({ role: 'user', content: results });
      if (opts.signal && opts.signal.aborted) throw err('cancelled');
    }
    return { text };
  }
  sample.limits = async () => ({ tools: true });

  // db stand-in: live/feed from feed.json, no shared collections
  const db = {
    doc(path) {
      return { async get() {
        if (path !== 'live/feed') return { exists: false, data: () => null };
        const r = await fetch('feed.json?t=' + Math.floor(Date.now() / 600e3), { cache: 'no-store' });
        if (!r.ok) return { exists: false, data: () => null };
        const d = await r.json();
        return { exists: true, data: () => d };
      } };
    },
    collection() { return { async get() { return { docs: [] }; } }; }
  };

  window.claude = { use: async cap => { if (cap === 'db') return db; if (cap === 'sample') return sample; throw err('not_granted'); }, web: true };
})();
