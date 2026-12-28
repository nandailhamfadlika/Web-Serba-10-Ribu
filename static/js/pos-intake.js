/**
 * Fast In-Take POS Pagi — Grid Revamp Controller
 * Handles live filtering (search, H-1 schedule, category, partner),
 * compact operational grid, Katalog vs Riwayat tabs, slide-over Quick Input Drawer
 * (AJAX submit keeping active filters intact), and quick-create Mitra/Menu modals.
 */
(function () {
  const CATEGORY_ORDER = [
    { id: 'all', label: 'Semua Kategori' },
    { id: 'makanan_berat', label: 'Makanan Berat' },
    { id: 'snack', label: 'Snack & Kue Basah' },
    { id: 'minuman', label: 'Minuman' },
    { id: 'lainnya', label: 'Lainnya' },
  ];

  const CATEGORY_LABEL = {
    makanan_berat: 'Makanan Berat',
    snack: 'Snack & Kue Basah',
    minuman: 'Minuman',
    lainnya: 'Lainnya',
  };

  const CATEGORY_ICON_CLASS = {
    makanan_berat: 'pos-cat-berat',
    snack: 'pos-cat-snack',
    minuman: 'pos-cat-minuman',
    lainnya: 'pos-cat-lainnya',
  };

  function getCategorySvg(cat) {
    if (cat === 'makanan_berat') {
      return '<svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 13h16a7 7 0 0 1-7 7h-2a7 7 0 0 1-7-7Z"/><path d="M8 9c0-1.5 1-2.5 1-4"/><path d="M12 9c0-1.5 1-2.5 1-4"/><path d="M16 9c0-1.5 1-2.5 1-4"/></svg>';
    }
    if (cat === 'snack') {
      return '<svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4c4.97 0 9 3.134 9 7 0 2.38-1.54 4.48-3.89 5.75L16 20H8l-1.11-3.25C4.54 15.48 3 13.38 3 11c0-3.866 4.03-7 9-7Z"/></svg>';
    }
    if (cat === 'minuman') {
      return '<svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 8h1a4 4 0 1 1 0 8h-1"/><path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z"/><path d="M6 2v3M10 2v3M14 2v3"/></svg>';
    }
    return '<svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>';
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtRp(num) {
    return 'Rp ' + Number(num || 0).toLocaleString('id-ID');
  }

  function initPosIntakeGrid() {
    const app = document.getElementById('pos-intake-app');
    const dataEl = document.getElementById('pos-initial-data');
    if (!app || !dataEl) return;

    let initial;
    try {
      initial = JSON.parse(dataEl.textContent);
    } catch (err) {
      console.error('Failed to parse pos-initial-data:', err);
      return;
    }

    const intakeUrl = app.dataset.intakeUrl || window.location.pathname;
    const quickPartnerUrl = app.dataset.quickPartnerUrl || '/mitra/api/quick-create/';
    const quickProductUrl = app.dataset.quickProductUrl || '/admin/pos/api/products/quick-create/';
    const branchSlug = (initial.branch && initial.branch.slug) || app.dataset.branchSlug || 'ciomas';

    function getCsrfToken() {
      const input = app.querySelector('input[name="csrfmiddlewaretoken"]');
      return input ? input.value : '';
    }

    const state = {
      branchName: (initial.branch && initial.branch.name) || '',
      items: Array.isArray(initial.items) ? initial.items : [],
      partners: Array.isArray(initial.partners) ? initial.partners : [],
      kpis: initial.kpis || { total_porsi: 0, total_mitra: 0, total_nominal_rp: 0 },
      tab: 'catalog',
      search: '',
      partnerSearch: '',
      category: 'all',
      partnerId: null,
      h1Only: false,
      historySearch: '',
      selectedProductId: null,
      mobileFiltersOpen: false,
      lastCreatedPartnerId: null,
    };

    function applyServerPayload(payload) {
      if (!payload) return;
      state.items = Array.isArray(payload.items) ? payload.items : state.items;
      state.partners = Array.isArray(payload.partners) ? payload.partners : state.partners;
      if (payload.kpis) state.kpis = payload.kpis;
    }

    function getFilteredItems(ignoreCategory) {
      const q = state.search.trim().toLowerCase();
      return state.items.filter(function (item) {
        if (state.h1Only && !item.h1_scheduled) return false;
        if (!ignoreCategory && state.category !== 'all' && item.category !== state.category) return false;
        if (state.partnerId !== null && item.partner_id !== state.partnerId) return false;
        if (q) {
          const hay = (item.name + ' ' + item.partner_name).toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
    }

    function countActiveFilters() {
      let count = 0;
      if (state.search.trim()) count++;
      if (state.category !== 'all') count++;
      if (state.partnerId !== null) count++;
      if (state.h1Only) count++;
      return count;
    }

    function getPartnerById(id) {
      return state.partners.find(function (p) { return p.id === id; }) || null;
    }

    // Toast notification
    let toastTimer = null;
    function showToast(message, isError, actionLabel, onAction) {
      const toast = document.getElementById('pos-toast');
      const iconBox = document.getElementById('pos-toast-icon');
      const msgEl = document.getElementById('pos-toast-message');
      const actBtn = document.getElementById('pos-toast-action');
      if (!toast || !msgEl) return;

      msgEl.textContent = message;
      if (iconBox) {
        iconBox.className = isError
          ? 'w-8 h-8 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center justify-center shrink-0'
          : 'w-8 h-8 rounded-lg bg-[#ECFDF3] border border-[#BBF7D0] text-[#15803D] flex items-center justify-center shrink-0';
        iconBox.innerHTML = isError
          ? '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>'
          : '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';
      }

      if (actBtn) {
        if (actionLabel && onAction) {
          actBtn.textContent = actionLabel;
          actBtn.classList.remove('hidden');
          actBtn.onclick = function () {
            hideToast();
            onAction();
          };
        } else {
          actBtn.classList.add('hidden');
          actBtn.onclick = null;
        }
      }

      toast.classList.add('is-open');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(hideToast, actionLabel ? 6000 : 3400);
    }

    function hideToast() {
      const toast = document.getElementById('pos-toast');
      if (toast) toast.classList.remove('is-open');
    }

    // Render KPIs
    function renderKpis() {
      const porsiEl = document.getElementById('kpi-porsi');
      const mitraEl = document.getElementById('kpi-mitra');
      const nomEl = document.getElementById('kpi-nominal');
      if (porsiEl) porsiEl.textContent = Number(state.kpis.total_porsi || 0).toLocaleString('id-ID');
      if (mitraEl) mitraEl.textContent = Number(state.kpis.total_mitra || 0).toLocaleString('id-ID');
      if (nomEl) nomEl.textContent = fmtRp(state.kpis.total_nominal_rp || 0);
    }

    // Render Sidebar Filters
    function renderFilters() {
      const h1Count = state.items.filter(function (i) { return i.h1_scheduled; }).length;
      const h1CountEl = document.getElementById('pos-h1-menu-count');
      const h1Toggle = document.getElementById('pos-toggle-h1');
      if (h1CountEl) h1CountEl.textContent = h1Count;
      if (h1Toggle) h1Toggle.checked = state.h1Only;

      const clearSearchBtn = document.getElementById('pos-btn-clear-search');
      if (clearSearchBtn) {
        if (state.search.trim()) {
          clearSearchBtn.classList.remove('hidden');
          clearSearchBtn.classList.add('inline-flex');
        } else {
          clearSearchBtn.classList.add('hidden');
          clearSearchBtn.classList.remove('inline-flex');
        }
      }

      // Categories
      const baseForCat = getFilteredItems(true);
      const catListEl = document.getElementById('pos-category-filter-list');
      if (catListEl) {
        catListEl.innerHTML = CATEGORY_ORDER.map(function (cat) {
          const count = cat.id === 'all'
            ? baseForCat.length
            : baseForCat.filter(function (i) { return i.category === cat.id; }).length;
          const active = state.category === cat.id;
          return (
            '<button type="button" data-category="' + cat.id + '" ' +
            'class="pos-cat-btn pos-tactile w-full min-h-[40px] px-3 py-2 rounded-xl text-xs flex items-center justify-between gap-2 text-left border ' +
            (active
              ? 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA] font-bold'
              : 'bg-transparent border-transparent text-[#181512] hover:bg-[#F3EFEA] font-medium') +
            '">' +
            '<span class="truncate">' + escapeHtml(cat.label) + '</span>' +
            '<span class="tabular-nums px-1.5 py-0.5 rounded-md text-xs ' +
            (active
              ? 'bg-[#E52329] text-white font-bold'
              : 'bg-[#F3EFEA] text-[#5C554E] border border-[#E6E0D6]') +
            '">' + count + '</span>' +
            '</button>'
          );
        }).join('');

        catListEl.querySelectorAll('.pos-cat-btn').forEach(function (btn) {
          btn.addEventListener('click', function () {
            state.category = this.dataset.category;
            renderAll();
          });
        });
      }

      // Partners
      const allPartnersBtn = document.getElementById('pos-btn-all-partners');
      if (allPartnersBtn) {
        allPartnersBtn.classList.toggle('hidden', state.partnerId === null);
      }

      const pq = state.partnerSearch.trim().toLowerCase();
      const sortedPartners = state.partners
        .filter(function (p) { return !pq || p.name.toLowerCase().includes(pq); })
        .sort(function (a, z) {
          const h1Diff = Number(Boolean(z.h1_scheduled)) - Number(Boolean(a.h1_scheduled));
          if (h1Diff !== 0) return h1Diff;
          const menuDiff = Number(z.menu_count > 0) - Number(a.menu_count > 0);
          if (menuDiff !== 0) return menuDiff;
          return a.name.localeCompare(z.name, 'id');
        });

      const partnerListEl = document.getElementById('pos-partner-filter-list');
      if (partnerListEl) {
        if (sortedPartners.length === 0) {
          partnerListEl.innerHTML = '<div class="py-3 text-center text-xs text-[#5C554E]">Mitra tidak ditemukan</div>';
        } else {
          partnerListEl.innerHTML = sortedPartners.map(function (p) {
            const active = state.partnerId === p.id;
            return (
              '<button type="button" data-partner-id="' + p.id + '" ' +
              'class="pos-partner-btn pos-tactile w-full min-h-[38px] px-2.5 py-1.5 rounded-lg text-xs flex items-center justify-between gap-2 text-left border ' +
              (active
                ? 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA] font-bold'
                : 'bg-transparent border-transparent text-[#181512] hover:bg-[#F3EFEA] font-medium') +
              '">' +
              '<span class="flex items-center gap-2 min-w-0">' +
              '<span class="w-2 h-2 rounded-full shrink-0 ' + (p.h1_scheduled ? 'bg-[#B45309]' : 'bg-[#D5CCC0]') + '" title="' + (p.h1_scheduled ? 'Jadwal Hadir H-1' : 'Belum terjadwal H-1') + '" aria-hidden="true"></span>' +
              '<span class="truncate">' + escapeHtml(p.name) + '</span>' +
              '</span>' +
              '<span class="tabular-nums text-xs text-[#5C554E] shrink-0">' + p.menu_count + '</span>' +
              '</button>'
            );
          }).join('');

          partnerListEl.querySelectorAll('.pos-partner-btn').forEach(function (btn) {
            btn.addEventListener('click', function () {
              const pid = parseInt(this.dataset.partnerId, 10);
              state.partnerId = state.partnerId === pid ? null : pid;
              renderAll();
            });
          });
        }
      }

      // Reset wrapper & mobile filter badge
      const resetWrap = document.getElementById('pos-sidebar-reset-wrap');
      if (resetWrap) resetWrap.classList.toggle('hidden', countActiveFilters() === 0);

      const mobileBadge = document.getElementById('pos-mobile-filter-count');
      const filterOnlyCount =
        (state.category !== 'all' ? 1 : 0) +
        (state.partnerId !== null ? 1 : 0) +
        (state.h1Only ? 1 : 0);
      if (mobileBadge) {
        if (filterOnlyCount > 0) {
          mobileBadge.textContent = filterOnlyCount;
          mobileBadge.classList.remove('hidden');
        } else {
          mobileBadge.classList.add('hidden');
        }
      }
    }

    // Active Filter Chips
    function renderChips() {
      const row = document.getElementById('pos-active-chips');
      if (!row) return;

      const chips = [];
      if (state.search.trim()) chips.push({ key: 'search', label: 'Cari: "' + state.search.trim() + '"' });
      if (state.h1Only) chips.push({ key: 'h1', label: 'Jadwal Hadir H-1' });
      if (state.category !== 'all') chips.push({ key: 'category', label: CATEGORY_LABEL[state.category] || state.category });
      if (state.partnerId !== null) {
        const pr = getPartnerById(state.partnerId);
        chips.push({ key: 'partner', label: 'Mitra: ' + (pr ? pr.name : '#' + state.partnerId) });
      }

      if (chips.length === 0) {
        row.classList.add('hidden');
        row.classList.remove('flex');
        row.innerHTML = '';
        return;
      }

      row.classList.remove('hidden');
      row.classList.add('flex');
      row.innerHTML = chips.map(function (c) {
        return (
          '<button type="button" data-remove-chip="' + c.key + '" ' +
          'class="pos-chip-remove pos-tactile inline-flex items-center gap-1.5 px-2.5 py-1 min-h-[30px] rounded-lg bg-[#FEF2F2] text-[#B91C1C] border border-[#FECACA] text-xs font-semibold">' +
          '<span>' + escapeHtml(c.label) + '</span>' +
          '<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>' +
          '</button>'
        );
      }).join('') +
      '<button type="button" id="pos-chip-clear-all" class="text-xs font-semibold text-[#5C554E] hover:text-[#181512] px-1.5 py-1">Hapus semua</button>';

      row.querySelectorAll('.pos-chip-remove').forEach(function (btn) {
        btn.addEventListener('click', function () {
          const k = this.dataset.removeChip;
          if (k === 'search') {
            state.search = '';
            const si = document.getElementById('pos-search-input');
            if (si) si.value = '';
          } else if (k === 'h1') {
            state.h1Only = false;
          } else if (k === 'category') {
            state.category = 'all';
          } else if (k === 'partner') {
            state.partnerId = null;
          }
          renderAll();
        });
      });

      const clearAll = document.getElementById('pos-chip-clear-all');
      if (clearAll) clearAll.addEventListener('click', resetFilters);
    }

    // Tabs
    function renderTabs() {
      const filtered = getFilteredItems(false);
      const historyCount = state.items.filter(function (i) { return i.stock_in > 0; }).length;

      const catCountEl = document.getElementById('pos-tab-catalog-count');
      const histCountEl = document.getElementById('pos-tab-history-count');
      if (catCountEl) catCountEl.textContent = filtered.length;
      if (histCountEl) histCountEl.textContent = historyCount;

      const isCatalog = state.tab === 'catalog';
      const tabCat = document.getElementById('pos-tab-catalog');
      const tabHist = document.getElementById('pos-tab-history');

      if (tabCat) {
        tabCat.setAttribute('aria-selected', isCatalog ? 'true' : 'false');
        tabCat.className = isCatalog
          ? 'pos-tactile px-3.5 py-2 min-h-[40px] rounded-lg text-xs font-bold inline-flex items-center gap-2 bg-white text-[#181512] border border-[#E6E0D6]'
          : 'pos-tactile px-3.5 py-2 min-h-[40px] rounded-lg text-xs font-semibold inline-flex items-center gap-2 text-[#5C554E] border border-transparent hover:text-[#181512]';
      }
      if (tabHist) {
        tabHist.setAttribute('aria-selected', !isCatalog ? 'true' : 'false');
        tabHist.className = !isCatalog
          ? 'pos-tactile px-3.5 py-2 min-h-[40px] rounded-lg text-xs font-bold inline-flex items-center gap-2 bg-white text-[#181512] border border-[#E6E0D6]'
          : 'pos-tactile px-3.5 py-2 min-h-[40px] rounded-lg text-xs font-semibold inline-flex items-center gap-2 text-[#5C554E] border border-transparent hover:text-[#181512]';
      }

      const panelCat = document.getElementById('pos-panel-catalog');
      const panelHist = document.getElementById('pos-panel-history');
      if (panelCat) panelCat.classList.toggle('hidden', !isCatalog);
      if (panelHist) panelHist.classList.toggle('hidden', isCatalog);
    }

    // Compact Operational Menu Grid
    function renderGrid() {
      const items = getFilteredItems(false);
      const grid = document.getElementById('pos-menu-grid');
      const empty = document.getElementById('pos-grid-empty');
      const summary = document.getElementById('pos-grid-summary');

      if (summary) {
        summary.textContent = 'Menampilkan ' + items.length + ' dari ' + state.items.length + ' menu di ' + state.branchName;
      }
      if (!grid || !empty) return;

      if (items.length === 0) {
        grid.innerHTML = '';
        empty.classList.remove('hidden');
        return;
      }
      empty.classList.add('hidden');

      grid.innerHTML = items.map(function (item) {
        const isSelected = state.selectedProductId === item.id;
        const hasDrop = item.stock_in > 0;
        const iconBox = item.photo_url
          ? '<img src="' + escapeHtml(item.photo_url) + '" alt="' + escapeHtml(item.name) + '" class="w-9 h-9 rounded-lg object-cover border border-[#E6E0D6] shrink-0" loading="lazy" />'
          : '<div class="w-9 h-9 rounded-lg ' + (CATEGORY_ICON_CLASS[item.category] || 'pos-cat-lainnya') + ' flex items-center justify-center shrink-0">' + getCategorySvg(item.category) + '</div>';

        return (
          '<button type="button" data-product-id="' + item.id + '" ' +
          'class="pos-menu-card ' + (isSelected ? 'is-selected' : '') + ' w-full text-left bg-white border border-[#E6E0D6] rounded-[14px] p-3.5 flex flex-col justify-between gap-3 min-h-[128px]">' +
          '<div class="w-full space-y-2.5">' +
          '<div class="flex items-start justify-between gap-2">' +
          iconBox +
          '<div class="flex flex-wrap items-center justify-end gap-1.5">' +
          (hasDrop ? '<span class="inline-flex items-center px-2 py-0.5 rounded-md text-xs font-bold tabular-nums bg-[#ECFDF3] text-[#166534] border border-[#BBF7D0]">Masuk: ' + item.stock_in + ' pcs</span>' : '') +
          (item.h1_scheduled ? '<span class="inline-flex items-center px-1.5 py-0.5 rounded-md text-xs font-bold bg-[#FFFBEB] text-[#92400E] border border-[#FDE68A]">H-1</span>' : '') +
          '</div>' +
          '</div>' +
          '<div class="min-w-0">' +
          '<div class="text-sm font-bold text-[#181512] leading-snug line-clamp-2">' + escapeHtml(item.name) + '</div>' +
          '<div class="text-xs text-[#5C554E] mt-0.5 truncate">' + escapeHtml(item.partner_name) + '</div>' +
          '</div>' +
          '</div>' +
          '<div class="w-full pt-2.5 border-t border-[#F3EFEA] flex items-center justify-between gap-2 text-xs">' +
          '<span class="text-[#5C554E] truncate">' + escapeHtml(CATEGORY_LABEL[item.category] || item.category_label) + '</span>' +
          '<span class="font-bold text-[#E52329] shrink-0">' + (hasDrop ? '+ Tambah' : '+ Catat') + '</span>' +
          '</div>' +
          '</button>'
        );
      }).join('');

      grid.querySelectorAll('.pos-menu-card').forEach(function (card) {
        card.addEventListener('click', function () {
          openDrawer(parseInt(this.dataset.productId, 10));
        });
      });
    }

    // Riwayat Pagi Ini
    function renderHistory() {
      const q = state.historySearch.trim().toLowerCase();
      const dropped = state.items
        .filter(function (i) { return i.stock_in > 0; })
        .sort(function (a, z) {
          return String(z.updated_ts || '').localeCompare(String(a.updated_ts || ''));
        });

      const subEl = document.getElementById('pos-history-subtitle');
      if (subEl) subEl.textContent = dropped.length + ' catatan transaksi masuk hari ini';

      const list = dropped.filter(function (i) {
        if (!q) return true;
        return (i.name + ' ' + i.partner_name).toLowerCase().includes(q);
      });

      const listEl = document.getElementById('pos-history-list');
      const emptyEl = document.getElementById('pos-history-empty');
      if (!listEl || !emptyEl) return;

      if (list.length === 0) {
        listEl.innerHTML = '';
        emptyEl.classList.remove('hidden');
        return;
      }
      emptyEl.classList.add('hidden');

      listEl.innerHTML = list.map(function (item) {
        const estPayout = item.stock_in * 9000;
        const thumb = item.proof_photo_url
          ? '<a href="' + escapeHtml(item.proof_photo_url) + '" target="_blank" rel="noopener noreferrer" title="Lihat foto bukti" class="w-11 h-11 rounded-xl border border-[#E6E0D6] overflow-hidden shrink-0 block bg-white">' +
            '<img src="' + escapeHtml(item.proof_photo_url) + '" alt="Bukti ' + escapeHtml(item.name) + '" class="w-full h-full object-cover" />' +
            '</a>'
          : '<div class="w-11 h-11 rounded-xl border border-[#E6E0D6] shrink-0 flex items-center justify-center ' + (CATEGORY_ICON_CLASS[item.category] || 'pos-cat-lainnya') + '">' +
            getCategorySvg(item.category) +
            '</div>';

        return (
          '<div class="p-3.5 rounded-xl bg-[#FAF8F5] border border-[#E6E0D6] flex flex-col sm:flex-row sm:items-center justify-between gap-3">' +
          '<div class="flex items-center gap-3 min-w-0">' +
          thumb +
          '<div class="min-w-0">' +
          '<div class="text-sm font-bold text-[#181512] truncate">' + escapeHtml(item.name) + '</div>' +
          '<div class="text-xs text-[#5C554E] truncate">' + escapeHtml(item.partner_name) + '</div>' +
          '<div class="flex flex-wrap items-center gap-2 mt-1 text-xs text-[#5C554E]">' +
          '<span class="tabular-nums">Update ' + escapeHtml(item.updated_at || '-') + ' WIB</span>' +
          (item.proof_photo_url ? '<span class="inline-flex items-center px-1.5 py-0.5 rounded bg-[#ECFDF3] text-[#166534] border border-[#BBF7D0] text-xs font-semibold">Bukti Foto Ada</span>' : '') +
          '</div>' +
          '</div>' +
          '</div>' +
          '<div class="flex items-center justify-between sm:justify-end gap-3 shrink-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-[#E6E0D6]">' +
          '<div class="text-left sm:text-right">' +
          '<span class="inline-flex items-center px-2.5 py-1 rounded-lg bg-white border border-[#E6E0D6] text-xs font-bold tabular-nums text-[#181512]">' + item.stock_in + ' pcs</span>' +
          '<div class="text-xs text-[#5C554E] tabular-nums mt-1">Est. bagi hasil ' + fmtRp(estPayout) + '</div>' +
          '</div>' +
          '<button type="button" data-history-product-id="' + item.id + '" ' +
          'class="pos-history-add-btn pos-tactile min-h-[40px] px-3 py-2 rounded-xl bg-[#FEF2F2] hover:bg-[#FEE2E2] text-[#B91C1C] border border-[#FECACA] text-xs font-bold shrink-0">+ Tambah</button>' +
          '</div>' +
          '</div>'
        );
      }).join('');

      listEl.querySelectorAll('.pos-history-add-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
          openDrawer(parseInt(this.dataset.historyProductId, 10));
        });
      });
    }

    function renderAll() {
      renderKpis();
      renderFilters();
      renderChips();
      renderTabs();
      renderGrid();
      renderHistory();
    }

    function resetFilters() {
      state.search = '';
      state.partnerSearch = '';
      state.category = 'all';
      state.partnerId = null;
      state.h1Only = false;
      const si = document.getElementById('pos-search-input');
      const pi = document.getElementById('pos-partner-search-input');
      if (si) si.value = '';
      if (pi) pi.value = '';
      renderAll();
    }

    // Quick Input Drawer
    const drawerBackdrop = document.getElementById('pos-drawer-backdrop');
    const drawerPanel = document.getElementById('pos-drawer-panel');
    const drawerForm = document.getElementById('pos-drawer-form');
    const drawerError = document.getElementById('pos-drawer-error');
    const qtyInput = document.getElementById('drawer-qty-input');
    const proofInput = document.getElementById('drawer-proof-input');
    const proofDropzone = document.getElementById('drawer-proof-dropzone');
    const proofPreview = document.getElementById('drawer-proof-preview');
    const proofImg = document.getElementById('drawer-proof-img');
    const proofName = document.getElementById('drawer-proof-name');
    const proofSize = document.getElementById('drawer-proof-size');
    const submitDrawerBtn = document.getElementById('pos-btn-submit-drawer');

    function updateDrawerSubtotal() {
      const qty = Math.max(0, parseInt(qtyInput.value, 10) || 0);
      const label = document.getElementById('drawer-subtotal-label');
      if (label) label.textContent = fmtRp(qty * 10000);
    }

    function clearProofPreview() {
      if (proofInput) proofInput.value = '';
      if (proofPreview) proofPreview.classList.add('hidden');
      if (proofDropzone) proofDropzone.classList.remove('hidden');
    }

    function hideDrawerError() {
      if (drawerError) {
        drawerError.textContent = '';
        drawerError.classList.add('hidden');
      }
    }

    function showDrawerError(msg) {
      if (drawerError) {
        drawerError.textContent = msg;
        drawerError.classList.remove('hidden');
      }
    }

    function openDrawer(productId) {
      const item = state.items.find(function (i) { return i.id === productId; });
      if (!item || !drawerPanel || !drawerBackdrop) return;

      state.selectedProductId = productId;
      document.getElementById('drawer-product-id').value = String(item.id);
      document.getElementById('drawer-partner-id').value = String(item.partner_id);
      document.getElementById('drawer-menu-title').textContent = item.name;
      document.getElementById('drawer-partner-name').textContent = item.partner_name;
      document.getElementById('drawer-category-badge').textContent = CATEGORY_LABEL[item.category] || item.category_label;
      document.getElementById('drawer-h1-badge').classList.toggle('hidden', !item.h1_scheduled);

      const existingBanner = document.getElementById('drawer-existing-banner');
      if (item.stock_in > 0) {
        existingBanner.classList.remove('hidden');
        document.getElementById('drawer-existing-text').textContent =
          'Sudah masuk hari ini: ' + item.stock_in + ' pcs. Input baru akan ditambahkan ke total hari ini.';
      } else {
        existingBanner.classList.add('hidden');
      }

      hideDrawerError();
      qtyInput.value = '20';
      updateDrawerSubtotal();
      clearProofPreview();
      renderGrid();

      drawerBackdrop.classList.add('is-open');
      drawerBackdrop.setAttribute('aria-hidden', 'false');
      drawerPanel.classList.add('is-open');
      drawerPanel.setAttribute('aria-hidden', 'false');

      setTimeout(function () {
        qtyInput.focus();
        qtyInput.select();
      }, 120);
    }

    function closeDrawer() {
      state.selectedProductId = null;
      if (drawerBackdrop) {
        drawerBackdrop.classList.remove('is-open');
        drawerBackdrop.setAttribute('aria-hidden', 'true');
      }
      if (drawerPanel) {
        drawerPanel.classList.remove('is-open');
        drawerPanel.setAttribute('aria-hidden', 'true');
      }
      renderGrid();
    }

    const closeDrawerBtn = document.getElementById('pos-btn-close-drawer');
    if (closeDrawerBtn) closeDrawerBtn.addEventListener('click', closeDrawer);
    if (drawerBackdrop) drawerBackdrop.addEventListener('click', closeDrawer);

    if (qtyInput) qtyInput.addEventListener('input', updateDrawerSubtotal);
    app.querySelectorAll('.pos-qty-step-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const delta = parseInt(this.dataset.step || '0', 10);
        const current = parseInt(qtyInput.value || '0', 10);
        qtyInput.value = String(Math.max(1, current + delta));
        updateDrawerSubtotal();
      });
    });
    app.querySelectorAll('.pos-qty-preset-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        qtyInput.value = this.dataset.preset;
        updateDrawerSubtotal();
      });
    });

    if (proofInput) {
      proofInput.addEventListener('change', function () {
        const file = this.files && this.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function (e) {
          if (proofImg) proofImg.src = e.target.result;
          if (proofName) proofName.textContent = file.name;
          if (proofSize) proofSize.textContent = Math.max(1, Math.round(file.size / 1024)) + ' KB';
          if (proofDropzone) proofDropzone.classList.add('hidden');
          if (proofPreview) proofPreview.classList.remove('hidden');
        };
        reader.readAsDataURL(file);
      });
    }
    const removeProofBtn = document.getElementById('pos-btn-remove-proof');
    if (removeProofBtn) removeProofBtn.addEventListener('click', clearProofPreview);

    // AJAX Submit Quick Input Drawer
    if (drawerForm) {
      drawerForm.addEventListener('submit', function (e) {
        e.preventDefault();
        hideDrawerError();

        const qty = parseInt(qtyInput.value, 10);
        if (!qty || qty < 1) {
          showDrawerError('Jumlah kuantitas masuk minimal 1 pcs.');
          qtyInput.focus();
          return;
        }

        const formData = new FormData(drawerForm);
        formData.set('csrfmiddlewaretoken', getCsrfToken());

        if (submitDrawerBtn) {
          submitDrawerBtn.disabled = true;
          submitDrawerBtn.textContent = 'Menyimpan In-Take...';
        }

        fetch(intakeUrl, {
          method: 'POST',
          body: formData,
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        })
          .then(function (res) {
            return res.json().then(function (data) {
              return { ok: res.ok, data: data };
            });
          })
          .then(function (result) {
            if (submitDrawerBtn) {
              submitDrawerBtn.disabled = false;
              submitDrawerBtn.textContent = 'Simpan In-Take Barang';
            }

            if (result.ok && result.data.status === 'success') {
              applyServerPayload(result.data.payload);
              closeDrawer();
              renderAll();
              showToast(result.data.message || 'In-take berhasil disimpan.', false);
            } else {
              showDrawerError(result.data.message || 'Gagal menyimpan data in-take.');
            }
          })
          .catch(function (err) {
            console.error('POS intake submit error:', err);
            if (submitDrawerBtn) {
              submitDrawerBtn.disabled = false;
              submitDrawerBtn.textContent = 'Simpan In-Take Barang';
            }
            showDrawerError('Terjadi kesalahan koneksi server. Silakan coba lagi.');
          });
      });
    }

    // Modal helpers
    function openModal(id) {
      const el = document.getElementById(id);
      if (!el) return;
      el.classList.add('is-open');
      el.setAttribute('aria-hidden', 'false');
    }
    function closeModal(id) {
      const el = document.getElementById(id);
      if (!el) return;
      el.classList.remove('is-open');
      el.setAttribute('aria-hidden', 'true');
    }

    app.querySelectorAll('[data-close-pos-modal]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        closeModal(this.dataset.closePosModal);
      });
    });
    app.querySelectorAll('.pos-modal-backdrop').forEach(function (backdrop) {
      backdrop.addEventListener('click', function (e) {
        if (e.target === backdrop) closeModal(backdrop.id);
      });
    });

    function openMitraModal() {
      const form = document.getElementById('form-quick-partner');
      const fb = document.getElementById('quick-partner-feedback');
      if (form) form.reset();
      if (fb) fb.classList.add('hidden');
      openModal('modal-tambah-mitra');
      setTimeout(function () {
        const inp = document.getElementById('quick-partner-name');
        if (inp) inp.focus();
      }, 120);
    }

    function openMenuModal(preselectPartnerId) {
      const select = document.getElementById('quick-menu-partner');
      const fb = document.getElementById('quick-menu-feedback');
      if (fb) fb.classList.add('hidden');

      if (select) {
        const sorted = state.partners.slice().sort(function (a, z) {
          return a.name.localeCompare(z.name, 'id');
        });
        select.innerHTML = sorted.map(function (p) {
          return '<option value="' + p.id + '">' + escapeHtml(p.name) + '</option>';
        }).join('');

        if (preselectPartnerId) {
          select.value = String(preselectPartnerId);
        } else if (state.partnerId !== null) {
          select.value = String(state.partnerId);
        }
      }

      const nameInput = document.getElementById('quick-menu-name');
      const qtyInitInput = document.getElementById('quick-menu-qty');
      if (nameInput) nameInput.value = '';
      if (qtyInitInput) qtyInitInput.value = '';

      openModal('modal-tambah-menu');
      setTimeout(function () {
        if (nameInput) nameInput.focus();
      }, 120);
    }

    const openMitraBtn = document.getElementById('pos-btn-open-mitra-modal');
    if (openMitraBtn) openMitraBtn.addEventListener('click', openMitraModal);

    ['pos-btn-open-menu-sidebar', 'pos-btn-open-menu-top', 'pos-btn-empty-add-menu'].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) el.addEventListener('click', function () { openMenuModal(null); });
    });

    // AJAX Submit Tambah Mitra Baru
    const quickPartnerForm = document.getElementById('form-quick-partner');
    if (quickPartnerForm) {
      quickPartnerForm.addEventListener('submit', function (e) {
        e.preventDefault();
        const fb = document.getElementById('quick-partner-feedback');
        const btn = document.getElementById('btn-submit-quick-partner');
        const formData = new FormData(quickPartnerForm);
        formData.set('csrfmiddlewaretoken', getCsrfToken());
        formData.set('branch', branchSlug);

        if (btn) {
          btn.disabled = true;
          btn.textContent = 'Menyimpan Mitra...';
        }

        fetch(quickPartnerUrl, {
          method: 'POST',
          body: formData,
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        })
          .then(function (res) {
            return res.json().then(function (data) { return { ok: res.ok, data: data }; });
          })
          .then(function (result) {
            if (btn) {
              btn.disabled = false;
              btn.textContent = 'Simpan & Pilih Mitra';
            }

            if (result.ok && result.data.status === 'success') {
              const p = result.data.partner;
              const existing = getPartnerById(p.id);
              if (!existing) {
                state.partners.push({
                  id: p.id,
                  name: p.name,
                  h1_scheduled: false,
                  menu_count: 0,
                });
              }
              state.partnerId = p.id;
              state.lastCreatedPartnerId = p.id;
              closeModal('modal-tambah-mitra');
              renderAll();
              showToast(
                'Mitra "' + p.name + '" ditambahkan dan dipilih.',
                false,
                'Tambah Menu Baru untuk Mitra Ini',
                function () { openMenuModal(state.lastCreatedPartnerId); }
              );
            } else {
              const errMsg = result.data.errors
                ? Object.values(result.data.errors).join(' ')
                : (result.data.message || 'Gagal menyimpan mitra.');
              if (fb) {
                fb.textContent = errMsg;
                fb.classList.remove('hidden');
              }
            }
          })
          .catch(function (err) {
            console.error('Quick partner error:', err);
            if (btn) {
              btn.disabled = false;
              btn.textContent = 'Simpan & Pilih Mitra';
            }
            if (fb) {
              fb.textContent = 'Terjadi kesalahan koneksi server.';
              fb.classList.remove('hidden');
            }
          });
      });
    }

    // AJAX Submit Tambah Menu Baru
    const quickMenuForm = document.getElementById('form-quick-menu');
    if (quickMenuForm) {
      quickMenuForm.addEventListener('submit', function (e) {
        e.preventDefault();
        const fb = document.getElementById('quick-menu-feedback');
        const btn = document.getElementById('btn-submit-quick-menu');
        const formData = new FormData(quickMenuForm);
        formData.set('csrfmiddlewaretoken', getCsrfToken());
        formData.set('branch', branchSlug);

        if (btn) {
          btn.disabled = true;
          btn.textContent = 'Menyimpan Menu...';
        }

        fetch(quickProductUrl, {
          method: 'POST',
          body: formData,
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        })
          .then(function (res) {
            return res.json().then(function (data) { return { ok: res.ok, data: data }; });
          })
          .then(function (result) {
            if (btn) {
              btn.disabled = false;
              btn.textContent = 'Simpan Menu';
            }

            if (result.ok && result.data.status === 'success') {
              applyServerPayload(result.data.payload);
              state.tab = 'catalog';
              closeModal('modal-tambah-menu');
              renderAll();
              showToast(result.data.message || 'Menu berhasil ditambahkan.', false);
            } else {
              if (fb) {
                fb.textContent = result.data.message || 'Gagal menyimpan menu baru.';
                fb.classList.remove('hidden');
              }
            }
          })
          .catch(function (err) {
            console.error('Quick menu error:', err);
            if (btn) {
              btn.disabled = false;
              btn.textContent = 'Simpan Menu';
            }
            if (fb) {
              fb.textContent = 'Terjadi kesalahan koneksi server.';
              fb.classList.remove('hidden');
            }
          });
      });
    }

    // Wire Tabs, Search, Filters, Mobile Toggle & Keyboard Shortcuts
    const tabCat = document.getElementById('pos-tab-catalog');
    const tabHist = document.getElementById('pos-tab-history');
    if (tabCat) tabCat.addEventListener('click', function () { state.tab = 'catalog'; renderTabs(); });
    if (tabHist) tabHist.addEventListener('click', function () { state.tab = 'history'; renderTabs(); });

    const searchInput = document.getElementById('pos-search-input');
    if (searchInput) {
      searchInput.addEventListener('input', function () {
        state.search = this.value;
        state.tab = 'catalog';
        renderAll();
      });
    }

    const clearSearchBtn = document.getElementById('pos-btn-clear-search');
    if (clearSearchBtn) {
      clearSearchBtn.addEventListener('click', function () {
        state.search = '';
        if (searchInput) {
          searchInput.value = '';
          searchInput.focus();
        }
        renderAll();
      });
    }

    const partnerSearchInput = document.getElementById('pos-partner-search-input');
    if (partnerSearchInput) {
      partnerSearchInput.addEventListener('input', function () {
        state.partnerSearch = this.value;
        renderFilters();
      });
    }

    const h1Toggle = document.getElementById('pos-toggle-h1');
    if (h1Toggle) {
      h1Toggle.addEventListener('change', function () {
        state.h1Only = this.checked;
        renderAll();
      });
    }

    const allPartnersBtn = document.getElementById('pos-btn-all-partners');
    if (allPartnersBtn) {
      allPartnersBtn.addEventListener('click', function () {
        state.partnerId = null;
        renderAll();
      });
    }

    ['pos-btn-reset-filters', 'pos-btn-empty-reset'].forEach(function (id) {
      const btn = document.getElementById(id);
      if (btn) btn.addEventListener('click', resetFilters);
    });

    const histSearch = document.getElementById('pos-history-search');
    if (histSearch) {
      histSearch.addEventListener('input', function () {
        state.historySearch = this.value;
        renderHistory();
      });
    }

    const mobileFilterBtn = document.getElementById('pos-btn-mobile-filters');
    if (mobileFilterBtn) {
      mobileFilterBtn.addEventListener('click', function () {
        state.mobileFiltersOpen = !state.mobileFiltersOpen;
        const body = document.getElementById('pos-sidebar-filter-body');
        if (body) body.classList.toggle('hidden', !state.mobileFiltersOpen);
        this.setAttribute('aria-expanded', state.mobileFiltersOpen ? 'true' : 'false');
      });
    }

    document.addEventListener('keydown', function (e) {
      const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : '';
      const isTyping = tag === 'input' || tag === 'textarea' || tag === 'select';
      if (e.key === '/' && !isTyping) {
        e.preventDefault();
        if (searchInput) searchInput.focus();
        return;
      }
      if (e.key === 'Escape') {
        const menuModal = document.getElementById('modal-tambah-menu');
        const mitraModal = document.getElementById('modal-tambah-mitra');
        if (menuModal && menuModal.classList.contains('is-open')) {
          closeModal('modal-tambah-menu');
        } else if (mitraModal && mitraModal.classList.contains('is-open')) {
          closeModal('modal-tambah-mitra');
        } else if (drawerPanel && drawerPanel.classList.contains('is-open')) {
          closeDrawer();
        }
      }
    });

    renderAll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initPosIntakeGrid);
  } else {
    initPosIntakeGrid();
  }
})();
