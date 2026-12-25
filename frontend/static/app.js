/* ToolNest — shared script: header, footer, tools list, favourites, helpers */
(function () {
  const ROOT = document.body.dataset.root || '';

  // ---------- Tools list (add new tools here) ----------
  // cat: image | pdf | text | calc | util | doc
  const TOOLS = [
    // Image
    { id: 'image-compressor', name: 'Image Compressor', icon: '🗜️', cat: 'image', desc: 'Reduce photo size to a target KB (e.g. under 100 KB) for forms.', pop: true },
    { id: 'image-resizer', name: 'Image Resizer', icon: '📐', cat: 'image', desc: 'Change width and height. Passport, Instagram & more presets.', pop: true },
    { id: 'image-cropper', name: 'Image Cropper', icon: '✂️', cat: 'image', desc: 'Crop photos to any size, ratio or circle shape.' },
    { id: 'image-converter', name: 'Image Converter', icon: '🔄', cat: 'image', desc: 'Convert JPG, PNG and WEBP images in one click.' },
    { id: 'background-remover', name: 'Background Remover', icon: '✂️', cat: 'image', desc: 'Remove photo background with AI. Pick any new colour.', pop: true },
    { id: 'image-to-text', name: 'Text Extractor (OCR)', icon: '🔤', cat: 'image', desc: 'Extract text from images AND videos. English, Urdu & more.', pop: true },
    // PDF
    { id: 'images-to-pdf', name: 'Images to PDF', icon: '📄', cat: 'pdf', desc: 'Turn multiple photos into one PDF. Reorder pages.', pop: true },
    { id: 'pdf-merge', name: 'PDF Merge', icon: '📚', cat: 'pdf', desc: 'Combine several PDF files into one.', pop: true },
    { id: 'pdf-to-word', name: 'PDF to Word', icon: '📃', cat: 'pdf', desc: 'Convert PDF files into editable Word documents.', pop: true },
    { id: 'pdf-split', name: 'PDF Split', icon: '✂️', cat: 'pdf', desc: 'Extract pages or split a PDF into parts.' },
    // Video
    { id: 'video-compressor', name: 'Video Compressor', icon: '🎬', cat: 'video', desc: 'Make videos smaller and sharp. Trim, mute and resize too.', pop: true },
    // Text
    { id: 'word-counter', name: 'Word Counter', icon: '📝', cat: 'text', desc: 'Count words, characters, sentences and reading time.' },
    { id: 'case-converter', name: 'Case Converter', icon: '🔠', cat: 'text', desc: 'UPPERCASE, lowercase, Title Case, camelCase and more.' },
    { id: 'text-translator', name: 'Language Translator', icon: '🌐', cat: 'text', desc: 'Translate text between English, Urdu, Arabic and 20+ languages.' },
    { id: 'text-to-speech', name: 'Text to Speech', icon: '🔊', cat: 'text', desc: 'Listen to any text read aloud. Choose voice and speed.' },
    // Calculators
    { id: 'cgpa-calculator', name: 'CGPA Calculator', icon: '🎓', cat: 'calc', desc: 'Semester GPA and overall CGPA with credit hours.', pop: true },
    { id: 'age-calculator', name: 'Age Calculator', icon: '🎂', cat: 'calc', desc: 'Exact age in years, months, days — and next birthday.' },
    { id: 'percentage-calculator', name: 'Percentage Calculator', icon: '％', cat: 'calc', desc: 'Marks percentage, discounts, increase and decrease.' },
    { id: 'number-to-words', name: 'Number to Words', icon: '🔢', cat: 'calc', desc: 'Write amounts in words for cheques (PKR, USD).' },
    { id: 'zakat-calculator', name: 'Zakat Calculator', icon: '🌙', cat: 'calc', desc: 'Calculate zakat on gold, silver, cash and business.' },
    { id: 'unit-converter', name: 'Unit Converter', icon: '⚖️', cat: 'calc', desc: 'Length, weight, temperature, area, speed, data and more.' },
    // Utility / Documents
    { id: 'qr-code-generator', name: 'QR Code Generator', icon: '▦', cat: 'util', desc: 'QR codes for links, WhatsApp, WiFi. PNG and SVG download.', pop: true },
    { id: 'password-generator', name: 'Password Generator', icon: '🔐', cat: 'util', desc: 'Create strong, secure random passwords.' },
    { id: 'cv-maker', name: 'CV / Resume Maker', icon: '📋', cat: 'doc', desc: 'Build a professional CV with live preview. Download as PDF.', pop: true },
  ];
  const CATS = { all: 'All Tools', image: 'Image', video: 'Video', pdf: 'PDF', text: 'Text', calc: 'Calculators', util: 'Utility', doc: 'Documents' };
  const CAT_NAMES = { image: 'Image Tools', video: 'Video Tools', pdf: 'PDF Tools', text: 'Text Tools', calc: 'Calculators', util: 'Utility Tools', doc: 'Documents' };

  // ---------- Safe storage ----------
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
  };
  const getFavs = () => store.get('tn-favs', []);
  function toggleFav(id) {
    let f = getFavs();
    f = f.includes(id) ? f.filter(x => x !== id) : [...f, id];
    store.set('tn-favs', f);
    toast(f.includes(id) ? '⭐ Added to favourites' : 'Removed from favourites');
    return f.includes(id);
  }

  // ---------- Header & footer ----------
  const header = document.createElement('header');
  header.className = 'site-header';
  header.innerHTML = `<div class="wrap">
      <a class="logo" href="/"><span class="logo-mark">⚡</span><span>Tool<b>Nest</b></span></a>
      <nav class="nav" aria-label="Main">
        <a class="hide-sm" href="/#tools">All Tools</a>
        <a class="hide-sm" href="/about">About</a>
        <a class="hide-sm" href="/contact">Contact</a>
        <a class="cta" href="/#tools">Explore tools</a>
      </nav></div>`;
  document.body.prepend(header);

  const mk = cat => TOOLS.filter(t => t.cat === cat && !t.soon).slice(0, 5)
    .map(t => `<a href="/tools/${t.id}">${t.name}</a>`).join('');
  const footer = document.createElement('footer');
  footer.className = 'site-footer';
  footer.innerHTML = `<div class="wrap">
      <div class="foot-grid">
        <div><a class="logo" href="/" style="padding:0"><span class="logo-mark">⚡</span><span>Tool<b>Nest</b></span></a>
          <p style="margin:12px 0 0;max-width:280px">Free online tools for images, PDF, text and everyday calculations. Fast, secure, and no sign-up.</p></div>
        <div><h4>Image, Video &amp; PDF</h4>${mk('image')}${mk('video')}${mk('pdf')}</div>
        <div><h4>Calculators &amp; Text</h4>${mk('calc')}${mk('text')}</div>
        <div><h4>Company</h4><a href="/about">About</a><a href="/privacy">Privacy Policy</a><a href="/contact">Contact</a><a href="/contact">Request a tool</a></div>
      </div>
      <div class="foot-note"><span>© ${new Date().getFullYear()} ToolNest. All rights reserved.</span><span>🔒 Files are deleted right after processing.</span></div>
    </div>`;
  document.body.append(footer);

  // ---------- Toast ----------
  const toastEl = document.createElement('div');
  toastEl.className = 'toast'; toastEl.setAttribute('role', 'status');
  document.body.append(toastEl);
  let toastTimer;
  function toast(msg) {
    toastEl.textContent = msg; toastEl.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => toastEl.classList.remove('show'), 2300);
  }

  // ---------- Card builder ----------
  function card(t) {
    const a = document.createElement('a');
    a.className = 'tool-card' + (t.soon ? ' soon' : '');
    a.href = t.soon ? '#' : `/tools/${t.id}`;
    a.innerHTML = `<div class="tool-icon cat-${t.cat}">${t.icon}</div><h3>${t.name}</h3><p>${t.desc}</p>`;
    if (t.soon) {
      a.insertAdjacentHTML('beforeend', '<span class="tag">Coming soon</span>');
    } else {
      const fb = document.createElement('button');
      fb.className = 'fav-btn' + (getFavs().includes(t.id) ? ' on' : '');
      fb.title = 'Add to favourites'; fb.setAttribute('aria-label', 'Add to favourites'); fb.textContent = '⭐';
      fb.onclick = e => { e.preventDefault(); fb.classList.toggle('on', toggleFav(t.id)); if (window.TN_onFavChange) window.TN_onFavChange(); };
      a.append(fb);
    }
    return a;
  }

  // ---------- Tool page extras ----------
  const toolId = document.body.dataset.tool;
  if (toolId) {
    const t = TOOLS.find(x => x.id === toolId);
    const recent = store.get('tn-recent', []).filter(x => x !== toolId);
    store.set('tn-recent', [toolId, ...recent].slice(0, 6));
    const head = document.querySelector('.tool-head');
    if (head && t) {
      const fb = document.createElement('button');
      fb.className = 'fav-btn' + (getFavs().includes(t.id) ? ' on' : '');
      fb.title = 'Add to favourites'; fb.setAttribute('aria-label', 'Add to favourites'); fb.textContent = '⭐';
      fb.onclick = () => fb.classList.toggle('on', toggleFav(t.id));
      head.append(fb);
    }
    const crumb = document.querySelector('.crumbs');
    if (crumb && t) crumb.innerHTML = `<a href="/">Home</a> › <a href="/#tools">${CAT_NAMES[t.cat]}</a> › ${t.name}`;
    const rel = document.getElementById('related');
    if (rel && t) {
      const same = TOOLS.filter(x => !x.soon && x.id !== toolId && x.cat === t.cat);
      const others = TOOLS.filter(x => !x.soon && x.id !== toolId && x.cat !== t.cat && x.pop);
      const list = [...same, ...others].slice(0, 4);
      rel.innerHTML = '<h2 class="section-title">Related tools</h2>';
      const g = document.createElement('div'); g.className = 'grid';
      list.forEach(x => g.append(card(x)));
      rel.append(g);
    }
  }

  // ---------- Helpers for tools ----------
  function formatBytes(b) {
    if (b < 1024) return b + ' B';
    if (b < 1048576) return (b / 1024).toFixed(1) + ' KB';
    return (b / 1048576).toFixed(2) + ' MB';
  }
  function download(blob, name) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = name;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); toast('✅ Copied!'); }
    catch (e) {
      const ta = document.createElement('textarea'); ta.value = text; document.body.append(ta); ta.select();
      try { document.execCommand('copy'); toast('✅ Copied!'); } catch (_) { toast('Copy failed'); }
      ta.remove();
    }
  }
  function dropzone(zone, onFiles, accept) {
    const input = zone.querySelector('input[type=file]');
    const filter = files => [...files].filter(f => !accept || f.type.startsWith(accept) || f.type === accept);
    zone.addEventListener('click', () => input.click());
    input.addEventListener('change', () => { const f = filter(input.files); if (f.length) onFiles(f); else if (input.files.length) toast('⚠️ This file type is not supported here'); input.value = ''; });
    ['dragenter', 'dragover'].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add('over'); }));
    ['dragleave', 'drop'].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.remove('over'); }));
    zone.addEventListener('drop', e => {
      const f = filter(e.dataTransfer.files);
      if (f.length) onFiles(f); else toast('⚠️ This file type is not supported here');
    });
  }
  function loadImage(file) {
    return new Promise((res, rej) => {
      const img = new Image();
      img.onload = () => res(img);
      img.onerror = () => rej(new Error('Could not read image'));
      img.src = URL.createObjectURL(file);
    });
  }

  // Sharp resizing: halve the image step by step (avoids the blur of one big jump), then optional light sharpening.
  function drawScaled(src, w, h) {
    let sw = src.naturalWidth || src.videoWidth || src.width, sh = src.naturalHeight || src.videoHeight || src.height, cur = src;
    while (sw / 2 >= w && sh / 2 >= h) {
      const c = document.createElement('canvas'); sw = Math.round(sw / 2); sh = Math.round(sh / 2); c.width = sw; c.height = sh;
      const x = c.getContext('2d'); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'; x.drawImage(cur, 0, 0, sw, sh); cur = c;
    }
    const out = document.createElement('canvas'); out.width = w; out.height = h;
    const ctx = out.getContext('2d'); ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'; ctx.drawImage(cur, 0, 0, w, h);
    return out;
  }
  function sharpen(canvas, amount) {
    amount = amount == null ? 0.3 : amount;
    const w = canvas.width, h = canvas.height; if (w < 3 || h < 3 || amount <= 0) return canvas;
    const ctx = canvas.getContext('2d'), img = ctx.getImageData(0, 0, w, h), d = img.data, o = new Uint8ClampedArray(d);
    const a = amount, c = 1 + 4 * a;
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const i = (y * w + x) * 4;
      for (let k = 0; k < 3; k++) o[i + k] = c * d[i + k] - a * (d[i - 4 + k] + d[i + 4 + k] + d[i - w * 4 + k] + d[i + w * 4 + k]);
    }
    ctx.putImageData(new ImageData(o, w, h), 0, 0); return canvas;
  }
  // Some videos (e.g. WebM recordings) report an unknown length until you jump to the end — this finds the real duration.
  async function videoDuration(v) {
    if (isFinite(v.duration) && v.duration > 0) return v.duration;
    await new Promise(res => { const t = setTimeout(res, 6000); v.ondurationchange = () => { if (isFinite(v.duration)) { clearTimeout(t); res(); } }; v.currentTime = 1e101; });
    const d = isFinite(v.duration) ? v.duration : 0;
    v.ondurationchange = null;
    await new Promise(res => { v.onseeked = () => { v.onseeked = null; res(); }; v.currentTime = 0; setTimeout(res, 2000); });
    return d;
  }
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  function baseName(name) { return name.replace(/\.[^.]+$/, ''); }
  function esc(s) { return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }


  // ---------- Talking to the Python (Flask) server ----------
  // TN.upload(url, FormData, onProgress) -> { blob, meta, name }   (server returns a file)
  function upload(url, form, onProgress, signal) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', url); xhr.responseType = 'blob';
      if (signal) signal.addEventListener('abort', () => xhr.abort());
      if (onProgress) xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
      xhr.onerror = () => reject(new Error('Could not reach the server. Is it running?'));
      xhr.onabort = () => reject(new Error('Cancelled'));
      xhr.onload = async () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          let meta = {}; try { meta = JSON.parse(decodeURIComponent(xhr.getResponseHeader('X-ToolNest-Meta') || '{}')); } catch (e) {}
          const cd = xhr.getResponseHeader('Content-Disposition') || '';
          const m = /filename\*=UTF-8''([^;]+)/.exec(cd);
          resolve({ blob: xhr.response, meta, name: m ? decodeURIComponent(m[1]) : 'result' });
        } else {
          let msg = 'Server error (' + xhr.status + ')';
          try { msg = JSON.parse(await xhr.response.text()).error || msg; } catch (e) {}
          reject(new Error(msg));
        }
      };
      xhr.send(form);
    });
  }
  // JSON in, JSON out. Starting a job returns { job: id }.
  async function api(url, body) {
    let r;
    try {
      r = await fetch(url, body instanceof FormData ? { method: 'POST', body } : body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
    } catch (e) { throw new Error('Could not reach the server. Is it running?'); }
    let j = {}; try { j = await r.json(); } catch (e) {}
    if (!r.ok) throw new Error(j.error || 'Server error (' + r.status + ')');
    return j;
  }
  // Upload with progress but JSON answer (used for starting jobs)
  function uploadJson(url, form, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest(); xhr.open('POST', url); xhr.responseType = 'json';
      if (onProgress) xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
      xhr.onerror = () => reject(new Error('Could not reach the server. Is it running?'));
      xhr.onload = () => (xhr.status >= 200 && xhr.status < 300) ? resolve(xhr.response) : reject(new Error((xhr.response && xhr.response.error) || 'Server error (' + xhr.status + ')'));
      xhr.send(form);
    });
  }
  // Ask the server how a job is going every second until it ends. onUpdate(state) is called each time.
  async function pollJob(id, onUpdate, signal) {
    for (;;) {
      if (signal && signal.cancelled) throw new Error('Cancelled');
      const s = await api('/api/job/' + id);
      if (onUpdate) onUpdate(s);
      if (s.status === 'done') return s;
      if (s.status === 'error') throw new Error(s.error || 'Failed');
      if (s.status === 'cancelled') throw new Error('Cancelled');
      await sleep(1000);
    }
  }

  window.TN = { upload, api, uploadJson, pollJob, TOOLS, CATS, CAT_NAMES, card, getFavs, store, toast, formatBytes, download, copy, dropzone, loadImage, baseName, esc, drawScaled, sharpen, sleep, videoDuration };
})();
