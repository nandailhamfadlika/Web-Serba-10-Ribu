/**
 * Serba 10 Ribu Group - Interactive Split Web-GIS & Live Morning Market Engine
 * Zero-reload branch switching, Leaflet spatial sync, curated SVG category tickets,
 * live search/filter/sort, Quick-View detail dialog, and offline "Daftar Incaran" drawer.
 */
(function () {
    'use strict';

    const PLAN_STORAGE_KEY = 'serba10ribu_visit_plan_v2';

    // XSS-safe HTML escaper (django-security)
    function escapeHtml(value) {
        return String(value ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function formatRupiah(amount) {
        return 'Rp' + Number(amount || 0).toLocaleString('id-ID');
    }

    // Custom Geometric Vector SVG Art per Culinary Category (Zero Emoji, craft-floor compliant)
    function getCategorySvgArt(category) {
        switch (category) {
            case 'makanan_berat':
                return `
                    <svg class="w-12 h-12 text-brand-600/80" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                        <path stroke-linecap="round" d="M16 14c0-3 2-4 2-7M24 14c0-3 2-4 2-7M32 14c0-3 2-4 2-7"/>
                        <path stroke-linecap="round" stroke-linejoin="round" d="M8 23h32a14 14 0 01-14 14h-4A14 14 0 018 23z"/>
                        <line x1="15" y1="41" x2="33" y2="41" stroke-linecap="round"/>
                    </svg>`;
            case 'snack':
                return `
                    <svg class="w-12 h-12 text-brand-600/80" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                        <rect x="8" y="16" width="32" height="20" rx="10"/>
                        <path stroke-linecap="round" d="M16 16c2 5 2 15 0 20M24 16v20M32 16c-2 5-2 15 0 20"/>
                    </svg>`;
            case 'minuman':
                return `
                    <svg class="w-12 h-12 text-brand-600/80" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M14 16h20l-2.5 23h-15L14 16z"/>
                        <line x1="12" y1="16" x2="36" y2="16" stroke-linecap="round"/>
                        <path stroke-linecap="round" d="M24 16V9l6-3"/>
                    </svg>`;
            default:
                return `
                    <svg class="w-12 h-12 text-brand-600/80" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M10 28a14 14 0 0128 0H10z"/>
                        <circle cx="24" cy="12" r="2"/>
                        <line x1="6" y1="32" x2="42" y2="32" stroke-linecap="round"/>
                    </svg>`;
        }
    }

    function calculateHaversineKm(lat1, lon1, lat2, lon2) {
        const toRad = (deg) => (deg * Math.PI) / 180;
        const R = 6371;
        const dLat = toRad(lat2 - lat1);
        const dLon = toRad(lon2 - lon1);
        const a =
            Math.sin(dLat / 2) * Math.sin(dLat / 2) +
            Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) *
            Math.sin(dLon / 2) * Math.sin(dLon / 2);
        return parseFloat((R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))).toFixed(2));
    }

    function estimateMotorMinutes(distanceKm) {
        // Rata-rata kecepatan motor jalan raya Bogor ~26 km/jam, minimal 2 menit
        return Math.max(2, Math.round((distanceKm / 26) * 60));
    }

    document.addEventListener('DOMContentLoaded', function () {
        const payloadEl = document.getElementById('storefront-payload-json');
        if (!payloadEl) return;

        let initialData;
        try {
            initialData = JSON.parse(payloadEl.textContent);
        } catch (err) {
            console.error('Invalid storefront payload:', err);
            return;
        }

        // Application State
        const state = {
            selectedSlug: initialData.selected_slug || 'ciomas',
            todayDisplay: initialData.today_display || '',
            tomorrowDisplay: initialData.tomorrow_display || '',
            openState: initialData.open_state || { state: 'open', label: 'Buka 06:00 - 10:00 WIB' },
            branches: initialData.branches || [],
            catalogCache: {},
            mode: 'today', // 'today' | 'tomorrow'
            category: 'all',
            searchQuery: '',
            readyOnly: false,
            sortBy: 'stock_desc',
            userCoords: null,
            plansByBranch: loadPlansFromStorage(),
            activeQuickViewItem: null,
            lastFocusedTrigger: null,
        };

        if (state.selectedSlug && initialData.catalog) {
            state.catalogCache[state.selectedSlug] = initialData.catalog;
        }

        function loadPlansFromStorage() {
            try {
                const raw = localStorage.getItem(PLAN_STORAGE_KEY);
                return raw ? JSON.parse(raw) : {};
            } catch (e) {
                return {};
            }
        }

        function savePlansToStorage() {
            try {
                localStorage.setItem(PLAN_STORAGE_KEY, JSON.stringify(state.plansByBranch));
            } catch (e) {
                // Storage quota or private mode fallback
            }
        }

        function getActiveBranch() {
            return state.branches.find((b) => b.slug === state.selectedSlug) || state.branches[0] || null;
        }

        function getActiveCatalog() {
            return state.catalogCache[state.selectedSlug] || {
                live_items: [],
                tomorrow_menus: [],
                tomorrow_partners: [],
                stats: { total_menus: 0, ready_menus: 0, ready_pcs: 0, tomorrow_partner_count: 0, tomorrow_menu_count: 0 },
            };
        }

        function getActivePlanMap() {
            if (!state.plansByBranch[state.selectedSlug]) {
                state.plansByBranch[state.selectedSlug] = {};
            }
            return state.plansByBranch[state.selectedSlug];
        }

        // =====================================================================
        // 1. LEAFLET INTERACTIVE WEB-GIS INITIALIZATION
        // =====================================================================
        let map = null;
        const markers = {};
        let userMarker = null;
        let routeLine = null;

        function createBranchMarkerIcon(branch, isActive) {
            const fill = isActive ? '#E52329' : '#4A443E';
            const ring = isActive ? '0 6px 14px rgba(229, 35, 41, 0.35)' : '0 4px 10px rgba(24, 21, 18, 0.22)';
            const shortLabel = branch.slug === 'dramaga' ? 'Dramaga' : 'Ciomas';
            const readyCount = Number(branch.ready_menus || 0);
            const html = `
                <div style="display:flex;flex-direction:column;align-items:center;transform:translateY(-4px);">
                    <div style="background:${fill};color:#FFFFFF;font-family:'Plus Jakarta Sans',sans-serif;font-size:11px;font-weight:800;padding:3px 8px;border-radius:999px;border:2px solid #FFFFFF;box-shadow:${ring};white-space:nowrap;">
                        ${escapeHtml(shortLabel)} (${readyCount})
                    </div>
                    <div style="width:0;height:0;border-left:6px solid transparent;border-right:6px solid transparent;border-top:7px solid ${fill};margin-top:-1px;"></div>
                </div>
            `;
            return L.divIcon({
                html: html,
                className: 'serba10k-map-pin',
                iconSize: [110, 38],
                iconAnchor: [55, 34],
                popupAnchor: [0, -32],
            });
        }

        function buildPopupHtml(branch, isActive) {
            const distText = typeof branch.distance === 'number'
                ? `<div style="font-size:11px;font-weight:700;color:#C4191F;margin-bottom:6px;">Jarak: ${branch.distance} km (~${estimateMotorMinutes(branch.distance)} mnt berkendara)</div>`
                : '';

            const switchAction = !isActive
                ? `<button type="button" data-map-switch="${escapeHtml(branch.slug)}" style="width:100%;margin-bottom:6px;padding:7px 10px;border-radius:8px;border:1px solid #E6E0D6;background:#FAF8F5;color:#181512;font-size:11px;font-weight:800;cursor:pointer;">Lihat Stok ${escapeHtml(branch.name)}</button>`
                : '';

            return `
                <div style="min-width:210px;max-width:240px;text-align:left;">
                    <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
                        <img src="${escapeHtml(branch.logo_url)}" alt="${escapeHtml(branch.name)}" width="36" height="36" style="width:36px;height:36px;object-fit:contain;border-radius:8px;border:1px solid #E6E0D6;padding:2px;background:#fff;">
                        <div>
                            <div style="font-weight:800;font-size:13px;color:#181512;line-height:1.2;">${escapeHtml(branch.name)}</div>
                            <div style="font-size:11px;font-weight:700;color:#15803D;">${Number(branch.ready_menus || 0)} menu ready pagi ini</div>
                        </div>
                    </div>
                    <div style="font-size:11px;color:#5C554E;line-height:1.4;margin-bottom:6px;">${escapeHtml(branch.address)}</div>
                    ${distText}
                    ${switchAction}
                    <a href="${escapeHtml(branch.gmaps_url)}" target="_blank" rel="noopener noreferrer"
                       style="display:block;text-align:center;font-size:11.5px;font-weight:800;color:#FFFFFF;background:#E52329;padding:7px 10px;border-radius:8px;text-decoration:none;">
                        Buka Rute Google Maps
                    </a>
                </div>
            `;
        }

        function initMap() {
            const mapEl = document.getElementById('store-map');
            if (!mapEl || typeof L === 'undefined') return;

            const active = getActiveBranch();
            const initialCenter = active ? [active.lat, active.lng] : [-6.5887, 106.7550];

            map = L.map('store-map', {
                zoomControl: true,
                scrollWheelZoom: false,
            }).setView(initialCenter, 13);

            const osmHot = L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
                maxZoom: 19,
                attribution: '&copy; OpenStreetMap contributors',
            }).addTo(map);

            const esriStreets = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
                maxZoom: 19,
                attribution: 'Tiles &copy; Esri',
            });

            L.control.layers(
                { 'Peta Jalan (OSM)': osmHot, 'Peta Detail (Esri)': esriStreets },
                null,
                { position: 'topright' }
            ).addTo(map);

            state.branches.forEach((b) => {
                const isActive = b.slug === state.selectedSlug;
                const marker = L.marker([b.lat, b.lng], {
                    icon: createBranchMarkerIcon(b, isActive),
                }).addTo(map);

                marker.bindPopup(buildPopupHtml(b, isActive));
                marker.on('click', () => {
                    if (b.slug !== state.selectedSlug) {
                        switchBranch(b.slug, { pushHistory: true });
                    }
                });
                markers[b.slug] = marker;
            });

            // Fit both Bogor branches initially so spatial relationship is clear
            const allMarkers = Object.values(markers);
            if (allMarkers.length > 1) {
                const group = new L.featureGroup(allMarkers);
                map.fitBounds(group.getBounds().pad(0.32));
            }
            if (active && markers[active.slug]) {
                markers[active.slug].openPopup();
            }

            map.on('popupopen', function (e) {
                const popupNode = e.popup && e.popup.getElement();
                if (!popupNode) return;
                const switchBtn = popupNode.querySelector('[data-map-switch]');
                if (switchBtn) {
                    switchBtn.addEventListener('click', function () {
                        switchBranch(this.getAttribute('data-map-switch'), { pushHistory: true });
                    });
                }
            });
        }

        function syncMapMarkersAndCamera(flyToActive) {
            if (!map) return;
            const active = getActiveBranch();

            state.branches.forEach((b) => {
                const m = markers[b.slug];
                if (!m) return;
                const isActive = b.slug === state.selectedSlug;
                m.setIcon(createBranchMarkerIcon(b, isActive));
                m.setPopupContent(buildPopupHtml(b, isActive));
            });

            if (state.userCoords && active) {
                drawUserToBranchLine(state.userCoords.lat, state.userCoords.lng, active.lat, active.lng);
            }

            if (flyToActive && active) {
                const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                if (prefersReduced) {
                    map.setView([active.lat, active.lng], 15);
                } else {
                    map.flyTo([active.lat, active.lng], 14, { duration: 0.65 });
                }
                if (markers[active.slug]) {
                    markers[active.slug].openPopup();
                }
            }
        }

        function drawUserToBranchLine(uLat, uLng, bLat, bLng) {
            if (!map) return;
            if (routeLine) {
                map.removeLayer(routeLine);
            }
            routeLine = L.polyline(
                [[uLat, uLng], [bLat, bLng]],
                { color: '#E52329', weight: 2.5, opacity: 0.75, dashArray: '6, 8' }
            ).addTo(map);
        }

        // =====================================================================
        // 2. ZERO-RELOAD BRANCH SWITCHING & HEADER SYNC
        // =====================================================================
        function syncBranchChrome() {
            const branch = getActiveBranch();
            if (!branch) return;

            const catalog = getActiveCatalog();
            document.title = `Serba 10 Ribu | ${branch.name} - Lokasi Gerai & Stok Sarapan`;

            const headerLogo = document.getElementById('header-brand-logo');
            const heroLogo = document.getElementById('hero-branch-logo');
            if (headerLogo) headerLogo.src = branch.logo_url;
            if (heroLogo) {
                heroLogo.src = branch.logo_url;
                heroLogo.alt = `Logo Resmi ${branch.name}`;
            }

            const activeLabel = document.getElementById('hero-active-branch-label');
            if (activeLabel) activeLabel.textContent = `Gerai Aktif: ${branch.name}`;

            const hoursInline = document.getElementById('branch-hours-inline');
            if (hoursInline) hoursInline.textContent = `Jam buka: ${branch.opening_hours}`;

            const mapTitle = document.getElementById('map-branch-title');
            const mapAddr = document.getElementById('map-branch-address');
            const gmapsBtn = document.getElementById('btn-active-gmaps');
            const planGmapsBtn = document.getElementById('btn-plan-gmaps');
            if (mapTitle) mapTitle.textContent = branch.name;
            if (mapAddr) mapAddr.textContent = branch.address;
            if (gmapsBtn) gmapsBtn.href = branch.gmaps_url;
            if (planGmapsBtn) planGmapsBtn.href = branch.gmaps_url;

            const catBranchName = document.getElementById('catalog-branch-name');
            if (catBranchName) catBranchName.textContent = branch.name;

            const catSubtitle = document.getElementById('catalog-subtitle');
            if (catSubtitle) {
                catSubtitle.textContent = state.mode === 'today'
                    ? `Data stok diperbarui langsung dari meja serah terima kasir pagi (${state.todayDisplay}).`
                    : `Pratinjau menu dan mitra UMKM yang siap mengirim pasokan besok subuh (${state.tomorrowDisplay}).`;
            }

            const mobileBranchLabel = document.getElementById('mobile-nav-branch');
            if (mobileBranchLabel) {
                mobileBranchLabel.textContent = branch.slug === 'dramaga' ? 'Dramaga' : 'Ciomas';
            }

            // Update branch tabs selection and live ready badges
            state.branches.forEach((b) => {
                const tab = document.getElementById(`branch-tab-${b.slug}`);
                const dot = document.querySelector(`[data-active-pill="${b.slug}"]`);
                const readyPill = document.getElementById(`branch-ready-pill-${b.slug}`);
                const isSelected = b.slug === state.selectedSlug;

                if (tab) tab.setAttribute('aria-selected', isSelected ? 'true' : 'false');
                if (dot) dot.classList.toggle('hidden', !isSelected);
                if (readyPill) {
                    readyPill.textContent = `${Number(b.ready_menus || 0)} menu ready`;
                    readyPill.className = Number(b.ready_menus || 0) > 0
                        ? 'tabular-nums text-[11px] font-extrabold px-2 py-0.5 rounded-md border bg-pandan-50 text-pandan-800 border-pandan-200'
                        : 'tabular-nums text-[11px] font-extrabold px-2 py-0.5 rounded-md border bg-paper-subtle text-ink-muted border-paper-border';
                }
            });

            // Update Today / Tomorrow tab counters
            const countToday = document.getElementById('tab-count-today');
            const countTomorrow = document.getElementById('tab-count-tomorrow');
            if (countToday) countToday.textContent = catalog.stats.ready_menus;
            if (countTomorrow) countTomorrow.textContent = catalog.stats.tomorrow_partner_count;

            const tomorrowDateEl = document.getElementById('tomorrow-date-label');
            if (tomorrowDateEl && state.tomorrowDisplay) tomorrowDateEl.textContent = state.tomorrowDisplay;
        }

        function setLoadingUi(isLoading) {
            const loadingEl = document.getElementById('catalog-loading-state');
            const stageEl = document.getElementById('catalog-stage');
            const errorEl = document.getElementById('catalog-error-state');
            if (errorEl) errorEl.classList.add('hidden');

            if (isLoading) {
                if (stageEl) stageEl.classList.add('is-switching');
                if (loadingEl) loadingEl.classList.remove('hidden');
            } else {
                if (loadingEl) loadingEl.classList.add('hidden');
                if (stageEl) stageEl.classList.remove('is-switching');
            }
        }

        function showErrorUi(message) {
            const loadingEl = document.getElementById('catalog-loading-state');
            const stageEl = document.getElementById('catalog-stage');
            const errorEl = document.getElementById('catalog-error-state');
            const msgEl = document.getElementById('catalog-error-message');
            if (loadingEl) loadingEl.classList.add('hidden');
            if (stageEl) stageEl.classList.add('hidden');
            if (msgEl && message) msgEl.textContent = message;
            if (errorEl) errorEl.classList.remove('hidden');
        }

        function switchBranch(targetSlug, options) {
            const opts = options || {};
            if (!targetSlug) return;
            const branchExists = state.branches.some((b) => b.slug === targetSlug);
            if (!branchExists) return;

            state.selectedSlug = targetSlug;
            const stageEl = document.getElementById('catalog-stage');
            if (stageEl) stageEl.classList.remove('hidden');

            if (opts.pushHistory) {
                const url = new URL(window.location.href);
                url.searchParams.set('branch', targetSlug);
                window.history.pushState({ branch: targetSlug }, '', url.toString());
            }

            syncBranchChrome();
            syncMapMarkersAndCamera(true);
            renderPlanUi();

            // Fetch fresh catalog JSON from server for live accuracy
            setLoadingUi(true);
            fetch(`/api/branches/${encodeURIComponent(targetSlug)}/catalog/`, {
                headers: { 'Accept': 'application/json' },
            })
                .then((res) => {
                    if (!res.ok) throw new Error('Respon server tidak berhasil');
                    return res.json();
                })
                .then((data) => {
                    if (data.status !== 'success') throw new Error('Format data tidak valid');
                    state.catalogCache[targetSlug] = data.catalog;
                    state.todayDisplay = data.today_display || state.todayDisplay;
                    state.tomorrowDisplay = data.tomorrow_display || state.tomorrowDisplay;

                    if (data.branch_summaries) {
                        state.branches.forEach((b) => {
                            const sum = data.branch_summaries[String(b.id)];
                            if (sum) {
                                b.ready_menus = sum.ready_menus;
                                b.total_menus = sum.total_menus;
                                b.ready_pcs = sum.ready_pcs;
                            }
                        });
                    }

                    setLoadingUi(false);
                    syncBranchChrome();
                    syncMapMarkersAndCamera(false);
                    renderCatalog();
                })
                .catch(() => {
                    setLoadingUi(false);
                    if (state.catalogCache[targetSlug]) {
                        renderCatalog();
                    } else {
                        showErrorUi('Tidak dapat memuat data stok terbaru untuk cabang ini. Periksa koneksi internet Anda lalu coba kembali.');
                    }
                });
        }

        // =====================================================================
        // 3. CATALOG RENDERING (TODAY LIVE STOCK & TOMORROW H-1 SCHEDULE)
        // =====================================================================
        function buildStockBadgeHtml(item) {
            if (!item.is_ready || item.stock_left <= 0) {
                return `<span class="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-extrabold bg-stone-900/80 text-white">Habis Terjual</span>`;
            }
            if (item.is_low_stock) {
                return `<span class="tabular-nums inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-extrabold bg-amber-50 text-amber-900 border border-amber-300">Sisa ${item.stock_left} pcs</span>`;
            }
            return `<span class="tabular-nums inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-extrabold bg-pandan-50 text-pandan-800 border border-pandan-200"><span class="w-1.5 h-1.5 rounded-full bg-pandan-700"></span>Ready ${item.stock_left} pcs</span>`;
        }

        function buildCardMediaHtml(item, isTomorrow) {
            const statusOverlay = !isTomorrow && (!item.is_ready || item.stock_left <= 0)
                ? `<div class="absolute inset-0 bg-stone-900/35 flex items-center justify-center"><span class="bg-white text-ink font-display font-extrabold text-xs px-3 py-1 rounded-lg border border-paper-border">Habis Pagi Ini</span></div>`
                : '';

            const topBadge = isTomorrow
                ? `<div class="absolute top-2.5 right-2.5"><span class="inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-extrabold bg-white/95 text-brand-700 border border-brand-200">Jadwal Besok</span></div>`
                : `<div class="absolute top-2.5 right-2.5">${buildStockBadgeHtml(item)}</div>`;

            const categoryTag = `
                <div class="absolute top-2 left-2 max-w-[52%]">
                    <span class="block truncate bg-white/95 text-ink text-[10px] font-bold px-2 py-0.5 rounded-md border border-paper-border">
                        ${escapeHtml(item.category_label)}
                    </span>
                </div>`;

            if (item.photo_url) {
                return `
                    <div class="relative aspect-[4/3] bg-paper-subtle border-b border-paper-border overflow-hidden">
                        <img src="${escapeHtml(item.photo_url)}"
                             alt="${escapeHtml(item.name)}"
                             width="400"
                             height="300"
                             loading="lazy"
                             class="w-full h-full object-cover card-media-zoom">
                        ${categoryTag}
                        ${topBadge}
                        ${statusOverlay}
                    </div>`;
            }

            // Curated SVG Culinary Ticket Canvas (Zero Emoji)
            return `
                <div class="relative aspect-[4/3] culinary-ticket-canvas border-b border-paper-border flex flex-col items-center justify-center p-4 overflow-hidden">
                    <div class="card-media-zoom flex flex-col items-center">
                        ${getCategorySvgArt(item.category)}
                        <span class="mt-1.5 inline-flex items-center gap-1 text-[10px] font-bold text-ink-muted bg-white/90 px-2 py-0.5 rounded-md border border-paper-border">
                            <span>Mitra ${escapeHtml(item.partner_initials)}</span>
                        </span>
                    </div>
                    ${categoryTag}
                    ${topBadge}
                    ${statusOverlay}
                </div>`;
        }

        function renderTodayCatalog() {
            const catalog = getActiveCatalog();
            const gridEl = document.getElementById('today-catalog-grid');
            const emptyEl = document.getElementById('today-empty-state');
            const emptyTitle = document.getElementById('today-empty-title');
            const emptyDesc = document.getElementById('today-empty-desc');
            const resetBtn = document.getElementById('btn-reset-filters');
            const summaryEl = document.getElementById('today-result-summary');
            if (!gridEl || !emptyEl) return;

            const q = state.searchQuery.toLowerCase().trim();
            let filtered = catalog.live_items.filter((item) => {
                if (state.category !== 'all' && item.category !== state.category) return false;
                if (state.readyOnly && !item.is_ready) return false;
                if (q) {
                    const hay = `${item.name} ${item.partner_name} ${item.category_label}`.toLowerCase();
                    if (!hay.includes(q)) return false;
                }
                return true;
            });

            filtered = filtered.slice().sort((a, b) => {
                if (state.sortBy === 'name_asc') return a.name.localeCompare(b.name, 'id');
                if (state.sortBy === 'partner_asc') return a.partner_name.localeCompare(b.partner_name, 'id');
                // Default: stock_desc (ready items with highest stock first)
                if (b.stock_left !== a.stock_left) return b.stock_left - a.stock_left;
                return a.name.localeCompare(b.name, 'id');
            });

            if (summaryEl) {
                summaryEl.textContent = `Menampilkan ${filtered.length} dari ${catalog.live_items.length} menu tercatat pagi ini (${catalog.stats.ready_pcs} porsi ready)`;
            }

            if (filtered.length === 0) {
                gridEl.innerHTML = '';
                gridEl.classList.add('hidden');
                emptyEl.classList.remove('hidden');

                const hasFilter = state.category !== 'all' || state.readyOnly || q.length > 0;
                if (hasFilter && catalog.live_items.length > 0) {
                    if (emptyTitle) emptyTitle.textContent = 'Menu Tidak Ditemukan pada Filter Ini';
                    if (emptyDesc) emptyDesc.textContent = 'Tidak ada menu yang cocok dengan kata pencarian atau filter kategori yang sedang aktif.';
                    if (resetBtn) resetBtn.classList.remove('hidden');
                } else {
                    const branch = getActiveBranch();
                    if (emptyTitle) emptyTitle.textContent = 'Belum Ada Serah Terima Stok Pagi Ini';
                    if (emptyDesc) emptyDesc.textContent = `Kasir ${branch ? branch.name : 'gerai'} belum menginput barang masuk hari ini, atau cek jadwal kiriman mitra untuk besok.`;
                    if (resetBtn) resetBtn.classList.add('hidden');
                }
                return;
            }

            emptyEl.classList.add('hidden');
            gridEl.classList.remove('hidden');

            const planMap = getActivePlanMap();

            gridEl.innerHTML = filtered.map((item) => {
                const plannedEntry = planMap[String(item.product_id)];
                const plannedQty = plannedEntry ? plannedEntry.qty : 0;

                let actionControlHtml = '';
                if (!item.is_ready || item.stock_left <= 0) {
                    actionControlHtml = `
                        <button type="button" disabled class="px-2.5 py-1.5 min-h-[36px] rounded-lg text-[11px] font-bold bg-paper-subtle text-ink-soft border border-paper-border">
                            Habis
                        </button>`;
                } else if (plannedQty > 0) {
                    const canAddMore = plannedQty < item.stock_left;
                    actionControlHtml = `
                        <div class="inline-flex items-center rounded-lg border border-brand-600 bg-brand-50 overflow-hidden">
                            <button type="button" data-plan-dec="${item.product_id}" aria-label="Kurangi incaran ${escapeHtml(item.name)}" class="btn-tactile w-8 h-8 flex items-center justify-center font-extrabold text-brand-700 hover:bg-brand-100">-</button>
                            <span class="tabular-nums px-2 text-xs font-extrabold text-ink">${plannedQty}</span>
                            <button type="button" data-plan-inc="${item.product_id}" ${canAddMore ? '' : 'disabled'} aria-label="Tambah incaran ${escapeHtml(item.name)}" class="btn-tactile w-8 h-8 flex items-center justify-center font-extrabold text-brand-700 hover:bg-brand-100">+</button>
                        </div>`;
                } else {
                    actionControlHtml = `
                        <button type="button"
                                data-plan-inc="${item.product_id}"
                                aria-label="Tambahkan ${escapeHtml(item.name)} ke daftar incaran"
                                class="btn-tactile whitespace-nowrap px-3 py-1.5 min-h-[36px] rounded-lg text-xs font-extrabold bg-ink hover:bg-brand-600 text-white">
                            + Incar
                        </button>`;
                }

                return `
                    <article class="market-card overflow-hidden flex flex-col justify-between">
                        <div>
                            <button type="button"
                                    data-quickview-id="${item.product_id}"
                                    aria-label="Lihat detail ${escapeHtml(item.name)}"
                                    class="block w-full text-left focus:outline-none">
                                ${buildCardMediaHtml(item, false)}
                            </button>

                            <div class="p-3 sm:p-4 pb-2">
                                <div class="flex items-center gap-1.5 text-[11px] text-ink-muted mb-1">
                                    <span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-paper-subtle border border-paper-border text-[9px] font-extrabold text-ink shrink-0">
                                        ${escapeHtml(item.partner_initials)}
                                    </span>
                                    <span class="font-semibold truncate">${escapeHtml(item.partner_name)}</span>
                                </div>
                                <button type="button"
                                        data-quickview-id="${item.product_id}"
                                        class="text-left block w-full group">
                                    <h3 class="font-display font-bold text-sm sm:text-base text-ink leading-snug line-clamp-2 group-hover:text-brand-600 transition-colors">
                                        ${escapeHtml(item.name)}
                                    </h3>
                                </button>
                            </div>
                        </div>

                        <div class="px-3 sm:px-4 pb-3 sm:pb-4 pt-2 flex items-center justify-between gap-2 border-t border-paper-subtle mt-1">
                            <span class="price-ticket-stamp text-xs">${formatRupiah(item.price)}</span>
                            ${actionControlHtml}
                        </div>
                    </article>
                `;
            }).join('');
        }

        function renderTomorrowCatalog() {
            const catalog = getActiveCatalog();
            const menusSec = document.getElementById('tomorrow-menus-section');
            const menusGrid = document.getElementById('tomorrow-menus-grid');
            const partnersSec = document.getElementById('tomorrow-partners-section');
            const partnersGrid = document.getElementById('tomorrow-partners-grid');
            const emptyEl = document.getElementById('tomorrow-empty-state');
            const summaryBadge = document.getElementById('tomorrow-summary-badge');

            if (summaryBadge) {
                summaryBadge.textContent = `${catalog.tomorrow_partners.length} mitra • ${catalog.tomorrow_menus.length} rencana menu`;
            }

            const q = state.searchQuery.toLowerCase().trim();
            const filteredMenus = catalog.tomorrow_menus.filter((m) => {
                if (state.category !== 'all' && m.category !== state.category) return false;
                if (q) {
                    const hay = `${m.name} ${m.partner_name} ${m.category_label} ${m.partner_note}`.toLowerCase();
                    if (!hay.includes(q)) return false;
                }
                return true;
            });

            const filteredPartners = catalog.tomorrow_partners.filter((p) => {
                if (!q) return true;
                return `${p.partner_name} ${p.notes}`.toLowerCase().includes(q);
            });

            if (filteredMenus.length === 0 && filteredPartners.length === 0) {
                if (menusSec) menusSec.classList.add('hidden');
                if (partnersSec) partnersSec.classList.add('hidden');
                if (emptyEl) emptyEl.classList.remove('hidden');
                return;
            }

            if (emptyEl) emptyEl.classList.add('hidden');

            if (filteredMenus.length > 0 && menusSec && menusGrid) {
                menusSec.classList.remove('hidden');
                menusGrid.innerHTML = filteredMenus.map((item) => `
                    <article class="market-card overflow-hidden flex flex-col justify-between">
                        <div>
                            ${buildCardMediaHtml(item, true)}
                            <div class="p-3 sm:p-4">
                                <div class="flex items-center gap-1.5 text-[11px] text-ink-muted mb-1">
                                    <span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-paper-subtle border border-paper-border text-[9px] font-extrabold text-ink shrink-0">
                                        ${escapeHtml(item.partner_initials)}
                                    </span>
                                    <span class="font-semibold truncate">${escapeHtml(item.partner_name)}</span>
                                </div>
                                <h5 class="font-display font-bold text-sm sm:text-base text-ink leading-snug line-clamp-2">
                                    ${escapeHtml(item.name)}
                                </h5>
                                ${item.partner_note ? `<p class="mt-1.5 text-[11px] text-ink-muted bg-paper p-2 rounded-lg border border-paper-border line-clamp-2">"${escapeHtml(item.partner_note)}"</p>` : ''}
                            </div>
                        </div>
                        <div class="px-3 sm:px-4 pb-3 pt-2 border-t border-paper-subtle flex items-center justify-between">
                            <span class="price-ticket-stamp text-xs">${formatRupiah(item.price)}</span>
                            <span class="text-[11px] font-bold text-pandan-700">Hadir Besok</span>
                        </div>
                    </article>
                `).join('');
            } else if (menusSec) {
                menusSec.classList.add('hidden');
            }

            if (filteredPartners.length > 0 && partnersSec && partnersGrid) {
                partnersSec.classList.remove('hidden');
                partnersGrid.innerHTML = filteredPartners.map((p) => `
                    <div class="market-panel p-4 flex flex-col justify-between gap-2">
                        <div class="flex items-center justify-between gap-2">
                            <div class="flex items-center gap-2.5 min-w-0">
                                <span class="w-9 h-9 rounded-xl bg-brand-50 border border-brand-200 font-display font-extrabold text-xs text-brand-700 flex items-center justify-center shrink-0">
                                    ${escapeHtml(p.partner_initials)}
                                </span>
                                <div class="min-w-0">
                                    <div class="font-display font-bold text-sm text-ink truncate">${escapeHtml(p.partner_name)}</div>
                                    <div class="text-[11px] text-ink-muted tabular-nums">Estimasi drop: ${escapeHtml(p.arrival_time)} WIB</div>
                                </div>
                            </div>
                            <span class="shrink-0 text-[11px] font-extrabold text-pandan-800 bg-pandan-50 border border-pandan-200 px-2.5 py-0.5 rounded-md">
                                Siap Kirim
                            </span>
                        </div>
                        ${p.notes ? `<p class="text-xs text-ink-muted bg-paper px-3 py-2 rounded-xl border border-paper-border">"${escapeHtml(p.notes)}"</p>` : ''}
                    </div>
                `).join('');
            } else if (partnersSec) {
                partnersSec.classList.add('hidden');
            }
        }

        function renderCatalog() {
            const panelToday = document.getElementById('panel-today');
            const panelTomorrow = document.getElementById('panel-tomorrow');
            const todayControls = document.getElementById('today-only-controls');
            const tabToday = document.getElementById('mode-tab-today');
            const tabTomorrow = document.getElementById('mode-tab-tomorrow');
            const mobToday = document.getElementById('mobile-nav-today');
            const mobTomorrow = document.getElementById('mobile-nav-tomorrow');

            const isToday = state.mode === 'today';
            if (panelToday) panelToday.classList.toggle('hidden', !isToday);
            if (panelTomorrow) panelTomorrow.classList.toggle('hidden', isToday);
            if (todayControls) todayControls.classList.toggle('hidden', !isToday);

            if (tabToday && tabTomorrow) {
                tabToday.setAttribute('aria-selected', isToday ? 'true' : 'false');
                tabTomorrow.setAttribute('aria-selected', !isToday ? 'true' : 'false');
                tabToday.className = isToday
                    ? 'btn-tactile inline-flex items-center gap-2 px-3.5 py-2 min-h-[42px] rounded-lg text-xs sm:text-sm font-bold bg-white text-ink border border-paper-border'
                    : 'btn-tactile inline-flex items-center gap-2 px-3.5 py-2 min-h-[42px] rounded-lg text-xs sm:text-sm font-bold text-ink-muted hover:text-ink border border-transparent';
                tabTomorrow.className = !isToday
                    ? 'btn-tactile inline-flex items-center gap-2 px-3.5 py-2 min-h-[42px] rounded-lg text-xs sm:text-sm font-bold bg-white text-ink border border-paper-border'
                    : 'btn-tactile inline-flex items-center gap-2 px-3.5 py-2 min-h-[42px] rounded-lg text-xs sm:text-sm font-bold text-ink-muted hover:text-ink border border-transparent';
            }

            if (mobToday && mobTomorrow) {
                mobToday.className = isToday
                    ? 'btn-tactile flex flex-col items-center justify-center min-h-[48px] rounded-xl text-[11px] font-extrabold text-brand-700'
                    : 'btn-tactile flex flex-col items-center justify-center min-h-[48px] rounded-xl text-[11px] font-bold text-ink-muted hover:text-brand-700';
                mobTomorrow.className = !isToday
                    ? 'btn-tactile flex flex-col items-center justify-center min-h-[48px] rounded-xl text-[11px] font-extrabold text-brand-700'
                    : 'btn-tactile flex flex-col items-center justify-center min-h-[48px] rounded-xl text-[11px] font-bold text-ink-muted hover:text-brand-700';
            }

            syncBranchChrome();
            if (isToday) {
                renderTodayCatalog();
            } else {
                renderTomorrowCatalog();
            }
        }

        // =====================================================================
        // 4. OFFLINE VISIT CHECKLIST ("DAFTAR INCARAN KE GERAI")
        // =====================================================================
        function modifyPlanItem(productId, delta) {
            const catalog = getActiveCatalog();
            const liveItem = catalog.live_items.find((i) => Number(i.product_id) === Number(productId));
            const planMap = getActivePlanMap();
            const key = String(productId);
            const current = planMap[key];

            if (!current && delta > 0 && liveItem && liveItem.is_ready) {
                planMap[key] = {
                    product_id: liveItem.product_id,
                    name: liveItem.name,
                    partner_name: liveItem.partner_name,
                    price: liveItem.price || 10000,
                    max_stock: liveItem.stock_left,
                    qty: 1,
                };
            } else if (current) {
                const maxAllowed = liveItem ? liveItem.stock_left : (current.max_stock || 99);
                const nextQty = current.qty + delta;
                if (nextQty <= 0) {
                    delete planMap[key];
                } else if (nextQty <= maxAllowed) {
                    current.qty = nextQty;
                    current.max_stock = maxAllowed;
                }
            }

            savePlansToStorage();
            renderPlanUi();
            if (state.mode === 'today') renderTodayCatalog();
        }

        function computeActivePlanTotals() {
            const planMap = getActivePlanMap();
            const items = Object.values(planMap);
            let totalPortions = 0;
            let totalRupiah = 0;
            items.forEach((it) => {
                totalPortions += Number(it.qty || 0);
                totalRupiah += Number(it.qty || 0) * Number(it.price || 10000);
            });
            return { items, totalPortions, totalRupiah };
        }

        function buildPlanShareText() {
            const branch = getActiveBranch();
            const { items, totalPortions, totalRupiah } = computeActivePlanTotals();
            if (!branch || items.length === 0) return '';

            const lines = [
                `Catatan Belanja Sarapan - ${branch.name}`,
                `Tanggal: ${state.todayDisplay}`,
                '',
                ...items.map((it, idx) => `${idx + 1}. ${it.name} (${it.partner_name}) x ${it.qty} = ${formatRupiah(it.qty * it.price)}`),
                '',
                `Total Incaran: ${totalPortions} porsi (${formatRupiah(totalRupiah)})`,
                `Lokasi Gerai: ${branch.gmaps_url}`,
            ];
            return lines.join('\n');
        }

        function renderPlanUi() {
            const branch = getActiveBranch();
            const { items, totalPortions, totalRupiah } = computeActivePlanTotals();

            const headerCount = document.getElementById('header-plan-count');
            const mobileCount = document.getElementById('mobile-plan-count');
            const floatingBar = document.getElementById('floating-plan-bar');
            const floatingBadge = document.getElementById('floating-plan-badge');
            const floatingTotal = document.getElementById('floating-plan-total');
            const drawerBranch = document.getElementById('plan-drawer-branch');
            const itemsContainer = document.getElementById('plan-items-container');
            const sumPortions = document.getElementById('plan-summary-portions');
            const sumRupiah = document.getElementById('plan-summary-rupiah');

            if (headerCount) headerCount.textContent = totalPortions;
            if (mobileCount) {
                mobileCount.textContent = totalPortions;
                mobileCount.classList.toggle('hidden', totalPortions === 0);
                mobileCount.classList.toggle('inline-flex', totalPortions > 0);
            }

            if (floatingBar) {
                floatingBar.classList.toggle('hidden', totalPortions === 0);
                if (floatingBadge) floatingBadge.textContent = totalPortions;
                if (floatingTotal) floatingTotal.textContent = `Estimasi ${formatRupiah(totalRupiah)} di ${branch ? branch.name : 'gerai'}`;
            }

            if (drawerBranch && branch) drawerBranch.textContent = branch.name;
            if (sumPortions) sumPortions.textContent = `${totalPortions} porsi dipilih`;
            if (sumRupiah) sumRupiah.textContent = formatRupiah(totalRupiah);

            if (!itemsContainer) return;

            if (items.length === 0) {
                itemsContainer.innerHTML = `
                    <div class="text-center py-10 px-4 rounded-2xl bg-paper border border-dashed border-paper-strong">
                        <p class="font-display font-bold text-sm text-ink">Belum Ada Menu di Daftar Incaran</p>
                        <p class="text-xs text-ink-muted mt-1 leading-relaxed">
                            Ketuk tombol <strong>+ Incar</strong> pada kartu menu untuk menghitung estimasi porsi sarapan yang ingin dibeli di ${escapeHtml(branch ? branch.name : 'gerai')}.
                        </p>
                    </div>`;
                return;
            }

            itemsContainer.innerHTML = items.map((it) => `
                <div class="p-3.5 rounded-xl bg-paper border border-paper-border flex items-center justify-between gap-3">
                    <div class="min-w-0">
                        <div class="font-display font-bold text-sm text-ink truncate">${escapeHtml(it.name)}</div>
                        <div class="text-[11px] text-ink-muted truncate">Mitra: ${escapeHtml(it.partner_name)}</div>
                        <div class="tabular-nums text-xs font-extrabold text-brand-700 mt-1">${formatRupiah(it.qty * it.price)}</div>
                    </div>
                    <div class="inline-flex items-center rounded-lg border border-paper-strong bg-white overflow-hidden shrink-0">
                        <button type="button" data-drawer-dec="${it.product_id}" aria-label="Kurangi ${escapeHtml(it.name)}" class="btn-tactile w-9 h-9 flex items-center justify-center font-extrabold text-ink hover:bg-paper-subtle">-</button>
                        <span class="tabular-nums px-2.5 text-xs font-extrabold text-ink">${it.qty}</span>
                        <button type="button" data-drawer-inc="${it.product_id}" aria-label="Tambah ${escapeHtml(it.name)}" class="btn-tactile w-9 h-9 flex items-center justify-center font-extrabold text-ink hover:bg-paper-subtle">+</button>
                    </div>
                </div>
            `).join('');
        }

        // =====================================================================
        // 5. DIALOGS: QUICK-VIEW MODAL & PLAN DRAWER (Focus + Escape Managed)
        // =====================================================================
        const qvBackdrop = document.getElementById('quickview-backdrop');
        const qvDialog = document.getElementById('quickview-dialog');
        const planBackdrop = document.getElementById('plan-backdrop');
        const planDrawer = document.getElementById('plan-drawer');

        function openQuickView(productId, triggerEl) {
            const catalog = getActiveCatalog();
            const item = catalog.live_items.find((i) => Number(i.product_id) === Number(productId));
            if (!item || !qvBackdrop || !qvDialog) return;

            state.activeQuickViewItem = item;
            state.lastFocusedTrigger = triggerEl || document.activeElement;

            const branch = getActiveBranch();
            const mediaBox = document.getElementById('qv-media-box');
            if (mediaBox) {
                mediaBox.innerHTML = item.photo_url
                    ? `<img src="${escapeHtml(item.photo_url)}" alt="${escapeHtml(item.name)}" class="w-full h-full object-cover">`
                    : `<div class="w-full h-full culinary-ticket-canvas flex flex-col items-center justify-center">${getCategorySvgArt(item.category)}<span class="mt-1 text-xs font-bold text-ink-muted">Sajian Mitra ${escapeHtml(item.partner_name)}</span></div>`;
            }

            document.getElementById('qv-category').textContent = item.category_label;
            document.getElementById('qv-title').textContent = item.name;
            document.getElementById('qv-partner').textContent = `Mitra UMKM: ${item.partner_name}`;
            document.getElementById('qv-price').textContent = formatRupiah(item.price);
            document.getElementById('qv-stock-in').textContent = `${item.stock_in} pcs`;

            const stockLeftEl = document.getElementById('qv-stock-left');
            stockLeftEl.textContent = item.is_ready ? `${item.stock_left} pcs` : 'Habis';
            stockLeftEl.className = item.is_ready
                ? 'font-display font-extrabold text-sm text-pandan-700 tabular-nums mt-0.5'
                : 'font-display font-extrabold text-sm text-brand-700 tabular-nums mt-0.5';

            document.getElementById('qv-note').textContent = item.updated_time
                ? `Tercatat di meja kasir ${branch ? branch.name : ''} pukul ${item.updated_time} WIB. Pembelian dilayani langsung di gerai.`
                : `Tersedia untuk pembelian langsung di ${branch ? branch.name : 'gerai fisik'}.`;

            const addBtn = document.getElementById('qv-btn-add-plan');
            if (addBtn) {
                addBtn.disabled = !item.is_ready;
                addBtn.textContent = item.is_ready ? '+ Tambah ke Daftar Incaran' : 'Stok Sudah Habis';
            }

            const gmapsLink = document.getElementById('qv-btn-gmaps');
            if (gmapsLink && branch) gmapsLink.href = branch.gmaps_url;

            qvBackdrop.classList.add('is-open');
            qvBackdrop.setAttribute('aria-hidden', 'false');
            qvDialog.classList.add('is-open');
            document.getElementById('btn-close-quickview')?.focus();
        }

        function closeQuickView() {
            if (!qvBackdrop || !qvDialog) return;
            qvDialog.classList.remove('is-open');
            qvBackdrop.classList.remove('is-open');
            qvBackdrop.setAttribute('aria-hidden', 'true');
            state.activeQuickViewItem = null;
            if (state.lastFocusedTrigger && typeof state.lastFocusedTrigger.focus === 'function') {
                state.lastFocusedTrigger.focus();
            }
        }

        function openPlanDrawer(triggerEl) {
            if (!planBackdrop || !planDrawer) return;
            state.lastFocusedTrigger = triggerEl || document.activeElement;
            renderPlanUi();
            planBackdrop.classList.add('is-open');
            planBackdrop.setAttribute('aria-hidden', 'false');
            planDrawer.classList.add('is-open');
            planDrawer.setAttribute('aria-hidden', 'false');
            document.getElementById('btn-close-plan-drawer')?.focus();
        }

        function closePlanDrawer() {
            if (!planBackdrop || !planDrawer) return;
            planDrawer.classList.remove('is-open');
            planDrawer.setAttribute('aria-hidden', 'true');
            planBackdrop.classList.remove('is-open');
            planBackdrop.setAttribute('aria-hidden', 'true');
            if (state.lastFocusedTrigger && typeof state.lastFocusedTrigger.focus === 'function') {
                state.lastFocusedTrigger.focus();
            }
        }

        // =====================================================================
        // 6. GPS GEOLOCATION ENGINE (Inline Feedback, Zero Browser Alert)
        // =====================================================================
        function renderGeoBanner(type, htmlContent) {
            const banner = document.getElementById('geo-status-banner');
            if (!banner) return;
            const styles = {
                info: 'bg-paper border-paper-strong text-ink',
                success: 'bg-pandan-50 border-pandan-200 text-ink',
                error: 'bg-brand-50 border-brand-200 text-brand-900',
            };
            banner.className = `mt-3 p-3 rounded-xl border text-xs ${styles[type] || styles.info}`;
            banner.innerHTML = htmlContent;
            banner.classList.remove('hidden');
        }

        function handleFindNearest() {
            const btn = document.getElementById('btn-find-nearest');
            const btnLabel = document.getElementById('btn-find-nearest-label');

            if (!navigator.geolocation) {
                renderGeoBanner('error', 'Peramban perangkat ini belum mendukung fitur GPS otomatis. Silakan pilih tab Ciomas atau Dramaga secara langsung di atas.');
                return;
            }

            if (btn) btn.disabled = true;
            if (btnLabel) btnLabel.textContent = 'Mendeteksi titik koordinat GPS Anda...';

            navigator.geolocation.getCurrentPosition(
                function (pos) {
                    const uLat = pos.coords.latitude;
                    const uLng = pos.coords.longitude;
                    state.userCoords = { lat: uLat, lng: uLng };

                    if (map) {
                        if (userMarker) {
                            userMarker.setLatLng([uLat, uLng]);
                        } else {
                            const userIcon = L.divIcon({
                                className: 'leaflet-user-dot',
                                iconSize: [18, 18],
                                iconAnchor: [9, 9],
                            });
                            userMarker = L.marker([uLat, uLng], { icon: userIcon }).addTo(map);
                            userMarker.bindPopup('<strong style="font-size:12px;">Posisi Anda Saat Ini</strong>');
                        }
                    }

                    let nearest = null;
                    let minKm = Infinity;

                    state.branches.forEach((b) => {
                        const dist = calculateHaversineKm(uLat, uLng, b.lat, b.lng);
                        b.distance = dist;
                        const mins = estimateMotorMinutes(dist);
                        const badge = document.getElementById(`distance-badge-${b.slug}`);
                        if (badge) {
                            badge.textContent = `${dist} km • ~${mins} mnt`;
                            badge.classList.remove('hidden');
                        }
                        if (dist < minKm) {
                            minKm = dist;
                            nearest = b;
                        }
                    });

                    if (btn) btn.disabled = false;
                    if (btnLabel && nearest) {
                        btnLabel.textContent = `Terdekat: ${nearest.name} (${minKm} km)`;
                    }

                    if (nearest) {
                        const isAlreadyActive = nearest.slug === state.selectedSlug;
                        const actionHtml = isAlreadyActive
                            ? `<span class="shrink-0 font-extrabold text-pandan-800">Sedang Ditampilkan</span>`
                            : `<button type="button" id="btn-geo-switch-nearest" data-target-slug="${escapeHtml(nearest.slug)}" class="btn-tactile shrink-0 px-3 py-1.5 rounded-lg bg-brand-600 text-white font-extrabold">Buka ${escapeHtml(nearest.name)}</button>`;

                        renderGeoBanner(
                            'success',
                            `<div class="flex items-center justify-between gap-2">
                                <div>
                                    <div class="font-extrabold">Gerai Terdekat: ${escapeHtml(nearest.name)}</div>
                                    <div class="text-[11px] text-ink-muted tabular-nums">${minKm} km dari posisi Anda (~${estimateMotorMinutes(minKm)} menit berkendara)</div>
                                </div>
                                ${actionHtml}
                            </div>`
                        );

                        document.getElementById('btn-geo-switch-nearest')?.addEventListener('click', function () {
                            switchBranch(this.getAttribute('data-target-slug'), { pushHistory: true });
                        });

                        if (map && userMarker && markers[nearest.slug]) {
                            drawUserToBranchLine(uLat, uLng, nearest.lat, nearest.lng);
                            const fg = new L.featureGroup([userMarker, markers[nearest.slug]]);
                            map.fitBounds(fg.getBounds().pad(0.25));
                        }
                        syncMapMarkersAndCamera(false);
                    }
                },
                function (err) {
                    if (btn) btn.disabled = false;
                    if (btnLabel) btnLabel.textContent = 'Deteksi Cabang Terdekat (GPS Saya)';
                    const denied = err && err.code === err.PERMISSION_DENIED;
                    renderGeoBanner(
                        'error',
                        denied
                            ? 'Izin lokasi GPS ditolak oleh peramban. Anda tetap dapat memilih Cabang Ciomas atau Dramaga secara manual pada kartu di atas.'
                            : 'Sinyal GPS belum berhasil dikunci. Pastikan layanan lokasi aktif atau pilih cabang secara manual.'
                    );
                },
                { timeout: 10000, enableHighAccuracy: true }
            );
        }

        // =====================================================================
        // 7. EVENT LISTENERS & KEYBOARD INTERACTION WIRING
        // =====================================================================
        // Branch tabs
        document.querySelectorAll('[data-branch-slug]').forEach((btn) => {
            btn.addEventListener('click', function () {
                const slug = this.getAttribute('data-branch-slug');
                if (slug && slug !== state.selectedSlug) {
                    switchBranch(slug, { pushHistory: true });
                } else if (slug) {
                    syncMapMarkersAndCamera(true);
                }
            });
        });

        window.addEventListener('popstate', function () {
            const params = new URLSearchParams(window.location.search);
            const slug = params.get('branch') || 'ciomas';
            if (slug !== state.selectedSlug) {
                switchBranch(slug, { pushHistory: false });
            }
        });

        // Recenter map
        document.getElementById('btn-recenter-map')?.addEventListener('click', function () {
            syncMapMarkersAndCamera(true);
        });

        // Retry catalog button on error state
        document.getElementById('btn-retry-catalog')?.addEventListener('click', function () {
            switchBranch(state.selectedSlug, { pushHistory: false });
        });

        // Geolocation trigger
        document.getElementById('btn-find-nearest')?.addEventListener('click', handleFindNearest);

        // Today vs Tomorrow mode tabs & mobile bottom buttons
        document.getElementById('mode-tab-today')?.addEventListener('click', () => {
            state.mode = 'today';
            renderCatalog();
        });
        document.getElementById('mode-tab-tomorrow')?.addEventListener('click', () => {
            state.mode = 'tomorrow';
            renderCatalog();
        });
        document.getElementById('btn-jump-tomorrow')?.addEventListener('click', () => {
            state.mode = 'tomorrow';
            renderCatalog();
        });
        document.getElementById('mobile-nav-today')?.addEventListener('click', () => {
            state.mode = 'today';
            renderCatalog();
            document.getElementById('etalase-menu')?.scrollIntoView({ behavior: 'smooth' });
        });
        document.getElementById('mobile-nav-tomorrow')?.addEventListener('click', () => {
            state.mode = 'tomorrow';
            renderCatalog();
            document.getElementById('etalase-menu')?.scrollIntoView({ behavior: 'smooth' });
        });

        // Search input + Clear button
        const searchInput = document.getElementById('catalog-search-input');
        const clearSearchBtn = document.getElementById('btn-clear-search');
        if (searchInput) {
            searchInput.addEventListener('input', function () {
                state.searchQuery = this.value;
                if (clearSearchBtn) {
                    clearSearchBtn.classList.toggle('hidden', !this.value);
                    clearSearchBtn.classList.toggle('flex', Boolean(this.value));
                }
                renderCatalog();
            });
        }
        if (clearSearchBtn && searchInput) {
            clearSearchBtn.addEventListener('click', function () {
                searchInput.value = '';
                state.searchQuery = '';
                this.classList.add('hidden');
                this.classList.remove('flex');
                renderCatalog();
                searchInput.focus();
            });
        }

        // Ready-only toggle & Sort select
        document.getElementById('filter-ready-only')?.addEventListener('change', function () {
            state.readyOnly = this.checked;
            renderCatalog();
        });
        document.getElementById('catalog-sort-select')?.addEventListener('change', function () {
            state.sortBy = this.value;
            renderCatalog();
        });

        // Category pills
        const catBtns = document.querySelectorAll('.category-filter-btn');
        catBtns.forEach((btn) => {
            btn.addEventListener('click', function () {
                state.category = this.getAttribute('data-category') || 'all';
                catBtns.forEach((b) => {
                    const active = b.getAttribute('data-category') === state.category;
                    b.className = active
                        ? 'category-filter-btn btn-tactile whitespace-nowrap inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[40px] rounded-xl text-xs font-bold bg-brand-600 text-white border border-brand-600'
                        : 'category-filter-btn btn-tactile whitespace-nowrap inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[40px] rounded-xl text-xs font-bold bg-white text-ink border border-paper-border hover:border-paper-strong';
                });
                renderCatalog();
            });
        });

        // Reset filters button in Empty State
        document.getElementById('btn-reset-filters')?.addEventListener('click', function () {
            state.category = 'all';
            state.searchQuery = '';
            state.readyOnly = false;
            if (searchInput) searchInput.value = '';
            if (clearSearchBtn) {
                clearSearchBtn.classList.add('hidden');
                clearSearchBtn.classList.remove('flex');
            }
            const readyChk = document.getElementById('filter-ready-only');
            if (readyChk) readyChk.checked = false;
            catBtns.forEach((b) => {
                const active = b.getAttribute('data-category') === 'all';
                b.className = active
                    ? 'category-filter-btn btn-tactile whitespace-nowrap inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[40px] rounded-xl text-xs font-bold bg-brand-600 text-white border border-brand-600'
                    : 'category-filter-btn btn-tactile whitespace-nowrap inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[40px] rounded-xl text-xs font-bold bg-white text-ink border border-paper-border hover:border-paper-strong';
            });
            renderCatalog();
        });

        // Event delegation on Today Grid (Quick-View & + Incar / Stepper)
        document.getElementById('today-catalog-grid')?.addEventListener('click', function (e) {
            const incBtn = e.target.closest('[data-plan-inc]');
            if (incBtn) {
                modifyPlanItem(incBtn.getAttribute('data-plan-inc'), 1);
                return;
            }
            const decBtn = e.target.closest('[data-plan-dec]');
            if (decBtn) {
                modifyPlanItem(decBtn.getAttribute('data-plan-dec'), -1);
                return;
            }
            const qvBtn = e.target.closest('[data-quickview-id]');
            if (qvBtn) {
                openQuickView(qvBtn.getAttribute('data-quickview-id'), qvBtn);
            }
        });

        // Event delegation inside Plan Drawer
        document.getElementById('plan-items-container')?.addEventListener('click', function (e) {
            const incBtn = e.target.closest('[data-drawer-inc]');
            if (incBtn) {
                modifyPlanItem(incBtn.getAttribute('data-drawer-inc'), 1);
                return;
            }
            const decBtn = e.target.closest('[data-drawer-dec]');
            if (decBtn) {
                modifyPlanItem(decBtn.getAttribute('data-drawer-dec'), -1);
            }
        });

        // Quick-View controls
        document.getElementById('btn-close-quickview')?.addEventListener('click', closeQuickView);
        qvBackdrop?.addEventListener('click', function (e) {
            if (e.target === qvBackdrop) closeQuickView();
        });
        document.getElementById('qv-btn-add-plan')?.addEventListener('click', function () {
            if (state.activeQuickViewItem) {
                modifyPlanItem(state.activeQuickViewItem.product_id, 1);
                closeQuickView();
                openPlanDrawer();
            }
        });

        // Plan Drawer open/close & share/copy/clear controls
        document.getElementById('btn-open-plan-drawer')?.addEventListener('click', function () {
            openPlanDrawer(this);
        });
        document.getElementById('btn-floating-open-plan')?.addEventListener('click', function () {
            openPlanDrawer(this);
        });
        document.getElementById('mobile-nav-plan')?.addEventListener('click', function () {
            openPlanDrawer(this);
        });
        document.getElementById('btn-close-plan-drawer')?.addEventListener('click', closePlanDrawer);
        planBackdrop?.addEventListener('click', closePlanDrawer);

        document.getElementById('btn-clear-plan')?.addEventListener('click', function () {
            state.plansByBranch[state.selectedSlug] = {};
            savePlansToStorage();
            renderPlanUi();
            if (state.mode === 'today') renderTodayCatalog();
        });

        document.getElementById('btn-share-wa-plan')?.addEventListener('click', function () {
            const text = buildPlanShareText();
            if (!text) return;
            window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener,noreferrer');
        });

        document.getElementById('btn-copy-plan')?.addEventListener('click', function () {
            const text = buildPlanShareText();
            if (!text) return;
            const label = document.getElementById('btn-copy-plan-label');
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(text).then(() => {
                    if (label) {
                        label.textContent = 'Catatan Tersalin!';
                        setTimeout(() => { label.textContent = 'Salin Catatan'; }, 1800);
                    }
                });
            }
        });

        // Global Escape key closes active modal/drawer
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                if (qvDialog && qvDialog.classList.contains('is-open')) {
                    closeQuickView();
                } else if (planDrawer && planDrawer.classList.contains('is-open')) {
                    closePlanDrawer();
                }
            }
        });

        // Boot initial render
        initMap();
        syncBranchChrome();
        renderCatalog();
        renderPlanUi();
    });
})();
