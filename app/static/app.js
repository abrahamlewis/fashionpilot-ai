/* FashionPilot AI — 7-Page Merchant Workspace Client */

const state = {
  me: null,
  currentPage: 'dashboard',
  products: [],
  dashboard: null,
  brandProfile: null,
  calendarPosts: [],
  libraryPosts: [],
  analytics: null,
  studioResults: null,
  studioPrefillProductId: '',
  studioEditIndex: null,
};

const STATUS_META = {
  draft: { label: '草稿', cls: 'bg-stone-100 text-stone-700' },
  pending_review: { label: '待审核', cls: 'bg-amber-100 text-amber-800' },
  approved: { label: '已批准', cls: 'bg-emerald-100 text-emerald-800' },
  scheduled: { label: '待发布', cls: 'bg-sky-100 text-sky-800' },
  published: { label: '已发布', cls: 'bg-purple-100 text-purple-800' },
};

const PRODUCT_STATUS_META = {
  new: { label: '新品', cls: 'bg-rose-100 text-rose-800' },
  hot: { label: '热卖', cls: 'bg-amber-100 text-amber-800' },
  promo: { label: '促销', cls: 'bg-emerald-100 text-emerald-800' },
  archived: { label: '下架', cls: 'bg-stone-200 text-stone-600' },
  active: { label: '在售', cls: 'bg-sky-100 text-sky-800' },
};

