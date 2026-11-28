/* 남은날수 · 생활 D-day
 *  - 세탁물 찾는 날, 시험 날짜, 기념일처럼 알림이 따로 안 오는 날짜를 1, 2, 3… 순서로 보여준다.
 *  - 저장은 이 기기의 localStorage 에만. 사진은 크롭 후 900px 이하 JPEG 로 압축한다.
 */
(() => {
  'use strict';

  const KEY = 'daysleft.v1';
  const VERSION = 1;

  const CATS = [
    { id: 'laundry', label: '세탁물', emoji: '🧺' },
    { id: 'parcel', label: '택배예정', emoji: '📦' },
    { id: 'exam', label: '시험', emoji: '📝' },
    { id: 'repair', label: '수리/AS', emoji: '🔧' },
    { id: 'document', label: '서류/민원', emoji: '📄' },
    { id: 'anniv', label: '기념일', emoji: '🎉' },
    { id: 'etc', label: '기타', emoji: '📌' },
  ];
  const CAT = Object.fromEntries(CATS.map((c) => [c.id, c]));

  /* 예전 버전에서 저장된 종류 키(베페/예약·티켓/쿠폰)도 그대로 살린다 */
  const CAT_ALIAS = {
    booking: 'exam', babyfair: 'exam', babyFair: 'exam', reservation: 'exam', test: 'exam',
    ticket: 'anniv', coupon: 'anniv', couponTicket: 'anniv', anniversary: 'anniv',
  };
  const catId = (id) => {
    if (CAT[id]) return id;
    const alias = CAT_ALIAS[id];
    return CAT[alias] ? alias : 'etc';
  };

  const PRESETS = [
    { cat: 'laundry', title: '세탁물 찾기', label: '세탁물 찾기', glyph: '🧺' },
    { cat: 'parcel', title: '택배 도착예정', label: '택배 도착예정', glyph: '📦' },
    { cat: 'exam', title: '시험', label: '시험', glyph: '📝' },
    { cat: 'repair', title: '수리/AS 찾기', label: '수리/AS 찾기', glyph: '🔧' },
    { cat: 'document', title: '서류·민원', label: '서류·민원', glyph: '📄' },
    { cat: 'anniv', title: '기념일', label: '기념일', glyph: '🎉' },
  ];

  const QUICK = [
    { label: '+1일', days: 1 },
    { label: '+2일', days: 2 },
    { label: '+3일', days: 3 },
    { label: '+5일', days: 5 },
    { label: '+1주', days: 7 },
    { label: '+2주', days: 14 },
    { label: '+1달', months: 1 },
  ];

  const WEEK = ['일', '월', '화', '수', '목', '금', '토'];
  const DAY = 86400000;

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = { items: [], tab: 'active', cat: 'all', q: '' };
  let form = null;
  let confirmAction = null;
  let lockDepth = 0;
  let savedScroll = 0;
  let toastTimer = 0;

  /* ── 날짜 도우미 ───────────────────────── */
  const pad2 = (n) => String(n).padStart(2, '0');

  function today() {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), d.getDate());
  }
  function iso(d) {
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  }
  function parseISO(s) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || ''));
    if (!m) return today();
    return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  }
  function addDays(d, n) {
    const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    x.setDate(x.getDate() + n);
    return x;
  }
  function addMonths(d, n) {
    const day = d.getDate();
    const x = new Date(d.getFullYear(), d.getMonth() + n, 1);
    const last = new Date(x.getFullYear(), x.getMonth() + 1, 0).getDate();
    x.setDate(Math.min(day, last));
    return x;
  }
  function diffDays(dateStr) {
    return Math.round((parseISO(dateStr) - today()) / DAY);
  }
  function prettyDate(dateStr) {
    const d = parseISO(dateStr);
    return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WEEK[d.getDay()]})`;
  }
  function prettyFull(dateStr) {
    const d = parseISO(dateStr);
    return `${d.getFullYear()}년 ${d.getMonth() + 1}월 ${d.getDate()}일 (${WEEK[d.getDay()]})`;
  }
  function ddayText(diff) {
    if (diff === 0) return '오늘!';
    return diff > 0 ? `D-${diff}` : `D+${-diff}`;
  }
  function relText(diff) {
    if (diff === 0) return '오늘!';
    return diff > 0 ? `${diff}일 남음` : `${-diff}일 지남`;
  }
  function toneOf(diff) {
    if (diff < 0) return 'past';
    if (diff === 0) return 'today';
    if (diff <= 2) return 'soon';
    return 'later';
  }

  /* ── 작은 도구 ───────────────────────── */
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
  const uid = () => `d${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;

  function toast(msg) {
    const el = $('#toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
  }

  /* ── 스크롤 잠금 ───────────────────────── */
  function lockScroll() {
    if (lockDepth > 0) { lockDepth += 1; return; }
    lockDepth = 1;
    savedScroll = window.scrollY || 0;
    document.body.style.top = `-${savedScroll}px`;
    document.body.classList.add('modal-open');
  }
  function unlockScroll() {
    if (lockDepth === 0) return;
    lockDepth -= 1;
    if (lockDepth > 0) return;
    document.body.classList.remove('modal-open');
    document.body.style.top = '';
    window.scrollTo(0, savedScroll);
  }
  function showOverlay(el) {
    el.hidden = false;
    lockScroll();
  }
  function hideOverlay(el) {
    if (el.hidden) return;
    el.hidden = true;
    unlockScroll();
  }

  /* ── 저장 ───────────────────────── */
  function normalize(it) {
    const now = Date.now();
    return {
      id: typeof it.id === 'string' && it.id ? it.id : uid(),
      title: String(it.title || '').slice(0, 60),
      cat: catId(it.cat),
      date: /^\d{4}-\d{2}-\d{2}$/.test(String(it.date || '')) ? it.date : iso(today()),
      memo: String(it.memo || '').slice(0, 120),
      photo: typeof it.photo === 'string' ? it.photo : '',
      done: !!it.done,
      doneAt: Number(it.doneAt) || null,
      createdAt: Number(it.createdAt) || now,
      updatedAt: Number(it.updatedAt) || now,
    };
  }

  function persist() {
    localStorage.setItem(KEY, JSON.stringify({ version: VERSION, items: state.items }));
  }

  function load() {
    try {
      const raw = JSON.parse(localStorage.getItem(KEY) || 'null');
      if (raw && Array.isArray(raw.items)) state.items = raw.items.map(normalize);
    } catch (err) {
      state.items = [];
    }
  }

  /** 항목을 바꾸고 저장한다. 저장 공간이 모자라면 원래대로 되돌린다. */
  function mutate(fn) {
    const backup = JSON.stringify(state.items);
    fn();
    try {
      persist();
    } catch (err) {
      state.items = JSON.parse(backup);
      toast('저장 공간이 부족해요. 사진을 빼고 다시 시도해 주세요.');
      render();
      return false;
    }
    render();
    return true;
  }

  /* ── 목록 그리기 ───────────────────────── */
  function visibleItems() {
    const q = state.q.trim().toLowerCase();
    let list = state.items.filter((it) => (state.tab === 'done' ? it.done : !it.done));
    if (state.cat !== 'all') list = list.filter((it) => it.cat === state.cat);
    if (q) {
      list = list.filter((it) => {
        const c = CAT[it.cat];
        return `${it.title} ${it.memo} ${c ? c.label : ''}`.toLowerCase().includes(q);
      });
    }
    if (state.tab === 'done') {
      list.sort((a, b) => (b.doneAt || 0) - (a.doneAt || 0) || diffDays(b.date) - diffDays(a.date));
    } else {
      list.sort((a, b) => diffDays(a.date) - diffDays(b.date) || a.createdAt - b.createdAt);
    }
    return list;
  }

  function cardHtml(it, index) {
    const diff = diffDays(it.date);
    const tone = it.done ? 'done' : toneOf(diff);
    const cat = CAT[it.cat] || CAT.etc;
    const badge = it.done
      ? '<span class="dday is-done">완료</span>'
      : `<span class="dday${diff === 0 ? ' is-today' : ''}">${ddayText(diff)}</span>`;
    const meta = it.done
      ? `${prettyDate(it.date)} 마감`
      : `${prettyDate(it.date)} · ${relText(diff)}`;
    const actions = it.done
      ? `<button type="button" class="act restore" data-restore="${it.id}">되돌리기</button>
         <button type="button" class="act danger" data-del="${it.id}">삭제</button>`
      : `<button type="button" class="act primary" data-done="${it.id}">✓ 완료</button>
         <button type="button" class="act" data-snooze="${it.id}" data-days="1">+1일 미루기</button>
         <button type="button" class="act" data-snooze="${it.id}" data-days="3">+3일 미루기</button>`;
    return `<li class="item tone-${tone}" data-id="${it.id}">
      <div class="item-head">
        <span class="num" aria-label="순번 ${index + 1}">${index + 1}</span>
        <span class="item-cat">${cat.emoji} ${esc(cat.label)}</span>
        ${badge}
      </div>
      <div class="item-body">
        <button type="button" class="item-main" data-edit="${it.id}" aria-label="${esc(it.title)} 수정">
          <span class="item-title">${esc(it.title)}</span>
          <span class="item-meta">${meta}</span>
          ${it.memo ? `<span class="item-memo">${esc(it.memo)}</span>` : ''}
        </button>
        ${it.photo ? `<button type="button" class="item-thumb" data-zoom="${it.id}" aria-label="${esc(it.title)} 사진 크게 보기"><img src="${it.photo}" alt="보관증 사진"></button>` : ''}
      </div>
      <div class="item-actions">${actions}</div>
    </li>`;
  }

  function render() {
    const active = state.items.filter((it) => !it.done);
    const done = state.items.filter((it) => it.done);
    const soon = active.filter((it) => {
      const d = diffDays(it.date);
      return d === 0 || d === 1;
    });
    $('#statActive').textContent = String(active.length);
    $('#statSoon').textContent = String(soon.length);
    $('#statDone').textContent = String(done.length);
    $('#tabActiveCount').textContent = String(active.length);
    $('#tabDoneCount').textContent = String(done.length);

    $$('#tabSeg button[data-tab]').forEach((b) => {
      b.setAttribute('aria-selected', b.dataset.tab === state.tab ? 'true' : 'false');
    });
    $$('#catFilters button[data-cat]').forEach((b) => {
      b.setAttribute('aria-selected', b.dataset.cat === state.cat ? 'true' : 'false');
    });
    $('#searchClear').hidden = !state.q;

    const list = visibleItems();
    $('#itemList').innerHTML = list.map((it, i) => cardHtml(it, i)).join('');

    const empty = $('#emptyState');
    if (list.length) {
      empty.hidden = true;
    } else {
      empty.hidden = false;
      const filtered = state.cat !== 'all' || state.q.trim();
      if (state.tab === 'done') {
        $('#emptyTitle').textContent = '완료한 항목이 없어요';
        $('#emptyDesc').innerHTML = '챙긴 항목을 ✓ 완료로 넘기면<br>여기에 모아 둘 수 있어요.';
      } else if (filtered) {
        $('#emptyTitle').textContent = '조건에 맞는 항목이 없어요';
        $('#emptyDesc').innerHTML = '다른 종류를 골라 보거나<br>검색어를 지워 보세요.';
      } else {
        $('#emptyTitle').textContent = '아직 챙길 게 없어요';
        $('#emptyDesc').innerHTML = '세탁물 찾는 날, 시험·기념일처럼<br>알림이 따로 안 오는 것들을 적어 두면<br><span class="empty-cta">＋ 새 항목으로 첫 날짜를 담아 보세요</span>';
      }
    }
  }

  /* ── 추가·수정 시트 ───────────────────────── */
  function buildStaticChips() {
    $('#presetGrid').innerHTML = PRESETS.map((p) => (
      `<button type="button" data-preset="${p.cat}" aria-pressed="false"><span class="preset-glyph" aria-hidden="true">${p.glyph}</span>${esc(p.label)}</button>`
    )).join('');
    $('#dateQuick').innerHTML = QUICK.map((q) => (
      `<button type="button" data-quick="${q.label}">${q.label}</button>`
    )).join('');
  }

  function defaultDate() {
    return iso(addDays(today(), 1));
  }

  function openForm(item, presetCat) {
    const editing = !!item;
    form = editing
      ? {
        id: item.id,
        title: item.title,
        cat: item.cat,
        date: item.date,
        memo: item.memo,
        photo: item.photo,
        done: item.done,
      }
      : { id: null, title: '', cat: presetCat || 'etc', date: defaultDate(), memo: '', photo: '', done: false };

    $('#addTitle').textContent = editing ? '항목 수정' : '새 항목';
    $('#fTitle').value = form.title;
    $('#fMemo').value = form.memo;
    $('#fDate').value = form.date;
    $('#formDelete').hidden = !editing;
    renderPresetState();
    renderCatState();
    renderPhotoSlot();
    renderDatePreview();
    showOverlay($('#addWrap'));
    $('#addBody').scrollTop = 0;
  }

  function closeForm() {
    hideOverlay($('#addWrap'));
    form = null;
  }

  function renderPresetState() {
    $$('#presetGrid button[data-preset]').forEach((b) => {
      const p = PRESETS.find((x) => x.cat === b.dataset.preset);
      const on = !!p && form && form.cat === p.cat && form.title === p.title;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function renderCatState() {
    $$('#catSeg button[data-cat]').forEach((b) => {
      b.setAttribute('aria-selected', form && b.dataset.cat === form.cat ? 'true' : 'false');
    });
  }

  function quickTarget(q) {
    return q.months ? iso(addMonths(today(), q.months)) : iso(addDays(today(), q.days));
  }

  function renderDatePreview() {
    const q = $('#fDate').value || form.date;
    const target = parseISO(q);
    const text = q
      ? `${prettyDate(q)} · ${relText(diffDays(q))}`
      : '날짜를 골라 주세요';
    $('#datePreview').textContent = text;
    $('#datePreview').classList.toggle('is-error', !q);
    $$('#dateQuick button[data-quick]').forEach((b) => {
      const item = QUICK.find((x) => x.label === b.dataset.quick);
      const on = !!item && form && quickTarget(item) === q;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    // 날짜가 오늘보다 과거면 살짝 알려 준다
    if (q && diffDays(q) < 0) {
      $('#datePreview').textContent = `${prettyDate(q)} · ${relText(diffDays(q))}`;
    }
    return target;
  }

  function renderPhotoSlot() {
    const slot = $('#photoSlot');
    if (!form) { slot.innerHTML = ''; return; }
    if (form.photo) {
      slot.innerHTML = `<div class="photo-cell">
        <button type="button" class="photo-img-btn" id="photoCell" aria-label="사진 크게 보기"><img src="${form.photo}" alt="보관증 사진"></button>
        <button type="button" class="photo-del" id="photoDel" aria-label="사진 빼기">×</button>
      </div>`;
    } else {
      slot.innerHTML = `<button type="button" class="photo-add" id="photoAdd"><span class="photo-add-glyph" aria-hidden="true">＋</span>사진 추가</button>`;
    }
  }

  function pickPreset(cat) {
    const p = PRESETS.find((x) => x.cat === cat);
    if (!p) return;
    form.cat = p.cat;
    form.title = p.title;
    $('#fTitle').value = p.title;
    renderPresetState();
    renderCatState();
  }

  function pickQuick(label) {
    const q = QUICK.find((x) => x.label === label);
    if (!q) return;
    form.date = quickTarget(q);
    $('#fDate').value = form.date;
    renderDatePreview();
  }

  function saveForm() {
    if (!form) return;
    const title = $('#fTitle').value.trim();
    if (!title) {
      toast('무엇을 챙길지 먼저 적어 주세요');
      $('#fTitle').focus();
      return;
    }
    const date = /^\d{4}-\d{2}-\d{2}$/.test($('#fDate').value) ? $('#fDate').value : form.date;
    const memo = $('#fMemo').value.trim().slice(0, 120);
    const editing = !!form.id;
    const ok = mutate(() => {
      if (editing) {
        const it = state.items.find((x) => x.id === form.id);
        if (!it) return;
        it.title = title.slice(0, 60);
        it.cat = form.cat;
        it.date = date;
        it.memo = memo;
        it.photo = form.photo;
        it.updatedAt = Date.now();
      } else {
        state.items.push(normalize({
          id: uid(),
          title,
          cat: form.cat,
          date,
          memo,
          photo: form.photo,
          done: false,
          createdAt: Date.now(),
          updatedAt: Date.now(),
        }));
        state.tab = 'active';
        state.cat = 'all';
        state.q = '';
        $('#searchInput').value = '';
      }
    });
    if (!ok) return;
    closeForm();
    toast(editing ? '수정했어요' : '새 항목을 담았어요');
  }

  function askConfirm({ title, desc, ok = '확인', danger = false, action }) {
    $('#confirmTitle').textContent = title;
    $('#confirmDesc').textContent = desc;
    const btn = $('#confirmOk');
    btn.textContent = ok;
    btn.classList.toggle('danger', danger);
    btn.classList.toggle('primary', !danger);
    confirmAction = action;
    showOverlay($('#confirmWrap'));
  }

  function closeConfirm(run) {
    hideOverlay($('#confirmWrap'));
    const fn = confirmAction;
    confirmAction = null;
    if (run && fn) fn();
  }

  /* ── 사진 ───────────────────────── */
  function compressImage(file, maxSide = 900, quality = 0.82) {
    return new Promise((resolve) => {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => {
        try {
          const w0 = img.naturalWidth || img.width;
          const h0 = img.naturalHeight || img.height;
          const k = Math.min(1, maxSide / Math.max(w0, h0));
          const w = Math.max(1, Math.round(w0 * k));
          const h = Math.max(1, Math.round(h0 * k));
          const cv = document.createElement('canvas');
          cv.width = w;
          cv.height = h;
          const ctx = cv.getContext('2d');
          ctx.imageSmoothingEnabled = true;
          ctx.imageSmoothingQuality = 'high';
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, w, h);
          ctx.drawImage(img, 0, 0, w, h);
          const data = cv.toDataURL('image/jpeg', quality);
          URL.revokeObjectURL(url);
          resolve(data);
        } catch (err) {
          URL.revokeObjectURL(url);
          resolve('');
        }
      };
      img.onerror = () => { URL.revokeObjectURL(url); resolve(''); };
      img.src = url;
    });
  }

  async function handlePhotoFiles(files) {
    if (!form || !files || !files.length) return;
    if (!window.CropKit) {
      toast('사진을 자를 수 없어요');
      return;
    }
    let picked = [];
    try {
      picked = await window.CropKit.open([files[0]], { maxSide: 1400 });
    } catch (err) {
      picked = [];
    }
    if (!picked.length) return;
    const data = await compressImage(picked[0], 900, 0.82);
    if (!data) {
      toast('사진을 읽지 못했어요');
      return;
    }
    if (!form) return;
    form.photo = data;
    renderPhotoSlot();
    toast('사진을 담았어요');
  }

  function openZoom(src) {
    $('#zoomImg').src = src;
    $('#zoomWrap').hidden = false;
  }
  function closeZoom() {
    $('#zoomWrap').hidden = true;
    $('#zoomImg').removeAttribute('src');
  }

  /* ── 백업 · 복원 ───────────────────────── */
  function openBackup() {
    const photos = state.items.filter((it) => it.photo).length;
    $('#backupInfo').innerHTML = `<span>항목 ${state.items.length}개</span><span>사진 ${photos}장</span>`;
    showOverlay($('#backupWrap'));
  }

  function exportJson() {
    const payload = {
      app: 'days-left',
      version: VERSION,
      exportedAt: new Date().toISOString(),
      items: state.items,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `days-left-backup-${iso(today())}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    hideOverlay($('#backupWrap'));
    toast('백업 파일을 내려받았어요');
  }

  async function importJson(file) {
    if (!file) return;
    let data = null;
    try {
      data = JSON.parse(await file.text());
    } catch (err) {
      toast('백업 파일을 읽지 못했어요');
      return;
    }
    const items = Array.isArray(data) ? data : (data && Array.isArray(data.items) ? data.items : null);
    if (!items) {
      toast('남은날수 백업 파일이 아니에요');
      return;
    }
    const clean = items.map(normalize).filter((it) => it.title);
    askConfirm({
      title: `${clean.length}개 항목을 가져올까요?`,
      desc: '지금 목록은 백업 파일 내용으로 바뀌어요.',
      ok: '가져오기',
      action: () => {
        const ok = mutate(() => { state.items = clean; });
        if (ok) {
          hideOverlay($('#backupWrap'));
          toast(`${clean.length}개 항목을 가져왔어요`);
        }
      },
    });
  }

  /* ── 이벤트 ───────────────────────── */
  function bind() {
    // 추가·수정
    $('#addBtn').addEventListener('click', () => openForm(null));
    $('#addClose').addEventListener('click', closeForm);
    $('#addSave').addEventListener('click', saveForm);

    $('#presetGrid').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-preset]');
      if (b && form) pickPreset(b.dataset.preset);
    });

    $('#catSeg').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-cat]');
      if (!b || !form) return;
      form.cat = b.dataset.cat;
      renderCatState();
      renderPresetState();
    });

    $('#dateQuick').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-quick]');
      if (b && form) pickQuick(b.dataset.quick);
    });

    $('#fDate').addEventListener('change', () => {
      if (!form) return;
      form.date = $('#fDate').value;
      renderDatePreview();
    });
    $('#fDate').addEventListener('input', () => {
      if (!form) return;
      form.date = $('#fDate').value;
      renderDatePreview();
    });

    $('#fTitle').addEventListener('input', () => {
      if (!form) return;
      form.title = $('#fTitle').value;
      renderPresetState();
    });

    $('#photoSlot').addEventListener('click', (e) => {
      if (e.target.closest('#photoAdd')) {
        $('#photoInput').click();
        return;
      }
      if (e.target.closest('#photoDel')) {
        if (form) { form.photo = ''; renderPhotoSlot(); }
        return;
      }
      if (e.target.closest('#photoCell') && form && form.photo) openZoom(form.photo);
    });
    $('#photoInput').addEventListener('change', (e) => {
      const files = Array.from(e.target.files || []);
      e.target.value = '';
      handlePhotoFiles(files);
    });

    $('#formDelete').addEventListener('click', () => {
      if (!form || !form.id) return;
      const id = form.id;
      askConfirm({
        title: `'${$('#fTitle').value.trim() || '항목'}' 지울까요?`,
        desc: '지우면 되돌릴 수 없어요.',
        ok: '삭제',
        danger: true,
        action: () => {
          const ok = mutate(() => { state.items = state.items.filter((x) => x.id !== id); });
          if (ok) { closeForm(); toast('삭제했어요'); }
        },
      });
    });

    // 탭 · 필터 · 검색
    $('#tabSeg').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-tab]');
      if (!b) return;
      state.tab = b.dataset.tab;
      render();
    });
    $('#catFilters').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-cat]');
      if (!b) return;
      state.cat = b.dataset.cat;
      render();
    });
    $('#searchInput').addEventListener('input', (e) => {
      state.q = e.target.value;
      render();
    });
    $('#searchClear').addEventListener('click', () => {
      state.q = '';
      $('#searchInput').value = '';
      $('#searchInput').focus();
      render();
    });

    // 카드 동작
    $('#itemList').addEventListener('click', (e) => {
      const edit = e.target.closest('[data-edit]');
      if (edit) {
        const it = state.items.find((x) => x.id === edit.dataset.edit);
        if (it) openForm(it);
        return;
      }
      const zoom = e.target.closest('[data-zoom]');
      if (zoom) {
        const it = state.items.find((x) => x.id === zoom.dataset.zoom);
        if (it && it.photo) openZoom(it.photo);
        return;
      }
      const done = e.target.closest('[data-done]');
      if (done) {
        const id = done.dataset.done;
        const ok = mutate(() => {
          const it = state.items.find((x) => x.id === id);
          if (!it) return;
          it.done = true;
          it.doneAt = Date.now();
          it.updatedAt = Date.now();
        });
        if (ok) toast('완료함으로 옮겼어요');
        return;
      }
      const restore = e.target.closest('[data-restore]');
      if (restore) {
        const id = restore.dataset.restore;
        const ok = mutate(() => {
          const it = state.items.find((x) => x.id === id);
          if (!it) return;
          it.done = false;
          it.doneAt = null;
          it.updatedAt = Date.now();
        });
        if (ok) toast('진행 중으로 되돌렸어요');
        return;
      }
      const snooze = e.target.closest('[data-snooze]');
      if (snooze) {
        const id = snooze.dataset.snooze;
        const n = Number(snooze.dataset.days) || 1;
        let moved = '';
        const ok = mutate(() => {
          const it = state.items.find((x) => x.id === id);
          if (!it) return;
          it.date = iso(addDays(parseISO(it.date), n));
          it.updatedAt = Date.now();
          moved = prettyDate(it.date);
        });
        if (ok) toast(`${n}일 미뤘어요 · ${moved}`);
        return;
      }
      const del = e.target.closest('[data-del]');
      if (del) {
        const id = del.dataset.del;
        const it = state.items.find((x) => x.id === id);
        askConfirm({
          title: `'${it ? it.title : '항목'}' 지울까요?`,
          desc: '지우면 되돌릴 수 없어요.',
          ok: '삭제',
          danger: true,
          action: () => {
            const ok = mutate(() => { state.items = state.items.filter((x) => x.id !== id); });
            if (ok) toast('삭제했어요');
          },
        });
      }
    });

    // 백업
    $('#backupBtn').addEventListener('click', openBackup);
    $('#backupClose').addEventListener('click', () => hideOverlay($('#backupWrap')));
    $('#exportBtn').addEventListener('click', exportJson);
    $('#importBtn').addEventListener('click', () => $('#importInput').click());
    $('#importInput').addEventListener('change', async (e) => {
      const file = (e.target.files || [])[0] || null;
      e.target.value = '';
      if (file) await importJson(file);
    });

    // 확인 창
    $('#confirmCancel').addEventListener('click', () => closeConfirm(false));
    $('#confirmOk').addEventListener('click', () => closeConfirm(true));

    // 사진 크게 보기
    $('#zoomClose').addEventListener('click', closeZoom);
    $('#zoomWrap').addEventListener('click', (e) => {
      if (e.target === $('#zoomWrap')) closeZoom();
    });

    // 바깥을 누르면 닫히는 시트
    $('#backupWrap').addEventListener('click', (e) => {
      if (e.target === $('#backupWrap')) hideOverlay($('#backupWrap'));
    });

    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      if (!$('#confirmWrap').hidden) { closeConfirm(false); return; }
      if (!$('#zoomWrap').hidden) { closeZoom(); return; }
      if (!$('#backupWrap').hidden) { hideOverlay($('#backupWrap')); return; }
      if (!$('#addWrap').hidden) closeForm();
    });

    // 앱으로 돌아왔을 때 날짜가 바뀌었으면 다시 센다
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && !form) render();
    });
  }

  /* ── 시작 ───────────────────────── */
  function init() {
    load();
    buildStaticChips();
    bind();
    render();
    document.documentElement.dataset.ready = '1';

    // 오프라인에서도 열리도록 캐시를 준비한다
    if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) {
      navigator.serviceWorker.register('./sw.js').catch(() => {});
    }
  }

  window.__daysleft = {
    get items() { return state.items; },
    get state() { return state; },
    get form() { return form; },
    version: VERSION,
  };

  init();
})();
