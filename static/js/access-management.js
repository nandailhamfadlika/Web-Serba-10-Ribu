/**
 * Kelola Pengguna & Role — Interactive Multi-Branch RBAC Controller
 * Supports Tab Pengguna (default) + Tab Role, live Role inheritance with
 * Override + / - badges, multi-branch checkboxes, and permission-ceiling delegation.
 */
(function () {
  function escapeHtml(s) {
    return String(s || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function initAccessManagement() {
    const app = document.getElementById('access-app');
    const dataEl = document.getElementById('access-initial-data');
    if (!app || !dataEl) return;

    let initial;
    try {
      initial = JSON.parse(dataEl.textContent);
    } catch (err) {
      console.error('Failed to parse access-initial-data:', err);
      return;
    }

    const saveUserUrl = app.dataset.saveUserUrl;
    const deleteUserBase = app.dataset.deleteUserBase;
    const saveRoleUrl = app.dataset.saveRoleUrl;
    const deleteRoleBase = app.dataset.deleteRoleBase;

    function getCsrfToken() {
      const inp = app.querySelector('input[name="csrfmiddlewaretoken"]');
      return inp ? inp.value : '';
    }

    const state = {
      data: initial,
      tab: 'users',
      search: '',
      filterRole: 'all',
      filterBranch: 'all',
      editingUserId: null,
      draftRoleId: null,
      draftAllBranches: false,
      draftBranchIds: new Set(),
      draftPerms: new Set(),
      editingRoleId: null,
      draftRolePerms: new Set(),
    };

    const permLabelMap = {};
    function rebuildPermMap() {
      (state.data.permission_groups || []).forEach(function (g) {
        (g.perms || []).forEach(function (p) {
          permLabelMap[p.code] = p.label;
        });
      });
    }
    rebuildPermMap();

    function allPermCodes() {
      return Object.keys(permLabelMap);
    }

    function getRole(id) {
      return (state.data.roles || []).find(function (r) { return r.id === id; }) || null;
    }

    function getBranch(id) {
      return (state.data.branches || []).find(function (b) { return b.id === id; }) || null;
    }

    function getCeilingSet() {
      return new Set((state.data.actor && state.data.actor.delegable_permissions) || []);
    }

    let toastTimer = null;
    function showToast(msg, isError) {
      const toast = document.getElementById('ax-toast');
      const icon = document.getElementById('ax-toast-icon');
      const msgEl = document.getElementById('ax-toast-msg');
      if (!toast || !msgEl) return;
      msgEl.textContent = msg;
      if (icon) {
        icon.className = isError
          ? 'w-8 h-8 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 flex items-center justify-center shrink-0'
          : 'w-8 h-8 rounded-lg bg-[#ECFDF3] border border-[#BBF7D0] text-[#15803D] flex items-center justify-center shrink-0';
        icon.innerHTML = isError
          ? '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>'
          : '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';
      }
      toast.classList.add('is-open');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(function () { toast.classList.remove('is-open'); }, 3400);
    }

    function getVisibleUsers() {
      const q = state.search.trim().toLowerCase();
      return (state.data.users || []).filter(function (u) {
        if (q && !u.username.toLowerCase().includes(q)) return false;
        if (state.filterRole !== 'all') {
          if (state.filterRole === 'superuser' && !u.is_superuser) return false;
          if (state.filterRole !== 'superuser' && String(u.role_id) !== state.filterRole) return false;
        }
        if (state.filterBranch !== 'all') {
          const bid = parseInt(state.filterBranch, 10);
          if (!u.all_branches && !(u.branch_ids || []).includes(bid)) return false;
        }
        return true;
      });
    }

    function renderKpis() {
      const actor = state.data.actor;
      const users = state.data.users || [];
      const activeCount = users.filter(function (u) { return u.is_active; }).length;
      document.getElementById('ax-kpi-users').textContent = activeCount;
      document.getElementById('ax-kpi-roles').textContent = actor.can_manage_roles ? state.data.roles.length : 'Terkunci';
      document.getElementById('ax-kpi-branches').textContent = state.data.branches.length;
      document.getElementById('ax-kpi-isolation').innerHTML = actor.is_master
        ? '<span class="w-2 h-2 rounded-full bg-[#15803D]" aria-hidden="true"></span><span>Penuh (Global)</span>'
        : '<span class="w-2 h-2 rounded-full bg-[#B45309]" aria-hidden="true"></span><span>' + state.data.branches.length + ' Cabang Diizinkan</span>';

      document.getElementById('ax-tab-count-users').textContent = users.length;
      document.getElementById('ax-tab-count-roles').textContent = state.data.roles.length;
    }

    function renderTabs() {
      const actor = state.data.actor;
      if (!actor.can_manage_roles && state.tab === 'roles') state.tab = 'users';

      const isUsers = state.tab === 'users';
      const tabUsers = document.getElementById('ax-tab-users');
      const tabRoles = document.getElementById('ax-tab-roles');

      tabUsers.setAttribute('aria-selected', isUsers ? 'true' : 'false');
      tabUsers.className = isUsers
        ? 'ax-tactile px-4 py-2 min-h-[42px] rounded-xl text-xs font-bold inline-flex items-center gap-2 bg-[#FAF8F5] text-[#181512] border border-[#E6E0D6]'
        : 'ax-tactile px-4 py-2 min-h-[42px] rounded-xl text-xs font-semibold inline-flex items-center gap-2 text-[#5C554E] border border-transparent hover:text-[#181512]';

      if (actor.can_manage_roles) {
        tabRoles.classList.remove('hidden');
        tabRoles.setAttribute('aria-selected', !isUsers ? 'true' : 'false');
        tabRoles.className = !isUsers
          ? 'ax-tactile px-4 py-2 min-h-[42px] rounded-xl text-xs font-bold inline-flex items-center gap-2 bg-[#FAF8F5] text-[#181512] border border-[#E6E0D6]'
          : 'ax-tactile px-4 py-2 min-h-[42px] rounded-xl text-xs font-semibold inline-flex items-center gap-2 text-[#5C554E] border border-transparent hover:text-[#181512]';
      } else {
        tabRoles.classList.add('hidden');
      }

      document.getElementById('ax-panel-users').classList.toggle('hidden', !isUsers);
      document.getElementById('ax-panel-roles').classList.toggle('hidden', isUsers);

      const ctaLabel = document.getElementById('ax-primary-cta-label');
      ctaLabel.textContent = isUsers
        ? (actor.is_master ? 'Tambah Pengguna' : 'Tambah Staf Cabang')
        : 'Tambah Role';
    }

    function renderFilters() {
      const actor = state.data.actor;
      const roleSel = document.getElementById('ax-filter-role');
      const branchSel = document.getElementById('ax-filter-branch');

      roleSel.innerHTML =
        '<option value="all">Semua Role</option>' +
        (actor.is_master ? '<option value="superuser">Owner Utama</option>' : '') +
        state.data.roles.map(function (r) {
          return '<option value="' + r.id + '">' + escapeHtml(r.name) + '</option>';
        }).join('');
      roleSel.value = state.filterRole;

      branchSel.innerHTML =
        '<option value="all">Semua Cabang</option>' +
        state.data.branches.map(function (b) {
          return '<option value="' + b.id + '">' + escapeHtml(b.name) + '</option>';
        }).join('');
      branchSel.value = state.filterBranch;
    }

    function renderUsers() {
      const list = getVisibleUsers();
      const tbody = document.getElementById('ax-users-tbody');
      const mobileList = document.getElementById('ax-users-mobile');
      const empty = document.getElementById('ax-users-empty');
      const totalMods = allPermCodes().length;

      if (list.length === 0) {
        tbody.innerHTML = '';
        mobileList.innerHTML = '';
        empty.classList.remove('hidden');
        return;
      }
      empty.classList.add('hidden');

      tbody.innerHTML = list.map(function (u) {
        const effCount = (u.effective_permissions || []).length;
        const addN = (u.extra_permissions || []).length;
        const revN = (u.revoked_permissions || []).length;

        const branchPills = u.all_branches
          ? '<span class="inline-flex items-center px-2 py-0.5 rounded-md bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD] font-bold">Semua Cabang</span>'
          : (u.branch_ids || []).map(function (bid) {
              const b = getBranch(bid);
              if (!b) return '';
              const cls = b.ownership_type === 'mitra'
                ? 'bg-[#FFFBEB] text-[#92400E] border border-[#FDE68A]'
                : 'bg-[#FAF8F5] text-[#181512] border border-[#E6E0D6]';
              return '<span class="inline-flex items-center px-2 py-0.5 rounded-md font-semibold ' + cls + '">' + escapeHtml(b.name.replace(/^Serba 10 Ribu\s*/i, '')) + '</span>';
            }).join('');

        const overrides =
          (addN > 0 ? '<span class="px-1.5 py-0.5 rounded bg-[#ECFDF3] text-[#166534] border border-[#BBF7D0] font-bold tabular-nums">+' + addN + '</span>' : '') +
          (revN > 0 ? '<span class="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 font-bold tabular-nums">-' + revN + '</span>' : '');

        let actionHtml = '';
        if (u.is_superuser) {
          actionHtml = '<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD] font-bold">Terkunci</span>';
        } else if (!state.data.actor.is_master && u.is_self) {
          actionHtml = '<span class="inline-flex items-center px-2.5 py-1 rounded-lg bg-[#F3EFEA] text-[#5C554E] border border-[#E6E0D6] font-semibold">Akun Anda</span>';
        } else {
          actionHtml =
            '<div class="inline-flex items-center gap-1.5">' +
            '<button type="button" data-edit-user="' + u.id + '" class="ax-btn-edit-user ax-tactile px-3 py-1.5 min-h-[34px] rounded-lg bg-[#FAF8F5] hover:bg-[#F3EFEA] border border-[#E6E0D6] font-bold text-[#181512]">Edit</button>' +
            '<button type="button" data-del-user="' + u.id + '" data-del-name="' + escapeHtml(u.username) + '" class="ax-btn-del-user ax-tactile px-3 py-1.5 min-h-[34px] rounded-lg bg-rose-50 hover:bg-rose-100 border border-rose-200 font-bold text-rose-700">Hapus</button>' +
            '</div>';
        }

        return (
          '<tr class="hover:bg-[#FAF8F5]/80 transition-colors">' +
          '<td class="px-5 py-3.5">' +
          '<div class="flex items-center gap-3">' +
          '<div class="w-9 h-9 rounded-xl ' + (u.is_superuser ? 'bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD]' : 'bg-[#F3EFEA] text-[#181512] border border-[#E6E0D6]') + ' flex items-center justify-center font-extrabold uppercase shrink-0">' + escapeHtml(u.username.charAt(0)) + '</div>' +
          '<div class="min-w-0">' +
          '<div class="font-bold text-[#181512] flex items-center gap-2"><span>' + escapeHtml(u.username) + '</span><span class="w-2 h-2 rounded-full ' + (u.is_active ? 'bg-[#15803D]' : 'bg-[#94A3B8]') + '"></span></div>' +
          '<div class="text-xs text-[#5C554E] mt-0.5">' + (u.is_superuser ? 'Owner Utama · Terkunci' : (u.is_active ? 'Akun Aktif' : 'Nonaktif')) + '</div>' +
          '</div></div></td>' +
          '<td class="px-4 py-3.5">' + (u.is_superuser
            ? '<span class="inline-flex px-2.5 py-1 rounded-lg bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD] font-bold">Owner Utama</span>'
            : '<span class="inline-flex px-2.5 py-1 rounded-lg bg-[#FAF8F5] border border-[#E6E0D6] font-semibold text-[#181512]">' + escapeHtml(u.role_name) + '</span>') + '</td>' +
          '<td class="px-4 py-3.5"><div class="flex flex-wrap gap-1.5">' + branchPills + '</div></td>' +
          '<td class="px-4 py-3.5"><div class="flex flex-wrap items-center gap-1.5"><span class="font-bold tabular-nums text-[#181512]">' + effCount + ' / ' + totalMods + ' modul</span>' + overrides + '</div></td>' +
          '<td class="px-5 py-3.5 text-right">' + actionHtml + '</td>' +
          '</tr>'
        );
      }).join('');

      mobileList.innerHTML = list.map(function (u) {
        const effCount = (u.effective_permissions || []).length;
        const canModify = !u.is_superuser && (state.data.actor.is_master || !u.is_self);
        const branchText = u.all_branches
          ? 'Semua Cabang'
          : (u.branch_ids || []).map(function (bid) {
              const b = getBranch(bid);
              return b ? b.name.replace(/^Serba 10 Ribu\s*/i, '') : '';
            }).filter(Boolean).join(', ');
        return (
          '<div class="bg-white border border-[#E6E0D6] rounded-2xl p-4 space-y-3">' +
          '<div class="flex items-start justify-between gap-2">' +
          '<div><div class="font-bold text-sm text-[#181512]">' + escapeHtml(u.username) + '</div><div class="text-xs text-[#5C554E]">' + escapeHtml(u.role_name) + '</div></div>' +
          '<span class="px-2 py-0.5 rounded-md text-xs font-bold ' + (u.is_active ? 'bg-[#ECFDF3] text-[#166534] border border-[#BBF7D0]' : 'bg-[#F3EFEA] text-[#5C554E] border border-[#E6E0D6]') + '">' + (u.is_active ? 'Aktif' : 'Nonaktif') + '</span>' +
          '</div>' +
          '<div class="flex flex-wrap items-center justify-between gap-2 text-xs pt-2 border-t border-[#F3EFEA]">' +
          '<span class="text-[#5C554E]">Cabang: <strong class="text-[#181512]">' + escapeHtml(branchText || '-') + '</strong></span>' +
          '<span class="font-bold tabular-nums text-[#181512]">' + effCount + '/' + totalMods + ' modul</span>' +
          '</div>' +
          (canModify
            ? '<div class="flex items-center gap-2">' +
              '<button type="button" data-edit-user="' + u.id + '" class="ax-btn-edit-user ax-tactile flex-1 min-h-[40px] rounded-xl bg-[#FAF8F5] border border-[#E6E0D6] text-xs font-bold text-[#181512]">Edit</button>' +
              '<button type="button" data-del-user="' + u.id + '" data-del-name="' + escapeHtml(u.username) + '" class="ax-btn-del-user ax-tactile flex-1 min-h-[40px] rounded-xl bg-rose-50 border border-rose-200 text-xs font-bold text-rose-700">Hapus</button>' +
              '</div>'
            : '') +
          '</div>'
        );
      }).join('');

      app.querySelectorAll('.ax-btn-edit-user').forEach(function (btn) {
        btn.addEventListener('click', function () { openUserDrawer(parseInt(this.dataset.editUser, 10)); });
      });
      app.querySelectorAll('.ax-btn-del-user').forEach(function (btn) {
        btn.addEventListener('click', function () {
          const uid = parseInt(this.dataset.delUser, 10);
          const uname = this.dataset.delName;
          if (!window.confirm('Hapus akun pengguna "' + uname + '"? Tindakan ini tidak dapat dibatalkan.')) return;
          fetch(deleteUserBase + uid + '/delete/', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCsrfToken(), 'X-Requested-With': 'XMLHttpRequest' },
          })
            .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
            .then(function (res) {
              if (res.ok && res.d.status === 'success') {
                state.data = res.d.payload;
                renderAll();
                showToast(res.d.message, false);
              } else {
                showToast(res.d.message || 'Gagal menghapus pengguna.', true);
              }
            })
            .catch(function () { showToast('Kesalahan koneksi server.', true); });
        });
      });
    }

    function renderRoles() {
      const grid = document.getElementById('ax-roles-grid');
      if (!grid) return;
      const totalMods = allPermCodes().length;

      grid.innerHTML = (state.data.roles || []).map(function (r) {
        const preview = (r.permissions || []).slice(0, 5).map(function (code) {
          return '<span class="inline-flex px-2 py-0.5 rounded-md bg-[#FAF8F5] border border-[#E6E0D6] text-xs text-[#181512]">' + escapeHtml(permLabelMap[code] || code) + '</span>';
        }).join('');
        const more = (r.permissions || []).length - 5;

        return (
          '<div class="ax-role-card bg-white border border-[#E6E0D6] rounded-2xl p-5 flex flex-col justify-between gap-4">' +
          '<div class="space-y-3">' +
          '<div class="flex items-start justify-between gap-2">' +
          '<div class="min-w-0">' +
          '<h3 class="ax-display text-sm font-extrabold text-[#181512] m-0">' + escapeHtml(r.name) + '</h3>' +
          '<p class="text-xs text-[#5C554E] mt-1 leading-relaxed">' + escapeHtml(r.description || 'Role kustom multi-cabang.') + '</p>' +
          '</div>' +
          '<span class="px-2 py-0.5 rounded-md bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD] text-xs font-bold tabular-nums shrink-0">' + r.user_count + ' akun</span>' +
          '</div>' +
          '<div class="flex flex-wrap gap-1.5">' + preview + (more > 0 ? '<span class="px-2 py-0.5 rounded-md bg-[#FFFBEB] text-[#92400E] border border-[#FDE68A] text-xs font-bold tabular-nums">+' + more + ' lagi</span>' : '') + '</div>' +
          '</div>' +
          '<div class="pt-3 border-t border-[#F3EFEA] flex items-center justify-between gap-2">' +
          '<span class="text-xs text-[#5C554E] font-semibold tabular-nums">' + (r.permissions || []).length + ' / ' + totalMods + ' izin aktif</span>' +
          '<div class="flex items-center gap-1.5">' +
          '<button type="button" data-edit-role="' + r.id + '" class="ax-btn-edit-role ax-tactile px-3 py-1.5 min-h-[36px] rounded-lg bg-[#FAF8F5] border border-[#E6E0D6] text-xs font-bold text-[#181512]">Edit Role</button>' +
          '<button type="button" data-del-role="' + r.id + '" data-del-name="' + escapeHtml(r.name) + '" ' + (r.user_count > 0 ? 'disabled title="Masih dipakai pengguna"' : '') + ' class="ax-btn-del-role ax-tactile px-3 py-1.5 min-h-[36px] rounded-lg bg-rose-50 border border-rose-200 text-xs font-bold text-rose-700 disabled:opacity-50 disabled:cursor-not-allowed">Hapus</button>' +
          '</div></div></div>'
        );
      }).join('');

      grid.querySelectorAll('.ax-btn-edit-role').forEach(function (btn) {
        btn.addEventListener('click', function () { openRoleDrawer(parseInt(this.dataset.editRole, 10)); });
      });
      grid.querySelectorAll('.ax-btn-del-role').forEach(function (btn) {
        btn.addEventListener('click', function () {
          const rid = parseInt(this.dataset.delRole, 10);
          const rname = this.dataset.delName;
          if (!window.confirm('Hapus Role "' + rname + '"?')) return;
          fetch(deleteRoleBase + rid + '/delete/', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCsrfToken(), 'X-Requested-With': 'XMLHttpRequest' },
          })
            .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
            .then(function (res) {
              if (res.ok && res.d.status === 'success') {
                state.data = res.d.payload;
                renderAll();
                showToast(res.d.message, false);
              } else {
                showToast(res.d.message || 'Gagal menghapus role.', true);
              }
            })
            .catch(function () { showToast('Kesalahan koneksi server.', true); });
        });
      });
    }

    function renderAll() {
      rebuildPermMap();
      renderKpis();
      renderTabs();
      renderFilters();
      renderUsers();
      renderRoles();
    }

    // --- User Drawer ---
    const uBackdrop = document.getElementById('ax-user-backdrop');
    const uPanel = document.getElementById('ax-user-panel');
    const uErr = document.getElementById('ax-user-error');

    function renderUserBranches() {
      const actor = state.data.actor;
      const container = document.getElementById('ax-uf-branches');
      const hint = document.getElementById('ax-uf-branch-hint');
      hint.textContent = actor.can_assign_all_branches ? 'Bisa pilih lebih dari 1' : 'Sesuai cabang yang Anda pegang';

      let html = '';
      if (actor.can_assign_all_branches) {
        html +=
          '<label class="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-[#FAF8F5] border border-[#E6E0D6] cursor-pointer">' +
          '<span class="flex items-center gap-2.5"><input id="ax-uf-all-branches" type="checkbox" class="w-4 h-4 accent-[#E52329]" ' + (state.draftAllBranches ? 'checked' : '') + ' />' +
          '<span class="text-xs font-bold text-[#181512]">Semua Cabang (Akses Lintas Gerai)</span></span>' +
          '<span class="px-2 py-0.5 rounded-md bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD] text-xs font-bold">Global</span></label>';
      }

      html += (state.data.branches || []).map(function (b) {
        const checked = state.draftAllBranches || state.draftBranchIds.has(b.id);
        const ownerBadge = b.ownership_type === 'mitra'
          ? 'bg-[#FFFBEB] text-[#92400E] border border-[#FDE68A]'
          : 'bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD]';
        return (
          '<label class="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-[#FAF8F5] border border-[#E6E0D6] ' + (state.draftAllBranches ? 'opacity-60' : 'cursor-pointer') + '">' +
          '<span class="flex items-center gap-2.5 min-w-0">' +
          '<input type="checkbox" data-ax-branch="' + b.id + '" class="ax-uf-branch-cb w-4 h-4 accent-[#E52329]" ' + (checked ? 'checked' : '') + ' ' + (state.draftAllBranches ? 'disabled' : '') + ' />' +
          '<span class="text-xs font-semibold text-[#181512] truncate">' + escapeHtml(b.name) + '</span>' +
          '</span>' +
          '<span class="px-2 py-0.5 rounded-md text-xs font-semibold shrink-0 ' + ownerBadge + '">' + escapeHtml(b.ownership_label) + '</span>' +
          '</label>'
        );
      }).join('');

      container.innerHTML = html;

      const allCb = document.getElementById('ax-uf-all-branches');
      if (allCb) {
        allCb.addEventListener('change', function () {
          state.draftAllBranches = this.checked;
          renderUserBranches();
        });
      }
      container.querySelectorAll('.ax-uf-branch-cb').forEach(function (cb) {
        cb.addEventListener('change', function () {
          const bid = parseInt(this.dataset.axBranch, 10);
          if (this.checked) state.draftBranchIds.add(bid);
          else state.draftBranchIds.delete(bid);
        });
      });
    }

    function renderUserPerms() {
      const container = document.getElementById('ax-uf-perms');
      const role = getRole(state.draftRoleId);
      const rolePerms = new Set(role ? role.permissions : []);
      const actor = state.data.actor;
      const ceiling = getCeilingSet();

      let hasOverride = false;
      allPermCodes().forEach(function (code) {
        if (!actor.is_master && !ceiling.has(code)) return;
        if (state.draftPerms.has(code) !== rolePerms.has(code)) hasOverride = true;
      });
      document.getElementById('ax-uf-reset-overrides').classList.toggle('hidden', !hasOverride);

      container.innerHTML = (state.data.permission_groups || []).map(function (group) {
        return (
          '<div class="space-y-1.5">' +
          '<div class="text-xs font-bold text-[#5C554E]">' + escapeHtml(group.title) + '</div>' +
          '<div class="space-y-1.5">' +
          group.perms.map(function (p) {
            const checked = state.draftPerms.has(p.code);
            const inRole = rolePerms.has(p.code);
            const blocked = !actor.is_master && !ceiling.has(p.code);

            let tag = '';
            if (blocked) {
              tag = '<span class="text-xs px-2 py-0.5 rounded-md bg-white border border-[#E6E0D6] text-[#5C554E] shrink-0">Di luar plafon izin</span>';
            } else if (checked && inRole) {
              tag = '<span class="text-xs px-2 py-0.5 rounded-md bg-[#F0F9FF] text-[#0369A1] border border-[#BAE6FD] font-semibold shrink-0">Bawaan Role</span>';
            } else if (checked && !inRole) {
              tag = '<span class="text-xs px-2 py-0.5 rounded-md bg-[#ECFDF3] text-[#166534] border border-[#BBF7D0] font-bold shrink-0">Override +</span>';
            } else if (!checked && inRole) {
              tag = '<span class="text-xs px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 border border-rose-200 font-bold shrink-0">Override -</span>';
            }

            return (
              '<label class="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-[#FAF8F5] border border-[#E6E0D6] ' + (blocked ? 'opacity-60 cursor-not-allowed' : 'cursor-pointer hover:bg-[#F3EFEA]') + '">' +
              '<span class="flex items-center gap-2.5 min-w-0">' +
              '<input type="checkbox" data-ax-perm="' + p.code + '" class="ax-uf-perm-cb w-4 h-4 accent-[#E52329] shrink-0" ' + (checked && !blocked ? 'checked' : '') + ' ' + (blocked ? 'disabled' : '') + ' />' +
              '<span class="text-xs font-semibold text-[#181512] truncate">' + escapeHtml(p.label) + '</span>' +
              '</span>' + tag + '</label>'
            );
          }).join('') +
          '</div></div>'
        );
      }).join('');

      container.querySelectorAll('.ax-uf-perm-cb').forEach(function (cb) {
        cb.addEventListener('change', function () {
          if (this.checked) state.draftPerms.add(this.dataset.axPerm);
          else state.draftPerms.delete(this.dataset.axPerm);
          renderUserPerms();
        });
      });
    }

    function openUserDrawer(userId) {
      const existing = userId ? (state.data.users || []).find(function (u) { return u.id === userId; }) : null;
      const actor = state.data.actor;
      const ceiling = getCeilingSet();

      state.editingUserId = existing ? existing.id : null;
      uErr.classList.add('hidden');

      document.getElementById('ax-user-drawer-title').textContent = existing
        ? 'Edit Pengguna: ' + existing.username
        : (actor.is_master ? 'Tambah Pengguna Baru' : 'Tambah Staf Cabang');

      const pwInput = document.getElementById('ax-uf-password');
      document.getElementById('ax-uf-pw-req').classList.toggle('hidden', Boolean(existing));
      pwInput.required = !existing;
      pwInput.value = '';
      pwInput.placeholder = existing ? 'Kosongkan jika tidak ganti sandi' : 'Masukkan kata sandi';

      const roleSel = document.getElementById('ax-uf-role');
      roleSel.innerHTML =
        '<option value="">-- Tanpa Role (Manual) --</option>' +
        (state.data.roles || []).map(function (r) {
          return '<option value="' + r.id + '">' + escapeHtml(r.name) + '</option>';
        }).join('');

      if (existing) {
        document.getElementById('ax-uf-username').value = existing.username;
        document.getElementById('ax-uf-active').checked = existing.is_active;
        state.draftRoleId = existing.role_id || null;
        state.draftAllBranches = existing.all_branches;
        state.draftBranchIds = new Set(existing.branch_ids || []);
        state.draftPerms = new Set((existing.effective_permissions || []).filter(function (c) {
          return actor.is_master || ceiling.has(c);
        }));
      } else {
        document.getElementById('ax-uf-username').value = '';
        document.getElementById('ax-uf-active').checked = true;
        const defaultRole = state.data.roles[0] || null;
        state.draftRoleId = defaultRole ? defaultRole.id : null;
        state.draftAllBranches = false;
        state.draftBranchIds = new Set(state.data.branches[0] ? [state.data.branches[0].id] : []);
        state.draftPerms = new Set((defaultRole ? defaultRole.permissions : []).filter(function (c) {
          return actor.is_master || ceiling.has(c);
        }));
      }

      roleSel.value = state.draftRoleId ? String(state.draftRoleId) : '';
      renderUserBranches();
      renderUserPerms();

      uBackdrop.classList.add('is-open');
      uPanel.classList.add('is-open');
      uPanel.setAttribute('aria-hidden', 'false');
      setTimeout(function () { document.getElementById('ax-uf-username').focus(); }, 120);
    }

    function closeUserDrawer() {
      uBackdrop.classList.remove('is-open');
      uPanel.classList.remove('is-open');
      uPanel.setAttribute('aria-hidden', 'true');
    }

    document.getElementById('ax-uf-role').addEventListener('change', function () {
      const actor = state.data.actor;
      const ceiling = getCeilingSet();
      state.draftRoleId = this.value ? parseInt(this.value, 10) : null;
      const role = getRole(state.draftRoleId);
      state.draftPerms = new Set((role ? role.permissions : []).filter(function (c) {
        return actor.is_master || ceiling.has(c);
      }));
      renderUserPerms();
    });

    document.getElementById('ax-uf-reset-overrides').addEventListener('click', function () {
      const actor = state.data.actor;
      const ceiling = getCeilingSet();
      const role = getRole(state.draftRoleId);
      state.draftPerms = new Set((role ? role.permissions : []).filter(function (c) {
        return actor.is_master || ceiling.has(c);
      }));
      renderUserPerms();
      showToast('Izin dikembalikan ke bawaan Role.', false);
    });

    document.getElementById('ax-user-form').addEventListener('submit', function (e) {
      e.preventDefault();
      uErr.classList.add('hidden');
      const btn = document.getElementById('ax-submit-user-btn');
      btn.disabled = true;
      btn.textContent = 'Menyimpan...';

      const payload = {
        id: state.editingUserId,
        username: document.getElementById('ax-uf-username').value.trim(),
        password: document.getElementById('ax-uf-password').value,
        is_active: document.getElementById('ax-uf-active').checked,
        role_id: state.draftRoleId,
        all_branches: state.draftAllBranches,
        branch_ids: state.draftAllBranches ? [] : Array.from(state.draftBranchIds),
        effective_permissions: Array.from(state.draftPerms),
      };

      fetch(saveUserUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrfToken(),
          'X-Requested-With': 'XMLHttpRequest',
        },
        body: JSON.stringify(payload),
      })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          btn.disabled = false;
          btn.textContent = 'Simpan Pengguna';
          if (res.ok && res.d.status === 'success') {
            state.data = res.d.payload;
            closeUserDrawer();
            renderAll();
            showToast(res.d.message, false);
          } else {
            uErr.textContent = res.d.message || 'Gagal menyimpan pengguna.';
            uErr.classList.remove('hidden');
          }
        })
        .catch(function () {
          btn.disabled = false;
          btn.textContent = 'Simpan Pengguna';
          uErr.textContent = 'Kesalahan koneksi server.';
          uErr.classList.remove('hidden');
        });
    });

    // --- Role Drawer ---
    const rBackdrop = document.getElementById('ax-role-backdrop');
    const rPanel = document.getElementById('ax-role-panel');
    const rErr = document.getElementById('ax-role-error');

    function renderRolePerms() {
      const container = document.getElementById('ax-rf-perms');
      container.innerHTML = (state.data.permission_groups || []).map(function (group) {
        return (
          '<div class="space-y-1.5">' +
          '<div class="text-xs font-bold text-[#5C554E]">' + escapeHtml(group.title) + '</div>' +
          '<div class="space-y-1.5">' +
          group.perms.map(function (p) {
            return (
              '<label class="flex items-center gap-2.5 p-2.5 rounded-xl bg-[#FAF8F5] border border-[#E6E0D6] cursor-pointer hover:bg-[#F3EFEA]">' +
              '<input type="checkbox" data-ax-rperm="' + p.code + '" class="ax-rf-perm-cb w-4 h-4 accent-[#E52329] shrink-0" ' + (state.draftRolePerms.has(p.code) ? 'checked' : '') + ' />' +
              '<span class="text-xs font-semibold text-[#181512]">' + escapeHtml(p.label) + '</span>' +
              '</label>'
            );
          }).join('') +
          '</div></div>'
        );
      }).join('');

      container.querySelectorAll('.ax-rf-perm-cb').forEach(function (cb) {
        cb.addEventListener('change', function () {
          if (this.checked) state.draftRolePerms.add(this.dataset.axRperm);
          else state.draftRolePerms.delete(this.dataset.axRperm);
        });
      });
    }

    function openRoleDrawer(roleId) {
      const existing = roleId ? getRole(roleId) : null;
      state.editingRoleId = existing ? existing.id : null;
      rErr.classList.add('hidden');
      document.getElementById('ax-role-drawer-title').textContent = existing ? 'Edit Role: ' + existing.name : 'Tambah Role Baru';
      document.getElementById('ax-rf-name').value = existing ? existing.name : '';
      document.getElementById('ax-rf-desc').value = existing ? (existing.description || '') : '';
      state.draftRolePerms = new Set(existing ? existing.permissions : ['pos_intake', 'attendance_h1']);
      renderRolePerms();

      rBackdrop.classList.add('is-open');
      rPanel.classList.add('is-open');
      rPanel.setAttribute('aria-hidden', 'false');
      setTimeout(function () { document.getElementById('ax-rf-name').focus(); }, 120);
    }

    function closeRoleDrawer() {
      rBackdrop.classList.remove('is-open');
      rPanel.classList.remove('is-open');
      rPanel.setAttribute('aria-hidden', 'true');
    }

    document.getElementById('ax-role-form').addEventListener('submit', function (e) {
      e.preventDefault();
      rErr.classList.add('hidden');
      const btn = document.getElementById('ax-submit-role-btn');
      btn.disabled = true;
      btn.textContent = 'Menyimpan...';

      const payload = {
        id: state.editingRoleId,
        name: document.getElementById('ax-rf-name').value.trim(),
        description: document.getElementById('ax-rf-desc').value.trim(),
        permissions: Array.from(state.draftRolePerms),
      };

      fetch(saveRoleUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrfToken(),
          'X-Requested-With': 'XMLHttpRequest',
        },
        body: JSON.stringify(payload),
      })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          btn.disabled = false;
          btn.textContent = 'Simpan Role';
          if (res.ok && res.d.status === 'success') {
            state.data = res.d.payload;
            closeRoleDrawer();
            renderAll();
            showToast(res.d.message, false);
          } else {
            rErr.textContent = res.d.message || 'Gagal menyimpan role.';
            rErr.classList.remove('hidden');
          }
        })
        .catch(function () {
          btn.disabled = false;
          btn.textContent = 'Simpan Role';
          rErr.textContent = 'Kesalahan koneksi server.';
          rErr.classList.remove('hidden');
        });
    });

    // Global wiring
    document.getElementById('ax-tab-users').addEventListener('click', function () { state.tab = 'users'; renderTabs(); });
    document.getElementById('ax-tab-roles').addEventListener('click', function () { state.tab = 'roles'; renderTabs(); });
    document.getElementById('ax-primary-cta').addEventListener('click', function () {
      if (state.tab === 'roles') openRoleDrawer(null);
      else openUserDrawer(null);
    });
    document.getElementById('ax-user-search').addEventListener('input', function () {
      state.search = this.value;
      renderUsers();
    });
    document.getElementById('ax-filter-role').addEventListener('change', function () {
      state.filterRole = this.value;
      renderUsers();
    });
    document.getElementById('ax-filter-branch').addEventListener('change', function () {
      state.filterBranch = this.value;
      renderUsers();
    });

    ['ax-close-user-drawer', 'ax-cancel-user-drawer'].forEach(function (id) {
      document.getElementById(id).addEventListener('click', closeUserDrawer);
    });
    uBackdrop.addEventListener('click', closeUserDrawer);

    ['ax-close-role-drawer', 'ax-cancel-role-drawer'].forEach(function (id) {
      document.getElementById(id).addEventListener('click', closeRoleDrawer);
    });
    rBackdrop.addEventListener('click', closeRoleDrawer);

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        if (uPanel.classList.contains('is-open')) closeUserDrawer();
        if (rPanel.classList.contains('is-open')) closeRoleDrawer();
      }
    });

    renderAll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAccessManagement);
  } else {
    initAccessManagement();
  }
})();