function esc(val) {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function showToast(msg, type = 'info') {
  const container = document.getElementById('toast-container');
  const el = document.createElement('div');
  const colors = type === 'error'
    ? 'bg-rose-600 text-white'
    : type === 'success'
      ? 'bg-emerald-700 text-white'
      : 'bg-stone-900 text-white';
  el.className = `${colors} px-4 py-2.5 rounded-xl shadow-lg text-xs font-medium fade-in`;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function api(url, opts = {}) {
  const isForm = opts.body instanceof FormData;
  const headers = isForm ? (opts.headers || {}) : { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  const res = await fetch(url, { credentials: 'include', ...opts, headers });
  let data = {};
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) {
    if (res.status === 401 && !url.startsWith('/api/auth/')) {
      showAuthView();
    }
    throw new Error(data.detail || `请求失败 (${res.status})`);
  }
  return data;
}

function openModal(html) {
  document.getElementById('modal-box').innerHTML = html;
  document.getElementById('modal-root').classList.remove('hidden');
}

function closeModal() {
  document.getElementById('modal-root').classList.add('hidden');
  document.getElementById('modal-box').innerHTML = '';
}

document.getElementById('modal-root').addEventListener('click', (e) => {
  if (e.target.id === 'modal-root') closeModal();
});

function toggleMobileSidebar() {
  const sb = document.getElementById('sidebar');
  sb.classList.toggle('hidden');
  sb.classList.toggle('fixed');
  sb.classList.toggle('inset-y-0');
  sb.classList.toggle('left-0');
  sb.classList.toggle('w-64');
  sb.classList.toggle('flex');
  sb.classList.toggle('flex-col');
}

/* ---------- Auth ---------- */

function switchAuthTab(tab) {
  const loginForm = document.getElementById('login-form');
  const regForm = document.getElementById('register-form');
  const loginBtn = document.getElementById('tab-login-btn');
  const regBtn = document.getElementById('tab-register-btn');
  if (tab === 'login') {
    loginForm.classList.remove('hidden');
    regForm.classList.add('hidden');
    loginBtn.className = 'pb-3 px-4 text-sm font-semibold border-b-2 border-brand-600 text-brand-600';
    regBtn.className = 'pb-3 px-4 text-sm font-semibold border-b-2 border-transparent text-stone-500';
  } else {
    loginForm.classList.add('hidden');
    regForm.classList.remove('hidden');
    regBtn.className = 'pb-3 px-4 text-sm font-semibold border-b-2 border-brand-600 text-brand-600';
    loginBtn.className = 'pb-3 px-4 text-sm font-semibold border-b-2 border-transparent text-stone-500';
  }
}

function showAuthView() {
  state.me = null;
  document.getElementById('auth-view').classList.remove('hidden');
  document.getElementById('app-shell').classList.add('hidden');
}

function showAppShell() {
  document.getElementById('auth-view').classList.add('hidden');
  document.getElementById('app-shell').classList.remove('hidden');
  document.getElementById('sidebar-store-name').textContent = state.me.tenant.name;
  document.getElementById('mobile-store-name').textContent = state.me.tenant.name;
  document.getElementById('sidebar-user-email').textContent = state.me.user.email;
  const caps = state.me.capabilities || {};
  document.getElementById('runtime-badges').innerHTML = `
    <div class="truncate" title="${esc(caps.database_hint || '')}">🗄️ ${esc(caps.database || '')}</div>
    ${caps.database_is_postgres === false && caps.database_hint ? `<div class="text-[10px] text-amber-700 leading-snug">${esc(caps.database_hint)}</div>` : ''}
    <div class="truncate">🔐 ${esc(caps.auth || '')}</div>
    <div class="truncate">🤖 ${esc(caps.ai || '')}</div>
  `;
}

async function handleLogin(e) {
  e.preventDefault();
  try {
    await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        email: document.getElementById('login-email').value,
        password: document.getElementById('login-password').value,
      }),
    });
    await bootstrapSession();
    showToast('欢迎回来！', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function handleRegister(e) {
  e.preventDefault();
  try {
    await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        store_name: document.getElementById('reg-store').value,
        location: document.getElementById('reg-location').value,
        display_name: document.getElementById('reg-name').value,
        industry: document.getElementById('reg-industry').value,
        email: document.getElementById('reg-email').value,
        password: document.getElementById('reg-password').value,
      }),
    });
    await bootstrapSession();
    showToast('店铺注册成功！先去添加您的第一件商品吧。', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function handleDemoLogin() {
  try {
    await api('/api/auth/demo-login', { method: 'POST' });
    await bootstrapSession();
    showToast('已进入 Luna Fashion 演示店铺', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function handleLogout() {
  await api('/api/auth/logout', { method: 'POST' });
  showAuthView();
}

async function bootstrapSession() {
  try {
    state.me = await api('/api/auth/me');
    showAppShell();
    await navigateTo('dashboard');
  } catch (_) {
    showAuthView();
  }
}

/* ---------- Navigation ---------- */

async function navigateTo(page, opts = {}) {
  state.currentPage = page;
  if (opts.productId) state.studioPrefillProductId = opts.productId;

  document.querySelectorAll('.nav-btn').forEach((btn) => {
    const active = btn.dataset.page === page;
    btn.className = active
      ? 'nav-btn w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold text-left bg-stone-900 text-white shadow-xs transition'
      : 'nav-btn w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium text-left text-stone-600 hover:bg-stone-100 transition';
  });

  const sb = document.getElementById('sidebar');
  if (!sb.classList.contains('hidden') && window.innerWidth < 768) {
    toggleMobileSidebar();
  }

  const container = document.getElementById('page-content');
  container.innerHTML = '<div class="py-16 text-center text-sm text-stone-400">正在加载页面数据...</div>';

  try {
    if (page === 'dashboard') await renderDashboard();
    else if (page === 'products') await renderProducts();
    else if (page === 'studio') await renderStudio();
    else if (page === 'weekly') await renderWeeklyPlan();
    else if (page === 'brand') await renderBrandProfile();
    else if (page === 'library') await renderLibrary();
    else if (page === 'analytics') await renderAnalytics();
  } catch (err) {
    container.innerHTML = `<div class="p-6 bg-rose-50 text-rose-700 rounded-2xl text-sm">${esc(err.message)}</div>`;
  }
}

/* ---------- Page 1: Dashboard ---------- */

async function renderDashboard() {
  const data = await api('/api/dashboard');
  state.dashboard = data;
  const k = data.kpis;
  const schedule = data.weekly_schedule || [];

  const rowsHtml = schedule.length
    ? schedule.map((item) => {
        const sm = STATUS_META[item.status] || STATUS_META.draft;
        const dt = item.scheduled_at ? new Date(item.scheduled_at) : null;
        const dayStr = dt ? dt.toLocaleDateString('zh-CN', { weekday: 'short', month: 'numeric', day: 'numeric' }) : '未排期';
        return `
          <tr class="border-b border-stone-100 hover:bg-stone-50/70">
            <td class="py-3 px-4 text-xs text-stone-500 whitespace-nowrap">${esc(dayStr)}</td>
            <td class="py-3 px-4 text-sm font-medium text-stone-800">${esc(item.title || item.theme)}</td>
            <td class="py-3 px-4 text-xs text-stone-500">${esc(item.product_name || '-')}</td>
            <td class="py-3 px-4 text-xs font-medium">${esc(item.platform)}</td>
            <td class="py-3 px-4"><span class="px-2.5 py-1 rounded-full text-[11px] font-semibold ${sm.cls}">${sm.label}</span></td>
          </tr>
        `;
      }).join('')
    : `<tr><td colspan="5" class="py-8 text-center text-sm text-stone-400">本周还没有排期内容，点击上方按钮或前往「AI 一周营销计划」一键生成！</td></tr>`;

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in space-y-6">
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 bg-white p-6 rounded-2xl border border-stone-200/80 shadow-xs">
        <div>
          <p class="text-xs uppercase tracking-wider text-brand-600 font-semibold">今日工作概览</p>
          <h2 class="text-2xl font-bold text-stone-900 mt-1">欢迎回来，${esc(state.me.tenant.name)}</h2>
          <p class="text-sm text-stone-500 mt-1">每次进来看清这周要发什么、哪几篇待审核，点击右侧按钮立即出稿。</p>
        </div>
        <button onclick="navigateTo('studio')"
          class="px-6 py-3.5 rounded-2xl bg-brand-600 hover:bg-brand-700 text-white font-semibold text-sm shadow-lg shadow-brand-600/25 transition shrink-0 flex items-center justify-center gap-2">
          <span class="text-lg leading-none">+</span>
          <span>AI 创建营销内容</span>
        </button>
      </div>

      ${k.products_count === 0 ? `
        <div class="bg-amber-50 border border-amber-200 rounded-2xl p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div class="text-sm text-amber-900">
            <strong>新店起步提示：</strong> 您还没有录入商品资料。先上传 1 件商品照片与价格，AI 就能写出贴合您店铺的文案。
          </div>
          <button onclick="navigateTo('products')" class="px-4 py-2 rounded-xl bg-amber-900 text-white text-xs font-semibold shrink-0">去添加商品</button>
        </div>
      ` : ''}

      <div class="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">本周内容</div>
          <div class="text-2xl font-bold text-stone-900 mt-2">已完成 ${k.weekly_completed}/${k.weekly_target} 篇</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">待审核</div>
          <div class="text-2xl font-bold text-amber-600 mt-2">${k.pending_review} 篇</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">待发布</div>
          <div class="text-2xl font-bold text-sky-600 mt-2">${k.to_publish} 篇</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">商品素材</div>
          <div class="text-2xl font-bold text-stone-900 mt-2">已有 ${k.products_count} 件商品</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80 col-span-2 lg:col-span-1">
          <div class="text-xs text-stone-500">本月营销</div>
          <div class="text-2xl font-bold text-brand-600 mt-2">已创建 ${k.monthly_created} 篇</div>
        </div>
      </div>

      <div class="bg-white rounded-2xl border border-stone-200/80 overflow-hidden">
        <div class="px-6 py-4 border-b border-stone-100 flex items-center justify-between">
          <h3 class="font-semibold text-stone-900">本周发布计划</h3>
          <button onclick="navigateTo('weekly')" class="text-xs font-semibold text-brand-600 hover:underline">查看完整周计划 →</button>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-left border-collapse">
            <thead>
              <tr class="bg-stone-50 text-[11px] uppercase text-stone-500 border-b border-stone-100">
                <th class="py-2.5 px-4">日期</th>
                <th class="py-2.5 px-4">内容主题</th>
                <th class="py-2.5 px-4">关联商品</th>
                <th class="py-2.5 px-4">平台</th>
                <th class="py-2.5 px-4">状态</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

/* ---------- Page 2: Products ---------- */

async function renderProducts(filterStatus = 'all', searchText = '') {
  const res = await api('/api/products');
  state.products = res.items || [];

  const filtered = state.products.filter((p) => {
    if (filterStatus !== 'all' && p.status !== filterStatus) return false;
    if (searchText && !`${p.name} ${p.category} ${p.material}`.toLowerCase().includes(searchText.toLowerCase())) return false;
    return true;
  });

  const cardsHtml = filtered.length
    ? filtered.map((p) => {
        const sm = PRODUCT_STATUS_META[p.status] || PRODUCT_STATUS_META.active;
        const img = p.image_url || 'https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=640&q=80';
        return `
          <div onclick="openProductDetail('${esc(p.id)}')" class="bg-white rounded-2xl border border-stone-200/80 overflow-hidden hover:shadow-md transition cursor-pointer flex flex-col">
            <div class="aspect-[4/3] bg-stone-100 relative overflow-hidden">
              <img src="${esc(img)}" alt="${esc(p.name)}" class="w-full h-full object-cover" />
              <span class="absolute top-3 left-3 px-2.5 py-1 rounded-full text-[11px] font-semibold ${sm.cls}">${sm.label}</span>
            </div>
            <div class="p-4 flex-1 flex flex-col justify-between space-y-2">
              <div>
                <div class="text-[11px] text-stone-400">${esc(p.category)}</div>
                <h4 class="font-semibold text-stone-900 truncate">${esc(p.name)}</h4>
              </div>
              <div class="text-xs text-stone-500 space-y-1">
                <div>颜色：${esc((p.colors || []).join(' / ') || '标准色')} · 尺码：${esc((p.sizes || []).join(' / ') || '均码')}</div>
                <div>材质：${esc(p.material || '待补充')}</div>
              </div>
              <div class="pt-2 border-t border-stone-100 flex items-center justify-between">
                <span class="font-bold text-stone-900">${esc(p.currency)} ${Number(p.price).toFixed(2)}</span>
                <span class="text-xs text-brand-600 font-medium">查看详情 →</span>
              </div>
            </div>
          </div>
        `;
      }).join('')
    : `<div class="col-span-full py-16 text-center bg-white rounded-2xl border border-dashed border-stone-300 text-sm text-stone-400">暂无符合条件的商品，点击右上角「+ 新增商品」录入第一件服装资料。</div>`;

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in space-y-6">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 class="text-2xl font-bold text-stone-900">商品素材库 Products</h2>
          <p class="text-sm text-stone-500 mt-1">这里为 AI 提供真实可靠的商品资料（名称、售价、颜色、尺码、材质与特色），无需做成复杂进销存。</p>
        </div>
        <button onclick="openProductForm()" class="px-5 py-2.5 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-sm font-semibold shrink-0">
          + 新增商品
        </button>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        ${['all', 'new', 'hot', 'promo', 'archived'].map((st) => {
          const label = st === 'all' ? '全部' : PRODUCT_STATUS_META[st].label;
          const active = filterStatus === st;
          return `<button onclick="renderProducts('${st}', document.getElementById('prod-search')?.value || '')" class="px-3.5 py-1.5 rounded-full text-xs font-medium ${active ? 'bg-stone-900 text-white' : 'bg-white border border-stone-200 text-stone-600 hover:bg-stone-50'}">${label}</button>`;
        }).join('')}
        <input id="prod-search" value="${esc(searchText)}" oninput="renderProducts('${filterStatus}', this.value)"
          placeholder="搜索商品名称、类别或材质..." class="ml-auto px-3.5 py-1.5 rounded-xl border border-stone-300 text-xs bg-white w-full sm:w-64" />
      </div>

      <div class="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">${cardsHtml}</div>
    </div>
  `;
}

function openProductDetail(productId) {
  const p = state.products.find((x) => x.id === productId);
  if (!p) return;
  const sm = PRODUCT_STATUS_META[p.status] || PRODUCT_STATUS_META.active;
  const variantsHtml = (p.variants || []).length
    ? p.variants.map((v) => `<span class="px-2.5 py-1 rounded-lg bg-stone-100 text-xs">${esc(v.color)} / ${esc(v.size)} (SKU: ${esc(v.sku || '-')})</span>`).join('')
    : '<span class="text-xs text-stone-400">未设置颜色尺码变体</span>';

  openModal(`
    <div class="space-y-4">
      <div class="flex items-start justify-between gap-4">
        <div>
          <span class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${sm.cls}">${sm.label}</span>
          <h3 class="text-xl font-bold text-stone-900 mt-1">${esc(p.name)}</h3>
          <p class="text-xs text-stone-500">${esc(p.category)} · ${esc(p.currency)} ${Number(p.price).toFixed(2)}</p>
        </div>
        <button onclick="closeModal()" class="text-stone-400 hover:text-stone-700 text-lg">✕</button>
      </div>
      ${p.image_url ? `<img src="${esc(p.image_url)}" class="w-full h-64 object-cover rounded-xl bg-stone-100" />` : ''}
      <div class="grid sm:grid-cols-2 gap-3 text-sm bg-stone-50 p-4 rounded-xl">
        <div><span class="text-stone-400 text-xs block">材质</span>${esc(p.material || '未填写')}</div>
        <div><span class="text-stone-400 text-xs block">商品特点</span>${esc((p.product_features || []).join(' · ') || '无')}</div>
        <div class="sm:col-span-2"><span class="text-stone-400 text-xs block">简介</span>${esc(p.description || '无')}</div>
        <div class="sm:col-span-2"><span class="text-stone-400 text-xs block mb-1">颜色与尺码</span><div class="flex flex-wrap gap-1.5">${variantsHtml}</div></div>
      </div>
      <div class="flex flex-wrap justify-between gap-2 pt-2">
        <button onclick="deleteProduct('${esc(p.id)}')" class="px-4 py-2 rounded-xl border border-rose-200 text-rose-600 text-xs font-semibold hover:bg-rose-50">删除商品</button>
        <div class="flex gap-2">
          <button onclick="openProductForm('${esc(p.id)}')" class="px-4 py-2 rounded-xl border border-stone-300 text-xs font-semibold hover:bg-stone-50">编辑资料</button>
          <button onclick="closeModal(); navigateTo('studio', { productId: '${esc(p.id)}' })" class="px-4 py-2 rounded-xl bg-brand-600 text-white text-xs font-semibold hover:bg-brand-700">✨ 用此商品生成 AI 文案</button>
        </div>
      </div>
    </div>
  `);
}

function openProductForm(productId = null) {
  const p = productId ? state.products.find((x) => x.id === productId) : null;
  openModal(`
    <form onsubmit="submitProductForm(event, '${esc(productId || '')}')" class="space-y-4">
      <div class="flex items-center justify-between">
        <h3 class="text-lg font-bold">${p ? '编辑商品资料' : '新增商品素材'}</h3>
        <button type="button" onclick="closeModal()" class="text-stone-400 hover:text-stone-700">✕</button>
      </div>

      <div class="bg-stone-50 p-3.5 rounded-xl border border-stone-200 space-y-2">
        <label class="block text-xs font-semibold text-stone-700">上传商品照片（可选：支持 AI 识图自动填表）</label>
        <div class="flex flex-wrap items-center gap-2">
          <input id="pf-file" type="file" accept="image/*" class="text-xs" />
          <button type="button" onclick="uploadAndAnalyzeProductImage()" class="px-3 py-1.5 rounded-lg bg-stone-900 text-white text-xs font-medium">上传并 AI 识图</button>
        </div>
        <input id="pf-image-url" type="text" value="${esc(p?.image_url || '')}" placeholder="或直接粘贴图片 URL"
          class="w-full px-3 py-2 rounded-lg border border-stone-300 text-xs bg-white" />
      </div>

      <div class="grid sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">商品名称 *</label>
          <input id="pf-name" required value="${esc(p?.name || '')}" placeholder="例如：Summer Floral Dress" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">类别</label>
          <input id="pf-category" value="${esc(p?.category || "Women's Dress")}" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">售价</label>
          <div class="flex gap-2">
            <input id="pf-currency" value="${esc(p?.currency || 'SGD')}" class="w-20 px-2.5 py-2 rounded-xl border border-stone-300 text-sm" />
            <input id="pf-price" type="number" step="0.01" value="${esc(p?.price ?? '59.90')}" class="flex-1 px-3 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
        </div>
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">状态</label>
          <select id="pf-status" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm bg-white">
            <option value="new" ${p?.status === 'new' ? 'selected' : ''}>新品</option>
            <option value="hot" ${p?.status === 'hot' ? 'selected' : ''}>热卖</option>
            <option value="promo" ${p?.status === 'promo' ? 'selected' : ''}>促销</option>
            <option value="archived" ${p?.status === 'archived' ? 'selected' : ''}>下架</option>
          </select>
        </div>
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">颜色（用 / 或逗号分隔）</label>
          <input id="pf-colors" value="${esc((p?.colors || ['Pink', 'Blue']).join(', '))}" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">尺码（用 / 或逗号分隔）</label>
          <input id="pf-sizes" value="${esc((p?.sizes || ['S', 'M', 'L']).join(', '))}" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
      </div>

      <div>
        <label class="block text-xs font-medium text-stone-600 mb-1">真实材质（AI 将严格遵守此字段）</label>
        <input id="pf-material" value="${esc(p?.material || '')}" placeholder="例如：Cotton Blend" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
      </div>
      <div>
        <label class="block text-xs font-medium text-stone-600 mb-1">商品特色（逗号分隔）</label>
        <input id="pf-features" value="${esc((p?.product_features || []).join(', '))}" placeholder="适合日常穿着, 轻盈舒适, 适合夏季搭配" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
      </div>
      <div>
        <label class="block text-xs font-medium text-stone-600 mb-1">补充说明</label>
        <textarea id="pf-desc" rows="2" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm">${esc(p?.description || '')}</textarea>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="closeModal()" class="px-4 py-2 rounded-xl border border-stone-300 text-xs font-semibold">取消</button>
        <button type="submit" class="px-5 py-2 rounded-xl bg-brand-600 text-white text-xs font-semibold">保存商品</button>
      </div>
    </form>
  `);
}

async function uploadAndAnalyzeProductImage() {
  const fileInput = document.getElementById('pf-file');
  const file = fileInput?.files?.[0];
  if (!file) return showToast('请先选择一张本地图片', 'error');

  try {
    showToast('正在上传并识别图片...');
    const fd1 = new FormData();
    fd1.append('file', file);
    const up = await api('/api/assets/upload', { method: 'POST', body: fd1 });
    document.getElementById('pf-image-url').value = up.url;

    const fd2 = new FormData();
    fd2.append('file', file);
    const aiRes = await api('/api/ai/analyze-product', { method: 'POST', body: fd2 });
    if (aiRes.suggested_name && !document.getElementById('pf-name').value) {
      document.getElementById('pf-name').value = aiRes.suggested_name;
    }
    if (aiRes.category) document.getElementById('pf-category').value = aiRes.category;
    if (aiRes.colors?.length) document.getElementById('pf-colors').value = aiRes.colors.join(', ');
    if (aiRes.features?.length) document.getElementById('pf-features').value = aiRes.features.join(', ');
    if (aiRes.description) document.getElementById('pf-desc').value = aiRes.description;
    showToast('图片上传并识别完成！请核对细节', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function submitProductForm(e, productId) {
  e.preventDefault();
  const colors = document.getElementById('pf-colors').value.split(/[,/，]/).map((s) => s.trim()).filter(Boolean);
  const sizes = document.getElementById('pf-sizes').value.split(/[,/，]/).map((s) => s.trim()).filter(Boolean);
  const variants = [];
  for (const c of (colors.length ? colors : ['Standard'])) {
    for (const s of (sizes.length ? sizes : ['Free'])) {
      variants.push({ color: c, size: s, stock_quantity: 10 });
    }
  }
  const payload = {
    name: document.getElementById('pf-name').value,
    category: document.getElementById('pf-category').value,
    currency: document.getElementById('pf-currency').value,
    price: parseFloat(document.getElementById('pf-price').value || '0'),
    status: document.getElementById('pf-status').value,
    material: document.getElementById('pf-material').value,
    description: document.getElementById('pf-desc').value,
    image_url: document.getElementById('pf-image-url').value,
    product_features: document.getElementById('pf-features').value.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
    variants,
  };
  try {
    if (productId) {
      await api(`/api/products/${productId}`, { method: 'PATCH', body: JSON.stringify(payload) });
      showToast('商品已更新', 'success');
    } else {
      await api('/api/products', { method: 'POST', body: JSON.stringify(payload) });
      showToast('商品已添加至素材库', 'success');
    }
    closeModal();
    await renderProducts();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteProduct(productId) {
  if (!confirm('确认删除这件商品吗？')) return;
  try {
    await api(`/api/products/${productId}`, { method: 'DELETE' });
    closeModal();
    showToast('已删除商品', 'success');
    await renderProducts();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

/* ---------- Page 3: Content Studio ---------- */

async function renderStudio() {
  const res = await api('/api/products');
  state.products = res.items || [];
  const selectedProdId = state.studioPrefillProductId || (state.products[0]?.id || '');

  const prodOptions = state.products.map(
    (p) => `<option value="${esc(p.id)}" ${p.id === selectedProdId ? 'selected' : ''}>${esc(p.name)} (${esc(p.currency)} ${Number(p.price).toFixed(2)})</option>`
  ).join('');

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in space-y-6">
      <div>
        <h2 class="text-2xl font-bold text-stone-900">AI 内容创作中心 Content Studio</h2>
        <p class="text-sm text-stone-500 mt-1">自动读取您的品牌档案与真实商品参数，一次生成 3 个不同风格的版本供您挑选。</p>
      </div>

      <div class="grid lg:grid-cols-12 gap-6 items-start">
        <!-- Left Config Form -->
        <form onsubmit="handleStudioGenerate(event)" class="lg:col-span-5 bg-white p-6 rounded-2xl border border-stone-200/80 space-y-4">
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">1. 选择商品素材</label>
            <select id="st-product" class="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 text-sm bg-white">
              <option value="">不绑定具体商品（店铺主题营销）</option>
              ${prodOptions}
            </select>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-semibold text-stone-700 mb-1">2. 目标平台</label>
              <select id="st-platform" class="w-full px-3 py-2.5 rounded-xl border border-stone-300 text-sm bg-white">
                <option value="Instagram">Instagram</option>
                <option value="Facebook">Facebook</option>
                <option value="小红书">小红书</option>
                <option value="TikTok">TikTok (30s 视频脚本)</option>
              </select>
            </div>
            <div>
              <label class="block text-xs font-semibold text-stone-700 mb-1">3. 内容语言</label>
              <select id="st-language" class="w-full px-3 py-2.5 rounded-xl border border-stone-300 text-sm bg-white">
                <option value="en">English</option>
                <option value="zh-CN">简体中文</option>
                <option value="bilingual">中英双语 (SG 常用)</option>
              </select>
            </div>
          </div>
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">4. 营销目标</label>
            <select id="st-objective" class="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 text-sm bg-white">
              <option value="new_arrival">新品上市（强调新品与卖点）</option>
              <option value="engagement">增加互动（穿搭建议与提问）</option>
              <option value="sales">促进销售（引导咨询下单）</option>
              <option value="branding">品牌建设（店铺故事与审美）</option>
              <option value="clearance">清理库存（组合搭配建议）</option>
            </select>
          </div>
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">5. 内容风格</label>
            <select id="st-style" class="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 text-sm bg-white">
              <option value="自然优雅">自然优雅（默认品牌语调）</option>
              <option value="亲切日常">亲切日常（像店主和朋友聊天）</option>
              <option value="干货穿搭">穿搭干货（一衣多穿技巧）</option>
              <option value="轻快种草">轻快种草（短句直给亮点）</option>
            </select>
          </div>
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">6. 补充要求（可选）</label>
            <textarea id="st-notes" rows="2" placeholder="例如：适合周末去乌节路逛街穿、周五晚上 7 点发..."
              class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm"></textarea>
          </div>
          <button id="st-submit-btn" type="submit" class="w-full py-3 rounded-xl bg-brand-600 hover:bg-brand-700 text-white font-semibold text-sm transition">
            ✨ 生成 3 个风格版本
          </button>
        </form>

        <!-- Right Output Versions -->
        <div id="studio-output" class="lg:col-span-7 space-y-4">
          ${renderStudioVersionsHtml()}
        </div>
      </div>
    </div>
  `;
}

async function handleStudioGenerate(e) {
  if (e) e.preventDefault();
  const btn = document.getElementById('st-submit-btn');
  btn.disabled = true;
  btn.textContent = 'AI 正在结合品牌档案创作 3 个版本...';
  try {
    const payload = {
      product_id: document.getElementById('st-product').value || null,
      platform: document.getElementById('st-platform').value,
      language: document.getElementById('st-language').value,
      objective: document.getElementById('st-objective').value,
      style: document.getElementById('st-style').value,
      extra_notes: document.getElementById('st-notes').value,
    };
    const res = await api('/api/ai/generate-content', { method: 'POST', body: JSON.stringify(payload) });
    state.studioResults = { ...res, request: payload };
    document.getElementById('studio-output').innerHTML = renderStudioVersionsHtml();
    showToast(`已生成 3 个版本（引擎：${res.model}）`, 'success');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '✨ 重新生成 3 个版本';
  }
}

function renderStudioVersionsHtml() {
  if (!state.studioResults) {
    return `
      <div class="bg-white rounded-2xl border border-dashed border-stone-300 p-12 text-center text-stone-400 text-sm">
        在左侧选好商品与平台，点击「生成 3 个风格版本」，右侧将即时输出文案、标签、行动号召与 TikTok 视频脚本。
      </div>
    `;
  }
  const { versions, request, provider } = state.studioResults;
  return `
    <div class="flex items-center justify-between px-1">
      <span class="text-xs font-semibold text-stone-500">
        共生成 ${versions.length} 个版本 · 引擎：${provider === 'gemini' ? 'Google Gemini Live' : '智能模板预览（配置 GEMINI_API_KEY 即切换 Gemini）'}
      </span>
      <button onclick="handleStudioGenerate(null)" class="text-xs font-semibold text-brand-600 hover:underline">↻ 换一批角度</button>
    </div>
    ${versions.map((v, idx) => `
      <div class="bg-white rounded-2xl border border-stone-200/80 p-5 space-y-3 shadow-xs">
        <div class="flex items-center justify-between gap-2">
          <span class="px-2.5 py-1 rounded-full bg-brand-50 text-brand-700 text-xs font-semibold">${esc(v.version_label || `版本 ${idx + 1}`)}</span>
          <span class="text-[11px] text-emerald-700 bg-emerald-50 px-2.5 py-0.5 rounded-full">✓ ${esc(v.fact_check_note || '已核对真实商品信息')}</span>
        </div>
        <div>
          <div class="text-xs text-stone-400 mb-0.5">标题</div>
          <input id="ver-head-${idx}" value="${esc(v.headline)}" class="w-full px-3 py-1.5 rounded-lg border border-stone-200 text-sm font-semibold" />
        </div>
        <div>
          <div class="text-xs text-stone-400 mb-0.5">${request.platform} 文案</div>
          <textarea id="ver-cap-${idx}" rows="4" class="w-full px-3 py-2 rounded-lg border border-stone-200 text-sm leading-relaxed">${esc(v.caption)}</textarea>
        </div>
        ${v.tiktok_script ? `
          <details class="bg-stone-50 rounded-xl p-3 text-xs text-stone-600">
            <summary class="font-semibold cursor-pointer">🎬 查看配套 30 秒短视频分镜脚本</summary>
            <div class="mt-2 space-y-1">
              <div><strong>0-5s Hook：</strong>${esc(v.tiktok_script.hook_0_5s || '')}</div>
              <div><strong>5-20s 展示：</strong>${esc(v.tiktok_script.body_5_20s || '')}</div>
              <div><strong>20-30s CTA：</strong>${esc(v.tiktok_script.cta_20_30s || '')}</div>
            </div>
          </details>
        ` : ''}
        <div class="grid sm:grid-cols-2 gap-3 text-xs">
          <div>
            <span class="text-stone-400 block mb-0.5">Hashtags</span>
            <input id="ver-tags-${idx}" value="${esc((v.hashtags || []).join(' '))}" class="w-full px-2.5 py-1.5 rounded-lg border border-stone-200" />
          </div>
          <div>
            <span class="text-stone-400 block mb-0.5">行动号召 CTA</span>
            <input id="ver-cta-${idx}" value="${esc(v.call_to_action || '')}" class="w-full px-2.5 py-1.5 rounded-lg border border-stone-200" />
          </div>
        </div>
        <div class="flex flex-wrap justify-end gap-2 pt-2 border-t border-stone-100">
          <button onclick="saveStudioVersion(${idx}, 'draft', false)" class="px-4 py-2 rounded-xl border border-stone-300 text-xs font-semibold hover:bg-stone-50">保存草稿</button>
          <button onclick="saveStudioVersion(${idx}, 'scheduled', true)" class="px-4 py-2 rounded-xl bg-stone-900 text-white text-xs font-semibold hover:bg-stone-800">加入发布日历</button>
        </div>
      </div>
    `).join('')}
  `;
}

async function saveStudioVersion(idx, statusVal, scheduleToday) {
  const { versions, request } = state.studioResults;
  const v = versions[idx];
  const headline = document.getElementById(`ver-head-${idx}`).value;
  const caption = document.getElementById(`ver-cap-${idx}`).value;
  const tags = document.getElementById(`ver-tags-${idx}`).value.split(/\s+/).filter(Boolean);
  const cta = document.getElementById(`ver-cta-${idx}`).value;
  const sched = scheduleToday ? new Date(Date.now() + 24 * 3600 * 1000).toISOString() : null;

  try {
    await api('/api/content', {
      method: 'POST',
      body: JSON.stringify({
        product_id: request.product_id || null,
        title: headline,
        theme: request.objective,
        platform: request.platform,
        language: request.language,
        content_type: request.platform === 'TikTok' ? 'video_script' : 'post',
        objective: request.objective,
        style_label: v.version_label || request.style,
        status: statusVal,
        scheduled_at: sched,
        headline,
        caption,
        hashtags: tags,
        call_to_action: cta,
        script: v.tiktok_script || {},
      }),
    });
    showToast(scheduleToday ? '已加入发布日历！' : '已保存为草稿！', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

/* ---------- Page 4: Weekly Plan ---------- */

async function renderWeeklyPlan() {
  const res = await api('/api/calendar');
  state.calendarPosts = res.items || [];

  const rowsHtml = state.calendarPosts.length
    ? state.calendarPosts.map((p) => {
        const sm = STATUS_META[p.status] || STATUS_META.draft;
        const dt = p.scheduled_at ? new Date(p.scheduled_at) : null;
        const weekday = dt ? dt.toLocaleDateString('zh-CN', { weekday: 'long' }) : '待定';
        const dateStr = dt ? dt.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' }) : '';
        return `
          <tr class="border-b border-stone-100 hover:bg-stone-50/70">
            <td class="py-3.5 px-4 whitespace-nowrap">
              <div class="text-sm font-semibold text-stone-900">${esc(weekday)}</div>
              <div class="text-[11px] text-stone-400">${esc(dateStr)}</div>
            </td>
            <td class="py-3.5 px-4">
              <div class="text-sm font-medium text-stone-900">${esc(p.title)}</div>
              <div class="text-xs text-stone-400 line-clamp-1">${esc(p.caption || '')}</div>
            </td>
            <td class="py-3.5 px-4 text-xs text-stone-600">${esc(p.product_name || '店铺通用')}</td>
            <td class="py-3.5 px-4 text-xs font-semibold">${esc(p.platform)}</td>
            <td class="py-3.5 px-4"><span class="px-2.5 py-1 rounded-full text-[11px] font-semibold ${sm.cls}">${sm.label}</span></td>
            <td class="py-3.5 px-4 text-right whitespace-nowrap space-x-1.5">
              ${p.status !== 'approved' && p.status !== 'published' ? `<button onclick="approvePost('${esc(p.id)}')" class="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-semibold hover:bg-emerald-100">批准</button>` : ''}
              ${p.status !== 'published' ? `<button onclick="publishPost('${esc(p.id)}')" class="px-2.5 py-1 rounded-lg bg-purple-50 text-purple-700 text-xs font-semibold hover:bg-purple-100">标记已发布</button>` : ''}
              <button onclick="openEditPostModal('${esc(p.id)}', 'weekly')" class="px-2.5 py-1 rounded-lg border border-stone-200 text-xs font-medium hover:bg-stone-100">查看/编辑</button>
            </td>
          </tr>
        `;
      }).join('')
    : `<tr><td colspan="6" class="py-12 text-center text-sm text-stone-400">暂无本周营销计划，点击右上角「AI 一键生成本周计划」立即规划周一至周五发布内容！</td></tr>`;

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in space-y-6">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 class="text-2xl font-bold text-stone-900">AI 一周营销计划 Weekly Plan</h2>
          <p class="text-sm text-stone-500 mt-1">帮老板把每天发什么提前排好，只使用店主授权的商品与店铺素材。</p>
        </div>
        <button id="gen-week-btn" onclick="generateWeeklyPlan()" class="px-5 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-sm font-semibold shrink-0">
          ✨ AI 一键生成本周计划
        </button>
      </div>

      <div class="bg-white rounded-2xl border border-stone-200/80 overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="bg-stone-50 text-[11px] uppercase text-stone-500 border-b border-stone-100">
              <th class="py-3 px-4">星期</th>
              <th class="py-3 px-4">内容主题与文案预览</th>
              <th class="py-3 px-4">关联商品</th>
              <th class="py-3 px-4">平台</th>
              <th class="py-3 px-4">状态</th>
              <th class="py-3 px-4 text-right">操作</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>
  `;
}

async function generateWeeklyPlan() {
  const btn = document.getElementById('gen-week-btn');
  btn.disabled = true;
  btn.textContent = 'AI 正在为您排期周一至周五 5 篇内容...';
  try {
    await api('/api/ai/generate-weekly-plan', { method: 'POST' });
    showToast('已生成本周 5 天营销计划！', 'success');
    await renderWeeklyPlan();
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '✨ AI 一键生成本周计划'; }
  }
}

async function approvePost(id) {
  try {
    await api(`/api/content/${id}/approve`, { method: 'POST' });
    showToast('已审核批准', 'success');
    await renderWeeklyPlan();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function publishPost(id) {
  try {
    await api(`/api/content/${id}/published`, { method: 'POST' });
    showToast('已标记为已发布', 'success');
    await renderWeeklyPlan();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

/* ---------- Page 5: Brand Profile ---------- */

async function renderBrandProfile() {
  const res = await api('/api/brand-profile');
  const bp = res.profile;
  state.brandProfile = bp;
  const sc = bp.social_channels || {};
  const langs = bp.languages || [];

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in max-w-3xl space-y-6">
      <div>
        <h2 class="text-2xl font-bold text-stone-900">品牌设置 Brand Profile</h2>
        <p class="text-sm text-stone-500 mt-1">这里相当于 AI 的长期记忆。每次创作文案时系统都会读取这份档案，保证不同店铺的文案各有专属风格。</p>
      </div>

      <form onsubmit="saveBrandProfile(event)" class="bg-white p-6 sm:p-8 rounded-2xl border border-stone-200/80 space-y-5">
        <div class="grid sm:grid-cols-2 gap-4">
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">店铺名称</label>
            <input id="bp-name" required value="${esc(bp.brand_name)}" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">地点 / 城市</label>
            <input id="bp-loc" value="${esc(bp.location)}" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
        </div>
        <div>
          <label class="block text-xs font-semibold text-stone-700 mb-1">店铺简介</label>
          <textarea id="bp-desc" rows="2" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm">${esc(bp.description)}</textarea>
        </div>
        <div class="grid sm:grid-cols-2 gap-4">
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">目标客户</label>
            <input id="bp-audience" value="${esc(bp.target_audience)}" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">主要商品</label>
            <input id="bp-products" value="${esc(bp.main_products)}" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
        </div>
        <div>
          <label class="block text-xs font-semibold text-stone-700 mb-1">品牌风格（例如：年轻、时尚、优雅、亲切）</label>
          <input id="bp-tone" value="${esc(bp.brand_tone)}" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-semibold text-stone-700 mb-1.5">常用语言</label>
          <div class="flex gap-4 text-sm">
            <label class="flex items-center gap-2"><input type="checkbox" id="bp-lang-en" ${langs.includes('en') ? 'checked' : ''} /> English</label>
            <label class="flex items-center gap-2"><input type="checkbox" id="bp-lang-zh" ${langs.includes('zh-CN') ? 'checked' : ''} /> 简体中文</label>
          </div>
        </div>
        <div class="grid sm:grid-cols-2 gap-4">
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">Instagram 账号</label>
            <input id="bp-ig" value="${esc(sc.instagram || '')}" placeholder="@lunafashion" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
          <div>
            <label class="block text-xs font-semibold text-stone-700 mb-1">TikTok / 小红书账号</label>
            <input id="bp-tt" value="${esc(sc.tiktok || '')}" placeholder="@lunafashion" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
          </div>
        </div>
        <div>
          <label class="block text-xs font-semibold text-stone-700 mb-1">内容偏好与禁区（逗号分隔）</label>
          <input id="bp-prefs" value="${esc((bp.content_preferences || []).join(', '))}" class="w-full px-3.5 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
        <div class="pt-2 flex justify-end">
          <button type="submit" class="px-6 py-2.5 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-sm font-semibold">
            保存品牌记忆
          </button>
        </div>
      </form>
    </div>
  `;
}

async function saveBrandProfile(e) {
  e.preventDefault();
  const langs = [];
  if (document.getElementById('bp-lang-en').checked) langs.push('en');
  if (document.getElementById('bp-lang-zh').checked) langs.push('zh-CN');
  try {
    const res = await api('/api/brand-profile', {
      method: 'PUT',
      body: JSON.stringify({
        brand_name: document.getElementById('bp-name').value,
        location: document.getElementById('bp-loc').value,
        description: document.getElementById('bp-desc').value,
        target_audience: document.getElementById('bp-audience').value,
        main_products: document.getElementById('bp-products').value,
        brand_tone: document.getElementById('bp-tone').value,
        languages: langs.length ? langs : ['en'],
        social_channels: {
          instagram: document.getElementById('bp-ig').value,
          tiktok: document.getElementById('bp-tt').value,
        },
        content_preferences: document.getElementById('bp-prefs').value.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
        hashtag_rules: state.brandProfile?.hashtag_rules || [],
      }),
    });
    state.me.tenant.name = res.profile.brand_name;
    showAppShell();
    showToast('品牌档案已更新，下次 AI 生成立即生效！', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

/* ---------- Page 6: Content Library ---------- */

async function renderLibrary(filters = {}) {
  const [prodRes, contentRes] = await Promise.all([
    api('/api/products'),
    api(`/api/content?${new URLSearchParams(
      Object.fromEntries(Object.entries(filters).filter(([, v]) => v))
    ).toString()}`),
  ]);
  state.products = prodRes.items || [];
  state.libraryPosts = contentRes.items || [];

  const cardsHtml = state.libraryPosts.length
    ? state.libraryPosts.map((p) => {
        const sm = STATUS_META[p.status] || STATUS_META.draft;
        return `
          <div class="bg-white p-5 rounded-2xl border border-stone-200/80 space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-stone-100 text-stone-800">${esc(p.platform)}</span>
                <span class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${sm.cls}">${sm.label}</span>
                <span class="text-[11px] text-stone-400">版本 v${p.current_version}</span>
              </div>
              <span class="text-[11px] text-stone-400">${esc((p.created_at || '').slice(0, 10))}</span>
            </div>
            <div>
              <h4 class="font-semibold text-stone-900">${esc(p.title)}</h4>
              <p class="text-xs text-stone-400 mt-0.5">商品：${esc(p.product_name || '通用内容')} · 主题：${esc(p.theme || '-')}</p>
            </div>
            <p class="text-sm text-stone-600 line-clamp-3 whitespace-pre-line">${esc(p.caption || '')}</p>
            <div class="flex flex-wrap justify-end gap-2 pt-2 border-t border-stone-100">
              <button onclick="openVersionHistory('${esc(p.id)}')" class="px-3 py-1.5 rounded-lg border border-stone-200 text-xs font-medium hover:bg-stone-50">修改历史 (v${p.current_version})</button>
              <button onclick="openEditPostModal('${esc(p.id)}', 'library')" class="px-3 py-1.5 rounded-lg bg-stone-900 text-white text-xs font-medium hover:bg-stone-800">编辑文案</button>
              <button onclick="deleteLibraryPost('${esc(p.id)}')" class="px-3 py-1.5 rounded-lg text-rose-600 text-xs hover:bg-rose-50">删除</button>
            </div>
          </div>
        `;
      }).join('')
    : `<div class="py-12 text-center bg-white rounded-2xl border border-dashed border-stone-300 text-sm text-stone-400">没有找到符合条件的内容记录。</div>`;

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in space-y-6">
      <div>
        <h2 class="text-2xl font-bold text-stone-900">内容管理 Content Library</h2>
        <p class="text-sm text-stone-500 mt-1">保存所有历史文案与视频脚本，支持多维度搜索与修改历史回滚，不怕误改或误删。</p>
      </div>

      <div class="bg-white p-4 rounded-2xl border border-stone-200/80 grid sm:grid-cols-4 gap-3">
        <input id="lib-q" value="${esc(filters.search || '')}" placeholder="搜索关键词 / 主题..." class="px-3 py-2 rounded-xl border border-stone-300 text-xs" />
        <select id="lib-plat" class="px-3 py-2 rounded-xl border border-stone-300 text-xs bg-white">
          <option value="">全部平台</option>
          ${['Instagram', 'Facebook', '小红书', 'TikTok'].map((pl) => `<option value="${pl}" ${filters.platform === pl ? 'selected' : ''}>${pl}</option>`).join('')}
        </select>
        <select id="lib-stat" class="px-3 py-2 rounded-xl border border-stone-300 text-xs bg-white">
          <option value="">全部状态</option>
          ${Object.entries(STATUS_META).map(([k, v]) => `<option value="${k}" ${filters.status === k ? 'selected' : ''}>${v.label}</option>`).join('')}
        </select>
        <button onclick="applyLibraryFilter()" class="px-4 py-2 rounded-xl bg-stone-900 text-white text-xs font-semibold">筛选查询</button>
      </div>

      <div class="space-y-4">${cardsHtml}</div>
    </div>
  `;
}

function applyLibraryFilter() {
  renderLibrary({
    search: document.getElementById('lib-q').value,
    platform: document.getElementById('lib-plat').value,
    status: document.getElementById('lib-stat').value,
  });
}

function openEditPostModal(postId, originPage) {
  const list = originPage === 'weekly' ? state.calendarPosts : state.libraryPosts;
  const p = list.find((x) => x.id === postId);
  if (!p) return;

  openModal(`
    <form onsubmit="submitEditPost(event, '${esc(postId)}', '${originPage}')" class="space-y-4">
      <div class="flex items-center justify-between">
        <h3 class="text-lg font-bold">编辑内容（保存将自动生成版本 v${p.current_version + 1}）</h3>
        <button type="button" onclick="closeModal()" class="text-stone-400">✕</button>
      </div>
      <div class="grid sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">标题</label>
          <input id="ep-title" value="${esc(p.title)}" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
        </div>
        <div>
          <label class="block text-xs font-medium text-stone-600 mb-1">状态</label>
          <select id="ep-status" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm bg-white">
            ${Object.entries(STATUS_META).map(([k, v]) => `<option value="${k}" ${p.status === k ? 'selected' : ''}>${v.label}</option>`).join('')}
          </select>
        </div>
      </div>
      <div>
        <label class="block text-xs font-medium text-stone-600 mb-1">文案正文</label>
        <textarea id="ep-caption" rows="5" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm">${esc(p.caption || '')}</textarea>
      </div>
      <div>
        <label class="block text-xs font-medium text-stone-600 mb-1">行动号召 CTA</label>
        <input id="ep-cta" value="${esc(p.call_to_action || '')}" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-sm" />
      </div>
      <div class="flex justify-end gap-2">
        <button type="button" onclick="closeModal()" class="px-4 py-2 rounded-xl border border-stone-300 text-xs font-semibold">取消</button>
        <button type="submit" class="px-5 py-2 rounded-xl bg-brand-600 text-white text-xs font-semibold">保存新版本</button>
      </div>
    </form>
  `);
}

async function submitEditPost(e, postId, originPage) {
  e.preventDefault();
  try {
    await api(`/api/content/${postId}`, {
      method: 'PATCH',
      body: JSON.stringify({
        title: document.getElementById('ep-title').value,
        headline: document.getElementById('ep-title').value,
        status: document.getElementById('ep-status').value,
        caption: document.getElementById('ep-caption').value,
        call_to_action: document.getElementById('ep-cta').value,
      }),
    });
    closeModal();
    showToast('已保存新版本并保留历史记录', 'success');
    if (originPage === 'weekly') await renderWeeklyPlan();
    else await renderLibrary();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function openVersionHistory(postId) {
  try {
    const res = await api(`/api/content/${postId}/versions`);
    const versions = res.versions || [];
    openModal(`
      <div class="space-y-4">
        <div class="flex items-center justify-between">
          <h3 class="text-lg font-bold">修改历史记录</h3>
          <button onclick="closeModal()" class="text-stone-400">✕</button>
        </div>
        <div class="space-y-3">
          ${versions.map((v) => `
            <div class="p-4 rounded-xl border border-stone-200 bg-stone-50/70 space-y-2">
              <div class="flex items-center justify-between">
                <span class="text-xs font-bold text-stone-900">版本 v${v.version_number}</span>
                <span class="text-[11px] text-stone-400">${esc((v.created_at || '').slice(0, 19).replace('T', ' '))}</span>
              </div>
              <div class="text-xs font-semibold text-stone-800">${esc(v.headline)}</div>
              <p class="text-xs text-stone-600 whitespace-pre-line">${esc(v.caption)}</p>
              <div class="flex justify-end">
                <button onclick="restoreVersion('${esc(postId)}', ${v.version_number})" class="px-3 py-1 rounded-lg bg-white border border-stone-300 text-[11px] font-semibold hover:bg-stone-100">恢复为此版本</button>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function restoreVersion(postId, versionNumber) {
  try {
    await api(`/api/content/${postId}/restore/${versionNumber}`, { method: 'POST' });
    closeModal();
    showToast(`已恢复到 v${versionNumber} 的内容`, 'success');
    await renderLibrary();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteLibraryPost(postId) {
  if (!confirm('确认删除这条内容吗？')) return;
  try {
    await api(`/api/content/${postId}`, { method: 'DELETE' });
    showToast('内容已删除', 'success');
    await renderLibrary();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

/* ---------- Page 7: Analytics ---------- */

async function renderAnalytics() {
  const [metricsRes, contentRes] = await Promise.all([api('/api/metrics'), api('/api/content')]);
  state.analytics = metricsRes;
  const rep = metricsRes.report;
  const t = rep.totals;
  const posts = contentRes.items || [];

  const postOptions = posts.map((p) => `<option value="${esc(p.id)}">[${esc(p.platform)}] ${esc(p.title)}</option>`).join('');
  const maxPlatViews = Math.max(1, ...(rep.by_platform || []).map((x) => x.views));

  document.getElementById('page-content').innerHTML = `
    <div class="fade-in space-y-6">
      <div>
        <h2 class="text-2xl font-bold text-stone-900">数据分析 Analytics</h2>
        <p class="text-sm text-stone-500 mt-1">登记帖子发布后的浏览与 WhatsApp 询盘数据，形成“发布 → 复盘 → 优化下周选题”的数据闭环。</p>
      </div>

      <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">累计浏览量</div>
          <div class="text-2xl font-bold text-stone-900 mt-2">${t.views.toLocaleString()}</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">总互动数 (赞/评/转/藏)</div>
          <div class="text-2xl font-bold text-stone-900 mt-2">${t.engagements.toLocaleString()}</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">平均互动率</div>
          <div class="text-2xl font-bold text-sky-600 mt-2">${t.engagement_rate}%</div>
        </div>
        <div class="bg-white p-5 rounded-2xl border border-stone-200/80">
          <div class="text-xs text-stone-500">带来询盘数 (DM / WhatsApp)</div>
          <div class="text-2xl font-bold text-brand-600 mt-2">${t.inquiries} 次</div>
        </div>
      </div>

      <div class="grid lg:grid-cols-12 gap-6">
        <div class="lg:col-span-7 space-y-6">
          <div class="bg-stone-900 text-white p-6 rounded-2xl space-y-3">
            <h3 class="font-semibold text-base flex items-center gap-2"><span>💡</span> 老板经营复盘报告</h3>
            <ul class="space-y-2 text-sm text-stone-200">
              ${(rep.insights || []).map((ins) => `<li class="flex gap-2"><span class="text-amber-300">•</span><span>${esc(ins)}</span></li>`).join('')}
            </ul>
          </div>

          <div class="bg-white p-6 rounded-2xl border border-stone-200/80 space-y-4">
            <h3 class="font-semibold text-stone-900">各平台转化表现</h3>
            ${(rep.by_platform || []).length ? rep.by_platform.map((pl) => `
              <div class="space-y-1">
                <div class="flex justify-between text-xs">
                  <span class="font-semibold text-stone-800">${esc(pl.platform)} (${pl.posts} 篇)</span>
                  <span class="text-stone-500">浏览 ${pl.views} · 询盘 <strong class="text-brand-600">${pl.inquiries}</strong> · 互动率 ${pl.engagement_rate}%</span>
                </div>
                <div class="h-2.5 bg-stone-100 rounded-full overflow-hidden">
                  <div class="h-full bg-brand-600 rounded-full" style="width:${Math.round((pl.views / maxPlatViews) * 100)}%"></div>
                </div>
              </div>
            `).join('') : '<div class="text-xs text-stone-400">暂无平台数据</div>'}
          </div>
        </div>

        <form onsubmit="submitMetric(event)" class="lg:col-span-5 bg-white p-6 rounded-2xl border border-stone-200/80 space-y-4">
          <h3 class="font-semibold text-stone-900">手动登记发布后数据</h3>
          <div>
            <label class="block text-xs font-medium text-stone-600 mb-1">选择对应内容</label>
            <select id="mt-post" required class="w-full px-3 py-2 rounded-xl border border-stone-300 text-xs bg-white">
              ${postOptions || '<option value="">请先在创作中心保存内容</option>'}
            </select>
          </div>
          <div>
            <label class="block text-xs font-medium text-stone-600 mb-1">发布 / 统计日期</label>
            <input id="mt-date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="w-full px-3 py-2 rounded-xl border border-stone-300 text-xs" />
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs text-stone-600 mb-1">浏览量 Views</label><input id="mt-views" type="number" min="0" value="1200" class="w-full px-3 py-1.5 rounded-xl border border-stone-300 text-sm" /></div>
            <div><label class="block text-xs text-stone-600 mb-1">点赞 Likes</label><input id="mt-likes" type="number" min="0" value="85" class="w-full px-3 py-1.5 rounded-xl border border-stone-300 text-sm" /></div>
            <div><label class="block text-xs text-stone-600 mb-1">评论 Comments</label><input id="mt-comments" type="number" min="0" value="12" class="w-full px-3 py-1.5 rounded-xl border border-stone-300 text-sm" /></div>
            <div><label class="block text-xs text-stone-600 mb-1">分享 Shares</label><input id="mt-shares" type="number" min="0" value="9" class="w-full px-3 py-1.5 rounded-xl border border-stone-300 text-sm" /></div>
            <div><label class="block text-xs text-stone-600 mb-1">收藏 Saves</label><input id="mt-saves" type="number" min="0" value="34" class="w-full px-3 py-1.5 rounded-xl border border-stone-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold text-brand-700 mb-1">询盘数量 (WhatsApp)</label><input id="mt-inquiries" type="number" min="0" value="7" class="w-full px-3 py-1.5 rounded-xl border border-brand-400 text-sm" /></div>
          </div>
          <button type="submit" class="w-full py-2.5 rounded-xl bg-stone-900 text-white text-xs font-semibold hover:bg-stone-800">
            保存数据并更新报告
          </button>
        </form>
      </div>
    </div>
  `;
}

async function submitMetric(e) {
  e.preventDefault();
  const postId = document.getElementById('mt-post').value;
  if (!postId) return showToast('请先选择关联内容', 'error');
  try {
    await api('/api/metrics', {
      method: 'POST',
      body: JSON.stringify({
        post_id: postId,
        recorded_at: document.getElementById('mt-date').value,
        views: parseInt(document.getElementById('mt-views').value || '0', 10),
        likes: parseInt(document.getElementById('mt-likes').value || '0', 10),
        comments: parseInt(document.getElementById('mt-comments').value || '0', 10),
        shares: parseInt(document.getElementById('mt-shares').value || '0', 10),
        saves: parseInt(document.getElementById('mt-saves').value || '0', 10),
        inquiries: parseInt(document.getElementById('mt-inquiries').value || '0', 10),
      }),
    });
    showToast('互动数据已保存，洞察报告已刷新！', 'success');
    await renderAnalytics();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

bootstrapSession();
